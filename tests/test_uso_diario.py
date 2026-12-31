"""Regressões do uso diário: projeção do orçamento, busca em todo o histórico, contas fixas de valor variável,
atrasos em Revisar e números no formato brasileiro."""
from __future__ import annotations

import re
from datetime import date, timedelta

import pytest

from app.agente import operacoes as op
from app.services import analytics, budgets, recurring
from app.services import transactions as tx_service

HOJE = date(2026, 12, 8)


def _tx(dia: str, reais: float, categoria: str, descricao: str, **extra) -> dict:
    return {"transaction_date": dia, "amount_cents": -round(reais * 100), "category": categoria, "description": descricao,
            "account_type": "BANK", "account_name": "Conta", **extra}


def _meta(transacoes: list[dict], limite: float, categoria: str = "Casa", hoje: date = HOJE) -> dict:
    budgets.save_budget(categoria, [categoria], round(limite * 100))
    return budgets.status(transacoes, today=hoje)["items"][0]


def _aluguel(meses=(9, 10, 11)) -> list[dict]:
    return [_tx(f"2026-{m:02d}-07", 2400, "Casa", "Aluguel Imobiliária") for m in meses]


# ---------------------------------------------------------------- orçamento

def test_gasto_fixo_ja_pago_nao_e_multiplicado_pelo_ritmo():
    """Aluguel de R$ 2.400 pago no dia 7 virava projeção de R$ 9.300 no dia 8."""
    meta = _meta(_aluguel() + [_tx("2026-12-07", 2400, "Casa", "Aluguel Imobiliária")], 2500)
    assert meta["projected"] == 240000


def test_projecao_soma_o_fixo_que_ainda_nao_caiu():
    historico = [_tx(f"2026-{m:02d}-25", 300, "Casa", "Condomínio") for m in (9, 10, 11)]
    meta = _meta(_aluguel() + historico + [_tx("2026-12-07", 2400, "Casa", "Aluguel Imobiliária")], 2500)
    assert meta["projected"] == 270000 and meta["state"] == "risco"


def test_projecao_do_gasto_variavel_segue_o_ritmo():
    meta = _meta([_tx("2026-12-02", 100, "Mercado", "Feira"), _tx("2026-12-05", 60, "Mercado", "Padaria")], 600, "Mercado")
    assert meta["projected"] == 16000 * 31 // 8 and meta["state"] == "risco"


def test_parcela_e_conta_fixa_vinculada_contam_uma_vez():
    itens = [_tx("2026-12-03", 459.9, "Compras", "Fast Shop Notebook 5/10"),
             _tx("2026-12-04", 100, "Compras", "Clube", recurring_id=7)]
    assert _meta(itens, 1000, "Compras")["projected"] == 55990


def test_perto_do_limite_nao_e_risco():
    """No último dia, gastar 83% do limite é perto do limite, não risco de estourar."""
    itens = [_tx("2026-12-30", 375, "Transporte", "Posto")]
    budgets.save_budget("Transporte", ["Transporte"], 45000)
    st = budgets.status(itens, today=date(2026, 12, 31))
    assert st["items"][0]["state"] == "perto"
    assert st["at_risk"] == 0 and st["near_limit"] == 1


def test_estorno_nao_deixa_projecao_menor_que_o_gasto():
    itens = [_tx("2026-12-03", 200, "Compras", "Loja A"), _tx("2026-12-04", -50, "Compras", "Estorno", account_type="CREDIT")]
    assert _meta(itens, 1000, "Compras")["projected"] >= 15000


# ---------------------------------------------------------------- busca

@pytest.fixture
def historico():
    for i in range(170):
        tx_service.create_transaction(account_id="dinheiro", transaction_date=(date(2026, 11, 30) - timedelta(days=i)).isoformat(),
                                      description=f"Padaria {i}", amount_cents=-1000 - i, category="Alimentação")
    tx_service.create_transaction(account_id="dinheiro", transaction_date="2025-01-10", description="Poltrona São João",
                                  amount_cents=-123456, category="Compras", note="sala nova")


