"""Testes de regressão de desempenho na troca de telas.

Protegem contra o retorno dos gargalos corrigidos:
1. Abrir dezenas de conexões SQLCipher numa mesma requisição ou deixar conexões abertas ao final;
2. Recalcular `Book`, `cash_transactions` e views de conciliação em toda troca de página sem que dados mudem;
3. Quebrar a invalidação do cache entre requisições após uma escrita (local ou via `db.session()`);
4. Enviar `Cache-Control: no-store` em `/static/*` (forçando rebaixar CSS/JS/fontes a cada clique) ou remover
   `no-store` das páginas HTML financeiras;
5. Regressão N+1 em `spending.categories_overview()`;
6. Divergência entre `Book.net_worth_today()` e `Book.series()[-1]["nw"]`;
7. Perder o cache de `spending.normalize()`.
"""
from __future__ import annotations

import time

import pytest

from app import __version__, db
from app.services import analytics, spending

from .conftest import csrf

TELAS_PRINCIPAIS = ("/", "/contas", "/contas/lancamentos", "/investimentos", "/carteira", "/patrimonio", "/recomendacoes")
TELAS_CACHE_QUENTE = ("/", "/contas", "/contas/lancamentos", "/investimentos", "/carteira", "/renda-fixa")


@pytest.fixture
def cliente_demo(client):
    client.post("/demo/entrar", data={"csrf_token": csrf(client)})
    return client


@pytest.mark.parametrize("rota", TELAS_PRINCIPAIS)
def test_requisicao_abre_no_maximo_uma_conexao_sqlcipher(cliente_demo, monkeypatch, rota):
    """Cada troca de tela abre no máximo 1 conexão SQLCipher e fecha ao terminar (evita travar backup/restore no Windows)."""
    db.invalidate_data_cache()
    abertas: list[object] = []
    orig_connect = db.connect

    def contar_connect(path=None):
        conn = orig_connect(path)
        abertas.append(conn)
        return conn

    monkeypatch.setattr(db, "connect", contar_connect)
    resp = cliente_demo.get(rota)
    assert resp.status_code == 200
    assert len(abertas) <= 1, f"{rota} abriu {len(abertas)} conexões SQLCipher (máximo esperado: 1)"

    for conn in abertas:
        with pytest.raises(Exception):
            conn.execute("SELECT 1")


def test_navegacao_repetida_usa_cache_sem_reabrir_sqlcipher(cliente_demo, monkeypatch):
    """Com o cache quente e sem escrita no banco, trocar entre as telas principais não precisa reabrir o SQLCipher."""
    for rota in TELAS_CACHE_QUENTE:
        assert cliente_demo.get(rota).status_code == 200

    abertas: list[object] = []
    orig_connect = db.connect

    def contar_connect(path=None):
        conn = orig_connect(path)
        abertas.append(conn)
        return conn

    monkeypatch.setattr(db, "connect", contar_connect)
    for rota in TELAS_CACHE_QUENTE:
        resp = cliente_demo.get(rota)
        assert resp.status_code == 200
    assert len(abertas) == 0, f"Navegação quente reabriu SQLCipher {len(abertas)}x"


