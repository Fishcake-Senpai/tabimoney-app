from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime
from pathlib import Path
from typing import BinaryIO, Callable, Iterator, TypeVar

import sqlcipher3

from app import db_crypto


ROOT_DIR = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = ROOT_DIR / "migrations"
REQUIRED_SCHEMA_OBJECTS = {
    "app_setting", "sync_run", "financial_account", "account_balance_snapshot",
    "cash_transaction", "instrument", "investment_event", "position_snapshot",
    "daily_quote", "reconciliation_note", "v_latest_position_per_account",
    "v_portfolio_positions", "v_asset_valuation", "v_portfolio_totals",
    "v_bank_latest_balances", "v_personal_totals", "v_position_reconciliation",
    "v_bank_balance_reconciliation", "fixed_income_snapshot", "benchmark_quote",
    "household_member", "pluggy_connection", "pluggy_item",
}
REQUIRED_SCHEMA_COLUMNS = {
    "sync_run": {"external_updated_at"},
    "cash_transaction": {"status", "category", "statement_ref"},
    "financial_account": {"credit_limit_cents", "available_limit_cents", "member_id"},
    "fixed_income_snapshot": {"purchase_date"},
}


def data_dir() -> Path:
    """Pasta dos dados: %LOCALAPPDATA%\\FinancasPessoais no Windows, ~/Library/Application Support/Tabimoney no
    macOS, $XDG_DATA_HOME/tabimoney (ou ~/.local/share/tabimoney) no Linux."""
    if os.name == "nt":
        folder = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "FinancasPessoais"
    elif sys.platform == "darwin":
        folder = Path.home() / "Library" / "Application Support" / "Tabimoney"
    else:
        folder = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "tabimoney"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


# Troca a base só no contexto atual (uma requisição, um comando): é o que isola a demonstração (app/demo.py).
_database_override: ContextVar[Path | None] = ContextVar("database_override", default=None)
# Reutiliza a conexão SQLCipher dentro da mesma requisição HTTP, mantendo o page cache quente e evitando
# reabrir/fechar a base (com PRAGMAs e wipe de memória) dezenas de vezes por página.
_scoped_conns: ContextVar[dict[str, sqlcipher3.Connection] | None] = ContextVar("scoped_conns", default=None)
_scoped_cache: ContextVar[dict[object, object] | None] = ContextVar("scoped_cache", default=None)

# Cache entre requisições, versionado por (caminho da base, geração de escrita local, stat do arquivo/.wal, dia).
# Evita reabrir SQLCipher e recalcular Book/conciliação/lançamentos a cada troca de página quando nada mudou,
# e invalida na hora tanto em escritas deste processo quanto em alterações externas (servidor MCP ou CLI).
_T = TypeVar("_T")
_data_cache_lock = threading.RLock()
_write_gen: dict[str, int] = {}
_data_cache: dict[str, tuple[tuple[object, ...], dict[object, object]]] = {}
_MAX_CACHED_DBS = 8


def _db_key(path: Path | None = None) -> str:
    return str((path or database_path()).resolve())


def _file_sig(path: Path) -> tuple[int, int]:
    try:
        st = path.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return (0, 0)


def data_stamp(path: Path | None = None) -> tuple[object, ...]:
    """Assinatura barata do estado atual da base (invalida em escrita local, escrita externa ou virada do dia)."""
    db_path = (path or database_path()).resolve()
    key = str(db_path)
    wal_path = Path(str(db_path) + "-wal")
    with _data_cache_lock:
        gen = _write_gen.get(key, 0)
    return (key, gen, _file_sig(db_path), _file_sig(wal_path), date.today().isoformat())


def invalidate_data_cache(path: Path | None = None) -> None:
    """Invalida o cache entre requisições para `path` (ou para todas as bases se None)."""
    clear_scope_cache()
    with _data_cache_lock:
        if path is None:
            for k in list(_write_gen):
                _write_gen[k] = _write_gen.get(k, 0) + 1
            _data_cache.clear()
            return
        key = _db_key(path)
        _write_gen[key] = _write_gen.get(key, 0) + 1
        _data_cache.pop(key, None)


