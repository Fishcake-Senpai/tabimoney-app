"""O app num navegador de verdade: menus, gráficos, JavaScript, formulários e a tela do celular.

Os testes com TestClient (tests/test_paginas.py) garantem que o HTML sai sem erro; estes garantem que a página
funciona: o JavaScript roda sem erro, os botões fazem o que dizem e nada estoura a largura da tela.
O servidor é compartilhado pela sessão, então quem grava algo usa um nome só dele.
"""
from __future__ import annotations

import re
from datetime import date

import pytest
from playwright.sync_api import Page, expect

MENU = [("Início", "/"), ("Gastos", "/contas"), ("Investimentos", "/investimentos"), ("Bens", "/patrimonio"),
        ("Impostos", "/imposto-de-renda"), ("Revisar", "/revisar")]
ABAS_INVESTIMENTOS = [("Ativos", "/carteira"), ("Proventos", "/rendimentos"), ("Metas", "/metas"), ("Resumo", "/investimentos")]
ABAS_GASTOS = [("Lançamentos", "/contas/lancamentos"), ("Planejamento", "/contas/orcamento"), ("Resumo", "/contas")]
ABAS_REVISAR = [("Pendências", "/conciliacao"), ("Sugestões da IA", "/recomendacoes"), ("Análises", "/analises"), ("Tudo", "/revisar")]
SEGUNDO_NIVEL = [("/carteira", "Renda fixa", "/renda-fixa"), ("/renda-fixa", "Previdência", "/previdencia"), ("/previdencia", "Ações e FIIs", "/carteira"),
                 ("/contas/orcamento", "Contas fixas", "/contas/fixas"), ("/contas/fixas", "Orçamento", "/contas/orcamento")]
PAGINAS = [c for _, c in MENU] + [c for _, c in ABAS_INVESTIMENTOS + ABAS_GASTOS if c not in {"/investimentos", "/contas"}] + [
    "/renda-fixa", "/previdencia", "/contas/fixas", "/recomendacoes", "/configuracoes",
    "/conciliacao", "/importar", "/analises", "/ativo/EGIE3", "/contas/gastos/Mercado",
    "/imposto-de-renda/acoes", "/imposto-de-renda/deducoes", "/imposto-de-renda/declaracao", "/buscar?q=uber"]


def _aviso(page: Page):
    """O aviso do que acabou de ser feito (o toast no canto)."""
    return page.locator(".flash-stack").first


def _titular(page: Page, nome: str):
    """Troca a visão pelo menu Casa, no pé do menu lateral."""
    page.locator(".member-btn").click()
    page.locator("#pop-casa .member-switch").get_by_role("button", name=nome).click()


# ---------------------------------------------------------------- navegação

def test_menu_abre_todas_as_paginas_sem_erro_de_javascript(page: Page, base_url):
    page.goto("/")
    for rotulo, caminho in MENU:
        page.locator(".sidebar nav.nav a", has_text=rotulo).click()
        expect(page).to_have_url(base_url + caminho)
        expect(page.locator(".sidebar a[aria-current=page]")).to_have_text(re.compile(rotulo))
        expect(page.locator("h1")).to_be_visible()


def test_abas_de_investimentos_gastos_e_revisar(page: Page, base_url):
    page.goto("/investimentos")
    for rotulo, caminho in ABAS_INVESTIMENTOS:
        page.locator("nav.tabs a", has_text=rotulo).click()
        expect(page).to_have_url(base_url + caminho)
        expect(page.locator("nav.tabs a[aria-current=page]")).to_have_text(rotulo)
        expect(page.locator(".sidebar a[aria-current=page]")).to_have_text(re.compile("Investimentos"))
    page.goto("/contas")
    for rotulo, caminho in ABAS_GASTOS:
        page.locator("nav.tabs a", has_text=rotulo).click()
        expect(page).to_have_url(base_url + caminho)
        expect(page.locator(".sidebar a[aria-current=page]")).to_have_text(re.compile("Gastos"))
    page.goto("/revisar")
    for rotulo, caminho in ABAS_REVISAR:
        page.locator("nav.tabs a", has_text=rotulo).click()
        expect(page).to_have_url(base_url + caminho)
        expect(page.locator(".sidebar a[aria-current=page]")).to_have_text(re.compile("Revisar"))
    for origem, rotulo, destino in SEGUNDO_NIVEL:
        page.goto(origem)
        page.locator("nav.subtabs a", has_text=rotulo).click()
        expect(page).to_have_url(base_url + destino)


@pytest.mark.parametrize(("item", "caminho", "dialogo"), [
    ("Importar arquivo", "/importar", None), ("Novo lançamento", "/contas/lancamentos", "#dlg-novo-tx"),
    ("Nova conta fixa", "/contas/fixas", "#dlg-nova-fixa"), ("Novo bem", "/patrimonio", "#dlg-novo-bem"),
    ("Aporte na previdência", "/previdencia", "#dlg-aporte"),
])
def test_adicionar_abre_o_formulario_certo(page: Page, item, caminho, dialogo):
    page.goto("/")
    page.get_by_role("button", name="Adicionar", exact=True).click()
    page.locator("#pop-add").get_by_role("link", name=item).click()
    expect(page).to_have_url(re.compile(re.escape(caminho)))
    if dialogo:
        expect(page.locator(dialogo)).to_be_visible()
        # na própria tela, abre de novo sem recarregar
        page.locator(dialogo).get_by_role("button", name="Fechar").click()
        page.get_by_role("button", name="Adicionar", exact=True).click()
        page.locator("#pop-add").get_by_role("link", name=item).click()
        expect(page.locator(dialogo)).to_be_visible()


@pytest.mark.parametrize(("caminho", "botao", "dialogo"), [
    ("/contas/fixas", "Nova conta fixa", "#dlg-nova-fixa"),
])
def test_botao_da_tela_abre_o_formulario(page: Page, caminho, botao, dialogo):
    page.goto(caminho)
    page.locator(".page-head").get_by_role("button", name=botao).click()
    expect(page.locator(dialogo)).to_be_visible()


def test_menu_casa_leva_as_configuracoes(page: Page, base_url):
    page.goto("/")
    page.locator(".member-btn").click()
    menu = page.locator("#pop-casa")
    expect(menu).to_be_visible()
    caixa = menu.bounding_box()
    assert caixa["y"] >= 0 and caixa["y"] + caixa["height"] <= page.viewport_size["height"]
    menu.get_by_role("link", name="Configurações").click()
    expect(page).to_have_url(base_url + "/configuracoes")