def test_cache_invalida_imediatamente_apos_escrita(cliente_demo):
    """Qualquer alteração em app_setting ou transação precisa aparecer na próxima requisição."""
    r1 = cliente_demo.get("/")
    assert r1.status_code == 200
    assert "NomeTesteCache" not in r1.text

    resp = cliente_demo.post(
        "/configuracoes",
        data={"csrf_token": csrf(cliente_demo), "section": "geral", "display_name": "NomeTesteCache"},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    r2 = cliente_demo.get("/")
    assert r2.status_code == 200
    assert "NomeTesteCache" in r2.text


def test_cache_invalida_apos_escrita_direta_em_session():
    """Escrita direta em db.session() (mesmo fora de db.transaction()) invalida o cache automaticamente."""
    db.set_setting("perf_probe", "antes")
    assert db.get_setting("perf_probe") == "antes"

    with db.session() as conn:
        conn.execute("UPDATE app_setting SET value = ? WHERE key = ?", ("depois", "perf_probe"))
        conn.commit()

    assert db.get_setting("perf_probe") == "depois"


def test_headers_cache_estaticos_vs_paginas_financeiras(cliente_demo, monkeypatch):
    """Páginas financeiras continuam com no-store; arquivos estáticos podem ser cacheados pelo navegador."""
    for rota in ("/", "/contas", "/carteira", "/configuracoes"):
        resp = cliente_demo.get(rota)
        assert resp.status_code == 200
        assert resp.headers.get("cache-control") == "no-store"

    abertas = 0
    orig_connect = db.connect

    def contar_connect(path=None):
        nonlocal abertas
        abertas += 1
        return orig_connect(path)

    monkeypatch.setattr(db, "connect", contar_connect)
    versioned = cliente_demo.get(f"/static/style.css?v={__version__}")
    assert versioned.status_code == 200
    assert "public" in versioned.headers.get("cache-control", "")
    assert "immutable" in versioned.headers.get("cache-control", "")

    unversioned = cliente_demo.get("/static/icons.svg")
    assert unversioned.status_code == 200
    assert "public" in unversioned.headers.get("cache-control", "")
    assert "no-store" not in unversioned.headers.get("cache-control", "")
    assert abertas == 0, "Arquivos estáticos não devem abrir o banco SQLCipher"


def test_inicio_nao_recalcula_cash_transactions_nem_conciliacao_varias_vezes(cliente_demo, monkeypatch):
    """GET / (mesmo com cache frio) não pode consultar cash_transaction nem conciliação em duplicidade."""
    db.invalidate_data_cache()
    consultas_tx = 0
    consultas_conciliacao = 0
    orig_rows = db.rows

    def contar_rows(query: str, parameters=()):
        nonlocal consultas_tx, consultas_conciliacao
        if "FROM cash_transaction t JOIN financial_account" in query:
            consultas_tx += 1
        if "v_position_reconciliation" in query:
            consultas_conciliacao += 1
        return orig_rows(query, parameters)

    monkeypatch.setattr(db, "rows", contar_rows)
    monkeypatch.setattr(analytics, "rows", contar_rows)
    resp = cliente_demo.get("/")
    assert resp.status_code == 200
    assert consultas_tx <= 1, f"GET / consultou cash_transaction {consultas_tx}x (máximo esperado: 1)"
    assert consultas_conciliacao <= 1, f"GET / consultou conciliação {consultas_conciliacao}x (máximo esperado: 1)"


def test_categories_overview_nao_faz_n_mais_um(cliente_demo, monkeypatch):
    """spending.categories_overview() deve rodar em poucas queries fixas, sem N+1 por categoria."""
    from app import demo

    db.invalidate_data_cache()
    consultas = 0
    orig_rows = spending.rows

    def contar_rows(query: str, parameters=()):
        nonlocal consultas
        consultas += 1
        return orig_rows(query, parameters)

    with demo.active():
        txs = analytics.cash_transactions()
        monkeypatch.setattr(spending, "rows", contar_rows)
        overview = spending.categories_overview(txs)

    assert len(overview) >= 15
    assert consultas <= 10, f"categories_overview fez {consultas} queries (regressão N+1; esperado <= 10)"


def test_book_net_worth_today_bate_com_series(cliente_demo):
    """Book.net_worth_today() deve coincidir exatamente com o último ponto coberto de Book.series()."""
    from app import demo

    with demo.active():
        book_fast = analytics.Book()
        nw_fast = book_fast.net_worth_today()
        series = book_fast.series()
        assert series
        assert nw_fast == int(series[-1]["nw"])


def test_spending_normalize_usa_cache():
    """spending.normalize é chamado milhares de vezes por página e deve manter lru_cache ativo."""
    assert hasattr(spending.normalize, "cache_info")
    spending.normalize.cache_clear()
    for _ in range(50):
        assert spending.normalize("Supermercado Pão de Açúcar") == "supermercado pao de acucar"
    info = spending.normalize.cache_info()
    assert info.misses == 1 and info.hits == 49


def test_telas_principais_respondem_dentro_do_orcamento_de_latencia(cliente_demo):
    """Sanity check com teto folgado (2,5 s) para pegar regressões severas sem flakiness no CI."""
    cliente_demo.get("/")  # warmup
    for rota in TELAS_PRINCIPAIS:
        t0 = time.perf_counter()
        resp = cliente_demo.get(rota)
        dt = time.perf_counter() - t0
        assert resp.status_code == 200
        assert dt < 2.5, f"GET {rota} levou {dt:.2f}s (teto de regressão: 2,5s)"