def cached(key: object, loader: Callable[[], _T], path: Path | None = None) -> _T:
    """Lê do cache versionado entre requisições; se `db.rows` foi substituído em teste, usa só o cache do escopo."""
    if rows is not _ORIG_ROWS:
        sc = _scoped_cache.get()
        if sc is not None and key in sc:
            return sc[key]  # type: ignore[return-value]
        value = loader()
        if sc is not None:
            sc[key] = value
        return value
    stamp = data_stamp(path)
    db_key = stamp[0]
    with _data_cache_lock:
        entry = _data_cache.get(db_key)  # type: ignore[arg-type]
        if entry is not None and entry[0] == stamp and key in entry[1]:
            return entry[1][key]  # type: ignore[return-value]
    value = loader()
    # Só grava no cache se o estado da base não mudou durante o cálculo (evita corrida com escrita paralela).
    if data_stamp(path) == stamp:
        with _data_cache_lock:
            entry = _data_cache.get(db_key)  # type: ignore[arg-type]
            if entry is None or entry[0] != stamp:
                if len(_data_cache) >= _MAX_CACHED_DBS and db_key not in _data_cache:
                    _data_cache.pop(next(iter(_data_cache)))
                bucket: dict[object, object] = {}
                _data_cache[db_key] = (stamp, bucket)  # type: ignore[index]
            else:
                bucket = entry[1]
            bucket[key] = value
    return value


def database_path() -> Path:
    return _database_override.get() or data_dir() / "financas.sqlite3"


def scope_cache() -> dict[object, object] | None:
    """Cache efêmero da requisição atual (limpo ao fim da requisição ou após qualquer transaction)."""
    return _scoped_cache.get()


def clear_scope_cache() -> None:
    cache = _scoped_cache.get()
    if cache is not None:
        cache.clear()


def close_scoped_connections() -> None:
    """Fecha todas as conexões abertas no escopo atual (use antes de substituir o arquivo da base)."""
    clear_scope_cache()
    pool = _scoped_conns.get()
    if not pool:
        return
    for conn in list(pool.values()):
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass
    pool.clear()


@contextmanager
def connection_scope() -> Iterator[None]:
    """Abre um escopo de reutilização de conexões SQLCipher; fecha tudo ao sair."""
    if _scoped_conns.get() is not None:
        yield
        return
    pool: dict[str, sqlcipher3.Connection] = {}
    cache: dict[object, object] = {}
    t_conn = _scoped_conns.set(pool)
    t_cache = _scoped_cache.set(cache)
    try:
        yield
    finally:
        close_scoped_connections()
        _scoped_conns.reset(t_conn)
        _scoped_cache.reset(t_cache)


@contextmanager
def using_database(path: Path) -> Iterator[Path]:
    """Tudo o que roda dentro do bloco (e nas threads que ele abre) lê e grava em outra base."""
    clear_scope_cache()
    token = _database_override.set(path)
    try:
        yield path
    finally:
        clear_scope_cache()
        _database_override.reset(token)


def connect(path: Path | None = None) -> sqlcipher3.Connection:
    """Abre a base criptografada, migrando uma base plaintext antiga na primeira vez."""
    db_path = path or database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    key, _ = db_crypto.prepare_database(db_path)
    return db_crypto.connect(db_path, key, timeout=20, verify=False)


def _acquire(path: Path | None = None) -> tuple[sqlcipher3.Connection, bool]:
    """Retorna (conexão, deve_fechar). Dentro de connection_scope(), reutiliza a mesma conexão por caminho."""
    pool = _scoped_conns.get()
    if pool is None:
        return connect(path), True
    key = str(path or database_path())
    conn = pool.get(key)
    if conn is None:
        conn = connect(path)
        pool[key] = conn
    return conn, False


@contextmanager
def session(path: Path | None = None) -> Iterator[sqlcipher3.Connection]:
    connection, should_close = _acquire(path)
    changes_before = connection.total_changes
    try:
        yield connection
    finally:
        if connection.total_changes != changes_before:
            invalidate_data_cache(path)
        if should_close:
            connection.close()


@contextmanager
def transaction(path: Path | None = None) -> Iterator[sqlcipher3.Connection]:
    connection, should_close = _acquire(path)
    try:
        yield connection
        connection.commit()
        invalidate_data_cache(path)
    except Exception:
        connection.rollback()
        raise
    finally:
        if should_close:
            connection.close()


def _apply_migrations(connection) -> None:
    connection.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations "
        "(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
    )
    applied = {
        row[0]
        for row in connection.execute("SELECT version FROM schema_migrations").fetchall()
    }
    for migration in sorted(MIGRATIONS_DIR.glob("[0-9]*_*.sql")):
        version = int(migration.name.split("_", maxsplit=1)[0])
        if version in applied:
            continue
        sql = migration.read_text(encoding="utf-8")
        connection.executescript(
            "BEGIN IMMEDIATE;\n"
            + sql
            + f"\nINSERT OR IGNORE INTO schema_migrations(version) VALUES ({version});\nCOMMIT;"
        )
    profile = connection.execute(
        "SELECT value FROM app_setting WHERE key = 'db_crypto_profile'"
    ).fetchone()
    if profile and profile["value"] != db_crypto.CRYPTO_PROFILE:
        raise db_crypto.DatabaseCryptoError(
            "Esta base usa um perfil de criptografia que esta versão do app não conhece."
        )
    connection.execute(
        "INSERT OR IGNORE INTO app_setting(key, value) VALUES ('db_crypto_profile', ?)",
        (db_crypto.CRYPTO_PROFILE,),
    )
    connection.commit()