@pytest.mark.parametrize("caminho", ["/", "/investimentos", "/carteira"])
def test_cards_clicaveis_levam_a_pagina_certa(page: Page, base_url, caminho):
    page.goto(caminho)
    destinos = page.locator("a.stat").evaluate_all("els => els.map(e => e.getAttribute('href'))")
    assert destinos and all(d.startswith("/") and '"' not in d for d in destinos), destinos
    for i, destino in enumerate(destinos):
        page.goto(caminho)
        page.locator("a.stat").nth(i).click()
        expect(page).to_have_url(base_url + destino)
        expect(page.locator("h1")).to_be_visible()


@pytest.mark.parametrize("caminho", ["/", "/contas", "/investimentos", "/carteira", "/rendimentos"])
def test_graficos_desenham(page: Page, caminho):
    page.goto(caminho)
    graficos = page.locator("[data-chart]")
    assert graficos.count() > 0
    for i in range(graficos.count()):
        grafico = graficos.nth(i)
        if grafico.is_visible():
            expect(grafico.locator("svg, .chart-empty").first).to_be_attached()


def test_legenda_liga_e_desliga_a_serie(page: Page):
    page.goto("/carteira")
    card = page.locator(".card", has=page.locator("[data-chart=returns]"))
    cdi = card.locator(".legend button", has_text="CDI")
    expect(cdi).to_have_attribute("aria-pressed", "true")
    cdi.click()
    expect(card.locator(".legend button", has_text="CDI")).to_have_attribute("aria-pressed", "false")


def test_ativo_abre_pelo_link_da_carteira(page: Page, base_url):
    page.goto("/carteira")
    page.get_by_role("link", name="ITSA4").first.click()
    expect(page).to_have_url(re.compile(re.escape(base_url + "/ativo/ITSA4") + r"(#.*)?$"))
    expect(page.locator("h1")).to_contain_text("ITSA4")
    page.locator("nav.tabs a", has_text="Eventos").click()
    expect(page.locator("main")).to_contain_text("Compra")


def test_mais_colunas_na_carteira(page: Page):
    page.goto("/carteira")
    coluna = page.locator("#positions th", has_text="Preço médio")
    expect(coluna).to_be_hidden()
    page.get_by_role("button", name="Mais colunas").click()
    expect(coluna).to_be_visible()
    page.reload()
    expect(page.locator("#positions th", has_text="Preço médio")).to_be_visible()  # a escolha fica guardada
    page.get_by_role("button", name="Mais colunas").click()


# ---------------------------------------------------------------- titulares

def test_seletor_de_titular_filtra_e_volta_para_a_casa(page: Page):
    page.goto("/contas/lancamentos")
    lista = page.locator("#tx")
    expect(lista).to_contain_text("Carrefour Hiper")
    expect(lista).to_contain_text("Supermercado Pão de Açúcar")

    _titular(page, "Marina")
    expect(page).to_have_url(re.compile(r"/contas/lancamentos$"))
    expect(page.locator(".member-btn")).to_contain_text("Marina")
    expect(page.locator("#pop-casa .member-note")).to_contain_text("Marina")
    expect(lista).to_contain_text("Carrefour Hiper")
    expect(lista).not_to_contain_text("Supermercado Pão de Açúcar")

    _titular(page, "Casa")
    expect(page.locator("#pop-casa .member-note")).to_have_count(0)
    expect(lista).to_contain_text("Supermercado Pão de Açúcar")


def test_carteira_do_titular_so_mostra_a_quantidade_dele(page: Page):
    page.goto("/ativo/ITSA4")
    expect(page.locator("main")).to_contain_text("1100")  # 800 do Lucas + 300 da Marina
    _titular(page, "Marina")
    expect(page.locator("main")).to_contain_text("300")
    expect(page.locator("main")).not_to_contain_text("1100")
    _titular(page, "Casa")


def test_cadastrar_e_excluir_titular(aceitar_confirmacoes: Page):
    page = aceitar_confirmacoes
    page.goto("/configuracoes#titulares")
    page.get_by_role("button", name="Novo titular").click()
    novo = page.locator("form[action='/configuracoes/titulares']")
    novo.get_by_label("Novo titular").fill("Bia")
    novo.get_by_role("button", name="Adicionar titular").click()
    expect(_aviso(page)).to_contain_text("Bia cadastrado(a) como titular.")
    expect(page.locator("#pop-casa .member-switch button", has_text="Bia")).to_have_count(1)  # dentro do menu fechado

    page.get_by_role("button", name="Editar Bia").click()
    page.get_by_role("button", name="Excluir Bia").click()
    expect(_aviso(page)).to_contain_text("Titular excluído.")
    expect(page.locator("#pop-casa .member-switch button", has_text="Bia")).to_have_count(0)


def test_cpf_invalido_mostra_erro(page: Page):
    page.goto("/configuracoes#titulares")
    page.get_by_role("button", name="Novo titular").click()
    novo = page.locator("form[action='/configuracoes/titulares']")
    novo.get_by_label("Novo titular").fill("Caio")
    novo.get_by_label("CPF (opcional)").fill("123.456.789-00")
    novo.get_by_role("button", name="Adicionar titular").click()
    expect(page.locator(".flash-error")).to_contain_text("CPF inválido")


# ---------------------------------------------------------------- conexões Pluggy

def test_criar_e_excluir_conexao_pluggy(aceitar_confirmacoes: Page):
    page = aceitar_confirmacoes
    page.goto("/configuracoes#open-finance")
    page.get_by_role("button", name="Nova conexão").click()
    nova = page.locator("#dlg-pluggy-nova form")
    nova.get_by_label("Nome da conexão", exact=True).fill("Pluggy E2E")
    nova.get_by_label("Client ID", exact=True).fill("id-e2e")
    nova.get_by_label("Client Secret", exact=True).fill("segredo-e2e")
    nova.get_by_label("Item IDs", exact=True).fill("44444444-4444-4444-8444-444444444444")
    nova.get_by_label("Titular dos Item IDs").select_option(label="Marina")
    nova.get_by_role("button", name="Criar conexão").click()
    expect(_aviso(page)).to_contain_text("Conexão salva.")

    linha = page.locator("#open-finance .set-row", has_text="Pluggy E2E")
    expect(linha).to_contain_text("item 44444444 (Marina)")
    expect(linha.locator(".badge")).to_have_text("Conectada")
    expect(page.locator("body")).not_to_contain_text("segredo-e2e")

    linha.get_by_role("button", name="Editar conexão Pluggy E2E").click()
    modal = page.locator("dialog[open]")
    expect(modal.locator(".kv", has_text="Client ID")).to_contain_text("Configurada")
    modal.get_by_role("button", name="Excluir conexão").click()
    expect(_aviso(page)).to_contain_text("Conexão excluída.")
    expect(page.locator("input[value='Pluggy E2E']")).to_have_count(0)


