"""Próximos dias: saldo livre até o salário, faturas, parcelas e aviso de assinatura que subiu de preço."""
from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from app import cli, db
from app.agente import operacoes as op
from app.providers.pluggy import PluggyClient, PluggyData, PluggyError
from app.services import household, recurring, sync, upcoming
from tests.conftest import avisos, csrf

HOJE = date(2027, 1, 8)
BANCO, CARTAO = 1, 2


def _conta(cid: int, nome: str, tipo: str, saldo: int | None = None) -> None:
    with db.transaction() as con:
        con.execute("INSERT INTO financial_account(id, institution, account_name, account_type, currency, provider, external_key) "
                    "VALUES (?, 'Nubank', ?, ?, 'BRL', 'pluggy', ?)", (cid, nome, tipo, f"k{cid}"))
        if saldo is not None:
            con.execute("INSERT INTO account_balance_snapshot(account_id, source, as_of_date, balance_cents) VALUES (?, 'pluggy', ?, ?)",
                        (cid, HOJE.isoformat(), saldo))


def _tx(conta: int, dia: str, descricao: str, centavos: int, categoria: str = "Outros", original: tuple[str, int] | None = None) -> int:
    with db.transaction() as con:
        n = con.execute("SELECT COUNT(*) FROM cash_transaction").fetchone()[0]
        return con.execute(
            "INSERT INTO cash_transaction(account_id, source, external_id, transaction_date, description, amount_cents, status, "
            "currency, category, original_currency, original_amount_cents) VALUES (?, 'pluggy', ?, ?, ?, ?, 'POSTED', 'BRL', ?, ?, ?)",
            (conta, f"t{n}", dia, descricao, centavos, categoria, *(original or (None, None)))).lastrowid


def _fatura(vence: str, fecha: str | None, centavos: int) -> None:
    with db.transaction() as con:
        con.execute("INSERT INTO card_bill(account_id, external_id, due_date, close_date, amount_cents) VALUES (?, ?, ?, ?, ?)",
                    (CARTAO, vence, vence, fecha, centavos))


def _salarios(dia: int = 1, centavos: int = 650000) -> None:
    for mes in ("2026-10", "2026-11", "2026-12"):
        _tx(BANCO, f"{mes}-{dia:02d}", "SALARIO BETA", centavos, "Salário")


@pytest.fixture
def base():
    _conta(BANCO, "Nubank ••••0001", "BANK", 1248000)
    # no Open Finance o saldo do cartão é o limite usado, com as parcelas futuras: não pode virar fatura
    _conta(CARTAO, "Nubank Cartão ••••7730", "CREDIT", -999900)


def _prever(hoje: date = HOJE) -> dict:
    return upcoming.forecast(today=hoje)


def _eventos(f: dict, tipo: str) -> list[tuple[str, int]]:
    return [(e["date"], e["cents"]) for e in f["events"] if e["kind"] == tipo]


# ---------------------------------------------------------------- saldo livre

def test_livre_e_o_saldo_menos_o_que_vence_antes_do_salario(base):
    _salarios()
    _tx(BANCO, "2027-01-01", "SALARIO BETA", 650000, "Salário")
    recurring.save_recurring(account_id=BANCO, description="Internet", amount_cents=-12990, start_date="2027-01-11", day_of_month=11)
    recurring.save_recurring(account_id=BANCO, description="Aluguel", amount_cents=-280000, start_date="2027-02-03", day_of_month=3)
    f = _prever()
    assert (f["salary"], f["until"], f["days_left"]) == ("2027-02-01", "2027-02-01", 24)
    assert (f["cash"], f["out"], f["free"], f["payments"]) == (1248000, 12990, 1235010, 1)
    assert f["per_day"] == 51000  # 514,58 arredondado para baixo
    assert _eventos(f, "fixa")[:2] == [("2027-01-11", -12990), ("2027-02-03", -280000)]
    assert f["days"][-1]["d"] == "2027-03-09" and f["negative_date"] is None