def _linhas(client, consulta: str) -> tuple[int, str]:
    html = client.get(f"/contas/lancamentos?{consulta}").text
    return html.count("data-tx-check"), html


@pytest.mark.parametrize("consulta", [
    "busca=poltrona", "busca=sao joao", "busca=1.234,56", "busca=1234,56", "busca=sala nova", "categoria=Compras",
    "de=2025-01-01&ate=2025-01-31", "minimo=1.000&maximo=1.300",
])
def test_busca_alcanca_o_historico_inteiro(client, historico, consulta):
    """A busca só olhava os 150 lançamentos carregados."""
    quantos, html = _linhas(client, consulta)
    assert quantos == 1 and "Poltrona São João" in html


def test_busca_com_muitos_resultados_avisa_o_total(client, historico):
    quantos, html = _linhas(client, "busca=padaria")
    assert quantos == 150 and "170 lançamentos" in html
    mais = re.search(r'href="(/contas/lancamentos\?[^"]*todos=1[^"]*)"', html)
    assert mais and "busca=padaria" in mais.group(1)


def test_busca_sem_resultado_mantem_o_formulario(client, historico):
    quantos, html = _linhas(client, "busca=inexistente")
    assert quantos == 0 and 'name="busca"' in html and "Nenhum lançamento encontrado" in html


def test_filtro_invalido_nao_derruba_a_tela(client, historico):
    assert client.get("/contas/lancamentos?minimo=abc&de=ontem").status_code == 200


def test_csv_respeita_os_mesmos_filtros(client, historico):
    texto = client.get("/csv/lancamentos.csv?busca=1.234,56&de=2025-01-01&ate=2025-01-31").content.decode("utf-8-sig")
    assert "Poltrona" in texto and "Padaria" not in texto


# ---------------------------------------------------------------- contas fixas

def _luz(variavel: bool, valor: int = -20000, **extra) -> dict:
    return recurring.save_recurring(account_id="dinheiro", description="Enel", amount_cents=valor, day_of_month=5,
                                    start_date="2026-12-01", variable_amount=variavel, **extra)


@pytest.mark.parametrize(("variavel", "estado"), [(True, "pago"), (False, "atrasado")])
def test_conta_de_valor_variavel_da_baixa(variavel, estado):
    """Conta de luz varia mais que 5%: ficava atrasada mesmo paga."""
    _luz(variavel)
    tx_service.create_transaction(account_id="dinheiro", transaction_date="2026-12-06", description="ENEL Distribuição",
                                  amount_cents=-26150, category="Casa")
    agenda = recurring.month_schedule("2026-12", today=HOJE)
    assert agenda["items"][0]["status"] == estado
    if variavel:
        assert agenda["total_paid_cents"] == 26150


def test_valor_variavel_exige_a_descricao():
    _luz(True)
    tx_service.create_transaction(account_id="dinheiro", transaction_date="2026-12-05", description="Mercado",
                                  amount_cents=-20000, category="Mercado")
    assert recurring.month_schedule("2026-12", today=HOJE)["items"][0]["status"] == "atrasado"


def test_editar_conta_fixa_pela_tela(client):
    criada = _luz(True, note="em nome da Ana")
    html = client.get("/contas/fixas").text
    assert f'id="dlg-fixa-{criada["id"]}"' in html
    form = html.split(f'id="dlg-fixa-{criada["id"]}"')[1].split("</form>")[0]
    campos = dict(re.findall(r'<input[^>]*name="(\w+)"[^>]*value="([^"]*)"', form))
    assert campos["note"] == "em nome da Ana" and campos["amount"] == "200,00"
    resposta = client.post("/contas/fixas", data={**campos, "amount": "250,00", "kind": "out", "frequency": "monthly",
                                                  "account_id": str(criada["account_id"])}, follow_redirects=False)
    assert resposta.status_code == 303
    salvas = recurring.list_recurring()
    assert len(salvas) == 1
    assert salvas[0]["amount_cents"] == -25000 and salvas[0]["note"] == "em nome da Ana"
    assert salvas[0]["variable_amount"] is False  # caixa desmarcada no formulário


