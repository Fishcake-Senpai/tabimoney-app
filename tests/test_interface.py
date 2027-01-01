"""A interface do revamp 0.14: formatação, ícones de categoria, menus, aparência e as abas novas.

Estilos e componentes: app/static/style.css e app/templates/_ui.html.
"""
from __future__ import annotations

import re

from datetime import date, datetime, timedelta, timezone

import pytest

from app import db
from app.services import categories, formatting, spending

from .conftest import avisos, csrf


# ---------------------------------------------------------------- formatação

def test_valor_heroi_separa_os_centavos():
    html = str(formatting.brl_hero(22601851))
    assert html == 'R$ 226.018<span class="cents">,51</span>'
    assert str(formatting.brl_hero(-500)).startswith("−R$ 5")
    assert str(formatting.brl_hero(None)) == "—"


@pytest.mark.parametrize("n, esperado", [(0, "0 metas"), (1, "1 meta"), (5, "5 metas"), (None, "0 metas")])
def test_plural(n, esperado):
    assert formatting.plural(n, "meta", "metas") == esperado


def test_plural_sem_forma_plural_acrescenta_s():
    assert formatting.plural(2, "conta") == "2 contas"


def test_dia_relativo():
    hoje = date(2026, 9, 30)
    assert formatting.day_label("2026-09-30", hoje) == "Hoje"
    assert formatting.day_label("2026-09-29", hoje) == "Ontem"
    assert formatting.day_label("2026-09-26", hoje) == "sáb, 26/09"
    assert formatting.day_label("2025-12-31", hoje) == "31/12/2025"


def test_tempo_desde_a_ultima_sincronizacao():
    agora = datetime(2026, 9, 30, 12, 0, tzinfo=timezone.utc)
    assert formatting.ago("2026-09-30 11:59:30", agora) == "agora"
    assert formatting.ago("2026-09-30 11:55:00", agora) == "há 5 min"
    assert formatting.ago("2026-09-30 09:00:00", agora) == "há 3 h"
    assert formatting.ago("2026-09-28 12:00:00", agora) == "há 2 dias"
    assert formatting.ago(None) == ""


def test_titulo_do_lancamento_e_mes_por_extenso():
    assert formatting.tx_title("Pix enviado|Marina") == "Pix enviado · Marina"
    assert formatting.month_long("2026-09", date(2026, 9, 30)) == "setembro"
    assert formatting.month_long("2025-12", date(2026, 9, 30)) == "dezembro de 2025"
    assert formatting.long_date("2026-09-30") == "quarta, 30 de setembro"


# ---------------------------------------------------------------- ícones de categoria

def test_icone_da_categoria():
    assert categories.category_icon("Mercado") == "shopping-cart"
    assert categories.category_icon("Pet shop do Totó") == "paw-print"  # pela palavra do nome
    assert categories.category_icon("Coisa nova") == "circle-dashed"
    assert categories.category_icon("Coisa nova", "gift") == "gift"
    assert categories.category_icon("Coisa nova", "nao-existe") == "circle-dashed"


def test_todo_icone_usado_existe_no_sprite():
    from pathlib import Path

    sprite = (Path(__file__).resolve().parents[1] / "app" / "static" / "icons.svg").read_text(encoding="utf-8")
    usados = set(categories.CATEGORY_ICONS.values()) | set(categories.CATEGORY_ICON_CHOICES)
    usados |= {icon for _, icon in categories.CATEGORY_ICON_HINTS}
    faltando = [nome for nome in usados if f'id="i-{nome}"' not in sprite]
    assert not faltando, f"rode packaging/icones.py com estes nomes: {faltando}"


def test_criar_categoria_com_icone_e_trocar(client):
    token = csrf(client)
    client.post("/contas/categorias", data={"csrf_token": token, "name": "Delivery", "icon": "gift"})
    assert spending.custom_icons() == {"Delivery": "gift"}
    r = client.post("/contas/categorias/icone", data={"csrf_token": token, "name": "Delivery", "icon": "coffee"})
    assert ("success", "Ícone de Delivery trocado.") in avisos(r.text)
    assert spending.custom_icons() == {"Delivery": "coffee"}
    r = client.post("/contas/categorias/icone", data={"csrf_token": token, "name": "Mercado", "icon": "coffee"})
    assert avisos(r.text)[0][0] == "error"  # as padrão têm ícone fixo


