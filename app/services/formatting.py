from __future__ import annotations

import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from markupsafe import Markup


def parse_decimal(raw: object) -> Decimal:
    value = str("" if raw is None else raw).strip().replace("R$", "").replace(" ", "")
    if not value:
        raise ValueError("Campo numérico vazio.")
    negative_parentheses = value.startswith("(") and value.endswith(")")
    value = value.strip("()")
    value = re.sub(r"[^0-9,.-]", "", value)
    if "," in value and "." in value:
        if value.rfind(",") > value.rfind("."):
            value = value.replace(".", "").replace(",", ".")
        else:
            value = value.replace(",", "")
    elif "," in value:
        value = value.replace(",", ".")
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Valor numérico inválido.") from exc
    if negative_parentheses:
        result = -abs(result)
    return result


def money_to_cents(raw: object) -> int:
    amount = parse_decimal(raw)
    return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def quantity_to_micros(raw: object) -> int:
    quantity = parse_decimal(raw)
    return int((quantity * 1_000_000).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def unit_price_cents(raw: object) -> int:
    return money_to_cents(raw)


def brl(cents: int | None) -> str:
    if cents is None:
        return "—"
    value = Decimal(cents) / 100
    rendered = f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {rendered}"


CURRENCY_SYMBOLS = {"USD": "US$", "EUR": "€", "GBP": "£"}


def foreign_money(cents: int | None, currency: str | None) -> str:
    """Valor original de uma compra em moeda estrangeira, sem sinal: 'US$ 21,36'."""
    if cents is None or not currency:
        return ""
    symbol = CURRENCY_SYMBOLS.get(currency.upper(), currency.upper())
    return symbol + brl(abs(cents))[2:]


def quantity(micros: int | None) -> str:
    if micros is None:
        return "—"
    value = Decimal(micros) / 1_000_000
    rendered = f"{value:.6f}".rstrip("0").rstrip(".")
    return rendered or "0"


def _br_number(value: Decimal | float, places: int) -> str:
    rendered = f"{value:,.{places}f}"
    return rendered.replace(",", "_").replace(".", ",").replace("_", ".")


def number(value: float | None, places: int = 0) -> str:
    """Número sem unidade no formato brasileiro: 10780 → '10.780'; 0.9 com duas casas → '0,90'."""
    return "—" if value is None else _br_number(float(value), places)


def brl_signed(cents: int | None) -> str:
    if cents is None:
        return "—"
    sign = "+" if cents > 0 else "−" if cents < 0 else ""
    return f"{sign}R$ {_br_number(Decimal(abs(cents)) / 100, 2)}"


def brl_compact(cents: int | None) -> str:
    if cents is None:
        return "—"
    value = Decimal(cents) / 100
    sign = "−" if value < 0 else ""
    value = abs(value)
    if value >= 1_000_000_000:
        return f"{sign}R$ {_br_number(value / 1_000_000_000, 1)} bi"
    if value >= 1_000_000:
        return f"{sign}R$ {_br_number(value / 1_000_000, 2)} mi"
    if value >= 10_000:
        return f"{sign}R$ {_br_number(value / 1_000, 1)} mil"
    return f"{sign}R$ {_br_number(value, 2)}"


def pct(value: float | None, places: int = 2, signed: bool = True) -> str:
    if value is None:
        return "—"
    number = value * 100
    sign = "+" if signed and number > 0.00001 else "−" if number < -0.00001 else ""
    return f"{sign}{_br_number(abs(number), places)}%"


def date_br(value: str | None, short: bool = False) -> str:
    if not value:
        return "—"
    text = str(value)[:10]
    try:
        year, month, day = text.split("-")
    except ValueError:
        return text
    return f"{day}/{month}" if short else f"{day}/{month}/{year}"


def multiple(value: float | None, places: int = 1) -> str:
    if value is None:
        return "—"
    return f"{_br_number(value, places)}x"


def indicator(value: float | None, kind: str) -> str:
    """Formata um indicador fundamentalista pelo tipo declarado em fundamentals.INDICATORS."""
    if value is None:
        return "—"
    if kind == "pct":
        return pct(value, 1, False) if value >= 0 else pct(value, 1)
    if kind == "x":
        return multiple(value)
    return brl(int(value * 100))


def brl_whole(cents: int | None) -> str:
    """Reais sem centavos, para tabelas densas (ex.: gasto por categoria mês a mês)."""
    if cents is None:
        return "—"
    sign = "−" if cents < 0 else ""
    return f"{sign}R$ {_br_number(Decimal(abs(cents)) / 100, 0)}"


def metric_value(value: float | None, unit: str | None) -> str:
    """Métrica livre do agente: formata pela unidade que ele declarou (fração, reais, x, dias…)."""
    if value is None:
        return "—"
    kind = (unit or "").strip().casefold()
    if kind in {"fração", "fracao", "ratio", "%", "pct", "percentual"}:
        return pct(value, 1, value < 0)
    if kind in {"r$", "reais", "brl"}:
        return brl_compact(int(round(value * 100)))
    if kind in {"x", "vezes", "múltiplo", "multiplo"}:
        return multiple(value)
    text = _br_number(value, 0 if float(value).is_integer() else 2)
    return f"{text} {unit}" if unit else text


def month_label(value: str) -> str:
    names = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
    year, month = value[:7].split("-")
    return f"{names[int(month) - 1]}/{year[2:]}"


def tone(value: float | int | None) -> str:
    """Classe CSS para ganho/perda; o sinal sempre acompanha o texto."""
    if value is None or value == 0:
        return ""
    return "up" if value > 0 else "down"


def brl_hero(cents: int | None) -> Markup:
    """Número herói: 'R$ 226.018' com ',51' menor e apagado (os centavos quase nunca mudam a decisão)."""
    if cents is None:
        return Markup("—")
    whole, _, decimals = brl(cents).partition(",")
    return Markup('{}<span class="cents">,{}</span>').format(whole.replace("R$ -", "−R$ "), decimals)


def tx_title(description: str | None) -> str:
    """Descrição de lançamento para leitura: 'Pix enviado|Marina' vira 'Pix enviado · Marina'."""
    parts = [p.strip() for p in str(description or "").split("|") if p.strip()]
    return " · ".join(parts) or "—"


def plural(count: int | None, singular: str, plural_form: str | None = None) -> str:
    """'1 meta', '5 metas', '0 metas'. Sem o forma plural, acrescenta 's'."""
    n = int(count or 0)
    return f"{n} {singular if n == 1 else (plural_form or singular + 's')}"


WEEKDAYS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
MONTHS_LONG = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
               "novembro", "dezembro"]