def test_saldo_que_nao_da_mostra_o_dia_em_que_fica_negativo(base):
    _salarios()
    _tx(BANCO, "2027-01-01", "SALARIO BETA", 650000, "Salário")
    for nome, valor, dia in (("Escola", -1200000, 15), ("Condomínio", -67731, 29)):
        recurring.save_recurring(account_id=BANCO, description=nome, amount_cents=valor, start_date=f"2027-01-{dia}", day_of_month=dia)
    f = _prever()
    assert (f["free"], f["negative_date"], f["lowest_date"], f["per_day"]) == (-19731, "2027-01-29", "2027-01-29", 0)


def test_salario_que_nao_cobre_o_mes_tambem_avisa(base):
    """O salário entra amanhã, mas o que vence depois é maior: só olhar até ele esconderia o problema."""
    _salarios()
    recurring.save_recurring(account_id=BANCO, description="Obra", amount_cents=-2500000, start_date="2027-01-11", end_date="2027-01-11", day_of_month=11)
    f = _prever(date(2026, 12, 31))
    assert (f["days_left"], f["free"], f["negative_date"]) == (1, 1248000, "2027-01-11")


def test_sem_salario_vale_30_dias(base):
    f = _prever()
    assert f["salary"] is None and f["until"] == "2027-02-07" and f["free"] == 1248000


def test_salario_que_ja_caiu_nao_e_esperado_de_novo_e_o_atrasado_fica_para_amanha(base):
    _salarios(dia=5)
    assert _eventos(_prever(), "salario")[0] == ("2027-01-09", 650000)  # esperado no dia 5, ainda não veio
    _tx(BANCO, "2027-01-07", "SALARIO BETA", 650000, "Salário")
    assert _eventos(_prever(), "salario")[0] == ("2027-02-05", 650000)


def test_adiantamento_e_pagamento_sao_dois_salarios(base):
    _salarios(dia=5, centavos=400000)
    _salarios(dia=20, centavos=300000)
    _tx(BANCO, "2027-01-05", "SALARIO BETA", 400000, "Salário")
    assert _eventos(_prever(), "salario")[:2] == [("2027-01-20", 300000), ("2027-02-05", 400000)]


def test_salario_cadastrado_como_conta_fixa_conta_uma_vez(base):
    _salarios()
    _tx(BANCO, "2027-01-01", "SALARIO BETA", 650000, "Salário")
    recurring.save_recurring(account_id=BANCO, description="Meu salário", amount_cents=650000, start_date="2027-02-01",
                             day_of_month=1, category="Salário")
    assert _eventos(_prever(), "salario") == [("2027-02-01", 650000), ("2027-03-01", 650000)]


# ---------------------------------------------------------------- contas

def test_conta_mensal_sem_cadastro_entra_e_a_cadastrada_nao_repete(base):
    for mes in ("2026-10", "2026-11", "2026-12"):
        _tx(BANCO, f"{mes}-12", "Pix enviado|Condomínio Lar", -60000, "Casa")
    assert _eventos(_prever(), "costume") == [("2027-01-12", -60000), ("2027-02-12", -60000)]
    recurring.save_recurring(account_id=BANCO, description="Condomínio Lar", amount_cents=-60000, start_date="2026-10-12", day_of_month=12)
    f = _prever()
    assert not _eventos(f, "costume") and _eventos(f, "fixa")[0] == ("2027-01-12", -60000)


def test_conta_fixa_atrasada_sai_hoje_e_a_de_valor_variavel_usa_os_ultimos_pagamentos(base):
    recurring.save_recurring(account_id=BANCO, description="Seguro", amount_cents=-10000, start_date="2027-01-04", day_of_month=4)
    recurring.save_recurring(account_id=BANCO, description="Enel", amount_cents=-1000, start_date="2026-10-20", day_of_month=20, variable_amount=True)
    for mes, valor in (("2026-10", -20000), ("2026-11", -30000), ("2026-12", -24000)):
        _tx(BANCO, f"{mes}-20", "Enel Energia", valor, "Casa")
    recurring.match_recurring(date(2026, 10, 1), date(2027, 1, 1), today=HOJE)
    assert _eventos(_prever(), "fixa")[:2] == [("2027-01-08", -10000), ("2027-01-20", -24000)]


