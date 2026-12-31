"""Backup com senha (abre em outro computador) e backup automático semanal."""
from __future__ import annotations

import io
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import db, db_crypto, security
from app.services import copias, transactions
from tests.conftest import CofreFalso, avisos, csrf

SENHA = "maçã d'água 2026"


@pytest.fixture(autouse=True)
def sem_espera(monkeypatch):
    monkeypatch.setattr(copias, "_next_try", None)


@pytest.fixture
def outro_computador(tmp_path, monkeypatch):
    """Troca a pasta de dados e o cofre: outra chave de base e nenhuma senha guardada."""
    def trocar():
        novo = tmp_path / "outro"
        monkeypatch.setattr(db, "data_dir", lambda: (novo.mkdir(exist_ok=True), novo)[1])
        cofre = CofreFalso()
        monkeypatch.setattr(security, "_system_vault", lambda: cofre)
        db_crypto.clear_key_cache()
        db.invalidate_data_cache()
        db.init_db()
        assert not db.rows("SELECT 1 FROM cash_transaction")
        return novo
    return trocar


def _anexo() -> str:
    tx = db.rows("SELECT id FROM cash_transaction LIMIT 1")[0]["id"]
    transactions.add_attachment(tx, "nota.pdf", b"%PDF recibo")
    return db.rows("SELECT stored_name FROM transaction_attachment")[0]["stored_name"]


def test_backup_com_senha_abre_em_outro_computador_com_os_comprovantes(dados_exemplo, tmp_path, outro_computador):
    anexo = _anexo()
    total = db.rows("SELECT COUNT(*) AS n FROM cash_transaction")[0]["n"]
    arquivo = copias.write_portable(tmp_path / "copia.tabimoney", SENHA)
    assert not db_crypto.is_plaintext(arquivo) and b"recibo" not in arquivo.read_bytes()
    assert not list(db.data_dir().glob("backup-*"))  # sem sobra de arquivo intermediário

    novo = outro_computador()
    with pytest.raises(ValueError, match="Digite a senha"):
        db.restore_database(arquivo.read_bytes())
    with pytest.raises(ValueError, match="senha não abre"):
        db.restore_database(arquivo.read_bytes(), "senha errada 123")
    assert not db.rows("SELECT 1 FROM cash_transaction")

    with arquivo.open("rb") as aberto:
        db.restore_database(aberto, SENHA)
    assert db.rows("SELECT COUNT(*) AS n FROM cash_transaction")[0]["n"] == total
    assert (novo / "attachments" / anexo).read_bytes() == b"%PDF recibo"
    assert not db.rows("SELECT 1 FROM sqlite_schema WHERE name LIKE 'backup_portatil%'")
    assert copias.saved_password() == SENHA  # os próximos backups já saem com ela
    assert not (novo / "restore-candidate.sqlite3").exists()


def test_senha_com_acento_decomposto_e_a_mesma(tmp_path, outro_computador):
    import unicodedata

    arquivo = copias.write_portable(tmp_path / "c.tabimoney", unicodedata.normalize("NFC", SENHA))
    outro_computador()
    db.restore_database(arquivo.read_bytes(), unicodedata.normalize("NFD", SENHA))


def test_backup_sem_senha_explica_que_so_abre_no_mesmo_computador(outro_computador):
    arquivo = db.create_backup().read_bytes()
    outro_computador()
    with pytest.raises(ValueError, match="só abre no computador em que foi criado"):
        db.restore_database(arquivo, SENHA)


def test_backup_de_versao_anterior_do_app_restaura_e_migra():
    with db.transaction() as con:
        con.execute("ALTER TABLE recurring_transaction DROP COLUMN variable_amount")
        con.execute("DELETE FROM schema_migrations WHERE version = 14")
    antigo = db.create_backup().read_bytes()
    db.init_db()
    db.restore_database(antigo)
    assert db.rows("SELECT 1 FROM schema_migrations WHERE version = 14")
    assert "variable_amount" in {r["name"] for r in db.rows("PRAGMA table_info(recurring_transaction)")}


def test_backup_de_versao_mais_nova_continua_recusado():
    with db.transaction() as con:
        con.execute("INSERT INTO schema_migrations(version) VALUES (999)")
    novo = db.create_backup().read_bytes()
    with db.transaction() as con:
        con.execute("DELETE FROM schema_migrations WHERE version = 999")
    with pytest.raises(ValueError, match="versão mais recente"):
        db.restore_database(novo)


@pytest.mark.parametrize("senha", ["curta", "com\nquebra de linha"])
def test_senha_ruim_e_recusada(senha):
    with pytest.raises(ValueError):
        copias.set_password(senha)
    assert not copias.saved_password()


