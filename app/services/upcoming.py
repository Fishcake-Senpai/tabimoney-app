"""Próximos dias: quanto do saldo em conta está livre até o próximo salário.

Junta o saldo das contas, as faturas de cartão, as contas fixas, o que costuma sair todo mês, o DARF e o salário
esperado, dia a dia. "Livre" é o menor saldo previsto antes do salário; o gasto do dia a dia não entra, e por isso
a tela mostra quanto o livre dá por dia.

A fatura sai dos lançamentos do cartão, nunca do saldo dele: no Open Finance o saldo é o limite usado, com todas as
parcelas futuras dentro. Quando o banco informa a fatura fechada (card_bill), vale o total dela.

Também acha assinaturas e contas mensais que subiram de preço (sempre pelo valor cobrado, sem abater reembolso).
"""
from __future__ import annotations

import calendar
import json
import statistics
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from app import db
from app.db import rows, transaction
from app.services import analytics, household, recurring, spending
from app.services.formatting import date_br, day_month, month_long, tx_title

HORIZONS = (30, 60)
DEFAULT_CLOSE_GAP = 7       # dias entre o fechamento e o vencimento, quando ninguém informa
LATE_DAYS = 7               # quanto uma cobrança mensal ou um salário pode atrasar antes de sumir da previsão
RISE_MIN_CENTS = 100
RISE_MIN_PCT = 0.02
RISE_WINDOW_DAYS = 90       # aumento mais velho que isso já é o preço normal
ACK_KEY = "aumentos_cientes"
BILL_PAYMENT = "Pagamento de fatura"