# ---------------------------------------------------------------- faturas

def test_fatura_fechada_do_banco_vale_o_total_dela(base):
    _fatura("2027-01-11", "2027-01-04", 394187)
    _tx(CARTAO, "2027-01-02", "Loja", -5000, "Compras")
    _tx(CARTAO, "2027-01-06", "Loja", -7000, "Compras")  # depois do fechamento: vai para a próxima
    assert _eventos(_prever(), "fatura") == [("2027-01-11", -394187), ("2027-02-11", -7000)]


def test_fatura_paga_antes_do_vencimento_some(base):
    _fatura("2027-01-11", "2027-01-04", 394187)
    _tx(CARTAO, "2027-01-07", "Pagamento recebido", 394187, "Pagamento de fatura")
    assert not _eventos(_prever(), "fatura")


def test_fatura_paga_que_o_cartao_nao_lista_usa_a_saida_da_conta(base):
    _fatura("2027-01-11", "2027-01-04", 394187)
    _tx(BANCO, "2027-01-07", "Pagamento de fatura", -394187, "Pagamento de fatura")
    assert not _eventos(_prever(), "fatura")


def test_sem_o_banco_o_vencimento_sai_dos_pagamentos_e_o_valor_das_compras(base):
    for dia in ("2026-10-15", "2026-11-15", "2026-12-15"):
        _tx(CARTAO, dia, "Pagamento recebido", 10000, "Pagamento de fatura")
    _tx(CARTAO, "2026-12-07", "Loja", -99900, "Compras")   # fatura anterior, já paga
    _tx(CARTAO, "2026-12-20", "Loja", -30000, "Compras")
    _tx(CARTAO, "2026-12-22", "Estorno Loja", 5000, "Compras")
    f = _prever()
    assert _eventos(f, "fatura") == [("2027-01-15", -25000)]
    assert f["cards"][0]["origin"] == "pagamentos" and "estimado" in f["events"][0]["sub"]


def test_cartao_sem_vencimento_avisa_e_o_dia_informado_resolve(base):
    _tx(CARTAO, "2026-12-20", "Loja", -30000, "Compras")
    f = _prever()
    assert f["cards_without_due"] == ["Nubank Cartão ••••7730"] and not _eventos(f, "fatura")
    upcoming.set_card_days(CARTAO, 20, 10)
    f = _prever()
    assert not f["cards_without_due"] and _eventos(f, "fatura") == [("2027-01-20", -30000)]
    for errado in ((40, None), (None, 5), (10, 10)):
        with pytest.raises(ValueError):
            upcoming.set_card_days(CARTAO, *errado)
    with pytest.raises(ValueError):
        upcoming.set_card_days(BANCO, 10)


def test_parcelas_e_assinaturas_entram_nas_faturas_certas(base):
    upcoming.set_card_days(CARTAO, 20, 10)
    for n, dia in ((1, "2026-11-15"), (2, "2026-12-15")):
        _tx(CARTAO, dia, f"Notebook {n}/4", -45990, "Compras")
    for dia in ("2026-10-25", "2026-11-25", "2026-12-25"):
        _tx(CARTAO, dia, "Spotify", -2190, "Assinaturas")
    f = _prever()
    # janeiro: parcela 2 e Spotify de dezembro. Fevereiro: parcela 3 e Spotify de janeiro
    assert _eventos(f, "fatura") == [("2027-01-20", -48180), ("2027-02-22", -48180)]
    assert [(i["number"], i["due"]) for i in f["installments"]] == [(3, "2027-02-22")]
    assert [s["name"] for s in f["subscriptions"]] == ["Spotify"]


# ---------------------------------------------------------------- aumento de preço