def test_icone_escolhido_aparece_nas_configuracoes(client):
    spending.create_category("Delivery", icon="coffee")
    assert "#i-coffee" in client.get("/configuracoes").text


# ---------------------------------------------------------------- menu Casa, Adicionar e Revisar

def _trecho(pagina: str, inicio: str, fim: str) -> str:
    return pagina.split(inicio, 1)[1].split(fim, 1)[0]


def test_menu_casa_reune_titular_sincronizar_configuracoes_e_atualizacoes(client):
    from app.services import household

    household.add_member("Ana")
    pagina = client.get("/contas").text
    assert 'popovertarget="pop-casa"' in pagina
    for menu in (_trecho(pagina, 'id="pop-casa"', 'id="pop-add"'), _trecho(pagina, 'id="pop-more"', "</body>")):  # computador e celular
        assert 'class="member-switch"' in menu and "Ana" in menu
        assert 'action="/sincronizar"' in menu and 'href="/configuracoes"' in menu and "Atualizações" in menu
    assert 'class="topbar"' not in pagina


def test_toda_tela_tem_o_olho_e_o_botao_adicionar(client):
    client.post("/demo/entrar", data={"csrf_token": csrf(client)})
    for rota in ("/", "/contas", "/contas/lancamentos", "/contas/fixas", "/contas/orcamento", "/contas/gastos/Mercado", "/investimentos",
                 "/carteira", "/renda-fixa", "/previdencia", "/rendimentos", "/metas", "/ativo/EGIE3", "/patrimonio", "/imposto-de-renda",
                 "/revisar", "/conciliacao", "/recomendacoes", "/analises", "/importar", "/configuracoes", "/buscar"):
        cabecalho = _trecho(client.get(rota).text, 'class="page-head', "Adicionar</span>")
        assert "data-discreet-toggle" in cabecalho and 'popovertarget="pop-add"' in cabecalho and 'data-dialog="dlg-busca"' in cabecalho, rota


def test_adicionar_abre_formularios_que_existem(client):
    client.post("/demo/entrar", data={"csrf_token": csrf(client)})
    menu = _trecho(client.get("/").text, 'id="pop-add"', "</div>\n  </div>")
    destinos = re.findall(r'<a [^>]*href="([^"]+)"', menu)
    assert len(destinos) == 5 and "/importar" in destinos
    for destino in destinos:
        rota, _, dialogo = destino.partition("#")
        assert not dialogo or f'id="{dialogo}"' in client.get(rota).text, destino


def test_todo_botao_de_formulario_aponta_para_um_que_existe(client):
    """Pega o botão que não faz nada: "Novo lançamento" e "Nova conta fixa" apontavam para um id sem o prefixo dlg-."""
    from fastapi.routing import APIRoute

    from app.main import app

    client.post("/demo/entrar", data={"csrf_token": csrf(client)})
    rotas = [r.path for r in app.routes if isinstance(r, APIRoute) and "GET" in r.methods and "{" not in r.path
             and not r.path.startswith("/csv/") and r.path != "/favicon.ico"]
    for rota in [*rotas, "/ativo/EGIE3", "/contas/gastos/Mercado"]:
        pagina = client.get(rota).text
        for alvo in set(re.findall(r'data-dialog="([^"]+)"', pagina)):
            assert f'id="{alvo}"' in pagina, f"{rota}: {alvo}"