# ---------------------------------------------------------------- semanal

def test_semanal_so_roda_com_dados_e_uma_vez_por_semana(monkeypatch):
    assert not copias.is_due()  # base vazia não tem o que guardar
    from tests.conftest import semear_exemplo

    semear_exemplo()
    copias.auto_weekly_once()
    copias.auto_weekly_once()
    assert [p.suffix for p in copias.default_folder().iterdir()] == [".sqlite3"]
    agora = datetime.now(timezone.utc)
    assert not copias.is_due(agora + timedelta(days=6)) and copias.is_due(agora + timedelta(days=8))
    db.set_setting(copias.KEY_ENABLED, "0")
    assert not copias.is_due(agora + timedelta(days=8))


def test_semanal_guarda_as_ultimas_e_so_apaga_as_que_criou(dados_exemplo, tmp_path, monkeypatch):
    pasta = tmp_path / "nuvem"
    pasta.mkdir()
    copias.set_password(SENHA)
    copias.set_folder(f'"{pasta}"')
    de_outro = pasta / "tabimoney-semanal-20200101-000000.tabimoney"
    de_outro.write_bytes(b"de outro computador")
    monkeypatch.setattr(copias, "KEEP", 2)
    nomes = iter(f"tabimoney-semanal-{n}.tabimoney" for n in range(3))
    monkeypatch.setattr(copias, "file_name", lambda *_: next(nomes))
    for _ in range(3):
        copias.run_weekly()
    assert sorted(p.name for p in pasta.iterdir()) == [
        "tabimoney-semanal-1.tabimoney", "tabimoney-semanal-2.tabimoney", de_outro.name]
    assert len(json.loads(db.get_setting(copias.KEY_FILES))) == 2


def test_outra_pasta_exige_senha_e_precisa_existir(tmp_path):
    with pytest.raises(ValueError, match="senha"):
        copias.set_folder(str(tmp_path))
    copias.set_password(SENHA)
    with pytest.raises(ValueError, match="não existe"):
        copias.set_folder(str(tmp_path / "nada"))
    with pytest.raises(ValueError, match="caminho completo"):
        copias.set_folder("Documentos")
    assert copias.set_folder(str(tmp_path)) == tmp_path
    assert copias.set_folder("") is None


def test_disco_desconectado_vira_aviso_em_revisar_e_some_quando_volta(client, dados_exemplo, tmp_path):
    pasta = tmp_path / "pendrive"
    pasta.mkdir()
    copias.set_password(SENHA)
    copias.set_folder(str(pasta))
    pasta.rmdir()
    copias.auto_weekly_once()
    assert "O backup semanal não foi feito" in client.get("/revisar").text
    copias.auto_weekly_once()  # dentro do intervalo de espera: não insiste
    pasta.mkdir()
    r = client.post("/backup/agora", data={"csrf_token": csrf(client)})
    assert avisos(r.text)[0][0] == "success" and len(list(pasta.iterdir())) == 1
    assert "O backup semanal não foi feito" not in client.get("/revisar").text


# ---------------------------------------------------------------- telas

def test_criar_senha_baixar_e_restaurar_pela_tela(client, dados_exemplo, outro_computador):
    token = csrf(client)
    r = client.post("/backup/senha", data={"csrf_token": token, "password": SENHA, "repeat": SENHA + "x"})
    assert "não são iguais" in r.text and not copias.saved_password()
    r = client.post("/backup/senha", data={"csrf_token": token, "password": SENHA, "repeat": SENHA})
    assert "Senha do backup salva" in r.text and SENHA not in r.text
    r = client.post("/backup", data={"csrf_token": token})
    assert ".tabimoney" in r.headers["content-disposition"]
    assert not list(copias.default_folder().glob("*.tabimoney"))  # a cópia de trabalho não se acumula

    outro_computador()
    envio = {"csrf_token": token, "confirmed": "on", "password": SENHA}
    r2 = client.post("/restaurar", data=envio, files={"file": ("b.tabimoney", io.BytesIO(r.content))})
    assert "Backup restaurado" in r2.text and db.rows("SELECT 1 FROM cash_transaction")


def test_na_demo_o_backup_semanal_fica_desligado(client, tmp_path):
    client.post("/demo/entrar", data={"csrf_token": csrf(client)})
    token = csrf(client)
    for rota in ("/backup/agora", "/backup/pasta", "/backup/senha"):
        r = client.post(rota, data={"csrf_token": token, "folder": str(tmp_path)})
        assert any(tipo == "warning" and "Na demonstração" in texto for tipo, texto in avisos(r.text))
    assert not Path(db.data_dir() / "backups").exists()