def _netflix(*precos: int, dolar: bool = False) -> None:
    for i, preco in enumerate(reversed(precos)):
        dia = (date(2027, 1, 2).replace(day=1) - timedelta(days=30 * i)).replace(day=2) if i else date(2027, 1, 2)
        _tx(CARTAO, dia.isoformat(), "Netflix.com", -preco, "Assinaturas", ("USD", -2000) if dolar else None)


def test_assinatura_que_subiu_avisa_com_o_custo_por_ano(base):
    _netflix(5590, 5590, 5590, 6290)
    subiu = _prever()["rises"]
    assert [(r["name"], r["old"], r["new"], r["since"], r["yearly"]) for r in subiu] == [("Netflix.com", 5590, 6290, "2027-01-02", 8400)]


@pytest.mark.parametrize("precos", [
    (5590, 5590, 5590, 5590),  # não mudou
    (6290, 6290, 6290, 5590),  # caiu
    (5590, 6100, 5590, 6290),  # já variava
    (5590, 5590, 6290),        # pouco histórico para saber
    (5590, 5590, 5590, 5650),  # centavos
])
def test_o_que_nao_e_aumento_nao_avisa(base, precos):
    _netflix(*precos)
    assert not _prever()["rises"]


def test_aumento_grande_ainda_avisa(base):
    _netflix(2000, 2000, 2000, 4500)
    assert _prever()["rises"][0]["new"] == 4500


def test_dolar_que_subiu_nao_e_aumento_da_assinatura(base):
    _netflix(10000, 10000, 10000, 11500, dolar=True)
    assert not _prever()["rises"]


def test_reembolso_nao_esconde_o_aumento(base):
    """A comparação é pelo valor cobrado: dividir a assinatura com alguém não muda o preço dela."""
    from app.services import refunds

    _netflix(5590, 5590, 5590, 6290)
    compra = db.rows("SELECT id FROM cash_transaction WHERE amount_cents = -6290")[0][0]
    refunds.link(_tx(BANCO, "2027-01-03", "Pix recebido|Rafael", 3000, "Pix e transferências"), compra)
    assert _prever()["rises"][0]["new"] == 6290


# ---------------------------------------------------------------- Pluggy

def _pluggy(bills: list[dict], credit: dict) -> None:
    with db.transaction() as con:
        run = con.execute("INSERT INTO sync_run(source, status) VALUES ('pluggy', 'success')").lastrowid
        sync._write_pluggy_data(con, "item", PluggyData(
            item={"lastUpdatedAt": "2027-01-08"},
            accounts=[{"id": "c", "type": "CREDIT", "number": "9999", "balance": 100, "creditData": credit}],
            bills_by_account={"c": bills}), run, "Itaú")


def test_sincronizacao_guarda_as_faturas_sem_duplicar():
    fatura = {"id": "b1", "dueDate": "2027-01-20T00:00:00.000Z", "billClosingDate": "2027-01-13T00:00:00", "totalAmount": 500.5}
    _pluggy([fatura, {"id": "ruim", "dueDate": None, "totalAmount": 1}], {"balanceDueDate": "2027-01-20"})
    _pluggy([{**fatura, "totalAmount": 510}], {})
    assert [tuple(r) for r in db.rows("SELECT due_date, close_date, amount_cents FROM card_bill")] == [("2027-01-20", "2027-01-13", 51000)]
    assert db.rows("SELECT card_due_date FROM financial_account WHERE account_type = 'CREDIT'")[0][0] == "2027-01-20"


