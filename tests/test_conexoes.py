"""Sincronização diária dos bancos e avisos de conexão em Revisar."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from app import db, security
from app.providers.pluggy import PluggyError
from app.services import conexoes, household, sync
from tests.conftest import csrf
from tests.test_titulares import ITEM_ANA, ITEM_GABRIEL, casal, pluggy  # noqa: F401 - fixtures


def _agora(**delta) -> str:
    return (datetime.now(timezone.utc) + timedelta(**delta)).isoformat()


def _mudar(item_id: str, **campos) -> None:
    db.set_setting(conexoes.KEY + item_id, json.dumps({**conexoes.state(item_id), **campos}))


def _titulos() -> list[str]:
    return [p["title"] for p in conexoes.problems()]


def _runs() -> int:
    return db.rows("SELECT COUNT(*) AS n FROM sync_run")[0]["n"]


def test_rotina_sincroniza_uma_vez_por_dia(casal):  # noqa: F811
    sync.auto_pluggy_once()
    assert _runs() == 2 and not conexoes.due_items() and not _titulos()
    sync.auto_pluggy_once()
    assert _runs() == 2
    assert set(conexoes.due_items(datetime.now(timezone.utc) + timedelta(days=1))) == {ITEM_GABRIEL, ITEM_ANA}


def test_sincronizar_pelo_botao_tambem_conta_para_o_dia(casal):  # noqa: F811
    sync.sync_pluggy()
    assert not conexoes.due_items()


def test_rotina_desligada_ou_sem_banco_nao_faz_nada(casal):  # noqa: F811
    db.set_setting(conexoes.AUTO_KEY, "0")
    sync.auto_pluggy_once()
    db.set_setting(conexoes.AUTO_KEY, "1")
    for item in household.item_ids():
        household.remove_item(item)
    sync.auto_pluggy_once()
    assert _runs() == 0


def test_so_o_banco_que_falhou_tenta_de_novo_com_intervalo_e_limite(casal, pluggy):  # noqa: F811
    del pluggy.itens[ITEM_ANA]
    sync.auto_pluggy_once()
    assert conexoes.due_items() == []  # espera 3 horas
    for tentativa in (2, 3):
        _mudar(ITEM_ANA, at=_agora(hours=-4))
        assert conexoes.due_items() == [ITEM_ANA]
        sync.auto_pluggy_once()
        assert conexoes.state(ITEM_ANA)["tries"] == tentativa
    _mudar(ITEM_ANA, at=_agora(hours=-4))
    assert conexoes.due_items() == []
    assert _runs() == 4


def test_mexer_na_conexao_libera_nova_tentativa(client, casal, pluggy):  # noqa: F811
    del pluggy.itens[ITEM_ANA]
    sync.auto_pluggy_once()
    client.post("/configuracoes/pluggy", data={"csrf_token": csrf(client), "connection_id": "1"})
    assert conexoes.due_items() == [ITEM_ANA]


def test_o_dia_da_rotina_vira_as_seis():
    def dia(hora):
        return conexoes._routine_day(datetime(2026, 5, 10, hora, 30, tzinfo=conexoes.LOCAL))
    assert (dia(5), dia(6)) == ("2026-05-09", "2026-05-10")


def test_falha_aparece_em_revisar_e_some_quando_volta(client, casal, pluggy):  # noqa: F811
    sync.sync_pluggy()
    guardado = pluggy.itens.pop(ITEM_ANA)
    sync.sync_pluggy()
    assert _titulos() == ["Nubank · Ana: a sincronização falhou"]
    assert "Nubank · Ana: a sincronização falhou" in client.get("/revisar").text
    assert "Com aviso" in client.get("/configuracoes").text
    pluggy.itens[ITEM_ANA] = guardado
    sync.sync_pluggy()
    assert not _titulos() and "a sincronização falhou" not in client.get("/revisar").text


def test_credencial_recusada_vira_um_aviso_so(casal):  # noqa: F811
    security.save_secret("pluggy_client_id", "recusado")
    sync.auto_pluggy_once()
    assert _titulos() == ["Conexão Principal: a sincronização falhou"]


def test_internet_fora_so_vira_aviso_depois_de_dois_dias(casal, pluggy, monkeypatch):  # noqa: F811
    sync.sync_pluggy()

    def sem_rede(_self, _item):
        raise PluggyError("Falha de rede ao consultar dados Pluggy.", transient=True)

    monkeypatch.setattr(pluggy, "collect", sem_rede)
    with pytest.raises(sync.SyncError):
        sync.sync_pluggy()
    assert not _titulos()
    _mudar(ITEM_ANA, ok_at=_agora(hours=-50))
    assert _titulos() == ["Nubank · Ana: a sincronização falhou"]


def test_autorizacao_vencida_com_listas_vazias_preserva_os_dados(casal, pluggy):  # noqa: F811
    cdb = {"id": "cdb-1", "type": "FIXED_INCOME", "subtype": "CDB", "name": "CDB", "balance": 1000, "amount": 1000}
    pluggy.itens[ITEM_ANA].investments.append(cdb)
    sync.sync_pluggy()
    antes = [tuple(r) for r in db.rows("SELECT account_name, institution FROM financial_account ORDER BY id")]
    vazio = pluggy.itens[ITEM_ANA]
    vazio.accounts, vazio.investments, vazio.transactions_by_account = [], [], {}
    vazio.item.update(status="LOGIN_ERROR", executionStatus="USER_AUTHORIZATION_EXPIRED")
    assert sync.sync_pluggy()["status"] == "partial"
    assert [tuple(r) for r in db.rows("SELECT account_name, institution FROM financial_account ORDER BY id")] == antes
    assert not db.rows("SELECT 1 FROM fixed_income_snapshot WHERE gross_value_cents = 0")
    assert _titulos() == ["Nubank · Ana: conexão parada"]


@pytest.mark.parametrize(("campos", "titulo"), [
    ({"consent": _agora(days=9)}, "autorização vence em"),
    ({"consent": _agora(days=-3)}, "autorização vencida"),
    ({"consent": _agora(days=60)}, None),
    ({"data_at": _agora(days=-6)}, "sem dados novos desde"),
    ({"data_at": _agora(days=-2)}, None),
    ({"access": "O banco bloqueou o acesso."}, "conexão parada"),
])
def test_avisos_por_situacao(casal, campos, titulo):  # noqa: F811
    sync.sync_pluggy()
    _mudar(ITEM_ANA, **campos)
    assert [titulo in t for t in _titulos()] == ([True] if titulo else [])


def test_vencimento_e_situacao_vem_do_item(casal, pluggy):  # noqa: F811
    pluggy.itens[ITEM_ANA].item.update(status="OUTDATED", executionStatus="ACCOUNT_NEEDS_ACTION",
                                       consentExpiresAt="2099-01-01T00:00:00.000Z")
    sync.sync_pluggy()
    found = conexoes.state(ITEM_ANA)
    assert "app do banco" in found["access"] and found["consent"].startswith("2099")


def test_duas_sincronizacoes_ao_mesmo_tempo_nao(casal):  # noqa: F811
    with sync.paused():
        with pytest.raises(sync.SyncError, match="sincronizando agora"):
            sync.sync_pluggy()
    assert sync.sync_pluggy()["status"] == "success"


def test_uma_rotina_com_erro_nao_para_as_outras(monkeypatch):
    import threading

    feitas, parar = [], threading.Event()
    monkeypatch.setattr(sync.copias, "auto_weekly_once", _quebra)
    monkeypatch.setattr(sync, "auto_pluggy_once", lambda: feitas.append("bancos"))
    monkeypatch.setattr(sync, "auto_daily_quotes_once", lambda: (feitas.append("cotacoes"), parar.set()))
    monkeypatch.setattr(parar, "wait", lambda _s: parar.is_set())
    sync.quote_scheduler(parar)
    assert feitas == ["bancos", "cotacoes"]


def _quebra():
    raise RuntimeError("erro simulado")


def test_desligar_a_sincronizacao_e_o_backup_pela_tela(client):
    token = csrf(client)
    client.post("/configuracoes", data={"csrf_token": token, "secao": "bancos"})
    client.post("/configuracoes", data={"csrf_token": token, "secao": "semanal"})
    from app.services import copias

    assert not conexoes.auto_enabled() and not copias.enabled()