def test_revisar_lista_o_mesmo_que_o_inicio_e_leva_a_cada_item(client):
    client.post("/demo/entrar", data={"csrf_token": csrf(client)})
    itens, titulos = r'class="inbox-item[^"]*" href="([^"]+)"', r'class="inbox-item[^>]*>.*?<b>(.*?)</b>'
    pagina, inicio = client.get("/revisar").text, client.get("/").text
    revisar = re.findall(itens, pagina)
    # Revisar agrupa por assunto e troca o resumo da IA por uma linha por sugestão, com o botão que aplica
    em_revisar, no_inicio = set(re.findall(titulos, pagina)), re.findall(titulos, inicio)
    assert no_inicio and {t for t in no_inicio if "sugestões da IA" not in t} <= em_revisar
    assert [g for g in ("Com prazo", "Para conferir", "Sugestões da IA</h2>") if g not in pagina] == []
    assert pagina.count('action="/orcamento/aplicar"') == 2
    assert 'action="/contas/proximos/ciente"' in pagina and "Ver cobranças" in pagina
    assert "/conciliacao" in revisar


def test_revisar_vazio_diz_que_esta_em_dia(client):
    pagina = client.get("/revisar").text
    assert "Nada pede sua atenção." in pagina and "inbox-item" not in _trecho(pagina, "<main", "</main>")


@pytest.mark.parametrize(("rota", "aba", "segundo"), [
    ("/contas/orcamento", "Planejamento", "Orçamento"), ("/contas/fixas", "Planejamento", "Contas fixas"),
    ("/carteira", "Ativos", "Ações e FIIs"), ("/renda-fixa", "Ativos", "Renda fixa"), ("/previdencia", "Ativos", "Previdência"),
    ("/conciliacao", "Pendências", None), ("/recomendacoes", "Sugestões da IA", None), ("/analises", "Análises", None),
])
def test_abas_marcam_onde_a_pessoa_esta(client, rota, aba, segundo):
    pagina = client.get(rota).text
    atual = r'aria-current="page">([^<]+)</a>'
    assert re.findall(atual, _trecho(pagina, 'class="tabs"', "</nav>")) == [aba]
    if segundo:
        assert re.findall(atual, _trecho(pagina, "subtabs", "</nav>")) == [segundo]


def test_sino_conta_as_sugestoes_da_ia_e_leva_para_elas(client):
    from app import demo

    client.post("/demo/entrar", data={"csrf_token": csrf(client)})
    pagina = client.get("/").text
    assert "sugestões da IA para o orçamento" in pagina
    assert "avisos nos seus ativos" in pagina
    assert "divergência na conciliação" in pagina
    assert demo.path().exists()


def test_sincronizar_na_demo_fica_desligado(client):
    client.post("/demo/entrar", data={"csrf_token": csrf(client)})
    r = client.post("/sincronizar", data={"csrf_token": csrf(client), "back": "/contas"})
    assert r.url.path == "/contas"
    assert any(tipo == "warning" and "sincronizar fica desligado" in msg for tipo, msg in avisos(r.text))


def test_sincronizar_sem_banco_conectado_so_atualiza_o_mercado(client):
    r = client.post("/sincronizar", data={"csrf_token": csrf(client)})
    fontes = [row["source"] for row in db.rows("SELECT source FROM sync_run")]
    assert fontes and all("Pluggy" not in f for f in fontes)
    assert avisos(r.text)  # sem rede nos testes: o mercado avisa o que houve, sem quebrar a página


def test_sincronizar_recusa_voltar_para_fora_do_app(client):
    r = client.post("/sincronizar", data={"csrf_token": csrf(client), "back": "//exemplo.com"}, follow_redirects=False)
    assert r.headers["location"] == "/"


# ---------------------------------------------------------------- aparência

def test_tema_e_modo_discreto_salvos_nas_configuracoes(client):
    token = csrf(client)
    assert 'data-tema-padrao="claro"' in client.get("/").text
    client.post("/configuracoes", data={"csrf_token": token, "secao": "tema", "ui_theme": "escuro"})
    client.post("/configuracoes", data={"csrf_token": token, "secao": "discreto", "ui_discreet": "on"})
    pagina = client.get("/").text
    assert 'data-tema-padrao="escuro"' in pagina and 'data-discreto-padrao="1"' in pagina
    client.post("/configuracoes", data={"csrf_token": token, "secao": "tema", "ui_theme": "roxo"})
    assert db.get_setting("ui_theme") == "escuro"  # valor desconhecido é ignorado
    client.post("/configuracoes", data={"csrf_token": token, "secao": "discreto"})
    assert db.get_setting("ui_discreet") == "0"