def _on_day(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _shift(d: date, months: int, day: int | None = None) -> date:
    y, m0 = divmod(d.year * 12 + d.month - 1 + months, 12)
    return _on_day(y, m0 + 1, day or d.day)


def _day(t: dict[str, Any]) -> date:
    return date.fromisoformat(t["transaction_date"][:10])


# ---------------------------------------------------------------- cobranças mensais e aumento de preço

def _rise(charges: list[tuple[date, int]], today: date) -> dict[str, Any] | None:
    """Mudança para cima no último preço: pelo menos 3 cobranças iguais antes, e o preço novo desde então."""
    prices = [v for _, v in charges]
    latest = prices[-1]
    same = lambda a, b: abs(a - b) <= max(1, b * 0.01)  # noqa: E731
    start = len(prices) - 1
    while start > 0 and same(prices[start - 1], latest):
        start -= 1
    before = prices[max(0, start - 3):start]
    if len(before) < 3 or not all(same(v, before[-1]) for v in before):
        return None
    old = before[-1]
    if latest - old < max(RISE_MIN_CENTS, old * RISE_MIN_PCT) or (today - charges[start][0]).days > RISE_WINDOW_DAYS:
        return None
    return {"old": old, "new": latest, "since": charges[start][0].isoformat()}


def monthly_charges(transactions: list[dict[str, Any]], today: date) -> list[dict[str, Any]]:
    """O que o mesmo estabelecimento cobra uma vez por mês na mesma conta, com valor estável, e continua ativo."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for t in transactions:
        if (t["amount_cents"] < 0 and _day(t) <= today and spending._spend_kind(t)
                and not spending.parcela(t["description"])):
            groups[(t["account_name"], spending.normalize(spending.merchant(t["description"])))].append(t)
    output = []
    for (account, key), txs in groups.items():
        txs.sort(key=lambda t: (t["transaction_date"], t["id"]))
        last = txs[-1]
        recent = [t for t in txs if (today - _day(t)).days <= 125]
        months = [t["transaction_date"][:7] for t in recent]
        if len(set(months)) < 3 or len(months) != len(set(months)) or (today - _day(last)).days > 31 + LATE_DAYS:
            continue
        # em dólar, o preço é o da moeda original: a cotação muda todo mês e não é aumento
        currency = last.get("original_currency")
        price = lambda t: abs(int((t.get("original_amount_cents") if currency else None) or t["amount_cents"]))  # noqa: E731
        category = last["category"] or "Outros"
        rise = _rise([(_day(t), price(t)) for t in txs if t.get("original_currency") == currency], today)
        values = [-int(t["amount_cents"]) for t in recent]
        if not rise and max(values) / max(1, min(values)) > (1.6 if category in ("Casa", "Moradia") else 1.25):
            continue
        steady = rise or max(values) - min(values) <= max(values) * 0.01
        day = int(statistics.median_low(_day(t).day for t in recent[-4:]))
        due = _shift(_day(last), 0, day)
        while (due - _day(last)).days <= 15:
            due = _shift(due, 1, day)
        output.append({
            "key": key, "name": spending.merchant(last["description"]), "category": category, "account_name": account,
            "account_type": last["account_type"], "day": day, "last_date": last["transaction_date"], "next": due,
            "amount": values[-1] if steady else int(statistics.median(values)), "steady": bool(steady),
            "currency": currency, "linked": any(t.get("recurring_id") for t in recent), "transaction_id": last["id"],
            "rise": rise and {**rise, "id": f"{account}|{key}|{rise['new']}", "currency": currency or "BRL",
                              "yearly": (rise["new"] - rise["old"]) * 12},
        })
    return sorted(output, key=lambda c: (-c["amount"], c["name"]))


def _acknowledged() -> list[str]:
    try:
        found = json.loads(db.get_setting(ACK_KEY) or "[]")
    except ValueError:
        return []
    return [str(i) for i in found] if isinstance(found, list) else []


def acknowledge_rise(rise_id: str) -> None:
    """"Está certo": o aviso deste preço some. Se subir de novo, avisa de novo."""
    if rise_id not in {c["rise"]["id"] for c in monthly_charges(analytics.cash_transactions(), date.today()) if c["rise"]}:
        raise ValueError("Este aviso não existe mais.")
    done = _acknowledged()
    if rise_id not in done:
        db.set_setting(ACK_KEY, json.dumps((done + [rise_id])[-200:], ensure_ascii=False))


# ---------------------------------------------------------------- cartão

def set_card_days(account_id: int, due_day: int | None, close_day: int | None = None) -> None:
    """Dia do vencimento e do fechamento acertados pelo usuário; vazio volta a usar o do banco."""
    for value in (due_day, close_day):
        if value is not None and not 1 <= value <= 31:
            raise ValueError("O dia precisa estar entre 1 e 31.")
    if close_day and not due_day:
        raise ValueError("Informe também o dia do vencimento.")
    if close_day and close_day == due_day:
        raise ValueError("O fechamento e o vencimento não podem ser no mesmo dia.")
    with transaction() as con:
        # a mesma conta pode ter vindo por arquivo e por Open Finance: as duas têm o mesmo nome
        done = con.execute(
            "UPDATE financial_account SET bill_due_day = ?, bill_close_day = ? WHERE account_type = 'CREDIT' AND "
            "account_name = (SELECT account_name FROM financial_account WHERE id = ?)", (due_day, close_day, int(account_id)))
        if not done.rowcount:
            raise ValueError("Cartão não encontrado.")


def _calendar(card: dict[str, Any], txs: list[dict[str, Any]], today: date) -> tuple[int, int, str] | None:
    """(dia do vencimento, dias entre fechar e vencer, origem). Usuário > banco > dia em que a fatura costuma ser paga."""
    bill = card["bills"][0] if card["bills"] else None
    gap = DEFAULT_CLOSE_GAP
    if bill and bill["close_date"]:
        gap = (date.fromisoformat(bill["due_date"]) - date.fromisoformat(bill["close_date"])).days
        gap = gap if 1 <= gap <= 25 else DEFAULT_CLOSE_GAP
    if card["bill_due_day"]:
        due = int(card["bill_due_day"])
        if card["bill_close_day"]:
            sample = _on_day(today.year, today.month, due)
            close = _on_day(today.year, today.month, int(card["bill_close_day"]))
            gap = (sample - (close if close < sample else _shift(close, -1, int(card["bill_close_day"])))).days
        return due, gap, "usuario"
    if bill:
        return date.fromisoformat(bill["due_date"]).day, gap, "banco"
    if card["card_due_date"]:
        return date.fromisoformat(card["card_due_date"]).day, gap, "banco"
    paid = sorted({_day(t) for t in txs if t["amount_cents"] > 0 and t["category"] == BILL_PAYMENT and _day(t) <= today})[-4:]
    if len(paid) >= 2:
        return int(statistics.median_low(d.day for d in paid)), gap, "pagamentos"
    return None


def _cards(member: int | None) -> dict[str, dict[str, Any]]:
    cards: dict[str, dict[str, Any]] = {}
    for r in rows("SELECT id, account_name, card_due_date, bill_due_day, bill_close_day, COALESCE(member_id, 1) AS member_id "
                  "FROM financial_account WHERE account_type = 'CREDIT' ORDER BY provider = 'pluggy' DESC, id"):
        if member is not None and r["member_id"] != member:
            continue
        card = cards.setdefault(r["account_name"], {**dict(r), "bills": []})
        for field in ("card_due_date", "bill_due_day", "bill_close_day"):
            card[field] = card[field] or r[field]
        card["bills"] += [dict(b) for b in rows(
            "SELECT due_date, close_date, amount_cents FROM card_bill WHERE account_id = ? ORDER BY due_date DESC LIMIT 6", (r["id"],))]
    for card in cards.values():
        card["bills"].sort(key=lambda b: b["due_date"], reverse=True)
    return cards


def _installments(txs: list[dict[str, Any]], today: date, end: date) -> list[dict[str, Any]]:
    """Parcelas que ainda vão cair no cartão, a partir da última vista de cada compra."""
    seen = [(spending.parcela(t["description"]), t) for t in txs if t["amount_cents"] < 0 and spending.parcela(t["description"])]
    purchases: dict[tuple[str, int], list[tuple[int, dict[str, Any]]]] = defaultdict(list)
    for (number, total), t in sorted(seen, key=lambda s: (s[0][0], s[1]["transaction_date"])):
        found = purchases[(spending.normalize(spending.merchant(t["description"])), total)]
        for i, (last, u) in enumerate(found):
            # a parcela seguinte da mesma compra: valor parecido, no mês esperado
            if (number > last and abs(t["amount_cents"] - u["amount_cents"]) <= abs(u["amount_cents"]) * 0.02
                    and abs((_shift(_day(u), number - last) - _day(t)).days) <= 20):
                found[i] = (number, t)
                break
        else:
            found.append((number, t))
    output = []
    for number, total, t in [(n, total, t) for (_, total), found in purchases.items() for n, t in found]:
        for k in range(1, total - number + 1):
            when = _shift(_day(t), k)
            if when <= today:
                if (today - when).days > LATE_DAYS:
                    break  # parou de aparecer: compra cancelada ou antecipada
                when = today + timedelta(days=1)
            if when > end:
                break
            output.append({"date": when, "cents": -int(t["amount_cents"]), "name": spending.merchant(t["description"]),
                           "number": number + k, "total": total, "category": t["category"] or "Outros"})
    return output


def _bills(card: dict[str, Any], txs: list[dict[str, Any]], bank: list[dict[str, Any]], planned: list[tuple[date, int]],
           today: date, end: date) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str | None]:
    """Faturas a vencer até `end`, as parcelas que entram nelas e de onde veio o vencimento."""
    known = _calendar(card, txs, today)
    if known is None:
        return [], [], None
    day, gap, origin = known
    due = _shift(today, -1, day)
    while recurring.adjust_to_business_day(due) < today:
        due = _shift(due, 1, day)
    charges = [(_day(t), -int(t["amount_cents"])) for t in txs if t["category"] != BILL_PAYMENT]
    installments = _installments(txs, today, end)
    future = planned + [(i["date"], i["cents"]) for i in installments]
    output = []
    first = True
    while (pay := recurring.adjust_to_business_day(due)) <= end:
        close, previous = due - timedelta(days=gap), _shift(due, -1, day) - timedelta(days=gap)
        closed = close < today
        amount = sum(v for d, v in charges + future if previous < d <= close)
        bank_bill = next((b for b in card["bills"] if abs((date.fromisoformat(b["due_date"]) - due).days) <= 5
                          and (b["close_date"] or close.isoformat()) < today.isoformat()), None)
        if bank_bill:
            closed, amount = True, int(bank_bill["amount_cents"])
        if first and closed:
            amount -= sum(int(t["amount_cents"]) for t in txs
                          if t["amount_cents"] > 0 and t["category"] == BILL_PAYMENT and close < _day(t) <= today)
            # banco que não lista o pagamento no cartão: a saída da conta com o valor da fatura já a quitou
            if amount > 0 and any(t["category"] == BILL_PAYMENT and not t.get("transfer_with") and close < _day(t) <= today
                                  and abs(-t["amount_cents"] - amount) <= amount * 0.01 for t in bank):
                amount = 0
        if amount > 0:
            output.append({"date": pay, "cents": -amount, "closed": closed, "first": first, "close": close})
        for i in installments:
            if previous < i["date"] <= close:
                i["due"] = pay
        first = False
        due = _shift(due, 1, day)
    return output, [i for i in installments if i.get("due")], origin


# ---------------------------------------------------------------- salário

def _salaries(bank: list[dict[str, Any]], today: date, end: date) -> list[dict[str, Any]]:
    """Salários esperados pelo dia e pelo valor dos últimos meses; adiantamento e pagamento são dois por mês."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for t in bank:
        if t["amount_cents"] > 0 and t["category"] == "Salário" and 0 <= (today - _day(t)).days <= 125:
            groups[(t["account_name"], spending.normalize(spending.merchant(t["description"])))].append(t)
    output = []
    for (account, _), txs in groups.items():
        by_month: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for t in sorted(txs, key=lambda t: t["transaction_date"]):
            by_month[t["transaction_date"][:7]].append(t)
        closed = [v for m, v in by_month.items() if m < today.strftime("%Y-%m")][-3:]
        if len(closed) < 2:
            continue
        for slot in range(min(len(v) for v in closed)):
            seen = [v[slot] for v in closed]
            day = int(statistics.median_low(_day(t).day for t in seen))
            cents = int(statistics.median_low(int(t["amount_cents"]) for t in seen))
            when = _shift(today, -1, day)
            while when <= end:
                arrived = any(abs((_day(t) - when).days) <= 10 and abs(int(t["amount_cents"]) - cents) <= cents * 0.4 for t in txs)
                if not arrived and (today - when).days <= LATE_DAYS:
                    late = when <= today
                    output.append({"date": today + timedelta(days=1) if late else when, "cents": cents, "account_name": account,
                                   "member_id": seen[0]["member_id"], "expected": when, "late": late})
                when = _shift(when, 1, day)
    return output


# ---------------------------------------------------------------- a previsão

def _tax(member: int | None, today: date) -> list[dict[str, Any]]:
    """DARF da bolsa ainda não pago. O imposto nunca pode derrubar a previsão."""
    from app.services.ir import renda_variavel

    output = []
    try:
        for person in household.members():
            if member is not None and person["id"] != member:
                continue
            for darf in renda_variavel.apurar(person["id"], today.year if today.month > 1 else today.year - 1, today)["darfs"]:
                if darf["pago"] is None and darf["vencimento"] and darf["vencimento"] >= today.isoformat():
                    output.append({"date": date.fromisoformat(darf["vencimento"]), "cents": -int(darf["darf"]), "month": darf["mes"]})
    except Exception:  # noqa: BLE001
        return []
    return output


def _round_down(cents: int) -> int:
    """R$ 230,52 por dia vira R$ 230; abaixo de R$ 100, só tira os centavos."""
    step = 1000 if cents >= 10000 else 100
    return cents // step * step


def _reserves(member: int | None) -> list[dict[str, Any]]:
    """Renda fixa que tem nome de reserva (caixinha, cofrinho, liquidez diária): de onde o dinheiro pode vir."""
    words = ("caixinha", "cofrinho", "porquinho", "reserva", "liquidez")
    return [{"name": p["name"], "account": p["account"], "gross": p["gross"]}
            for p in analytics.get_book(member).fixed_income()
            if any(w in spending.normalize(p["name"]) for w in words)][:3]


def forecast(member: int | None = None, today: date | None = None) -> dict[str, Any]:
    """Tudo o que está previsto nos próximos 60 dias, em centavos. `days` é o saldo previsto ao fim de cada dia."""
    today = today or date.today()
    return db.cached(("upcoming", member, today.isoformat()), lambda: _forecast(member, today))


def _forecast(member: int | None, today: date) -> dict[str, Any]:
    end = today + timedelta(days=max(HORIZONS))
    transactions = analytics.cash_transactions(member=member)
    bank = [t for t in transactions if t["account_type"] == "BANK"]
    accounts = [a for a in analytics.get_book(member).accounts() if a["type"] == "BANK"]
    cash = sum(int(a["balance"]) for a in accounts)
    acknowledged = set(_acknowledged())
    monthly = monthly_charges(transactions, today)
    for c in monthly:
        if c["rise"] and c["rise"]["id"] in acknowledged:
            c["rise"] = None
    fixed = recurring.list_recurring(member=member)
    shared = household.is_shared()
    names = {m["id"]: m["name"] for m in household.members()}
    events: list[dict[str, Any]] = []

    def add(when: date, title: str, sub: str, cents: int, kind: str, icon: str, href: str | None = None) -> None:
        events.append({"date": when.isoformat(), "title": title, "sub": sub, "cents": int(cents), "kind": kind,
                       "icon": icon, "category": None, "href": href})

    # contas fixas: as que ainda vão vencer e as atrasadas, que saem a qualquer momento
    planned: dict[str, list[tuple[date, int]]] = defaultdict(list)
    settled = {(int(r["recurring_id"]), str(r["recurring_due_date"])) for r in rows(
        "SELECT recurring_id, recurring_due_date FROM cash_transaction WHERE recurring_id IS NOT NULL AND deleted_at IS NULL")}
    paid: dict[int, list[int]] = defaultdict(list)
    for t in sorted(transactions, key=lambda t: t["transaction_date"]):
        if t.get("recurring_id"):
            paid[int(t["recurring_id"])].append(int(t["amount_cents"]))
    late = {(i["recurring_id"], i["due_date"]) for i in recurring.overdue(member, today)}
    expected_income: list[tuple[date, int]] = []
    for rec in fixed:
        cents = int(rec["amount_cents"])
        varies = rec["variable_amount"] and paid[rec["id"]]
        if varies:
            cents = int(statistics.median(paid[rec["id"]][-3:]))
        for due in recurring.occurrences(rec, today - timedelta(days=recurring.OVERDUE_WINDOW_DAYS), end):
            if (rec["id"], due.isoformat()) in settled or (due < today and (rec["id"], due.isoformat()) not in late):
                continue
            if rec["account_type"] == "CREDIT":
                if due > today:
                    planned[rec["account_name"]].append((due, -cents))
                continue
            if cents > 0 and due < today:
                continue  # entrada que não veio: não conte com ela
            if cents > 0:
                expected_income.append((due, cents))
            sub = (f"Conta fixa atrasada, venceu em {date_br(due.isoformat())}" if due < today
                   else "Estimada pelos últimos pagamentos" if varies else "Conta fixa")
            add(max(due, today), rec["description"], sub, cents, "receita" if cents > 0 else "fixa", "repeat", "/contas/fixas")
            events[-1]["category"] = rec["category"] or "Outros"

    # o que costuma sair todo mês e não foi cadastrado
    for c in monthly:
        covered = c["linked"] or any(
            r["account_name"] == c["account_name"] and recurring._description_matches(r, c["name"]) for r in fixed)
        if covered:
            continue
        due = c["next"]
        if due <= today and (today - due).days > LATE_DAYS:
            continue
        while due <= end:
            if c["account_type"] == "CREDIT":
                planned[c["account_name"]].append((max(due, today + timedelta(days=1)), c["amount"]))
            else:
                add(max(due, today), tx_title(c["name"]), f"Costuma sair no dia {c['day']}", -c["amount"], "costume", "history",
                    f"/contas/lancamentos#tx-{c['transaction_id']}")
                events[-1]["category"] = c["category"]
            due = _shift(due, 1, c["day"])

    # faturas
    cards, installments = [], []
    for name, card in _cards(member).items():
        txs = [t for t in transactions if t["account_name"] == name and t["account_type"] == "CREDIT"]
        bills, parts, origin = _bills(card, txs, bank, planned.get(name, []), today, end)
        installments += [{**p, "account_name": name} for p in parts]
        if txs or card["bills"]:
            known = _calendar(card, txs, today)
            cards.append({"id": card["id"], "name": name, "origin": origin, "due_day": known[0] if known else None,
                          "manual_due": card["bill_due_day"], "manual_close": card["bill_close_day"]})
        for b in bills:
            sub = ("Fechada" if b["closed"] else f"Aberta até {day_month(b['close'].isoformat())}, com o que já é certo" if b["first"]
                   else "Parcelas, assinaturas e compras que já são certas")
            if origin == "pagamentos":
                sub += " · vencimento estimado"
            add(b["date"], "Fatura " + name.replace(" Cartão", ""), sub, b["cents"], "fatura", "credit-card", "/contas/lancamentos")

    for d in _tax(member, today):
        add(d["date"], "DARF da bolsa", f"Imposto de {month_long(d['month'])}",
            d["cents"], "imposto", "landmark", "/imposto-de-renda/acoes")

    for s in _salaries(bank, today, end):
        # o salário que já está nas contas fixas não entra duas vezes
        if any(abs((d - s["date"]).days) <= LATE_DAYS and abs(v - s["cents"]) <= s["cents"] * 0.1 for d, v in expected_income):
            continue
        who = f" · {names[s['member_id']]}" if shared and s["member_id"] in names else ""
        add(s["date"], "Salário" + who, f"Era esperado em {date_br(s['expected'].isoformat())}" if s["late"] else "Esperado, pelos últimos meses",
            s["cents"], "salario", "briefcase")

    for e in events:  # salário cadastrado como conta fixa
        if e["kind"] == "receita" and e["category"] == "Salário":
            e["kind"] = "salario"
    events = [e for e in events if e["date"] <= end.isoformat()]
    events.sort(key=lambda e: (e["date"], e["cents"] > 0, e["cents"], e["title"]))

    by_day: dict[str, int] = defaultdict(int)
    for e in events:
        by_day[e["date"]] += e["cents"]
    days, balance = [], cash
    for k in range((end - today).days + 1):
        iso = (today + timedelta(days=k)).isoformat()
        balance += by_day.get(iso, 0)
        days.append({"d": iso, "v": balance})

    # o salário de hoje ainda não abriu um período novo: a conta vai até o próximo depois de hoje
    salary = next((e["date"] for e in events if e["kind"] == "salario" and e["date"] > today.isoformat()), None)
    until = salary or (today + timedelta(days=HORIZONS[0])).isoformat()
    before = [e for e in events if e["date"] < until]
    window = [d for d in days if d["d"] < until]
    lowest = min(window, key=lambda d: d["v"])
    n = (date.fromisoformat(until) - today).days
    # o salário pode entrar amanhã e ainda assim não cobrir o mês: olha 30 dias no mínimo
    month = max(until, (today + timedelta(days=HORIZONS[0])).isoformat())
    negative = next((d["d"] for d in days if d["d"] <= month and d["v"] < 0), None)
    return {
        "today": today.isoformat(), "has_accounts": bool(accounts), "cash": cash, "events": events, "days": days,
        "salary": salary, "until": until, "days_left": n,
        "out": -sum(e["cents"] for e in before if e["cents"] < 0), "incoming": sum(e["cents"] for e in before if e["cents"] > 0),
        "payments": sum(1 for e in before if e["cents"] < 0),
        "free": lowest["v"], "lowest_date": lowest["d"], "per_day": _round_down(max(lowest["v"], 0) // n),
        "reserves": _reserves(member) if lowest["v"] < 0 else [], "negative_date": negative,
        "cards": sorted(cards, key=lambda c: c["name"]), "cards_without_due": [c["name"] for c in cards if not c["origin"]],
        "installments": sorted(({**i, "date": i["date"].isoformat(), "due": i["due"].isoformat()} for i in installments),
                               key=lambda i: (i["due"], -i["cents"])),
        "subscriptions": [{**c, "next": c["next"].isoformat()} for c in monthly if c["category"] == "Assinaturas"],
        "rises": [{**c["rise"], "name": c["name"], "category": c["category"], "account_name": c["account_name"],
                   "transaction_id": c["transaction_id"]} for c in monthly if c["rise"]],
    }
