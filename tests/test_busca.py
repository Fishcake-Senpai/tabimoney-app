"""Busca geral: o que ela acha, como ordena e o que não pode vazar."""
from __future__ import annotations

import pytest

from app.main import app
from app.services import busca
from tests.conftest import csrf


@pytest.fixture()
def na_demo(client):
    client.post("/demo/entrar", data={"csrf_token": csrf(client)})
    return client


def _grupos(resultado):
    return {g["title"]: g["items"] for g in resultado["grupos"]}


def test_toda_tela_da_busca_existe():
    rotas = {getattr(r, "path", "") for r in app.routes}
    assert {href.partition("#")[0] for _, href, _, _ in busca.TELAS} <= rotas


@pytest.mark.parametrize(("termo", "tela"), [("acoes", "Ações e FIIs"), ("DARF", "Imposto da bolsa"), ("previd", "Previdência"),
                                             ("fipe", "Bens"), ("backup", "Dados e backup")])
def test_acha_a_tela_sem_acento_e_por_outra_palavra(client, termo, tela):
    assert tela in [i["title"] for i in _grupos(busca.buscar(termo))["Ir para"]]


@pytest.mark.parametrize("termo", ["", " ", "a", "  b  "])
def test_termo_curto_nao_procura(client, termo):
    assert busca.buscar(termo)["total"] == 0


def test_lancamentos_trazem_link_para_o_resto(client, dados_exemplo):
    resultado = busca.buscar("ifood")
    grupo = next(g for g in resultado["grupos"] if g["title"] == "Lançamentos")
    assert len(grupo["items"]) == busca.POR_GRUPO and grupo["more"]["href"] == "/contas/lancamentos?busca=ifood"
    assert all("#tx-" in i["href"] for i in grupo["items"])


def test_resultados_de_cada_tipo_na_demo(na_demo):
    for termo, grupo, texto in [("itsa", "Ativos", "ITSA4"), ("aliment", "Categorias", "Alimentação"), ("aluguel", "Contas fixas", "Aluguel"),
                                ("caixinha", "Renda fixa", "Caixinha"), ("corolla", "Bens", "Toyota Corolla"), ("itsa4", "Análises da IA", "ITSA4 3T26")]:
        pagina = na_demo.get("/buscar", params={"q": termo}).text
        assert f'<h2 class="card-title">{grupo}</h2>' in pagina and texto in pagina.split(f'card-title">{grupo}<', 1)[1], termo


def test_busca_respeita_o_titular(na_demo):
    def contas():
        pagina = na_demo.get("/buscar", params={"q": "salario"}).text
        return pagina.split("<main", 1)[1]

    assert "SALARIO EMPRESA BETA" in contas()          # o salário é da Marina
    na_demo.post("/titular", data={"csrf_token": csrf(na_demo), "member": "Lucas"})
    assert "SALARIO EMPRESA BETA" not in contas()


def test_o_que_a_pessoa_digita_sai_escapado(client):
    pagina = client.get("/buscar", params={"q": "<script>alert(1)</script>"}).text
    assert "<script>alert(1)" not in pagina and "Nada com" in pagina


def test_busca_vazia_oferece_as_telas(client):
    pagina = client.get("/buscar").text
    assert "Ir para" in pagina and 'href="/contas/proximos"' in pagina