def test_salvar_a_aparencia_nao_mexe_no_resto(client):
    db.set_setting("daily_quotes_enabled", "1")
    client.post("/configuracoes", data={"csrf_token": csrf(client), "secao": "tema", "ui_theme": "sistema"})
    assert db.get_setting("daily_quotes_enabled") == "1"


# ---------------------------------------------------------------- telas

def test_boas_vindas_na_base_vazia(client):
    pagina = client.get("/").text
    assert "Bem-vindo ao Tabimoney" in pagina and "Importe um extrato" in pagina and "Conecte a IA" in pagina


def test_inicio_com_dados_mostra_o_patrimonio_e_os_ultimos_lancamentos(client, dados_exemplo):
    pagina = client.get("/").text
    assert 'data-chart="net-worth"' in pagina and "Últimos lançamentos" in pagina
    assert "Pagamento de fatura" not in pagina.split("Últimos lançamentos", 1)[1].split("Pede sua atenção", 1)[0]


def test_gastos_troca_de_mes(client, dados_exemplo):
    anterior = (date.today().replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    frase = _trecho(client.get(f"/contas?mes={anterior}").text, 'class="answer"', "</h2>")
    assert "Você gastou" in frase and f"em {formatting.month_long(anterior)}." in frase
    # mês inválido cai no corrente
    frase = _trecho(client.get("/contas?mes=1999-01").text, 'class="answer"', "</h2>")
    assert f"em {formatting.month_long(date.today().isoformat())}." in frase


def test_lancamentos_abrem_no_painel_com_a_regra_ali(client, dados_exemplo):
    pagina = client.get("/contas/lancamentos").text
    assert 'id="dlg-tx"' in pagina and "Usar sempre para" in pagina
    assert pagina.count("data-tx=") >= 20


def test_trocar_categoria_pelo_painel_volta_para_os_lancamentos(client, dados_exemplo):
    tx = db.rows("SELECT id FROM cash_transaction WHERE description = 'iFood' LIMIT 1")[0][0]
    r = client.post("/contas/categoria", data={"csrf_token": csrf(client), "transaction_id": tx, "category": "Lazer",
                                               "back": "/contas/lancamentos"})
    assert r.url.path == "/contas/lancamentos"
    assert ("success", "Categoria alterada para Lazer.") in avisos(r.text)


def test_orcamento_cria_meta_pelo_dialogo_e_volta_para_a_aba(client, dados_exemplo):
    r = client.post("/orcamento", data={"csrf_token": csrf(client), "name": "Comida", "limit": "900",
                                        "categories": ["Alimentação"]})
    assert r.url.path == "/contas/orcamento"
    assert 'id="dlg-nova-meta"' in r.text and "Comida" in r.text


def test_categorias_e_regras_moraram_para_as_configuracoes(client):
    token = csrf(client)
    r = client.post("/contas/regras", data={"csrf_token": token, "pattern": "PADARIA", "category": "Alimentação"})
    assert r.url.path == "/configuracoes" and "“PADARIA” → Alimentação" in r.text
    r = client.post("/contas/categorias", data={"csrf_token": token, "name": "Academia"})
    assert r.url.path == "/configuracoes" and "Academia" in r.text


def test_backup_mora_nas_configuracoes(client):
    pagina = client.get("/configuracoes").text
    assert 'action="/backup"' in pagina and 'action="/restaurar"' in pagina
    assert 'action="/backup"' not in client.get("/importar").text


def test_investimentos_resumo_e_abas(client):
    from app import demo

    client.post("/demo/entrar", data={"csrf_token": csrf(client)})
    pagina = client.get("/investimentos").text
    for aba in ("/carteira", "/renda-fixa", "/previdencia", "/rendimentos", "/metas"):
        assert f'href="{aba}"' in pagina
    assert "Próximo aporte" in pagina and "Alocação" in pagina
    assert demo.path().exists()


def test_carteira_visao_de_fundamentos(client):
    client.post("/demo/entrar", data={"csrf_token": csrf(client)})
    assert 'id="positions"' in client.get("/carteira").text
    pagina = client.get("/carteira?vista=fundamentos").text
    assert 'id="positions"' not in pagina and 'id="avisos"' in pagina


@pytest.mark.parametrize("aba", ["visao", "fundamentos", "resultados", "analises", "eventos", "qualquer"])
def test_abas_do_ativo(client, aba):
    client.post("/demo/entrar", data={"csrf_token": csrf(client)})
    resposta = client.get(f"/ativo/EGIE3?aba={aba}")
    assert resposta.status_code == 200 and 'aria-current="page"' in resposta.text


def test_pendencias_reune_conciliacao_e_avisos(client):
    client.post("/demo/entrar", data={"csrf_token": csrf(client)})
    pagina = client.get("/conciliacao").text
    assert "<h1>Revisar</h1>" in pagina and 'id="avisos"' in pagina and "Transferências sem par" in pagina


def test_menu_tem_seis_destinos_e_o_celular_quatro(client, dados_exemplo):
    pagina = client.get("/").text
    principal = pagina.split('aria-label="Principal"', 1)[1].split("</nav>", 1)[0]
    rotulos = ["Início", "Gastos", "Investimentos", "Bens", "Impostos", "Revisar"]
    assert re.findall(r'class="nav-text">([^<]+)', principal) == rotulos
    celular = pagina.split('aria-label="Principal no celular"', 1)[1].split("</nav>", 1)[0]
    assert celular.count("<a ") == 4 and "Impostos" not in celular and "Bens" not in celular
    mais = pagina.split('id="pop-more"', 1)[1]
    assert 'href="/imposto-de-renda"' in mais and 'href="/patrimonio"' in mais  # no celular, ficam em "Mais"


def test_nenhuma_pagina_usa_style_inline(client, dados_exemplo):
    """A CSP (style-src 'self') bloqueia style="": larguras e cores saem de classe ou do app.js."""
    from fastapi.routing import APIRoute

    from app.main import app

    for rota in [r.path for r in app.routes if isinstance(r, APIRoute) and "GET" in r.methods and "{" not in r.path
                 and not r.path.startswith("/csv/") and r.path != "/favicon.ico"]:
        assert ' style="' not in client.get(rota).text, rota


def test_todo_link_interno_de_toda_pagina_abre(client):
    """Clicar em qualquer link (menu, abas, cards, linhas) nunca leva a 404 nem a erro.

    Pega, por exemplo, o href montado como texto num macro, que o Jinja escapava ("/%22/previdencia%22").
    """
    import re
    from html import unescape

    from fastapi.routing import APIRoute

    from app.main import app

    client.post("/demo/entrar", data={"csrf_token": csrf(client)})
    paginas = [r.path for r in app.routes if isinstance(r, APIRoute) and "GET" in r.methods and "{" not in r.path
               and not r.path.startswith("/csv/") and r.path not in {"/favicon.ico", "/importacoes"}]
    paginas += ["/ativo/EGIE3", "/contas/gastos/Mercado", "/carteira?vista=fundamentos"]
    links: dict[str, str] = {}
    for pagina in paginas:
        html = client.get(pagina).text
        assert "href=&#34;" not in html and "href=&quot;" not in html, f"{pagina}: href com aspas escapadas"
        for href in re.findall(r'<a [^>]*href="([^"]*)"', html):
            href = unescape(href).split("#")[0]
            if href.startswith("/") and not href.startswith("//") and not href.startswith("/static/"):
                links.setdefault(href, pagina)
    assert len(links) > 40
    quebrados = []
    for href, origem in sorted(links.items()):
        resposta = client.get(href, follow_redirects=True)
        if resposta.status_code != 200:
            quebrados.append(f"{href} (em {origem}): {resposta.status_code}")
    assert not quebrados, "\n".join(quebrados)
