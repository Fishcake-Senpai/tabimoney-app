"""Reembolso ligado à compra: pagou R$ 200, recebeu R$ 150, o gasto conta como R$ 50.

A ligação muda gastos, receitas, orçamento, relatório e IR; saldo e extrato seguem com o valor do banco.
"""
from __future__ import annotations

import json
from datetime import date

import pytest

from app import cli, db
from app.agente import operacoes as op
from app.services import analytics, budgets, refunds, relatorio, spending
from app.services import transactions as tx_service
from tests.conftest import avisos, csrf


def _tx(dia: str, descricao: str, centavos: int, categoria: str = "Alimentação", **extra) -> int:
    return tx_service.create_transaction(account_id="dinheiro", transaction_date=dia, description=descricao,
                                         amount_cents=centavos, category=categoria, **extra)["id"]


def _pix(dia: str, centavos: int, nome: str = "Pix recebido|Rafael") -> int:
    return _tx(dia, nome, centavos, "Pix e transferências")


def _fluxo() -> dict[str, tuple[int, int]]:
    return {r["m"]: (r["in"], r["out"]) for r in analytics.cash_flow(analytics.cash_transactions())}


def _por_id() -> dict[int, dict]:
    return {t["id"]: t for t in analytics.cash_transactions()}


@pytest.fixture
def jantar() -> tuple[int, int]:
    """Jantar de R$ 200 em outubro e o Pix de R$ 150 que voltou em novembro."""
    return _tx("2026-10-30", "Outback", -20000), _pix("2026-11-02", 15000)


def test_o_exemplo_200_menos_150(jantar):
    compra, pix = jantar
    assert _fluxo() == {"2026-10": (0, 20000), "2026-11": (15000, 0)}
    refunds.link(pix, compra)
    # o desconto entra no mês da compra, e o Pix deixa de ser receita
    assert _fluxo() == {"2026-10": (0, 5000), "2026-11": (0, 0)}
    txs = analytics.cash_transactions()
    assert spending.monthly_by_category(txs, ["2026-10"])["Alimentação"]["2026-10"] == 5000
    assert analytics.spending_by_category(txs, "2026-10-01") == [{"label": "Alimentação", "value": 5000, "pct": 1.0}]
    detalhe = spending.category_detail(txs, "Alimentação", date(2026, 11, 20))
    assert detalhe["last_value"] == 5000 and detalhe["merchants"][0]["value"] == 5000
    # o valor do banco não muda
    assert [_por_id()[i]["amount_cents"] for i in jantar] == [-20000, 15000]
    refunds.unlink(pix, compra)
    assert _fluxo() == {"2026-10": (0, 20000), "2026-11": (15000, 0)}


def test_saldo_e_movimento_da_conta_nao_mudam(jantar):
    antes = {k: dict(v) for k, v in analytics.Book().movements.items()}
    refunds.link(jantar[1], jantar[0])
    assert {k: dict(v) for k, v in analytics.Book().movements.items()} == antes


def test_varios_reembolsos_e_sobra_vai_para_outra_compra():
    compra, outra = _tx("2026-10-10", "Show", -20000, "Lazer"), _tx("2026-10-11", "Bar", -4000, "Lazer")
    ana, bia = _pix("2026-10-12", 12000, "Pix recebido|Ana"), _pix("2026-10-13", 13000, "Pix recebido|Bia")
    refunds.link(ana, compra)
    r = refunds.link(bia, compra)
    assert r["purchase"]["net_cents"] == 0 and r["refund"]["net_cents"] == 5000
    assert _fluxo()["2026-10"] == (5000, 4000)  # a sobra continua contando como receita
    assert refunds.link(bia, outra)["refund"]["net_cents"] == 1000
    assert _fluxo()["2026-10"] == (1000, 0)
    with pytest.raises(ValueError, match="já foi toda reembolsada"):
        refunds.link(_pix("2026-10-14", 100), compra)
    with pytest.raises(ValueError, match="todo usado"):
        refunds.link(ana, _tx("2026-10-15", "Café", -900))


def test_estorno_do_cartao_muda_para_o_mes_da_compra():
    compra = _tx("2026-09-20", "Amazon", -30000, "Compras")
    estorno = _tx("2026-10-05", "Estorno Amazon", 10000, "Compras")
    refunds.link(estorno, compra)
    tabela = spending.monthly_by_category(analytics.cash_transactions(), ["2026-09", "2026-10"])["Compras"]
    assert tabela["2026-09"] == 20000 and tabela["2026-10"] == 0


def test_ligacoes_invalidas(jantar):
    compra, pix = jantar
    fatura = _tx("2026-10-10", "Pagamento de fatura", -5000, "Pagamento de fatura")
    for args, texto in (((compra, pix), "Ligue uma entrada"), ((pix, pix), "Ligue uma entrada"),
                        ((pix, 99999), "não encontrado"), ((pix, fatura), "movimentação interna")):
        with pytest.raises(ValueError, match=texto):
            refunds.link(*args)
    tx_service.set_flags([pix], is_ignored=True)
    with pytest.raises(ValueError, match="ignorado"):
        refunds.link(pix, compra)
    with pytest.raises(ValueError, match="não estão ligados"):
        refunds.unlink(pix, compra)