def long_date(value: date | str | None = None) -> str:
    """'quarta, 30 de setembro' (hoje, sem argumento)."""
    day = date.fromisoformat(str(value)[:10]) if value else date.today()
    return f"{WEEKDAYS[day.weekday()]}, {day.day} de {MONTHS_LONG[day.month - 1]}"


def month_long(value: str, today: date | None = None) -> str:
    """'setembro' no ano corrente, 'dezembro de 2025' em outro ano."""
    year, month = (int(x) for x in str(value)[:7].split("-"))
    name = MONTHS_LONG[month - 1]
    return name if year == (today or date.today()).year else f"{name} de {year}"


def day_month(value: str) -> str:
    """'29 de janeiro', '1º de fevereiro'."""
    day = date.fromisoformat(str(value)[:10])
    return f"{'1º' if day.day == 1 else day.day} de {MONTHS_LONG[day.month - 1]}"


def day_ahead(value: str, today: date | None = None) -> str:
    """Cabeçalho de um dia que ainda vem: 'Hoje', 'Amanhã' ou 'segunda, 11 de janeiro'."""
    day, today = date.fromisoformat(str(value)[:10]), today or date.today()
    names = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
    return {0: "Hoje", 1: "Amanhã"}.get((day - today).days, f"{names[day.weekday()]}, {day_month(value)}")


def price(cents: int, currency: str = "BRL") -> str:
    """Preço na moeda em que é cobrado."""
    text = brl(cents)
    return text if currency == "BRL" else text.replace("R$", {"USD": "US$", "EUR": "€", "GBP": "£"}.get(currency, currency))


def day_label(value: str | None, today: date | None = None) -> str:
    """Cabeçalho de grupo de lançamentos: 'Hoje', 'Ontem', 'seg, 28/09' ou '28/09/2025' em outro ano."""
    if not value:
        return "—"
    day = date.fromisoformat(str(value)[:10])
    today = today or date.today()
    delta = (today - day).days
    if delta == 0:
        return "Hoje"
    if delta == 1:
        return "Ontem"
    if day.year != today.year:
        return date_br(value)
    return f"{WEEKDAYS[day.weekday()][:3]}, {day.day:02d}/{day.month:02d}"


def ago(value: str | None, now: datetime | None = None) -> str:
    """'agora', 'há 5 min', 'há 3 h', 'há 2 dias'. Aceita o CURRENT_TIMESTAMP do SQLite (UTC, sem fuso)."""
    if not value:
        return ""
    try:
        moment = datetime.fromisoformat(str(value).replace(" ", "T"))
    except ValueError:
        return ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    seconds = ((now or datetime.now(timezone.utc)) - moment).total_seconds()
    if seconds < 90:
        return "agora"
    if seconds < 3600:
        return f"há {int(seconds // 60)} min"
    if seconds < 86400:
        return f"há {int(seconds // 3600)} h"
    days = int(seconds // 86400)
    return f"há {days} dia{'s' if days > 1 else ''}"