def test_sincronizar_sem_internet_avisa_sem_quebrar(page: Page):
    page.goto("/contas")
    page.locator(".member-btn").click()
    page.locator("#pop-casa").get_by_role("button", name="Sincronizar").click()
    expect(page).to_have_url(re.compile(r"/contas$"))
    expect(page.locator(".flash-stack .flash").first).to_be_visible()
    expect(page.locator("h1")).to_be_visible()


# ---------------------------------------------------------------- gastos e metas

def test_recategorizar_pelo_painel_do_lancamento(page: Page):
    page.goto("/contas/lancamentos")
    page.locator("button[data-tx]", has_text="Uber").first.click()
    painel = page.locator("#dlg-tx")
    expect(painel).to_be_visible()
    expect(painel).to_contain_text("Uber")
    painel.get_by_label("Trocar a categoria").select_option("Lazer")
    painel.get_by_role("button", name="Salvar").click()
    expect(_aviso(page)).to_contain_text("Categoria alterada para Lazer.")
    expect(page.locator("button[data-tx]", has_text="Uber").first).to_contain_text("Lazer")


def test_ultimo_lancamento_do_inicio_abre_o_painel(page: Page):
    page.goto("/")
    page.locator("a.row[href*='/contas/lancamentos#tx-']").first.click()
    expect(page).to_have_url(re.compile(r"/contas/lancamentos#tx-\d+$"))
    expect(page.locator("#dlg-tx")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#dlg-tx")).to_be_hidden()


def test_busca_da_lista(page: Page):
    page.goto("/contas/lancamentos")
    page.get_by_label("Buscar lançamentos").fill("anthropic")
    page.keyboard.press("Enter")
    visiveis = page.locator("#tx [data-row]:visible")
    expect(visiveis.first).to_contain_text("Anthropic")
    assert all("Anthropic" in t for t in visiveis.all_inner_texts())
    expect(page.locator("[data-count-for=tx]")).not_to_contain_text("150")


def test_busca_acha_o_que_esta_fora_da_primeira_pagina(page: Page, base_url):
    """A lista abre com 150 lançamentos; a busca precisa achar os mais antigos e sobreviver ao recarregar."""
    page.goto("/contas/lancamentos")
    contador = page.locator("[data-count-for=tx]")
    expect(contador).to_contain_text("mostrando os 150")
    page.get_by_label("Buscar lançamentos").fill("aluguel")
    page.get_by_role("button", name="Buscar").click()
    expect(contador).not_to_contain_text("mostrando")
    assert page.locator("#tx [data-row]").count() > 12
    expect(page).to_have_url(base_url + "/contas/lancamentos?busca=aluguel")
    # salvar pelo painel lateral volta para a mesma busca
    page.locator("#tx button[data-tx]").first.click()
    expect(page.locator("#dlg-tx")).to_be_visible()
    assert page.locator('#dlg-tx input[name="back"]').first.input_value() == "/contas/lancamentos?busca=aluguel"
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Selecionar").click()
    page.get_by_label("Selecionar visíveis").check()
    expect(page.locator("#tx-batch-bar")).to_be_visible()
    page.reload()
    expect(page.get_by_label("Buscar lançamentos")).to_have_value("aluguel")
    page.get_by_role("link", name="Limpar filtros").click()
    expect(contador).to_contain_text("mostrando os 150")


def test_filtro_de_periodo_e_valor(page: Page):
    page.goto("/contas/lancamentos")
    page.get_by_text("Período e valor").click()
    page.get_by_label("Valor mínimo (R$)").fill("2.800")
    page.get_by_label("Valor máximo (R$)").fill("2.800")
    page.get_by_role("button", name="Filtrar").click()
    linhas = page.locator("#tx [data-row]")
    expect(linhas.first).to_contain_text("Aluguel")
    assert all("2.800,00" in t for t in linhas.all_inner_texts())


def test_escolher_categoria_ja_filtra(page: Page, base_url):
    page.goto("/contas/lancamentos")
    page.get_by_label("Categoria", exact=True).first.select_option("Pets")
    expect(page).to_have_url(base_url + "/contas/lancamentos?categoria=Pets")
    assert all("Pets" in t for t in page.locator("#tx [data-row]").all_inner_texts())


def test_ligar_e_desligar_reembolso(page: Page, base_url):
    """Do painel da entrada até a compra: a lista mostra quanto ela conta, e desligar volta ao que era."""
    page.goto("/contas/lancamentos?busca=bianca")
    page.locator("#tx button[data-tx]").first.click()
    page.locator("#dlg-tx").get_by_role("link", name="Ligar a uma compra").click()
    expect(page.locator("h1")).to_have_text("Reembolso")
    page.get_by_role("button", name="Ligar Pizzaria Bráz").click()
    expect(_aviso(page)).to_contain_text("Pizzaria Bráz agora conta como R$ 80,00.")
    page.get_by_role("link", name="Voltar").click()
    expect(page).to_have_url(base_url + "/contas/lancamentos?busca=bianca")
    page.goto("/contas/lancamentos?busca=pizzaria")
    linha = page.locator("#tx button[data-tx]").first
    expect(linha).to_contain_text("gasto real R$ 80,00")
    linha.click()
    expect(page.locator("#dlg-tx")).to_contain_text("Voltaram R$ 80,00. O gasto conta como R$ 80,00.")
    page.locator("#dlg-tx").get_by_role("link", name="Ver ou mudar").click()
    page.get_by_role("button", name="Desligar Pix recebido · Bianca Rocha").click()
    expect(_aviso(page)).to_contain_text("Ligação desfeita.")


def test_editar_conta_fixa(page: Page):
    page.goto("/contas/fixas")
    page.get_by_role("button", name="Editar Energia").click()
    dialogo = page.locator("dialog[open]")
    expect(dialogo.get_by_label("O valor varia todo mês")).to_be_checked()
    dialogo.get_by_label("Valor (R$)").fill("230,00")
    dialogo.get_by_role("button", name="Salvar").click()
    expect(page.locator("main")).to_contain_text("230,00")
    expect(page.locator("main")).to_contain_text("valor varia")


def test_receitas_e_despesas_em_uma_linha_no_celular(page: Page):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/contas")
    valores = page.locator(".flow-pairs dd")
    assert valores.count() == 2
    assert all(a <= 26 for a in valores.evaluate_all("els => els.map(e => e.getBoundingClientRect().height)"))
    assert len(set(valores.evaluate_all("els => els.map(e => e.getBoundingClientRect().top)"))) == 1
    # a barra do orçamento respira abaixo da frase
    frase = page.locator(".answer").bounding_box()
    assert page.locator(".budget-line .progress").bounding_box()["y"] - (frase["y"] + frase["height"]) >= 8


def test_exportar_relatorio_abre_em_outra_aba(page: Page):
    erros: list[str] = []
    page.context.on("page", lambda nova: (nova.on("pageerror", lambda exc: erros.append(str(exc))),
                                          nova.on("console", lambda m: erros.append(m.text) if m.type == "error" else None)))
    page.goto("/contas")
    page.get_by_role("button", name="Relatório").click()
    dialogo = page.locator("#dlg-relatorio")
    dialogo.get_by_label("Período").select_option("trimestre")
    with page.expect_popup() as aba:
        dialogo.get_by_role("button", name="Abrir").click()
    relatorio = aba.value
    expect(relatorio.locator("h1")).to_contain_text("trimestre")
    expect(relatorio.locator(".chip", has_text="mascarados")).to_be_visible()
    relatorio.get_by_role("button", name="Esconder os valores").click()
    expect(relatorio.locator("html")).to_have_class(re.compile("discreto"))
    relatorio.get_by_label("Buscar no extrato").fill("ifood")
    expect(relatorio.locator("details[data-group][open]").first).to_contain_text("iFood")
    assert not erros, erros  # CSP com nonce: estilo e script embutidos rodam sem violação
    baixado = page.request.get("/contas/relatorio?periodo=mes&enviado=1&mascarar=1&baixar=1")
    assert baixado.headers["content-disposition"].startswith('attachment; filename="Tabimoney-')


@pytest.mark.parametrize("periodo", ["mes", "trimestre", "ano"])
def test_relatorio_cabe_na_tela_do_celular(page: Page, periodo: str):
    """Seis meses de parcelas a vencer empurravam o relatório para além dos 390 px."""
    hoje = date.today()
    anterior = f"{hoje.year - (hoje.month == 1):04d}-{(hoje.month - 2) % 12 + 1:02d}"  # o mês com mais parcelas na demo
    page.set_viewport_size({"width": 390, "height": 800})
    page.goto(f"/contas/relatorio?periodo={periodo}&ref={anterior}")
    expect(page.locator("h1")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= 390


def test_nova_meta_de_gasto_pelo_dialogo(aceitar_confirmacoes: Page):
    page = aceitar_confirmacoes
    page.goto("/contas/orcamento")
    page.get_by_role("button", name="Nova meta").click()
    dialogo = page.locator("#dlg-nova-meta")
    dialogo.get_by_label("Nome").fill("Meta E2E")
    dialogo.get_by_label("Limite por mês (R$)").fill("321")
    dialogo.get_by_label("Educação").check()
    dialogo.get_by_role("button", name="Criar meta").click()
    expect(_aviso(page)).to_contain_text('Meta "Meta E2E" salva')
    page.locator("details.fold summary", has_text="Todas as metas").click()
    page.locator("button.row", has_text="Meta E2E").click()
    page.locator("dialog[open]").get_by_role("button", name="Excluir meta").click()
    expect(_aviso(page)).to_contain_text("Meta de gasto excluída.")


def test_metas_do_titular_e_da_casa(page: Page):
    page.goto("/metas")
    page.get_by_role("button", name="Editar metas").click()
    expect(page.get_by_label("Renda fixa (%)")).to_have_value("40")
    page.keyboard.press("Escape")
    _titular(page, "Marina")
    expect(page.locator("main")).to_contain_text("Marina tem metas próprias")
    page.get_by_role("button", name="Editar metas").click()
    expect(page.get_by_role("heading", name="Definir metas de Marina")).to_be_visible()
    page.get_by_label("Renda fixa (%)").fill("70")
    page.get_by_label("Renda variável (%)").fill("30")
    page.get_by_role("button", name="Salvar metas").click()
    expect(_aviso(page)).to_contain_text("Metas de Marina salvas.")
    page.get_by_role("button", name="Editar metas").click()
    expect(page.get_by_label("Renda fixa (%)")).to_have_value("70")

    page.get_by_role("button", name="Usar as metas da casa").click()
    expect(_aviso(page)).to_contain_text("voltou a usar as metas da casa")
    expect(page.locator("main")).to_contain_text("Marina ainda usa as metas da casa")
    page.get_by_role("button", name="Editar metas").click()
    expect(page.get_by_label("Renda fixa (%)")).to_have_value("40")
    page.keyboard.press("Escape")
    _titular(page, "Casa")
    page.get_by_role("button", name="Editar metas").click()
    expect(page.get_by_role("heading", name="Definir metas da casa")).to_be_visible()


def test_horizonte_do_investidor_pelo_chip_de_metas(page: Page):
    page.goto("/metas")
    _titular(page, "Marina")
    chip = page.get_by_role("button", name=re.compile("Horizonte: 10 a 20 anos"))
    expect(chip).to_be_visible()
    chip.click()
    expect(page.get_by_role("heading", name="Horizonte e objetivo de Marina")).to_be_visible()
    page.get_by_label("Por quanto tempo esse dinheiro fica investido?").select_option("mais-de-20")
    page.get_by_label("O que você busca na renda variável?").select_option("renda")
    page.get_by_role("button", name="Salvar", exact=True).click()
    expect(_aviso(page)).to_contain_text("Horizonte e objetivo salvos.")
    expect(page.get_by_role("button", name=re.compile("Horizonte: mais de 20 anos · renda passiva"))).to_be_visible()

    page.get_by_role("button", name=re.compile("Horizonte: mais de 20 anos")).click()
    page.get_by_role("button", name="Usar o da casa").click()
    expect(_aviso(page)).to_contain_text("voltou a usar o horizonte da casa")
    expect(page.get_by_role("button", name=re.compile("Horizonte: 10 a 20 anos"))).to_be_visible()
    _titular(page, "Casa")


def test_ativo_mostra_a_tese_e_o_acompanhamento(page: Page):
    page.goto("/ativo/WEGE3")
    expect(page.get_by_role("heading", name="Tese de longo prazo")).to_be_visible()
    expect(page.locator("main")).to_contain_text("Núcleo")
    page.locator("main").get_by_role("link", name=re.compile("Completa")).click()
    expect(page.locator("main")).to_contain_text("núcleo para 10 a 20 anos")
    page.locator("a.notice", has_text="Acompanhamento").click()
    expect(page.locator("main")).to_contain_text("tese de pé")


def test_categoria_nova_com_icone(aceitar_confirmacoes: Page):
    page = aceitar_confirmacoes
    page.goto("/configuracoes#categorias")
    page.get_by_role("button", name="Nova categoria").click()
    dialogo = page.locator("#dlg-cat-nova")
    dialogo.get_by_label("Nome").fill("Café E2E")
    dialogo.locator("label[title=coffee]").click()
    dialogo.get_by_role("button", name="Criar categoria").click()
    expect(_aviso(page)).to_contain_text("Categoria Café E2E criada.")
    icone = page.locator("#categorias .set-row-main", has_text="Café E2E").locator("use")
    expect(icone).to_have_attribute("href", "/static/icons.svg#i-coffee")
    page.get_by_role("button", name="Editar a categoria Café E2E").click()
    page.locator("dialog[open]").get_by_role("button", name="Excluir categoria").click()
    expect(_aviso(page)).to_contain_text("Categoria Café E2E excluída.")


# ---------------------------------------------------------------- preferências de interface

def test_modo_discreto_esconde_os_valores_e_fica_guardado(page: Page):
    page.goto("/")
    html = page.locator("html")
    olho = page.get_by_role("button", name="Esconder valores")
    olho.click()
    expect(html).to_have_attribute("data-discreto", "")
    expect(page.locator(".answer .money").first).to_have_css("filter", re.compile("blur"))
    page.goto("/contas")
    expect(html).to_have_attribute("data-discreto", "")
    page.get_by_role("button", name="Mostrar valores").click()
    expect(html).not_to_have_attribute("data-discreto", "")


def test_menu_recolhido_fica_guardado(page: Page):
    page.goto("/")
    page.get_by_role("button", name="Recolher o menu").click()
    expect(page.locator("html")).to_have_attribute("data-nav", "mini")
    expect(page.locator(".sidebar .nav-text").first).to_be_hidden()
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-nav", "mini")
    page.get_by_role("button", name="Abrir o menu").click()
    expect(page.locator(".sidebar .nav-text").first).to_be_visible()


def test_tema_pelas_configuracoes(page: Page):
    page.goto("/configuracoes#aparencia")
    expect(page.locator("html")).to_have_attribute("data-theme", "light")  # o padrão
    page.locator("#aparencia label", has_text="Escuro").click()
    expect(_aviso(page)).to_contain_text("Configurações salvas.")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.locator("#aparencia label", has_text="Claro").click()
    expect(page.locator("html")).to_have_attribute("data-theme", "light")


# ---------------------------------------------------------------- conectar à IA

def test_copiar_texto_para_a_ia(page: Page):
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.goto("/configuracoes#ia")
    page.get_by_role("button", name="Ver texto").click()
    botao = page.locator("button[data-copy='ia-texto']")
    botao.click()
    expect(botao).to_have_text("Copiado")
    copiado = page.evaluate("() => navigator.clipboard.readText()")
    assert "Nome do servidor: tabimoney" in copiado and "`status`" in copiado
    expect(botao).to_have_text("Copiar texto", timeout=3000)


def test_conectar_e_desconectar_o_claude_desktop(aceitar_confirmacoes: Page):
    page = aceitar_confirmacoes
    page.goto("/configuracoes#ia")
    linha = page.locator(".ia-cliente[data-cliente='claude-desktop']")
    linha.get_by_role("button", name="Conectar", exact=True).click()
    expect(_aviso(page)).to_contain_text("conectado ao Claude Desktop")
    expect(linha.locator(".badge")).to_have_text("Conectado")
    linha.get_by_role("button", name="Desconectar").click()
    expect(_aviso(page)).to_contain_text("desconectado do Claude Desktop")
    expect(linha.locator(".badge")).to_have_count(0)


def test_conectar_a_mao_mostra_o_comando_do_claude_code(page: Page):
    page.goto("/configuracoes#ia")
    linha = page.locator(".ia-cliente[data-cliente='claude-code']")
    linha.get_by_role("button", name="Conectar à mão").click()
    expect(linha.locator("textarea")).to_have_value(re.compile(r"^claude mcp add tabimoney --scope user"))


def test_configuracoes_uma_secao_por_vez_e_ajuda_no_popover(page: Page):
    page.goto("/configuracoes")
    expect(page.locator("#geral")).to_be_visible()
    expect(page.locator("#ia")).to_be_hidden()
    page.locator(".set-nav a", has_text="Conectar à IA").click()
    expect(page.locator("#ia")).to_be_visible()
    expect(page.locator("#geral")).to_be_hidden()
    ajuda = page.locator("#hint-ia")
    expect(ajuda).to_be_hidden()
    page.locator("#ia .hint").click()
    expect(ajuda).to_be_visible()
    expect(ajuda).to_contain_text("sem chave de API")
    page.keyboard.press("Escape")
    expect(ajuda).to_be_hidden()


def test_interruptor_salva_sozinho(page: Page):
    page.goto("/configuracoes#atualizacoes")
    interruptor = page.locator("#update_check")
    antes = interruptor.is_checked()
    interruptor.click()
    expect(_aviso(page)).to_contain_text("Configurações salvas.")
    expect(page.locator("#update_check")).to_be_checked(checked=not antes)
    page.locator("#update_check").click()  # volta como estava
    expect(page.locator("#update_check")).to_be_checked(checked=antes)


def test_revisar_leva_as_pendencias(page: Page, base_url):
    page.goto("/")
    expect(page.locator(".nav-review .count")).to_be_visible()
    page.locator(".nav-review").click()
    page.locator(".main .inbox").get_by_role("link", name=re.compile("na conciliação")).first.click()
    expect(page).to_have_url(base_url + "/conciliacao")
    expect(page.locator("nav.tabs a[aria-current=page]")).to_have_text("Pendências")


# ---------------------------------------------------------------- dados em todas as telas

@pytest.mark.parametrize("caminho", PAGINAS)
def test_nenhum_grafico_vazio(page: Page, caminho):
    """O servidor de teste usa os dados da demonstração: todo gráfico tem o que desenhar."""
    page.goto(caminho)
    expect(page.locator(".chart-empty")).to_have_count(0)


def test_ver_demonstracao_pelas_configuracoes(aceitar_confirmacoes: Page, base_url):
    page = aceitar_confirmacoes
    page.goto("/configuracoes")
    page.get_by_role("button", name="Ver demonstração").click()
    faixa = page.locator(".demo-banner")
    expect(faixa).to_contain_text("Demonstração · dados fictícios")
    expect(page.locator("h1")).to_have_text("Olá, Lucas!")
    for caminho in PAGINAS:
        page.goto(caminho)
        expect(faixa).to_be_visible()
        expect(page.locator(".chart-empty")).to_have_count(0)

    page.goto("/configuracoes#titulares")
    page.get_by_role("button", name="Novo titular").click()
    page.locator("form[action='/configuracoes/titulares']").get_by_label("Novo titular").fill("Visitante")
    page.get_by_role("button", name="Adicionar titular").click()
    expect(page.locator("#pop-casa .member-switch")).to_contain_text("Visitante")
    faixa.get_by_role("button", name="Recomeçar").click()
    expect(_aviso(page)).to_contain_text("Demonstração recomeçada")
    expect(page.locator("#pop-casa .member-switch")).not_to_contain_text("Visitante")

    page.locator(".member-btn").click()
    page.locator("#pop-casa").get_by_role("button", name="Sincronizar").click()
    expect(_aviso(page)).to_contain_text("Na demonstração, sincronizar fica desligado")

    faixa.get_by_role("button", name="Sair da demo").click()
    expect(page.locator(".demo-banner")).to_have_count(0)
    page.goto("/configuracoes")
    expect(page.get_by_role("button", name="Ver demonstração")).to_be_visible()


# ---------------------------------------------------------------- celular

@pytest.mark.parametrize("caminho", PAGINAS)
def test_celular_sem_rolagem_horizontal(page: Page, caminho):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(caminho)
    largura = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    assert largura <= 1, f"{caminho} passa {largura}px da largura do celular"


def test_celular_tem_a_barra_de_abas(page: Page, base_url):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/")
    expect(page.locator(".sidebar")).to_be_hidden()
    barra = page.locator("nav.tabbar")
    expect(barra).to_be_visible()
    barra.get_by_role("link", name="Gastos").click()
    expect(page).to_have_url(base_url + "/contas")
    barra.get_by_role("button", name="Mais opções").click()
    page.locator("#pop-more").get_by_role("link", name=re.compile("Configurações")).click()
    expect(page).to_have_url(base_url + "/configuracoes")


@pytest.mark.parametrize('path, chart, data_id', [
    ('/contas', 'cash-flow', 'data-cash-flow'),
    ('/rendimentos', 'income', 'data-income'),
    ('/carteira', 'monthly', 'data-monthly'),
    ('/contas/gastos/Mercado', 'category-monthly', 'data-category'),
])
def test_periodos_mensais_mostram_historico_completo(page: Page, path, chart, data_id):
    page.goto(path)
    if chart == 'monthly':
        page.locator('details.fold > summary', has_text='Mais números').click()
    graph = page.locator(f'[data-chart="{chart}"]')
    card = graph.locator('xpath=ancestor::*[contains(concat(" ", normalize-space(@class), " "), " card ")][1]')
    for key, count in [('24M', 24), ('36M', 36), ('ALL', None), ('12M', 12)]:
        card.locator(f'button[data-range="{key}"]').click()
        data = page.locator(f'#{data_id}').evaluate('e => JSON.parse(e.textContent)')
        data = data['months'] if chart == 'category-monthly' else data
        assert len(data) > 24
        assert graph.locator('.col-hit').count() == (len(data) if count is None else min(count, len(data)))


def test_tudo_inclui_primeiro_ponto_com_retorno_zero(page: Page):
    page.goto('/carteira')
    graph = page.locator('[data-chart=returns]')
    card = page.locator('.card', has=graph)
    card.locator('button[data-range=ALL]').click()
    hit = graph.locator('svg > rect').last
    hit.hover(position={'x': 0, 'y': 60})
    data = page.locator('#data-returns').evaluate('e => JSON.parse(e.textContent)')
    from datetime import date
    first = date.fromisoformat(data['series'][0]['d']).strftime('%d/%m/%y')
    expect(page.locator('[role=status]')).to_contain_text(first)
    expect(page.locator('[role=status]')).to_contain_text('0,00%')


def test_cdi_parte_do_zero_com_a_carteira_quando_o_periodo_e_maior(page: Page):
    # Regressão: no 36M com 1 ano de carteira, o CDI acumulava os 2 anos anteriores e já começava em +25%.
    import json
    import re

    def short_history(route):
        response = route.fetch()
        html = response.text()
        pattern = re.compile(r'(<script[^>]*id="data-returns"[^>]*>)(.*?)(</script>)', re.S)
        data = json.loads(pattern.search(html)[2])
        data['series'] = data['series'][-250:]
        route.fulfill(response=response, body=pattern.sub(lambda m: m[1] + json.dumps(data) + m[3], html))

    page.route('**/carteira', short_history)
    page.goto('/carteira')
    graph = page.locator('[data-chart=returns]')
    page.locator('.card', has=graph).locator('button[data-range="36M"]').click()
    graph.locator('svg > rect').last.hover(position={'x': 0, 'y': 60})
    status = page.locator('[role=status]')
    expect(status).to_contain_text('CDI')
    assert 'Carteira\n0,00%\nCDI\n0,00%' in status.inner_text()


@pytest.mark.parametrize('last, boundary', [
    ('2026-10-31', '2026-09-30'), ('2024-03-31', '2024-02-29'),
])
def test_periodo_diario_respeita_fim_de_mes_e_fuso(browser, base_url, last, boundary):
    import json
    context = browser.new_context(base_url=base_url, timezone_id='Pacific/Kiritimati')
    page = context.new_page()

    def prices(route):
        response = route.fetch()
        data = json.dumps({'prices': [{'d': '2023-01-01', 'v': 8000},
                                    {'d': boundary, 'v': 10000}, {'d': last, 'v': 11000}], 'avg': None})
        html = re.sub(r'(<script[^>]*id="data-price"[^>]*>).*?(</script>)',
                      lambda m: m[1] + data + m[2], response.text(), flags=re.S)
        route.fulfill(response=response, body=html)

    page.route('**/ativo/ITSA4', prices)
    try:
        page.goto('/ativo/ITSA4')
        graph = page.locator('[data-chart=price]')
        card = page.locator('.card', has=graph)
        for key, first in [('1M', boundary), ('24M', '2023-01-01' if last.startswith('2024') else boundary), ('36M', '2023-01-01' if last.startswith('2024') else boundary),
                           ('ALL', '2023-01-01')]:
            card.locator(f'button[data-range="{key}"]').click()
            graph.locator('svg > rect').last.hover(position={'x': 0, 'y': 60})
            label = first[8:10] + '/' + first[5:7] + '/' + first[2:4]
            expect(page.locator('.chart-tip')).to_contain_text(label)
    finally:
        context.close()


# ---------------------------------------------------------------- atualização com um clique

def _marcador(pasta, **estado) -> None:
    """Escreve o atualizacao.json como o servidor antigo e o vigia escreveriam (app/services/atualizador.py)."""
    import json
    from datetime import datetime

    estado.setdefault("atualizado_em", datetime.now().astimezone().isoformat(timespec="seconds"))
    (pasta / "atualizacao.json").write_text(json.dumps(estado), encoding="utf-8")


def test_progresso_da_atualizacao_acompanha_o_estado(page: Page, dados_do_servidor, erros_js):
    _marcador(dados_do_servidor, estado="baixando", de="0.1.0", para="9.9.9", progresso=0.5, baixado=5_000_000,
              total=10_000_000)
    try:
        page.goto("/atualizacao")
        expect(page.locator("h1")).to_have_text("Atualizando para a 9.9.9")
        expect(page.locator('[data-step="baixando"]')).to_have_class(re.compile("is-current"))
        expect(page.locator("[data-update-bytes]")).to_have_text("5,0 MB de 10,0 MB")

        # o servidor reinicia: a consulta falha e a página espera
        page.route("**/atualizacao/estado", lambda route: route.abort())
        expect(page.locator("[data-update-sub]")).to_contain_text("Reiniciando")
        expect(page.locator('[data-step="reiniciando"]')).to_have_class(re.compile("is-current"))
        page.unroute("**/atualizacao/estado")

        _marcador(dados_do_servidor, estado="falhou", de="0.1.0", para="9.9.9",
                  motivo="O arquivo baixado não confere com o SHA256SUMS.txt do Release.")
        expect(page.locator("h1")).to_have_text("Não deu para atualizar")
        expect(page.locator("[data-update-sub]")).to_contain_text("SHA256SUMS")
        expect(page.get_by_role("link", name="Voltar ao Tabimoney")).to_be_visible()
    finally:
        (dados_do_servidor / "atualizacao.json").unlink(missing_ok=True)
    # a consulta que falhou de propósito (o reinício) aparece no console; é esperado
    erros_js[:] = [e for e in erros_js if "Failed to load resource" not in e and "ERR_FAILED" not in e]


def test_atualizacao_concluida_volta_ao_app_com_o_aviso(page: Page, base_url, dados_do_servidor):
    from app import __version__

    _marcador(dados_do_servidor, estado="reiniciando", de="0.1.0", para=__version__)
    try:
        page.goto("/atualizacao")
        expect(page.locator("h1")).to_have_text(f"Atualizando para a {__version__}")
        _marcador(dados_do_servidor, estado="concluida", de="0.1.0", para=__version__)
        expect(page).to_have_url(base_url + "/")
        expect(_aviso(page)).to_contain_text(f"Tabimoney atualizado para a {__version__}")
    finally:
        (dados_do_servidor / "atualizacao.json").unlink(missing_ok=True)


# ---------------------------------------------------------------- imposto de renda

def test_aporte_da_empresa_nao_conta_no_pgbl(page: Page):
    page.goto("/imposto-de-renda")
    falta_antes = page.locator("[data-pgbl-falta]").inner_text()
    page.goto("/previdencia")
    page.get_by_role("button", name="Registrar aporte").first.click()
    dialogo = page.locator("#dlg-aporte")
    dialogo.get_by_label("Valor (R$)").fill("777")
    dialogo.get_by_label("A empresa (não deduz)").check()
    dialogo.get_by_role("button", name="Registrar").click()
    expect(_aviso(page)).to_contain_text("da empresa")
    expect(page.locator("#aportes")).to_contain_text("R$ 777,00")
    page.goto("/imposto-de-renda")
    expect(page.locator("[data-pgbl-falta]")).to_have_text(falta_antes)


def test_nova_renda_e_copiar_valor_da_declaracao(page: Page):
    page.goto("/imposto-de-renda?ano=2025")
    page.get_by_role("button", name="Cadastrar renda").click()
    dialogo = page.locator("#dlg-nova-fonte")
    dialogo.get_by_label("Quem paga").fill("Empresa E2E")
    dialogo.get_by_label("Bruto por mês (R$)").fill("9.000,00")
    dialogo.get_by_role("button", name="Incluir renda").click()
    expect(_aviso(page)).to_contain_text("Fonte de renda salva.")
    expect(page.locator("#fontes")).to_contain_text("Empresa E2E")
    page.goto("/imposto-de-renda/declaracao?ano=2025")
    botao = page.locator("#tributaveis-pj").get_by_role("button", name="Copiar Nome da fonte pagadora").first
    botao.click()
    expect(botao).to_have_text("Copiado")


def test_imposto_de_renda_cabe_no_celular(page: Page):
    page.set_viewport_size({"width": 390, "height": 800})
    for caminho in ("/imposto-de-renda", "/imposto-de-renda/acoes", "/imposto-de-renda/deducoes", "/imposto-de-renda/declaracao"):
        page.goto(caminho)
        expect(page.locator("h1")).to_have_text("Impostos")
        assert page.evaluate("document.documentElement.scrollWidth") <= 390, caminho


# ---------------------------------------------------------------- marca

def test_boi_na_ponta_da_linha_do_patrimonio(page: Page):
    page.goto("/")
    boi = page.locator("[data-chart='net-worth'] .ponta-marca")
    expect(boi).to_have_count(1)
    # inteiro dentro do gráfico, sem cortar na borda
    caixa, grafico = boi.bounding_box(), page.locator("[data-chart='net-worth'] svg").bounding_box()
    assert caixa["width"] > 10
    assert caixa["x"] + caixa["width"] <= grafico["x"] + grafico["width"] and caixa["y"] >= grafico["y"] - 1


@pytest.mark.parametrize("caminho", ["/", "/contas/fixas", "/carteira", "/ativo/EGIE3", "/imposto-de-renda", "/patrimonio"])
def test_valores_dos_cards_cabem_no_celular(page: Page, caminho):
    """Número cortado com reticências não serve: "R$ 2.669,…" aparecia assim em telas de 390 px."""
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(caminho)
    page.evaluate("document.fonts.ready")
    cortados = page.locator(".stat-value, .kpi-value").evaluate_all("els => els.filter(e => e.scrollWidth > e.clientWidth).map(e => e.textContent)")
    assert not cortados, f"{caminho}: {cortados}"


# ---------------------------------------------------------------- backup e bancos

def test_senha_do_backup_baixar_e_escolher_pasta(page: Page, dados_do_servidor, tmp_path):
    pasta = tmp_path / "nuvem"
    pasta.mkdir()
    page.goto("/configuracoes#dados")
    page.get_by_role("button", name="Criar senha").click()
    janela = page.locator("#dlg-senha-backup")
    janela.get_by_label("Senha", exact=True).fill("senha de teste 1")
    janela.get_by_label("Repita a senha").fill("senha de teste 1")
    janela.get_by_role("button", name="Salvar senha").click()
    expect(page.locator(".flash")).to_contain_text("Senha do backup salva")

    with page.expect_download() as baixado:
        page.locator("form[action='/backup'] button").click()
    assert baixado.value.suggested_filename.endswith(".tabimoney")

    page.goto("/configuracoes#dados")
    page.get_by_role("button", name="Escolher pasta").click()
    page.locator("#dlg-pasta-backup").get_by_label("Caminho da pasta").fill(str(pasta))
    page.get_by_role("button", name="Salvar pasta").click()
    expect(page.locator("#dados")).to_contain_text(str(pasta))
    page.get_by_role("button", name="Fazer agora").click()
    expect(page.locator(".flash")).to_contain_text("Backup salvo em")
    assert [p.suffix for p in pasta.iterdir()] == [".tabimoney"]


def test_banco_com_autorizacao_vencendo_leva_as_conexoes(page: Page, base_url):
    page.goto("/revisar")
    page.locator(".main .inbox").get_by_role("link", name=re.compile("autorização vence em")).click()
    expect(page).to_have_url(base_url + "/configuracoes#open-finance")
    expect(page.locator("#open-finance")).to_contain_text("Com aviso")


# ---------------------------------------------------------------- próximos dias

def test_proximos_dias_grafico_periodo_e_vencimento(page: Page):
    page.goto("/contas/proximos")
    expect(page.locator(".answer")).to_contain_text("livres até o salário")
    grafico = page.locator("[data-chart='upcoming'] svg")
    expect(grafico.locator(".point-label")).to_have_text("menor saldo")
    page.get_by_role("navigation", name="Período").get_by_role("link", name="60 dias").click()
    expect(page).to_have_url(re.compile("dias=60"))
    page.locator("#cartoes").get_by_role("button", name=re.compile("Nubank")).click()
    janela = page.locator("dialog[open]")
    janela.get_by_label("Dia do vencimento").fill("12")
    janela.get_by_role("button", name="Salvar").click()
    expect(page.locator("#cartoes")).to_contain_text("Dia 12, acertado por você")


def test_proximos_dias_cabe_no_celular(page: Page):
    page.set_viewport_size({"width": 390, "height": 844})
    for caminho in ("/contas/proximos", "/revisar"):
        page.goto(caminho)
        assert page.evaluate("document.documentElement.scrollWidth") <= 390, caminho


def test_assinatura_que_subiu_leva_as_cobrancas_e_aceita_o_preco(page: Page):
    page.goto("/revisar")
    aviso = page.locator(".main .inbox-item", has_text="Netflix.com subiu")
    aviso.get_by_role("link", name="Ver cobranças").click()
    expect(page.locator(".main")).to_contain_text("Netflix.com")
    page.goto("/revisar")
    aviso.get_by_role("button", name="Está certo").click()
    expect(page.locator(".flash")).to_contain_text("Certo, este preço passa a ser o normal")
    expect(aviso).to_have_count(0)


# ---------------------------------------------------------------- busca geral e modo de seleção

def test_busca_geral_pelo_teclado_e_pela_lupa(page: Page, base_url):
    page.goto("/")
    page.keyboard.press("Control+k")
    janela = page.locator("#dlg-busca")
    expect(janela).to_be_visible()
    campo = janela.get_by_role("searchbox")
    expect(campo).to_be_focused()
    telas = janela.locator("[data-search-screens] a:visible")
    expect(telas).to_have_count(8)
    # acha a tela por outra palavra e sem acento; a seta escolhe e o Enter abre
    campo.fill("dividendos")
    expect(telas).to_have_count(1)
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(page).to_have_url(base_url + "/rendimentos")
    # Enter sem escolher uma tela procura em tudo
    page.locator(".search-btn").click()
    expect(janela).to_be_visible()
    campo.fill("uber")
    expect(janela.locator("[data-search-term]")).to_have_text("uber")
    page.keyboard.press("Enter")
    expect(page).to_have_url(base_url + "/buscar?q=uber")
    page.locator(".search-group", has_text="Lançamentos").locator("a.row").first.click()
    expect(page.locator("#dlg-tx")).to_be_visible()


def test_busca_geral_com_uma_letra_nao_sai_da_janela(page: Page, base_url):
    page.goto("/")
    page.keyboard.press("Control+k")
    page.locator("#dlg-busca").get_by_role("searchbox").fill("u")
    page.keyboard.press("Enter")
    expect(page.locator("#dlg-busca")).to_be_visible()
    expect(page).to_have_url(base_url + "/")


def test_selecionar_lancamentos_mostra_e_esconde_as_caixas(page: Page):
    page.goto("/contas/lancamentos")
    caixas = page.locator("#tx input[data-tx-check]")
    expect(caixas.first).to_be_hidden()
    page.get_by_role("button", name="Selecionar").click()
    caixas.first.check()
    expect(page.locator("#tx-batch-bar")).to_be_visible()
    page.get_by_role("button", name="Cancelar").first.click()
    expect(page.locator("#tx-batch-bar")).to_be_hidden()
    expect(caixas.first).to_be_hidden()
    assert caixas.evaluate_all("els => els.every(e => !e.checked)")


def test_filtro_esconde_o_dia_que_ficou_vazio(page: Page):
    page.goto("/contas/gastos/Transporte")
    page.get_by_label("Buscar lançamentos").fill("uber")
    grupos = page.locator("#cat-tx .day-group:visible")
    assert 0 < grupos.count() < page.locator("#cat-tx .day-group").count()
    assert all("Uber" in t for t in grupos.all_inner_texts())


def test_patrimonio_aberto_diz_de_onde_saiu_e_quanto_mudou(page: Page):
    page.goto("/")
    pe = page.locator("[data-chart-foot]")
    expect(pe).to_contain_text("no período")
    antes = pe.inner_text()
    page.get_by_role("button", name="1M", exact=True).click()
    expect(pe).not_to_have_text(antes)
    grafico = page.locator("[data-chart='net-worth'] svg")
    expect(grafico.locator(".ponta-marca")).to_be_attached()


def test_aba_atual_nasce_a_vista_no_celular(page: Page):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/contas/orcamento")
    expect(page.locator("nav.tabs a[aria-current=page]")).to_be_in_viewport(ratio=1)


@pytest.mark.parametrize("caminho", PAGINAS)
def test_nenhuma_tela_passa_da_largura_do_celular(page: Page, caminho):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(caminho)
    assert page.evaluate("document.documentElement.scrollWidth") <= 390


def test_pendencia_no_celular_mostra_de_quem_e(page: Page):
    """O campo de anotação espremia o nome até sumir."""
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/conciliacao")
    nomes = page.locator(".pend-row:has(.note-form) .row-main")
    assert nomes.count() > 0
    assert all(w >= 150 for w in nomes.evaluate_all("els => els.map(e => e.getBoundingClientRect().width)"))
