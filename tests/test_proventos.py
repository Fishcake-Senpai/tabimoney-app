"""Regressão de proventos: eventos da corretora contam mesmo sem crédito 1-para-1 na conta corrente."""
import json
import re

from app import db
from app.services import analytics


def _setup_contas():
    with db.transaction() as con:
        con.executemany(
            "INSERT INTO financial_account(id, institution, account_name, account_type, provider, external_key) "
            "VALUES (?, ?, ?, ?, 'pluggy', ?)",
            [
                (1, "Nubank", "Nubank ••••4743", "BANK", "nubank-bank"),
                (2, "Nubank", "Nubank / NuInvest", "INVESTMENT", "nubank-inv"),
                (3, "Itaú", "Itaú ••••9265", "BANK", "itau-bank"),
            ],
        )
        con.executemany(
            "INSERT INTO instrument(id, ticker, name, asset_class) VALUES (?, ?, ?, 'Ação')",
            [
                (1, "CXSE3", "Caixa Seguridade"),
                (2, "TAEE11", "Taesa"),
                (3, "BBDC3", "Bradesco"),
            ],
        )


def _payload(response, name):
    return json.loads(re.search(r'<script[^>]*id="' + name + r'"[^>]*>(.*?)</script>', response.text, re.S)[1])


def test_provento_em_saldo_de_investimentos_aparece_sem_credito_na_conta(client):
    """Nubank passou a acumular proventos no Saldo de Investimentos e o saque entra em lote como transferência."""
    _setup_contas()
    with db.transaction() as con:
        con.executemany(
            "INSERT INTO investment_event(account_id, instrument_id, source, external_id, event_date, event_type, "
            "quantity_micros, amount_cents) VALUES (2, ?, 'pluggy', ?, ?, 'INTEREST', 0, ?)",
            [
                (1, "ev-cxse", "2026-11-17", 24955),
                (2, "ev-taee-1", "2026-11-26", 9016),
                (2, "ev-taee-2", "2026-11-26", 7319),
            ],
        )
        # Saque consolidado do Saldo de Investimentos: transferência própria, não crédito 1-para-1 de provento.
        con.execute(
            "INSERT INTO cash_transaction(account_id, source, external_id, transaction_date, description, "
            "amount_cents, category) VALUES (1, 'pluggy', 'saque-lote', '2026-11-27', "
            "'Dinheiro resgatado de Saldo de Investimentos', 41290, 'Transferência própria')"
        )

    credits = analytics.dividend_credits(analytics.cash_transactions())
    assert len(credits) == 3
    assert sum(c["amount"] for c in credits) == 41290
    assert {(c["d"], c["ticker"], c["amount"]) for c in credits} == {
        ("2026-11-17", "CXSE3", 24955),
        ("2026-11-26", "TAEE11", 9016),
        ("2026-11-26", "TAEE11", 7319),
    }

    resp = client.get("/rendimentos")
    assert resp.status_code == 200
    assert "CXSE3" in resp.text and "TAEE11" in resp.text
    chart = _payload(resp, "data-income")
    nov = next(p for p in chart if p["m"] == "2026-11")
    assert nov["prov"] == 41290


def test_provento_com_evento_e_credito_na_conta_nao_duplica():
    """Quando o banco credita o provento 1-para-1 na conta (modelo antigo/demo), não pode contar em dobro."""
    _setup_contas()
    with db.transaction() as con:
        con.executemany(
            "INSERT INTO investment_event(account_id, instrument_id, source, external_id, event_date, event_type, "
            "quantity_micros, amount_cents) VALUES (2, 3, 'pluggy', ?, ?, 'INTEREST', 0, ?)",
            [
                ("ev-bbdc-1", "2026-11-03", 900),
                ("ev-bbdc-2", "2026-11-04", 900),
            ],
        )
        # Apenas um dos dois foi creditado na conta corrente.
        con.execute(
            "INSERT INTO cash_transaction(account_id, source, external_id, transaction_date, description, "
            "amount_cents, category) VALUES (1, 'pluggy', 'tx-bbdc-1', '2026-11-03', "
            "'Valor recebido de Investimentos', 900, 'Proventos')"
        )

    credits = analytics.dividend_credits(analytics.cash_transactions())
    assert len(credits) == 2
    assert sum(c["amount"] for c in credits) == 1800
    assert all(c["ticker"] == "BBDC3" for c in credits)


def test_credito_de_provento_sem_evento_e_preservado():
    """Créditos de proventos sem evento correspondente na corretora (ex.: aplicação automática) continuam na lista."""
    _setup_contas()
    with db.transaction() as con:
        con.execute(
            "INSERT INTO cash_transaction(account_id, source, external_id, transaction_date, description, "
            "amount_cents, category) VALUES (3, 'pluggy', 'itau-rend', '2026-12-19', "
            "'Rendimentos REND PAGO APLIC AUT MAIS', 11, 'Proventos')"
        )

    credits = analytics.dividend_credits(analytics.cash_transactions())
    assert len(credits) == 1
    assert credits[0]["amount"] == 11
    assert credits[0]["ticker"] is None
    assert credits[0]["description"] == "Rendimentos REND PAGO APLIC AUT MAIS"


def test_prioridade_de_fonte_evita_duplicar_b3_e_pluggy():
    """O mesmo provento vindo da B3 e da Pluggy conta uma única vez (prioridade da fonte do Book)."""
    _setup_contas()
    with db.transaction() as con:
        con.executemany(
            "INSERT INTO investment_event(account_id, instrument_id, source, external_id, event_date, event_type, "
            "quantity_micros, amount_cents) VALUES (2, 3, ?, ?, '2026-10-01', ?, 0, 1500)",
            [
                ("b3", "b3-bbdc", "DIVIDEND"),
                ("pluggy", "pluggy-bbdc", "INTEREST"),
            ],
        )

    credits = analytics.dividend_credits(analytics.cash_transactions())
    assert len(credits) == 1
    assert credits[0]["ticker"] == "BBDC3"
    assert credits[0]["kind"] == "Dividendo"
    assert credits[0]["amount"] == 1500


def test_proventos_respeita_filtro_de_titular():
    """Eventos de provento filtram corretamente pelo titular selecionado."""
    with db.transaction() as con:
        con.execute("INSERT INTO household_member(id, name) VALUES (2, 'Marina')")
        con.executemany(
            "INSERT INTO financial_account(id, institution, account_name, account_type, provider, external_key, member_id) "
            "VALUES (?, 'Nubank', ?, 'INVESTMENT', 'pluggy', ?, ?)",
            [
                (1, "Nubank / NuInvest", "inv-1", None),
                (2, "Nubank / NuInvest · Marina", "inv-2", 2),
            ],
        )
        con.execute("INSERT INTO instrument(id, ticker, name, asset_class) VALUES (1, 'CXSE3', 'Caixa Seguridade', 'Ação')")
        con.executemany(
            "INSERT INTO investment_event(account_id, instrument_id, source, external_id, event_date, event_type, "
            "quantity_micros, amount_cents) VALUES (?, 1, 'pluggy', ?, '2026-11-17', 'INTEREST', 0, ?)",
            [
                (1, "ev-1", 10000),
                (2, "ev-2", 25000),
            ],
        )

    c1 = analytics.dividend_credits(analytics.cash_transactions(member=1), member=1)
    c2 = analytics.dividend_credits(analytics.cash_transactions(member=2), member=2)
    assert [c["amount"] for c in c1] == [10000]
    assert [c["amount"] for c in c2] == [25000]