@pytest.mark.parametrize("falha", [True, False])
def test_banco_sem_faturas_nao_derruba_a_sincronizacao(monkeypatch, falha):
    def pagina(self, path, params):
        if path == "/accounts":
            return [{"id": "c", "type": "CREDIT"}, {"id": "b", "type": "BANK"}]
        if path == "/bills":
            assert params == {"accountId": "c"}
            if falha:
                raise PluggyError("A Pluggy respondeu com HTTP 404.")
            return [{"id": "b1"}]
        return []

    monkeypatch.setattr(PluggyClient, "__init__", lambda self: None)
    monkeypatch.setattr(PluggyClient, "_get", lambda self, path, params=None: {"id": "i"})
    monkeypatch.setattr(PluggyClient, "_page_list", pagina)
    monkeypatch.setattr(PluggyClient, "_transaction_pages", lambda self, _id: [])
    dados = PluggyClient().collect("00000000-0000-0000-0000-000000000001")
    assert not dados.errors and dados.bills_by_account == ({} if falha else {"c": [{"id": "b1"}]})


# ---------------------------------------------------------------- telas e agentes

def _hoje_de_verdade(conta: int, meses: tuple[int, ...], descricao: str, valores: tuple[int, ...], categoria: str) -> None:
    for m, valor in zip(meses, valores):
        _tx(conta, upcoming._shift(date.today() - timedelta(days=3), -m).isoformat(), descricao, valor, categoria)


def test_tela_revisar_e_inicio_mostram_o_aumento_e_o_ciente_tira(client, base):
    _hoje_de_verdade(CARTAO, (3, 2, 1, 0), "Netflix.com", (-5590, -5590, -5590, -6290), "Assinaturas")
    assert "Netflix.com subiu" in client.get("/contas/proximos").text
    assert "Netflix.com subiu de R$ 55,90 para R$ 62,90" in client.get("/revisar").text.replace("\xa0", " ")
    assert "Livre em 30 dias" in client.get("/").text
    aviso = upcoming.forecast()["rises"][0]["id"]
    r = client.post("/contas/proximos/ciente", data={"csrf_token": csrf(client), "rise_id": aviso, "back": "/revisar"})
    assert r.url.path == "/revisar" and avisos(r.text)[0][0] == "success"
    assert "Netflix.com subiu" not in r.text and not upcoming.forecast()["rises"]
    r = client.post("/contas/proximos/ciente", data={"csrf_token": csrf(client), "rise_id": "inventado"})
    assert avisos(r.text)[0][0] == "error"


def test_saldo_que_nao_da_aparece_em_revisar(client, base):
    amanha = (date.today() + timedelta(days=1)).isoformat()
    recurring.save_recurring(account_id=BANCO, description="Reforma", amount_cents=-1300000, start_date=amanha, end_date=amanha)
    assert "Vão faltar R$ 520 nos próximos 30 dias" in client.get("/revisar").text.replace("\xa0", " ")
    assert "Vão faltar" in client.get("/contas/proximos").text


def test_formulario_do_vencimento_do_cartao(client, base):
    _hoje_de_verdade(CARTAO, (0,), "Loja", (-30000,), "Compras")
    assert "Falta o vencimento de" in client.get("/contas/proximos").text
    token = csrf(client)
    r = client.post("/contas/proximos/cartao", data={"csrf_token": token, "account_id": CARTAO, "due_day": "15", "close_day": ""})
    assert "Falta o vencimento de" not in r.text and "acertado por você" in r.text
    r = client.post("/contas/proximos/cartao", data={"csrf_token": token, "account_id": CARTAO, "due_day": "x"})
    assert avisos(r.text)[0][0] == "error"


def test_visao_de_um_titular_so_olha_as_contas_dele(base):
    ana = household.add_member("Ana")
    _conta(3, "Itaú ••••0002 · Ana", "BANK", 50000)
    with db.transaction() as con:
        con.execute("UPDATE financial_account SET member_id = ? WHERE id = 3", (ana["id"],))
    assert (upcoming.forecast(today=HOJE)["cash"], upcoming.forecast(ana["id"], HOJE)["cash"]) == (1298000, 50000)


def test_operacao_e_cli_dizem_o_mesmo(base, capsys):
    esperado = op.proximos_dias()
    assert esperado["saldo_em_conta"] == 12480 and esperado["livre"] == 12480
    cli.main(["proximos-dias"])
    assert json.loads(capsys.readouterr().out) == json.loads(json.dumps(esperado))
