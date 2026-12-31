"""Reembolso ligado à compra: pagou R$ 200 e recebeu R$ 150 de volta, o gasto conta como R$ 50.

A ligação não muda os lançamentos: o saldo e o extrato continuam com os valores do banco. O que muda é o
`net_cents` de cada lado, usado em gastos, receitas, orçamento e relatório. A compra perde o que voltou, no mês e na
categoria dela; o reembolso deixa de ser receita. O que passar do valor da compra continua contando onde contava.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.db import rows, transaction
from app.services import spending
from app.services.categories import INTERNAL_CATEGORIES
from app.services.formatting import brl, tx_title

# Entradas que quase nunca são reembolso: só aparecem entre as sugestões quando a pessoa busca por elas.
_EARNINGS = {"Salário", "Proventos", "Rendimentos"}
SUGGESTION_LIMIT = 30


def annotate(transactions: list[dict[str, Any]], twins: dict[int, int] | None = None) -> None:
    """Preenche `net_cents` em todos e, nos ligados, `refunds` (na compra) ou `refund_of` (no reembolso).

    `twins` diz qual lançamento ficou no lugar do que foi descartado por vir de duas origens (arquivo e Open
    Finance): a ligação feita no descartado passa a valer para o que ficou.
    """
    by_id = {int(t["id"]): t for t in transactions}
    for t in transactions:
        t["net_cents"] = int(t["amount_cents"])
    links = rows(
        "SELECT l.id, l.refund_id, l.purchase_id, r.amount_cents AS refund_cents, r.transaction_date AS refund_date, "
        "r.description AS refund_description, p.amount_cents AS purchase_cents, p.transaction_date AS purchase_date, "
        "p.description AS purchase_description FROM transaction_refund l "
        "JOIN cash_transaction r ON r.id = l.refund_id JOIN cash_transaction p ON p.id = l.purchase_id "
        "WHERE r.deleted_at IS NULL AND p.deleted_at IS NULL AND COALESCE(r.is_ignored, 0) = 0 "
        "AND r.amount_cents > 0 AND p.amount_cents < 0 "
        "ORDER BY r.transaction_date, r.id, p.transaction_date, p.id"
    )
    twins = twins or {}
    left: dict[int, int] = {}  # quanto ainda sobra de cada lado, em valor absoluto
    seen: dict[tuple[int, int], list[int]] = {}
    for link in links:
        refund, purchase = (twins.get(int(link[k]), int(link[k])) for k in ("refund_id", "purchase_id"))
        if (refund, purchase) in seen:
            seen[refund, purchase].append(int(link["id"]))
            continue
        link_ids = seen[refund, purchase] = [int(link["id"])]
        used = min(left.setdefault(refund, int(link["refund_cents"])), left.setdefault(purchase, -int(link["purchase_cents"])))
        left[refund] -= used
        left[purchase] -= used
        if refund in by_id:
            t = by_id[refund]
            t["net_cents"] -= used
            t.setdefault("refund_of", []).append({
                "id": purchase, "link_ids": link_ids, "used_cents": used, "amount_cents": int(link["purchase_cents"]),
                "date": link["purchase_date"], "title": tx_title(link["purchase_description"])})
        if purchase in by_id:
            t = by_id[purchase]
            t["net_cents"] += used
            t.setdefault("refunds", []).append({
                "id": refund, "link_ids": link_ids, "used_cents": used, "amount_cents": int(link["refund_cents"]),
                "date": link["refund_date"], "title": tx_title(link["refund_description"])})


def refunded_cents(t: dict[str, Any]) -> int:
    """Quanto da compra já voltou."""
    return sum(r["used_cents"] for r in t.get("refunds") or [])


def can_link(t: dict[str, Any]) -> bool:
    """Dinheiro que só mudou de lugar não é compra nem reembolso; o ignorado está fora de tudo."""
    return not (t.get("is_ignored") or t.get("transfer_with") or (t.get("category") or "") in INTERNAL_CATEGORIES)


def summary(t: dict[str, Any]) -> str:
    """Uma frase com o efeito das ligações do lançamento (vazia sem ligação)."""
    if t.get("refunds"):
        back = refunded_cents(t)
        return f"Voltaram {brl(back)}. O gasto conta como {brl(-t['net_cents'])}."
    if t.get("refund_of"):
        names = ", ".join(p["title"] for p in t["refund_of"])
        rest = f" Sobram {brl(t['net_cents'])}, que seguem fora da ligação." if t["net_cents"] else ""
        return f"Abate {brl(t['amount_cents'] - t['net_cents'])} de {names}.{rest}"
    return ""


def _transactions() -> list[dict[str, Any]]:
    from app.services import analytics  # o analytics usa este módulo ao carregar os lançamentos

    # a casa toda: o cartão pode ser de um titular e o Pix de volta cair na conta do outro
    return analytics.cash_transactions(include_ignored=True)


def get(transaction_id: int) -> dict[str, Any]:
    found = next((t for t in _transactions() if int(t["id"]) == int(transaction_id)), None)
    if found is None:
        raise ValueError("Lançamento não encontrado.")
    return found


def candidates(t: dict[str, Any], search: str = "") -> list[dict[str, Any]]:
    """O que pode ser o outro lado da ligação: compras para uma entrada, entradas para uma compra.

    Sem busca, olha perto da data (o dinheiro costuma voltar depois) e põe antes o mesmo estabelecimento, depois o
    que cabe no valor e o mais próximo. Com busca, o histórico inteiro."""
    from app.services.transactions import filter_transactions

    is_refund = t["amount_cents"] > 0
    linked = {x["id"] for x in (t.get("refund_of") if is_refund else t.get("refunds")) or []}
    pool = [
        c for c in _transactions()
        if (c["amount_cents"] < 0) == is_refund and c["net_cents"] and can_link(c) and int(c["id"]) not in linked
    ]
    if search.strip():
        return filter_transactions(pool, search=search)[:SUGGESTION_LIMIT]
    day = date.fromisoformat(t["transaction_date"][:10])
    before, after = (120, 15) if is_refund else (15, 120)
    start, end = (day - timedelta(days=before)).isoformat(), (day + timedelta(days=after)).isoformat()
    name = _merchant(t)

    def order(c: dict[str, Any]) -> tuple[Any, ...]:
        refund, purchase = (t, c) if is_refund else (c, t)
        gap = abs((date.fromisoformat(c["transaction_date"][:10]) - day).days)
        return _merchant(c) != name, refund["net_cents"] > -purchase["net_cents"], gap, -int(c["id"])

    near = [
        c for c in pool
        if start <= c["transaction_date"][:10] <= end and not c.get("effective_exclude_from_pnl")
        and (is_refund or c.get("category") not in _EARNINGS)
    ]
    return sorted(near, key=order)[:SUGGESTION_LIMIT]


def _merchant(t: dict[str, Any]) -> str:
    """Estabelecimento sem a palavra do estorno: 'Estorno Amazon' e 'Amazon' são o mesmo."""
    words = spending.normalize(spending.merchant(t["description"])).split()
    return " ".join(w for w in words if w not in {"estorno", "reembolso", "devolucao", "credito", "de"})


def link(refund_id: int, purchase_id: int, author: str = "usuario") -> dict[str, Any]:
    """Liga uma entrada à compra que ela devolve. Repetir a mesma ligação não muda nada."""
    refund, purchase = get(refund_id), get(purchase_id)
    if refund["amount_cents"] < 0 or purchase["amount_cents"] > 0:
        raise ValueError("Ligue uma entrada (o reembolso) a uma saída (a compra).")
    already = any(p["id"] == int(purchase_id) for p in refund.get("refund_of") or [])
    if not already:
        for t in (refund, purchase):
            if t["is_ignored"]:
                raise ValueError(f"{tx_title(t['description'])} está ignorado. Reative o lançamento antes de ligar.")
            if not can_link(t):
                raise ValueError(f"{tx_title(t['description'])} é uma movimentação interna ({t['category']}). "
                                 "Se não for, troque a categoria antes de ligar.")
        if not refund["net_cents"]:
            raise ValueError("Este reembolso já foi todo usado em outra compra.")
        if not purchase["net_cents"]:
            raise ValueError("Esta compra já foi toda reembolsada.")
        with transaction() as connection:
            connection.execute(
                "INSERT INTO transaction_refund(refund_id, purchase_id, author) VALUES (?, ?, ?) "
                "ON CONFLICT(refund_id, purchase_id) DO NOTHING", (int(refund_id), int(purchase_id), author),
            )
    return {"new": not already, "refund": get(refund_id), "purchase": get(purchase_id)}


def unlink(refund_id: int, purchase_id: int) -> dict[str, Any]:
    """Desfaz a ligação: a entrada e a compra voltam a contar pelo valor cheio."""
    refund = get(refund_id)
    found = next((p for p in refund.get("refund_of") or [] if p["id"] == int(purchase_id)), None)
    if found is None:
        raise ValueError("Estes lançamentos não estão ligados.")
    marks = ",".join("?" * len(found["link_ids"]))
    with transaction() as connection:
        connection.execute(f"DELETE FROM transaction_refund WHERE id IN ({marks})", tuple(found["link_ids"]))
    return {"refund": get(refund_id), "purchase": get(purchase_id)}