def test_repetir_a_ligacao_nao_desconta_duas_vezes(jantar):
    compra, pix = jantar
    assert refunds.link(pix, compra)["new"] is True
    repetida = refunds.link(pix, compra)
    assert repetida["new"] is False and repetida["purchase"]["net_cents"] == -5000


def test_excluir_ou_ignorar_o_reembolso_devolve_o_gasto_cheio(jantar):
    compra, pix = jantar
    refunds.link(pix, compra)
    tx_service.set_flags([pix], is_ignored=True)
    assert _por_id()[compra]["net_cents"] == -20000
    tx_service.set_flags([pix], is_ignored=False)
    assert _por_id()[compra]["net_cents"] == -5000
    tx_service.delete_transaction(pix)
    assert _por_id()[compra]["net_cents"] == -20000


def test_excluir_a_compra_devolve_a_entrada_a_receita(jantar):
    compra, pix = jantar
    refunds.link(pix, compra)
    tx_service.delete_transaction(compra)
    assert _fluxo() == {"2026-11": (15000, 0)}


def test_corrigir_o_valor_recalcula_o_desconto(jantar):
    compra, pix = jantar
    refunds.link(pix, compra)
    tx_service.update_transaction(compra, amount_cents=-10000)
    txs = _por_id()
    assert txs[compra]["net_cents"] == 0 and txs[pix]["net_cents"] == 5000


def test_ligacao_sobrevive_quando_o_open_finance_traz_a_mesma_compra():
    """A compra importada por arquivo é ligada; depois o Open Finance traz a mesma, que passa a valer no lugar dela."""
    with db.transaction() as con:
        for conta, origem in ((1, "ofx"), (2, "pluggy")):
            con.execute("INSERT INTO financial_account(id, institution, account_name, account_type, provider, external_key) "
                        "VALUES (?, 'Nubank', 'Nubank', 'CREDIT', ?, ?)", (conta, origem, f"c{conta}"))
        con.execute("INSERT INTO cash_transaction(id, account_id, source, external_id, transaction_date, description, "
                    "amount_cents, status, category) VALUES (500, 1, 'ofx', 'a', '2026-10-10', 'Outback', -20000, 'POSTED', "
                    "'Alimentação')")
    pix = _pix("2026-10-12", 15000)
    refunds.link(pix, 500)
    with db.transaction() as con:
        con.execute("INSERT INTO cash_transaction(id, account_id, source, external_id, transaction_date, description, "
                    "amount_cents, status, category) VALUES (701, 2, 'pluggy', 'b', '2026-10-11', 'OUTBACK SP', -20000, "
                    "'POSTED', 'Alimentação')")
    txs = _por_id()
    assert 500 not in txs and txs[701]["net_cents"] == -5000 and txs[pix]["net_cents"] == 0
    refunds.unlink(pix, 701)
    assert _por_id()[701]["net_cents"] == -20000


def test_reembolso_ligado_nao_vira_transferencia_entre_contas():
    """A conciliação casa entrada e saída de mesmo valor; o que o usuário ligou não pode ser puxado para dentro dela."""
    with db.transaction() as con:
        con.execute("INSERT INTO financial_account(id, institution, account_name, account_type, provider, external_key) "
                    "VALUES (1, 'Itaú', 'Itaú', 'BANK', 'pluggy', 'i'), (2, 'Nubank', 'Nubank', 'BANK', 'pluggy', 'n')")
        con.executemany(
            "INSERT INTO cash_transaction(id, account_id, source, external_id, transaction_date, description, amount_cents, "
            "status, category) VALUES (?, ?, 'pluggy', ?, ?, ?, ?, 'POSTED', ?)",
            [(600, 1, "a", "2026-10-10", "Hotel", -30000, "Viagem"),
             (601, 2, "b", "2026-10-12", "Pix recebido|Ana", 15000, "Pix e transferências")])
    refunds.link(601, 600)
    with db.transaction() as con:
        con.execute("INSERT INTO cash_transaction(id, account_id, source, external_id, transaction_date, description, "
                    "amount_cents, status, category) VALUES (602, 1, 'pluggy', 'c', '2026-10-12', 'TED para mim', -15000, "
                    "'POSTED', 'Transferência própria')")
    txs = _por_id()
    assert not txs[601].get("transfer_with") and txs[601]["net_cents"] == 0 and txs[600]["net_cents"] == -15000


def test_orcamento_usa_o_valor_descontado():
    """Aluguel de R$ 2.000 dividido ao meio: a meta gasta R$ 1.000, e o fixo não vira gasto variável negativo."""
    for mes in ("07", "08", "09", "10"):
        aluguel = _tx(f"2026-{mes}-03", "Aluguel", -200000, "Casa")
        refunds.link(_pix(f"2026-{mes}-05", 100000), aluguel)
    budgets.save_budget("Casa", ["Casa"], 150000)
    txs = analytics.cash_transactions()
    item = budgets.status(txs, date(2026, 10, 10))["items"][0]
    assert (item["spent"], item["projected"], item["state"]) == (100000, 100000, "ok")
    # no mês seguinte, antes de pagar, o previsto também é a metade
    assert budgets.status(txs, date(2026, 11, 2))["items"][0]["projected"] == 100000