def init_db() -> None:
    with session() as connection:
        _apply_migrations(connection)
    invalidate_data_cache()


def _all_settings() -> dict[str, str]:
    return cached(
        "app_settings",
        lambda: {str(r["key"]): str(r["value"]) for r in rows("SELECT key, value FROM app_setting")},
    )


def get_setting(key: str, default: str = "") -> str:
    return _all_settings().get(key, default)


def set_setting(key: str, value: str) -> None:
    with transaction() as connection:
        connection.execute(
            "INSERT INTO app_setting(key, value, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP",
            (key, value),
        )


def create_backup() -> Path:
    backup_dir = data_dir() / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")
    destination = backup_dir / f"financas-backup-{stamp}.sqlite3"
    counter = 1
    while destination.exists():
        destination = backup_dir / f"financas-backup-{stamp}-{counter}.sqlite3"
        counter += 1
    source_path = database_path()
    key, _ = db_crypto.prepare_database(source_path)
    db_crypto.backup_database(source_path, destination, key)
    return destination


def encrypt_legacy_backups() -> dict[str, list[str]]:
    """Criptografa os backups antigos em texto claro, exceto o backup de uma atualização em andamento."""
    folder = data_dir() / "backups"
    try:
        key = db_crypto.get_or_create_key(database_path(), create=False)
    except db_crypto.DatabaseCryptoError:
        return {"criptografados": [], "falharam": ["chave da base não disponível"], "ignorados": []}
    skip: set[Path] = set()
    try:
        state = json.loads((data_dir() / "atualizacao.json").read_text(encoding="utf-8"))
        if state.get("estado") not in ("concluida", "revertida") and state.get("backup"):
            skip.add(Path(state["backup"]))
    except (OSError, ValueError, TypeError):
        pass
    return db_crypto.encrypt_legacy_backups(folder, key, skip)


def _validate_connection(connection, allow_older: bool = False) -> tuple[bool, str]:
    integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        return False, "A verificação de integridade do SQLite falhou."
    has_schema = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
    ).fetchone()
    if not has_schema:
        return False, "O arquivo não contém o esquema desta aplicação."
    versions = connection.execute("SELECT version FROM schema_migrations").fetchall()
    current_version = max((row[0] for row in versions), default=0)
    expected_version = max(
        (int(file.name.split("_", maxsplit=1)[0]) for file in MIGRATIONS_DIR.glob("[0-9]*_*.sql")),
        default=0,
    )
    if current_version > expected_version:
        return False, "O backup foi criado por uma versão mais recente do aplicativo."
    if current_version < expected_version:
        if allow_older and current_version:
            return True, "Base de uma versão anterior."
        return False, "A versão do esquema não é compatível com esta aplicação."
    present = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
        )
    }
    missing = REQUIRED_SCHEMA_OBJECTS - present
    if missing:
        return False, "O esquema está incompleto e não pode ser restaurado com esta versão."
    for table_name, expected_columns in REQUIRED_SCHEMA_COLUMNS.items():
        actual_columns = {
            row[1] for row in connection.execute(f"PRAGMA table_info({table_name})")
        }
        if not expected_columns <= actual_columns:
            return False, "O esquema está incompleto e não pode ser restaurado com esta versão."
    for view_name in (
        "v_latest_position_per_account", "v_portfolio_positions", "v_asset_valuation",
        "v_portfolio_totals", "v_bank_latest_balances", "v_personal_totals",
        "v_position_reconciliation", "v_bank_balance_reconciliation",
    ):
        connection.execute(f"SELECT * FROM {view_name} LIMIT 0").fetchall()
    return True, "Base válida."


def validate_database(path: Path, allow_older: bool = False) -> tuple[bool, str]:
    """Valida uma base plaintext antiga ou uma base criptografada com a chave do cofre."""
    if not path.is_file() or path.stat().st_size == 0:
        return False, "O arquivo está vazio ou não existe."
    if db_crypto.is_plaintext(path):
        try:
            connection = sqlite3.connect(path, timeout=5)
            try:
                connection.execute("PRAGMA trusted_schema = OFF")
                return _validate_connection(connection, allow_older)
            finally:
                connection.close()
        except (sqlite3.DatabaseError, sqlcipher3.DatabaseError):
            return False, "Não foi possível abrir esse arquivo como uma base SQLite válida."
    try:
        key = db_crypto.get_or_create_key(path, create=False)
        connection = db_crypto.connect(path, key, timeout=5)
    except db_crypto.DatabaseKeyError:
        return False, "A chave de criptografia não abre esse backup. Ele pode ser de outro computador."
    except db_crypto.DatabaseCryptoError:
        return False, "Não foi possível abrir esse arquivo como uma base criptografada válida."
    except OSError:
        return False, "Não foi possível ler esse arquivo."
    try:
        problems = connection.execute("PRAGMA cipher_integrity_check").fetchall()
        if problems:
            return False, "A verificação de autenticação da base criptografada falhou."
        return _validate_connection(connection, allow_older)
    except (sqlite3.DatabaseError, sqlcipher3.DatabaseError):
        return False, "Não foi possível abrir esse arquivo como uma base SQLite válida."
    finally:
        connection.close()


