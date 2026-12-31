"""Backup que abre em outro computador e backup automático semanal.

A base do dia a dia usa uma chave que só existe no cofre deste computador. A cópia portátil (`.tabimoney`) usa a
senha escolhida pela pessoa: é uma base SQLCipher com os mesmos dados e, em duas tabelas à parte, os comprovantes e
a versão do app que a gerou. As credenciais da Pluggy e da brapi continuam só no cofre e nunca entram na cópia.

A senha fica no cofre para o backup semanal funcionar sozinho. Sem senha, o semanal é uma cópia comum na pasta de
backups do app, que só abre aqui; por isso escolher outra pasta exige a senha.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import sys
import tempfile
import threading
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

import sqlcipher3

from app import __version__, db, db_crypto
from app.db import get_setting, set_setting
from app.security import get_secret, save_secret

SUFFIX = ".tabimoney"
PASSWORD_SECRET = "backup_password"
MIN_PASSWORD = 10
KEEP = 8
INTERVAL = timedelta(days=7)
RETRY_AFTER = timedelta(hours=1)
INFO_TABLE, FILES_TABLE = "backup_portatil_info", "backup_portatil_anexo"

KEY_ENABLED = "backup_auto_enabled"
KEY_FOLDER = "backup_auto_folder"
KEY_LAST = "backup_auto_last"
KEY_ERROR = "backup_auto_error"
KEY_FILES = "backup_auto_files"

_STORED_NAME = re.compile(r"[0-9a-f]{32}\.[a-z0-9]{1,5}")
log = logging.getLogger("tabimoney.copias")
_lock = threading.Lock()


# ---------------------------------------------------------------- senha

def check_password(password: str) -> str:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"A senha do backup precisa ter pelo menos {MIN_PASSWORD} caracteres.")
    if any(unicodedata.category(char) == "Cc" for char in password):
        raise ValueError("A senha do backup tem um caractere que não dá para digitar. Escolha outra.")
    return password


def set_password(password: str) -> None:
    save_secret(PASSWORD_SECRET, check_password(password))


def saved_password() -> str:
    """A senha guardada no cofre, ou "" se não há senha ou o cofre não responde."""
    try:
        return get_secret(PASSWORD_SECRET) or ""
    except Exception:  # noqa: BLE001 - cofre indisponível vale como sem senha
        return ""


def remember_password(password: str) -> None:
    """Num computador novo, a senha que abriu o backup passa a valer para os próximos. Nunca troca uma já guardada."""
    if saved_password():
        return
    try:
        set_password(password)
    except Exception:  # noqa: BLE001 - sem cofre, a restauração continua valendo; a pessoa cria a senha depois
        log.warning("A senha do backup não pôde ser guardada no cofre")


# ---------------------------------------------------------------- cópia portátil

@contextmanager
def _workdir() -> Iterator[Path]:
    # dentro da pasta de dados, e não na temporária do sistema: o arquivo intermediário também é criptografado
    with tempfile.TemporaryDirectory(prefix="backup-", dir=db.data_dir(), ignore_cleanup_errors=True) as folder:
        yield Path(folder)


def _attachments_dir() -> Path:
    from app.services.transactions import attachments_dir

    return attachments_dir()


def write_portable(destination: Path, password: str) -> Path:
    """Gera a cópia com senha em `destination` e confere o conteúdo antes de devolver."""
    phrase = db_crypto.Passphrase(check_password(password))
    source = db.database_path()
    key, _ = db_crypto.prepare_database(source)
    with _workdir() as folder:
        plain = folder / "base.sqlite3"
        portable = folder / "copia.sqlite3"
        db_crypto.backup_database(source, plain, key)
        expected = db_crypto.export_copy(plain, key, portable, phrase)
        connection = db_crypto.connect(portable, phrase)
        try:
            if db_crypto.fingerprint(connection) != expected:
                raise db_crypto.DatabaseCryptoError("O backup não confere com a base original.")
            connection.execute(f"CREATE TABLE {INFO_TABLE} (versao_app TEXT NOT NULL, criado_em TEXT NOT NULL)")
            connection.execute(f"INSERT INTO {INFO_TABLE} VALUES (?, ?)",
                               (__version__, datetime.now(timezone.utc).isoformat(timespec="seconds")))
            connection.execute(f"CREATE TABLE {FILES_TABLE} (stored_name TEXT PRIMARY KEY, content BLOB NOT NULL)")
            receipts = _attachments_dir()
            for row in connection.execute(
                "SELECT DISTINCT stored_name FROM transaction_attachment WHERE deleted_at IS NULL"
            ).fetchall():
                path = receipts / Path(row[0]).name
                if path.is_file():
                    connection.execute(f"INSERT INTO {FILES_TABLE} VALUES (?, ?)", (path.name, path.read_bytes()))
            connection.commit()
            if connection.execute("PRAGMA cipher_integrity_check").fetchall():
                raise db_crypto.DatabaseCryptoError("A verificação de autenticação do backup falhou.")
        finally:
            connection.close()
        _place(portable, destination)
    return destination


def _place(source: Path, destination: Path) -> None:
    """Copia para a pasta escolhida (outro disco, nuvem) sem nunca deixar um arquivo pela metade com o nome final."""
    partial = destination.with_name(destination.name + ".parte")
    try:
        shutil.copyfile(source, partial)
        if partial.stat().st_size != source.stat().st_size:
            raise OSError("a cópia ficou incompleta")
        os.replace(partial, destination)
    except OSError:
        try:
            partial.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def unpack(portable: Path, destination: Path, key: db_crypto.DatabaseKey, password: str) -> None:
    """Abre a cópia com a senha e grava em `destination` uma base com a chave deste computador, já com os
    comprovantes de volta na pasta deles."""
    db_crypto.export_copy(portable, db_crypto.Passphrase(password), destination, key)
    connection = db_crypto.connect(destination, key)
    try:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}
        if FILES_TABLE in tables:
            folder = _attachments_dir()
            for name in [r[0] for r in connection.execute(f"SELECT stored_name FROM {FILES_TABLE}")]:
                target = folder / str(name)
                if not _STORED_NAME.fullmatch(str(name)) or target.exists():
                    continue
                content = connection.execute(
                    f"SELECT content FROM {FILES_TABLE} WHERE stored_name = ?", (name,)).fetchone()[0]
                target.write_bytes(content)
        for table in (FILES_TABLE, INFO_TABLE):
            connection.execute(f"DROP TABLE IF EXISTS {table}")
        connection.commit()
        connection.execute("VACUUM")  # sem isto, a base ficaria com o espaço dos comprovantes
    finally:
        connection.close()


def file_name(prefix: str = "tabimoney-backup", suffix: str = SUFFIX) -> str:
    return f"{prefix}-{datetime.now().astimezone().strftime('%Y%m%d-%H%M%S')}{suffix}"


# ---------------------------------------------------------------- backup semanal

def enabled() -> bool:
    return get_setting(KEY_ENABLED, "1") == "1"


def default_folder() -> Path:
    return db.data_dir() / "backups"


def check_folder(text: str) -> Path | None:
    """Valida a pasta escolhida (None = a do app). Aceita o caminho entre aspas que o Windows copia."""
    value = (text or "").strip().strip("\"'").strip()
    if not value:
        return None
    folder = Path(value).expanduser()
    if not folder.is_absolute():
        raise ValueError("Informe o caminho completo da pasta, por exemplo o que aparece na barra de endereço dela.")
    if not folder.is_dir():
        raise ValueError(f"A pasta {folder} não existe neste computador. Crie a pasta e tente de novo.")
    try:
        with tempfile.TemporaryFile(dir=folder):
            pass
    except OSError as exc:
        raise ValueError(f"O Tabimoney não consegue gravar em {folder}. Escolha outra pasta.") from exc
    if folder.resolve() == default_folder().resolve():
        return None
    if not saved_password():
        raise ValueError("Para guardar em outra pasta, crie antes a senha do backup: sem ela, a cópia só abre aqui.")
    return folder


def set_folder(text: str) -> Path | None:
    folder = check_folder(text)
    set_setting(KEY_FOLDER, str(folder) if folder else "")
    set_setting(KEY_ERROR, "")
    return folder


def suggested_folders() -> list[str]:
    """Pastas que costumam ir para a nuvem e existem neste computador, para completar o campo."""
    home = Path.home()
    options = [Path(os.environ[name]) for name in ("OneDrive", "OneDriveConsumer") if os.environ.get(name)]
    options += [home / "OneDrive", home / "Dropbox", home / "Google Drive"]
    if sys.platform == "darwin":
        options.append(home / "Library" / "Mobile Documents" / "com~apple~CloudDocs")
        options += sorted((home / "Library" / "CloudStorage").glob("*"))
    found: list[str] = []
    for option in options:
        try:
            if option.is_dir() and str(option) not in found:
                found.append(str(option))
        except OSError:
            continue
    return found


def _last() -> datetime | None:
    try:
        found = datetime.fromisoformat(get_setting(KEY_LAST))
    except ValueError:
        return None
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def is_due(now: datetime | None = None) -> bool:
    if not enabled():
        return False
    now, last = now or datetime.now(timezone.utc), _last()
    if last and timedelta(0) <= now - last < INTERVAL:
        return False
    return bool(db.rows(
        "SELECT 1 FROM financial_account UNION ALL SELECT 1 FROM physical_asset LIMIT 1"
    ))


def _created_files() -> list[str]:
    try:
        found = json.loads(get_setting(KEY_FILES) or "[]")
    except ValueError:
        return []
    return [str(item) for item in found] if isinstance(found, list) else []


def _prune(files: list[str]) -> list[str]:
    """Mantém as últimas cópias semanais. Só apaga arquivos que esta rotina criou, nunca o que mais houver na pasta."""
    kept, old = files[-KEEP:], files[:-KEEP]
    for name in old:
        try:
            Path(name).unlink(missing_ok=True)
        except OSError:
            kept.insert(0, name)  # pasta fora do ar: tenta de novo na próxima
    return kept


def run_weekly() -> Path:
    """Faz a cópia da semana agora e apaga as mais antigas."""
    with _lock:
        password, chosen = saved_password(), get_setting(KEY_FOLDER)
        try:
            folder = Path(chosen) if chosen else default_folder()
            if chosen and not password:
                raise ValueError("Falta a senha do backup neste computador. Crie a senha em Configurações.")
            if chosen and not folder.is_dir():
                raise ValueError(f"A pasta {folder} não foi encontrada. Conecte o disco ou escolha outra pasta.")
            folder.mkdir(parents=True, exist_ok=True)
            if password:
                path = write_portable(folder / file_name("tabimoney-semanal"), password)
            else:
                path = folder / file_name("tabimoney-semanal", ".sqlite3")
                key, _ = db_crypto.prepare_database(db.database_path())
                db_crypto.backup_database(db.database_path(), path, key)
        except (ValueError, OSError, db_crypto.DatabaseCryptoError, sqlcipher3.Error) as exc:
            message = str(exc) if isinstance(exc, (ValueError, db_crypto.DatabaseCryptoError)) else (
                "Não deu para gravar a cópia. Confira o espaço e a permissão da pasta.")
            log.warning("Backup semanal não foi feito: %s", exc)
            if get_setting(KEY_ERROR) != message:
                set_setting(KEY_ERROR, message)
            raise ValueError(message) from exc
        set_setting(KEY_LAST, datetime.now(timezone.utc).isoformat(timespec="seconds"))
        set_setting(KEY_ERROR, "")
        set_setting(KEY_FILES, json.dumps(_prune([*_created_files(), str(path)]), ensure_ascii=False))
        return path


_next_try: datetime | None = None


def auto_weekly_once() -> None:
    """Chamada pelo agendador a cada minuto; uma falha (disco desconectado) espera uma hora para tentar de novo."""
    global _next_try
    now = datetime.now(timezone.utc)
    if (_next_try and now < _next_try) or not is_due(now):
        return
    try:
        run_weekly()
        _next_try = None
    except ValueError:
        _next_try = now + RETRY_AFTER


def summary() -> dict[str, Any]:
    chosen = get_setting(KEY_FOLDER)
    return {
        "enabled": enabled(), "folder": chosen or str(default_folder()), "chosen_folder": chosen,
        "last": get_setting(KEY_LAST), "error": get_setting(KEY_ERROR), "keep": KEEP,
        "has_password": bool(saved_password()), "min_password": MIN_PASSWORD, "suggestions": suggested_folders(),
    }


def problem() -> dict[str, str] | None:
    """Aviso de Revisar quando a cópia da semana não saiu."""
    error = get_setting(KEY_ERROR)
    if not error or not enabled():
        return None
    return {"title": "O backup semanal não foi feito", "sub": error}