def test_relatorio_do_mes(jantar):
    compra, pix = jantar
    refunds.link(pix, compra)
    d = relatorio.montar("mes", "2026-10", today=date(2026, 11, 20))
    assert d["gastos"] == 5000 and d["maiores"][0]["liquido"] == 5000 * -1
    assert d["extrato"][0]["total"] == -5000 and d["extrato"][0]["linhas"][0]["valor"] == -20000
    assert "com o reembolso, conta" in relatorio.renderizar(d, "n")
    novembro = relatorio.montar("mes", "2026-11", today=date(2026, 11, 20))
    assert novembro["receitas"] == 0 and novembro["receitas_lista"] == []


def test_deducao_do_ir_desconta_o_reembolso():
    from app.services.ir import estimador

    consulta = _tx("2026-05-10", "Clínica Sorriso", -40000, "Saúde")
    estimador.marcar_lancamentos([consulta], "saude", reembolso_cents=10000)
    refunds.link(_pix("2026-05-20", 25000, "Unimed reembolso"), consulta)
    item = estimador.deducoes(None, 2026)["itens"][0]
    assert (item["valor"], item["reembolso"], item["conta"]) == (40000, 25000, 15000)


def test_csv_traz_o_valor_descontado(jantar):
    refunds.link(jantar[1], jantar[0])
    linhas = tx_service.export_csv(analytics.cash_transactions()).decode("utf-8-sig").splitlines()
    assert linhas[0].endswith("Valor após reembolso")
    assert next(x for x in linhas if "Outback" in x).endswith(";-50,00")


def test_sugestoes_poem_o_mesmo_estabelecimento_primeiro_e_a_busca_olha_tudo():
    antiga = _tx("2025-01-10", "Padaria", -900)
    amazon = _tx("2026-09-01", "Amazon", -30000, "Compras")
    _tx("2026-10-04", "Mercado Dia", -30000, "Mercado")
    _tx("2026-10-03", "Pagamento de fatura", -30000, "Pagamento de fatura")
    estorno = refunds.get(_tx("2026-10-05", "Estorno Amazon", 10000, "Compras"))
    sugestoes = refunds.candidates(estorno)
    assert sugestoes[0]["id"] == amazon
    assert {t["description"] for t in sugestoes} == {"Amazon", "Mercado Dia"}
    assert [t["id"] for t in refunds.candidates(estorno, "padaria")] == [antiga]
    # pela compra: salário não é sugestão de reembolso
    _tx("2026-09-05", "Salário", 500000, "Salário")
    assert [t["description"] for t in refunds.candidates(refunds.get(amazon))] == ["Estorno Amazon"]


def test_tela_liga_e_desliga(client, jantar):
    compra, pix = jantar
    voltar = "/contas/lancamentos?busca=pix"
    pagina = client.get(f"/contas/lancamentos/{pix}/reembolso", params={"voltar": voltar})
    assert pagina.status_code == 200 and "Outback" in pagina.text and f'href="{voltar}"' in pagina.text
    dados = {"csrf_token": csrf(client), "other_id": compra, "voltar": voltar}
    resposta = client.post(f"/contas/lancamentos/{pix}/reembolso", data=dados)
    assert avisos(resposta.text)[0] == ("success", "Reembolso ligado. Outback agora conta como R$ 50,00.")
    lista = client.get("/contas/lancamentos").text
    assert "Reembolsada" in lista and "gasto real R$ 50,00" in lista
    # desfaz pelo outro lado
    pagina = client.get(f"/contas/lancamentos/{compra}/reembolso").text
    assert "É o que conta como gasto" in pagina
    client.post(f"/contas/lancamentos/{compra}/reembolso", data={**dados, "other_id": pix, "action": "desligar"})
    assert _por_id()[compra]["net_cents"] == -20000


def test_tela_recusa_endereco_de_fora_e_lancamento_inexistente(client, jantar):
    assert "evil.example" not in client.get(f"/contas/lancamentos/{jantar[1]}/reembolso?voltar=//evil.example").text
    for errado in ("999999", "abc"):
        resposta = client.get(f"/contas/lancamentos/{errado}/reembolso", follow_redirects=False)
        assert resposta.status_code == 303 and resposta.headers["location"] == "/contas/lancamentos"


def test_operacoes_e_cli(jantar, capsys):
    compra, pix = jantar
    r = op.gastos_ligar_reembolso(pix, compra, autor="codex")
    assert (r["novo"], r["gasto_que_conta"], r["sobra_do_reembolso"]) == (True, 50, 0)
    assert r["compra"]["reembolsos"] == [{"id": pix, "valor": 150}] and r["compra"]["valor"] == -200
    assert db.rows("SELECT author FROM transaction_refund")[0][0] == "codex"
    cli.main(["gastos", "desligar-reembolso", "--reembolso", str(pix), "--compra", str(compra)])
    assert json.loads(capsys.readouterr().out)["gasto_que_conta"] == 200