def test_agente_salva_valor_variavel_e_preserva_ao_atualizar():
    criada = op.contas_fixas_salvar("Enel", 200, dia=5, valor_variavel=True)
    op.contas_fixas_salvar("Enel", 210, dia=5, conta_fixa_id=criada["id"])
    assert op.contas_fixas_listar()["cadastradas"][0]["valor_variavel"] is True


def _atrasar(dias: int) -> date:
    vencida = date.today() - timedelta(days=dias)
    recurring.save_recurring(account_id="dinheiro", description="Condomínio", amount_cents=-50000,
                             day_of_month=vencida.day, start_date=vencida.isoformat())
    return vencida


def test_conta_fixa_atrasada_aparece_em_revisar(client):
    vencida = _atrasar(3)
    html = client.get("/revisar").text
    assert "1 conta fixa atrasada" in html and "Condomínio" in html
    assert f"/contas/fixas?mes={vencida.isoformat()[:7]}" in html
    recurring.settle_occurrence(recurring.list_recurring()[0]["id"], vencida.isoformat())
    assert "conta fixa atrasada" not in client.get("/revisar").text


def test_conta_que_vence_hoje_nao_esta_atrasada():
    _atrasar(0)
    assert recurring.overdue() == []


def test_numero_do_menu_soma_tudo_o_que_esta_em_revisar(client):
    """O menu ignorava metas em risco, DARF e cotação antiga."""
    _atrasar(2)
    budgets.save_budget("Mercado", ["Mercado"], 10000)
    tx_service.create_transaction(account_id="dinheiro", transaction_date=date.today().isoformat(), description="Mercado",
                                  amount_cents=-20000, category="Mercado")
    for caminho in ("/revisar", "/configuracoes"):
        assert 'aria-label="2 itens">2<' in client.get(caminho).text


# ---------------------------------------------------------------- demonstração e formatos

@pytest.fixture
def dados_demo():
    from app import demo
    demo.seed()


def test_demo_contas_fixas_casam_com_o_extrato(dados_demo):
    hoje = date.today()
    mes_passado = (hoje.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    agenda = recurring.month_schedule(mes_passado)
    assert len(agenda["items"]) >= 4 and {i["status"] for i in agenda["items"]} == {"pago"}
    assert any(r["variable_amount"] for r in recurring.list_recurring())


def test_bens_usa_numeros_brasileiros(client, dados_demo):
    html = client.get("/patrimonio").text
    principal = html.split("<main")[1].split("<form method=\"post\" action=\"/patrimonio/salvar\"")[0]
    texto = re.sub(r"<[^>]+>", " ", principal)
    assert not re.search(r"R\$ \d{4,}", texto), re.findall(r"R\$ \d{4,}", texto)
    assert not re.search(r"R\$ \d+,\d{3}\b", texto)
    assert not re.search(r"\d\.\d m²", texto) and not re.search(r"\b0\.\d\d\b", texto)
    assert "MANUAL" not in texto


def test_por_classe_e_posicoes_encerradas(client, dados_demo):
    html = client.get("/carteira").text
    cartao = html.split("Por classe</h2>")[1].split("</article>")[0]
    soma = sum(float(p.replace(",", ".")) for p in re.findall(r'class="pct">([\d,]+)%', cartao))
    assert soma == pytest.approx(100, abs=0.3)
    tabela = html.split('id="positions"')[1].split("</table>")[0]
    assert "/ativo/PETR4" not in tabela
    assert "Posições encerradas" in html and "/ativo/PETR4" in html


def test_lancamentos_tem_um_botao_so_de_criar(client, historico):
    cabecalho = client.get("/contas/lancamentos").text.split('class="page-head"')[1].split("page-tools")[0]
    assert "Novo lançamento" not in cabecalho