def _open_restore_file(source: Path, staged: Path, key: db_crypto.DatabaseKey, password: str) -> None:
    """Grava em `staged` o conteúdo do backup com a chave deste computador, seja qual for o formato dele."""
    if not source.is_file() or source.stat().st_size == 0:
        raise ValueError("O arquivo está vazio ou não existe.")
    if db_crypto.is_plaintext(source):
        valid, reason = validate_database(source, allow_older=True)
        if not valid:
            raise ValueError(reason)
        db_crypto.encrypt_copy(source, staged, key)
        return
    try:
        db_crypto.verify_encrypted(source, key)
    except db_crypto.DatabaseKeyError:
        pass  # não é deste computador: só abre com a senha do backup
    else:
        shutil.copy2(source, staged)
        return
    from app.services import copias

    # a senha digitada e, se for outra ou nenhuma, a que este computador já usa nos backups dele
    attempts = [p for p in dict.fromkeys((password, copias.saved_password())) if p]
    for attempt in attempts:
        try:
            copias.unpack(source, staged, key, attempt)
            copias.remember_password(attempt)
            return
        except db_crypto.DatabaseKeyError:
            continue
    raise ValueError(
        "A senha não abre este backup. Confira maiúsculas e acentos. Um backup feito sem senha só abre no computador "
        "em que foi criado." if password else
        "Este backup não abre com a chave deste computador. Digite a senha do backup; um backup feito sem senha só "
        "abre no computador em que foi criado."
    )


def _prepare_restore_file(source: Path, destination: Path, password: str = "") -> Path:
    """Aceita backup antigo em texto claro, o criptografado deste computador ou o portátil com senha, e devolve uma
    cópia criptografada pronta para entrar. Um backup de versão anterior do app passa pelas migrações na cópia."""
    key = db_crypto.get_or_create_key(destination)
    staged = destination.with_name(destination.name + ".restore-staged")
    staged.unlink(missing_ok=True)
    try:
        _open_restore_file(source, staged, key, password)
        valid, reason = validate_database(staged, allow_older=True)
        if not valid:
            raise ValueError(reason)
        try:
            connection = db_crypto.connect(staged, key)
            try:
                _apply_migrations(connection)
            finally:
                connection.close()
        except sqlcipher3.DatabaseError as exc:
            raise ValueError("Não foi possível atualizar esse backup para a versão atual do app.") from exc
        valid, reason = validate_database(staged)
        if not valid:
            raise ValueError(reason)
        return staged
    except Exception:
        staged.unlink(missing_ok=True)
        raise


def restore_database(uploaded: bytes | BinaryIO, password: str = "") -> Path:
    close_scoped_connections()
    folder = data_dir()
    candidate = folder / "restore-candidate.sqlite3"
    prepared: Path | None = None
    try:
        with candidate.open("wb") as file:
            if isinstance(uploaded, bytes):
                file.write(uploaded)
            else:
                shutil.copyfileobj(uploaded, file, 1024 * 1024)
        prepared = _prepare_restore_file(candidate, database_path(), password)
        backup = create_backup()
        db_crypto.remove_sidecars(database_path())
        prepared.replace(database_path())
        db_crypto.invalidate(database_path())
        invalidate_data_cache(database_path())
        return backup
    finally:
        candidate.unlink(missing_ok=True)
        if prepared:
            prepared.unlink(missing_ok=True)


def restore_file(backup: Path) -> None:
    """Restaura um backup do atualizador, aceitando o plaintext da versão anterior e o criptografado novo."""
    close_scoped_connections()
    prepared = _prepare_restore_file(backup, database_path())
    try:
        db_crypto.remove_sidecars(database_path())
        prepared.replace(database_path())
    finally:
        prepared.unlink(missing_ok=True)
    db_crypto.invalidate(database_path())
    invalidate_data_cache(database_path())


def rows(query: str, parameters: tuple[object, ...] = ()) -> list[sqlcipher3.Row]:
    with session() as connection:
        return connection.execute(query, parameters).fetchall()


_ORIG_ROWS = rows
