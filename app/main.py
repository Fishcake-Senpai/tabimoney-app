from __future__ import annotations

import calendar
import contextvars
import hmac
import logging
import os
import secrets
import threading
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.background import BackgroundTask
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app import db, db_crypto, demo
from app.mcp_server import instalar as mcp_instalar
from app.security import delete_secret, get_secret, save_secret, vault_name
from app import __version__
from app.services import (
    analytics, atualizador, budgets, busca, conexoes, copias, frases, fundamentals, household, investor_profile, patrimonio, pension,
    recommendations, recurring, refunds, relatorio, spending, targets, transactions as tx_service, upcoming, updates,
)
from app.services.categories import CATEGORY_ICON_CHOICES, INCOME_CATEGORIES, INTERNAL_CATEGORIES, category_icon
from app.services.markdown import render as render_markdown
from app.services.formatting import (
    ago, brl, brl_compact, brl_hero, brl_signed, brl_whole, date_br, day_ahead, day_label, day_month, foreign_money, indicator, long_date,
    metric_value, month_label, month_long, multiple, number, pct, plural, price, quantity, tone,
    tx_title,
)
from app.services.importers import import_ofx, import_positions_csv, import_quotes_csv, normalize_ticker
from app.services.ir import declaracao as ir_declaracao, estimador as ir_estimador, parametros as ir_parametros
from app.services.ir import renda_variavel as ir_renda_variavel
from app.services.smart_import import import_file
from app.services.sync import SyncError, paused, quote_scheduler, sync_daily_quotes, sync_pluggy

APP_DIR = Path(__file__).resolve().parent
# TABIMONEY_PORTA só existe para os testes de navegador rodarem com o Tabimoney do dia a dia aberto.
PORT = int(os.environ.get("TABIMONEY_PORTA") or 8765)
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}


class LocalOnlyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        host = request.headers.get("host", "").lower()
        remote = request.client.host if request.client else ""
        if host not in ALLOWED_HOSTS or remote not in {"127.0.0.1", "::1"}:
            return PlainTextResponse("Este aplicativo só aceita conexões locais.", status_code=400)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            if origin and origin != "null" and origin not in {
                f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"
            }:
                return PlainTextResponse("Origem não permitida.", status_code=403)
            # Browser Fetch Metadata can report loopback/embedded form posts as cross-site.
            # Every state-changing route also validates a session-bound CSRF token.
        response = await call_next(request)
        # setdefault: a página de progresso da atualização libera connect-src para consultar o estado
        response.headers.setdefault("Content-Security-Policy", (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'none'; "
            "form-action 'self'; frame-ancestors 'none'; base-uri 'self'; object-src 'none'"
        ))
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        path = request.url.path
        if path.startswith("/static/") or path == "/favicon.ico":
            response.headers["Cache-Control"] = (
                "public, max-age=31536000, immutable" if request.query_params.get("v") else "public, max-age=3600"
            )
        else:
            response.headers["Cache-Control"] = "no-store"
        return response


def _finalize_migration() -> None:
    try:
        db_crypto.finalize_pending()
    except OSError:
        pass  # a próxima inicialização tenta de novo
    try:
        result = db.encrypt_legacy_backups()
        if result["falharam"]:
            logging.getLogger("tabimoney").warning(
                "Alguns backups antigos não puderam ser criptografados: %s", "; ".join(result["falharam"])
            )
    except Exception:  # noqa: BLE001 - a criptografia dos backups não pode impedir o app de funcionar
        logging.getLogger("tabimoney").exception("Falha ao criptografar backups antigos")


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        db.init_db()
        stop_event = threading.Event()
        worker = threading.Thread(target=quote_scheduler, args=(stop_event,), daemon=True)
        worker.start()
        checker = threading.Thread(target=updates.scheduler, args=(stop_event,), daemon=True)
        checker.start()
        janitor = threading.Thread(target=atualizador.janitor, args=(stop_event,), daemon=True)
        janitor.start()
        # A cópia plaintext da migração só é removida depois que o servidor subiu e a base criptografada abriu.
        # O pequeno atraso deixa o vigia da atualização confirmar a versão nova antes.
        finalize = threading.Timer(5.0, _finalize_migration)
        finalize.daemon = True
        finalize.start()
    except BaseException:
        # Se a inicialização falhar antes de abrir a porta, o vigia antigo precisa de uma base plaintext para voltar.
        db_crypto.rollback_pending()
        raise
    try:
        yield
    finally:
        finalize.cancel()
        stop_event.set()
        worker.join(timeout=2)
        checker.join(timeout=2)
        janitor.join(timeout=2)


class DemoMiddleware(BaseHTTPMiddleware):
    """Na demonstração, a requisição inteira lê e grava em demo.sqlite3 e usa o cofre em memória (app/demo.py).
    Também abre um escopo de conexão SQLCipher por requisição para manter o page cache quente."""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path.startswith("/static/") or path == "/favicon.ico":
            return await call_next(request)
        with db.connection_scope():
            if not request.session.get("demo"):
                return await call_next(request)
            with demo.active():
                return await call_next(request)


app = FastAPI(title="Tabimoney", version=__version__, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=4)
app.add_middleware(LocalOnlyMiddleware)
app.add_middleware(DemoMiddleware)  # por dentro da sessão: precisa do cookie já lido
app.add_middleware(
    SessionMiddleware,
    secret_key=secrets.token_urlsafe(48),
    session_cookie="financas_local_session",
    same_site="strict",
    https_only=False,
    max_age=60 * 60 * 12,
)
app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    # os navegadores pedem o ícone na raiz mesmo com <link rel="icon">
    return FileResponse(APP_DIR / "static" / "brand" / "favicon.ico", media_type="image/x-icon")


# ---------------------------------------------------------------- encerrar (launcher e botão)

def _schedule_shutdown(request: Request) -> bool:
    """Pede ao uvicorn para sair depois de responder. Só existe quando o app foi aberto pelo launcher."""
    server = getattr(request.app.state, "server", None)
    if server is None:
        return False
    threading.Timer(0.4, lambda: setattr(server, "should_exit", True)).start()
    return True


@app.post("/_sistema/encerrar", include_in_schema=False)
def shutdown_from_launcher(request: Request):
    """Chamado pelo Tabimoney.exe ao ser aberto de novo; o token vem do arquivo de trava local."""
    expected = str(getattr(request.app.state, "shutdown_token", "") or "")
    if not expected or not hmac.compare_digest(expected, request.headers.get("x-tabimoney-token", "")):
        raise HTTPException(status_code=403)
    _schedule_shutdown(request)
    return PlainTextResponse("encerrando")


@app.post("/sistema/encerrar", response_class=HTMLResponse)
def shutdown_from_user(request: Request, csrf_token: str = Form(...)):
    _check_csrf(request, csrf_token)
    request.session.pop("demo", None)
    if not _schedule_shutdown(request):
        _flash(request, "warning", "Este Tabimoney foi aberto pelo terminal: encerre com Ctrl+C na janela dele.")
        return _redirect(request, "/configuracoes")
    return _render(request, "closed.html")


templates = Jinja2Templates(directory=APP_DIR / "templates")
templates.env.filters["brl"] = brl
templates.env.filters["brl_signed"] = brl_signed
templates.env.filters["brl_compact"] = brl_compact
templates.env.filters["brl_whole"] = brl_whole
templates.env.filters["pct"] = pct
templates.env.filters["date_br"] = date_br
templates.env.filters["month_label"] = month_label
templates.env.filters["tone"] = tone
templates.env.filters["foreign_money"] = foreign_money
templates.env.filters["quantity"] = quantity
templates.env.filters["multiple"] = multiple
templates.env.filters["number"] = number
templates.env.filters["indicator"] = indicator
templates.env.filters["md"] = render_markdown
templates.env.globals["app_version"] = __version__
templates.env.globals["vault_name"] = vault_name()
templates.env.filters["metric_value"] = metric_value
templates.env.filters["brl_hero"] = brl_hero
templates.env.filters["plural"] = plural
templates.env.filters["day_label"] = day_label
templates.env.filters["ago"] = ago
templates.env.filters["day_ahead"] = day_ahead
templates.env.filters["day_month"] = day_month
templates.env.filters["price"] = price


def _charges_url(name: str) -> str:
    """Lançamentos de um estabelecimento, em todo o histórico."""
    return "/contas/lancamentos?" + urlencode({"busca": name})


templates.env.filters["charges_url"] = _charges_url
templates.env.filters["tx_title"] = tx_title
templates.env.filters["refund_summary"] = refunds.summary
templates.env.filters["month_long"] = month_long
templates.env.globals["long_date"] = long_date
templates.env.globals["telas"] = busca.TELAS
# ícone escolhido de cada categoria do usuário: lido uma vez por página em _render (o template renderiza na hora)
_CUSTOM_ICONS: contextvars.ContextVar[dict[str, str]] = contextvars.ContextVar("custom_icons", default={})


def _category_icon(name: str | None, chosen: str | None = None) -> str:
    return category_icon(name, chosen or _CUSTOM_ICONS.get().get(name or ""))


templates.env.globals["category_icon"] = _category_icon


def _csrf_token(request: Request) -> str:
    token = request.session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token


def _check_csrf(request: Request, submitted: str) -> None:
    expected = str(request.session.get("csrf_token", ""))
    if not expected or not hmac.compare_digest(expected, submitted or ""):
        raise HTTPException(status_code=403, detail="Formulário expirado. Atualize a página e tente novamente.")


def _flash(request: Request, kind: str, message: str) -> None:
    messages = list(request.session.get("flash_messages", []))
    messages.append({"kind": kind, "text": message})
    request.session["flash_messages"] = messages[-8:]


def _update_notice():
    try:
        notice = updates.status()
        if notice and notice["frozen"]:
            notice.update(atualizador.availability(notice))
            size = f" ({max(1, round(notice['size'] / 1_000_000))} MB)" if notice.get("size") else ""
            notice["confirm"] = (f"Atualizar para o Tabimoney {notice['version']}? O app baixa a versão nova{size}, "
                                 "faz um backup dos seus dados e reinicia. Leva cerca de um minuto.")
        return notice
    except Exception:  # noqa: BLE001 - o aviso de versão nunca pode derrubar uma página
        return None


def _update_result(request: Request) -> list[dict[str, str]]:
    """Resultado da atualização com um clique ("atualizado" ou "revertido"), mostrado uma vez."""
    if request.session.get("demo"):
        return []
    try:
        notice = atualizador.pending_notice()
    except Exception:  # noqa: BLE001
        return []
    return [{"kind": notice[0], "text": notice[1]}] if notice else []


UI_THEMES = ("claro", "escuro", "sistema")


def _ui_prefs() -> dict[str, object]:
    """Aparência (Configurações › Aparência): tema e se o app abre com os valores escondidos."""
    theme = db.get_setting("ui_theme", "claro")
    return {"theme": theme if theme in UI_THEMES else "claro", "discreet": db.get_setting("ui_discreet", "0") == "1"}


def _render(request: Request, template: str, **context):
    messages = _update_result(request) + request.session.pop("flash_messages", [])
    context.setdefault("update", None if request.session.get("demo") else _update_notice())
    context.setdefault("demo_mode", bool(request.session.get("demo")))
    context.setdefault("ui", _ui_prefs())
    context.setdefault("inbox", {"items": [], "count": 0})
    _CUSTOM_ICONS.set(spending.custom_icons())
    return templates.TemplateResponse(
        request=request,
        name=template,
        context={"csrf_token": _csrf_token(request), "flash_messages": messages, **context},
    )


def _redirect(request: Request, path: str = "/") -> RedirectResponse:
    return RedirectResponse(path, status_code=303)


def _secret_configured(key: str) -> str:
    try:
        return "Configurada" if get_secret(key) else "Não configurada"
    except Exception:
        return "Cofre do Windows indisponível"


def _nav_counts() -> dict[str, int]:
    def _load() -> dict[str, int]:
        pending = db.rows(
            "SELECT (SELECT COUNT(*) FROM v_position_reconciliation WHERE status = 'DIVERGENT') "
            "+ (SELECT COUNT(*) FROM v_bank_balance_reconciliation WHERE status = 'DIVERGENT') AS n"
        )
        return {"pending": int(pending[0]["n"]) if pending else 0}

    return dict(db.cached("nav_counts", _load))


def _member(request: Request) -> int | None:
    """Titular escolhido no seletor (None = a casa toda). Só vale com mais de um titular cadastrado."""
    value = request.session.get("member")
    if value is None or not household.is_shared():
        return None
    if household.member(int(value)) is None:
        request.session.pop("member", None)
        return None
    return int(value)


def _household_view(request: Request) -> dict[str, object] | None:
    if not household.is_shared():
        return None
    current = _member(request)
    members = household.members()
    return {
        "members": members, "current": current,
        "label": next((m["name"] for m in members if m["id"] == current), "Casa"),
    }


def _pending_items() -> list[dict[str, object]]:
    """Pendências que não dependem do titular nem do mês: conciliação, avisos dos ativos, regras do IR e IA."""
    def _load() -> list[dict[str, object]]:
        items: list[dict[str, object]] = []
        divergent = _nav_counts()["pending"]
        if divergent:
            items.append({"icon": "arrow-left-right", "tone": "down", "href": "/conciliacao", "count": divergent,
                          "title": plural(divergent, "divergência", "divergências") + " na conciliação",
                          "sub": "Posição ou saldo que não bate com as movimentações"})
        warnings = [a for a in fundamentals.alerts() if a["severity"] in ("critico", "atencao")]
        if warnings:
            tickers = sorted({a["ticker"] for a in warnings if a["ticker"]})
            items.append({"icon": "triangle-alert", "tone": "warn", "href": "/conciliacao#avisos", "count": len(warnings),
                          "title": plural(len(warnings), "aviso", "avisos") + " nos seus ativos",
                          "sub": ", ".join(tickers[:4]) + (" e outros" if len(tickers) > 4 else "")})
        rules = ir_parametros.alerta_calendario()
        if rules:
            items.append({"icon": "landmark", "tone": "warn", "href": "/imposto-de-renda", "title": rules["titulo"],
                          "sub": "Atualize o Tabimoney: os números do IR podem ser do ano passado"})
        advice = budgets.latest_advice()
        open_advice = [i for i in advice["items"] if i["applicable"]] if advice else []
        if open_advice:
            items.append({"icon": "sparkles", "tone": "up", "group": "ia", "href": "/recomendacoes", "count": len(open_advice),
                          "title": plural(len(open_advice), "sugestão da IA", "sugestões da IA") + " para o orçamento",
                          "sub": advice["title"]})
        return items

    return [dict(i) for i in db.cached(("pending_items", ir_parametros.EXERCICIO_CONFIRMADO), _load)]


def _inbox(member: int | None) -> dict[str, object]:
    """O número do menu Revisar: a soma de tudo o que a tela lista (cada item sem "count" vale 1)."""
    def _load() -> dict[str, object]:
        book = analytics.get_book(member)
        budget = budgets.status(analytics.cash_transactions())  # as metas de gastos são da casa
        items = _attention(budget, book.portfolio_kpis(book.assets()), member)
        return {"items": items, "count": sum(int(i.get("count", 1)) for i in items)}

    found = db.cached(("inbox", member, date.today().isoformat(), ir_parametros.EXERCICIO_CONFIRMADO), _load)
    return {"items": [dict(i) for i in found["items"]], "count": found["count"]}


def _last_sync() -> str:
    raw = db.cached(
        "last_sync_ts",
        lambda: (found[0][0] if (found := db.rows(
            "SELECT MAX(COALESCE(finished_at, started_at)) FROM sync_run WHERE status IN ('success', 'partial')"
        )) and found[0][0] else None),
    )
    return ago(raw) if raw else ""


def _page(request: Request, template: str, **context):
    return _render(request, template, nav=_nav_counts(), view=_household_view(request), inbox=_inbox(_member(request)),
                   last_sync=_last_sync(), **context)


def _in_demo(request: Request) -> bool:
    return bool(request.session.get("demo"))


def _demo_blocked(request: Request, what: str, back: str = "/") -> RedirectResponse | None:
    """Na demonstração, o que busca dados de fora ou mexe em arquivos do usuário fica desligado."""
    if not _in_demo(request):
        return None
    _flash(request, "warning", f"Na demonstração, {what} fica desligado. Saia da demo para usar com seus dados.")
    return _redirect(request, back)


@app.post("/demo/entrar")
def enter_demo(request: Request, csrf_token: str = Form(...)):
    _check_csrf(request, csrf_token)
    demo.ensure()
    request.session["demo"] = True
    request.session.pop("member", None)
    _flash(request, "success", "Bem-vindo à demonstração: um casal fictício, com dados inventados. Mexa à vontade.")
    return _redirect(request, "/")


@app.post("/demo/sair")
def leave_demo(request: Request, csrf_token: str = Form(...)):
    _check_csrf(request, csrf_token)
    request.session.pop("demo", None)
    request.session.pop("member", None)
    return _redirect(request, "/")


@app.post("/demo/recomecar")
def restart_demo(request: Request, csrf_token: str = Form(...)):
    _check_csrf(request, csrf_token)
    if not _in_demo(request):
        return _redirect(request, "/")
    demo.build()
    request.session.pop("member", None)
    _flash(request, "success", "Demonstração recomeçada: tudo voltou ao original.")
    return _redirect(request, "/")


def _household_transactions(member: int | None, transactions: list[dict]) -> list[dict]:
    """Metas de gastos são da casa: na visão de um titular, o orçamento continua olhando todos os gastos."""
    return transactions if member is None else analytics.cash_transactions()


@app.post("/titular")
def choose_member(request: Request, csrf_token: str = Form(...), member: str = Form(""), back: str = Form("/")):
    _check_csrf(request, csrf_token)
    try:
        chosen = household.resolve(member)
    except ValueError as exc:
        _flash(request, "error", str(exc))
        chosen = None
    if chosen is None:
        request.session.pop("member", None)
    else:
        request.session["member"] = chosen
    return _redirect(request, _local_path(back, "/"))


@app.get("/", response_class=HTMLResponse)
def overview(request: Request):
    member = _member(request)
    book = analytics.get_book(member)
    assets = book.assets()
    kpis = book.portfolio_kpis(assets)
    full_series = book.series(full_history=True)
    series = book.series()
    transactions = analytics.cash_transactions(member=member)
    flow = analytics.cash_flow(transactions + book.yield_entries())
    fixed = book.fixed_income()
    accounts = book.accounts()
    last = series[-1] if series else None
    month_ago = next((p for p in reversed(series) if last and p["d"] <= analytics._shift(last["d"], 30)), None)
    flow_by_month = {row["m"]: row for row in flow}
    previous = flow_by_month.get(analytics.month_start(1)[:7])
    card = [a for a in accounts if a["type"] == "CREDIT"]
    summary = {
        "net_worth": last["nw"] if last else None,
        "change_30d": last["nw"] - month_ago["nw"] if last and month_ago else None,
        "change_30d_pct": analytics._pct(last["nw"] - month_ago["nw"], month_ago["nw"]) if last and month_ago else None,
        "invested": kpis["value"] + sum(p["gross"] for p in fixed) + (book.pension_at(book.today) or 0),
        "cash": book.cash_at(book.today),
        "card_due": -sum(a["balance"] for a in card) if card else None,
        "card_available": sum(a["available"] or 0 for a in card) if any(a["available"] for a in card) else None,
        "spend_month": flow_by_month.get(analytics.month_start(0)[:7], {}).get("out"),
        "spend_prev": previous["out"] if previous else None,
    }
    budget = budgets.status(_household_transactions(member, transactions))
    patrimonio_summary = patrimonio.summary(member=member)
    has_data = bool(series or transactions or patrimonio_summary["count"])
    return _page(
        request, "overview.html", summary=summary, kpis=kpis, budget=budget,
        patrimonio_summary=patrimonio_summary,
        frase=frases.inicio(summary["net_worth"], summary["change_30d"], household.member(member)["name"] if member else None,
                            patrimonio_summary["total_cents"]),
        ahead=upcoming.forecast(member), display_name=db.get_setting("display_name"), attention=_inbox(member)["items"],
        recent=[t for t in transactions if t["category"] not in INTERNAL_CATEGORIES][:6],
        chart_series=[{k: p[k] for k in ("d", "eq", "fi", "pv", "cash", "debt", "nw")} for p in series],
        history_coverage=series[0]["d"] if series and full_series and full_series[0]["d"] < series[0]["d"] else None,
        has_data=has_data, welcome=None if has_data else _welcome_steps(),
    )


def _attention(budget: dict, kpis: dict, member: int | None = None) -> list[dict[str, object]]:
    """Bloco "Pede sua atenção" do Início e a lista de Revisar: as pendências e o que está fora do ritmo agora."""
    items = _pending_items()
    if copy := copias.problem():
        items.insert(0, {"icon": "database", "tone": "down", "href": "/configuracoes#dados", **copy})
    items[:0] = [{"icon": "landmark", "group": "prazo", "href": "/configuracoes#open-finance", **p} for p in conexoes.problems()]
    late = recurring.overdue(member)
    if late:
        names = list(dict.fromkeys(i["description"] for i in late))
        items.insert(0, {"icon": "calendar-clock", "tone": "down", "group": "prazo", "href": f"/contas/fixas?mes={late[0]['due_date'][:7]}",
                         "count": len(late), "title": plural(len(late), "conta fixa atrasada", "contas fixas atrasadas"),
                         "sub": ", ".join(names[:3]) + (" e outras" if len(names) > 3 else "")})
    ahead = upcoming.forecast(member)
    if ahead["has_accounts"] and ahead["negative_date"]:
        short = ahead["free"] < 0
        items.insert(0, {"icon": "calendar-clock", "tone": "down", "group": "prazo", "href": "/contas/proximos",
                         "title": f"Vão faltar {brl_whole(-ahead['free'])} " + ("antes do salário" if ahead["salary"] else "nos próximos 30 dias")
                         if short else f"O saldo fica negativo em {day_month(ahead['negative_date'])}",
                         "sub": f"O saldo fica negativo em {day_month(ahead['negative_date'])}" if short
                         else "O próximo salário não cobre tudo o que vence depois dele"})
    for rise in ahead["rises"]:
        items.append({"icon": "trending-up", "tone": "warn", "href": "/contas/proximos#aumentos", "rise_id": rise["id"],
                      "charges": _charges_url(rise["name"]),
                      "title": f"{rise['name']} subiu de {price(rise['old'], rise['currency'])} para {price(rise['new'], rise['currency'])}",
                      "sub": f"Desde {day_month(rise['since'])}. São {price(rise['yearly'], rise['currency'])} a mais por ano."})
    if budget["items"] and budget["at_risk"]:
        items.append({"icon": "wallet", "tone": "warn", "href": "/contas/orcamento", "count": budget["at_risk"],
                      "title": plural(budget["at_risk"], "meta de gasto", "metas de gasto") + " em risco",
                      "sub": "O ritmo do mês passa do limite"})
    if budget["items"] and budget["near_limit"]:
        near = [i["name"] for i in budget["items"] if i["state"] == "perto"]
        items.append({"icon": "wallet", "tone": "", "href": "/contas/orcamento", "count": budget["near_limit"],
                      "title": plural(budget["near_limit"], "meta de gasto", "metas de gasto") + " perto do limite",
                      "sub": ", ".join(near[:3]) + (" e outras" if len(near) > 3 else "")})
    items.extend(_ir_attention())
    stale = (kpis["stale_quotes"] or 0) + (kpis["missing_quotes"] or 0)
    if stale:
        items.append({"icon": "clock", "tone": "warn", "href": "/carteira", "count": stale,
                      "title": plural(stale, "ativo", "ativos") + " com cotação antiga",
                      "sub": "Sincronize para atualizar o mercado"})
    return items


def _ir_attention() -> list[dict[str, str]]:
    """Imposto de renda no Início: DARF da bolsa do mês passado, PGBL no fim do ano e a época da declaração."""
    today = analytics.date.today()

    def _load() -> list[dict[str, str]]:
        items: list[dict[str, str]] = []
        try:
            for member in household.members():
                rv = ir_renda_variavel.apurar(member["id"], today.year if today.month > 1 else today.year - 1, today)
                for darf in rv["darfs"]:
                    if darf["pago"] is None and darf["vencimento"] and darf["vencimento"] >= today.isoformat():
                        items.append({"icon": "receipt", "tone": "warn", "group": "prazo", "href": f"/imposto-de-renda/acoes?ano={darf['mes'][:4]}",
                                      "title": f"DARF de {brl(darf['darf'])} vence em {date_br(darf['vencimento'])}",
                                      "sub": f"Bolsa, {month_long(darf['mes'])}" + (f" · {member['name']}" if household.is_shared() else "")})
            if today.month >= 10:
                est = ir_estimador.estimar(household.PRIMARY_ID, today.year, hoje=today)
                prev = est["previdencia"]
                if est["tem_fontes"] and prev["ajuda"] and prev["falta"]:
                    items.append({"icon": "piggy-bank", "tone": "up", "group": "prazo", "href": "/imposto-de-renda#previdencia",
                                  "title": f"Faltam {brl(prev['falta'])} de PGBL para o limite",
                                  "sub": f"Aportar até 31/12 reduz o IR em cerca de {brl(prev['economia_completar'])}"})
            if 3 <= today.month <= 5:
                items.append({"icon": "file-text", "tone": "", "group": "prazo", "href": "/imposto-de-renda/declaracao",
                              "title": f"Declaração {today.year} aberta", "sub": "Veja o passo a passo ficha por ficha"})
        except Exception:  # noqa: BLE001 - o IR nunca pode derrubar o Início
            return []
        return items

    return list(db.cached(("ir_attention", today.isoformat()), _load))


def _welcome_steps() -> list[dict[str, object]]:
    """Primeiros passos da base vazia; cada um marca sozinho quando feito."""
    try:
        ai = any(c.get("conectado") for c in mcp_instalar.situacao())
    except Exception:  # noqa: BLE001 - a situação da IA nunca pode derrubar o Início
        ai = False
    return [
        {"icon": "upload", "href": "/importar", "done": False, "title": "Importe um extrato",
         "sub": "OFX ou CSV do banco, fatura do cartão ou planilhas da B3"},
        {"icon": "landmark", "href": "/configuracoes#open-finance", "done": bool(household.items()),
         "title": "Conecte o Open Finance", "sub": "Os bancos chegam sozinhos pelo Meu Pluggy"},
        {"icon": "sparkles", "href": "/configuracoes#ia", "done": ai, "title": "Conecte a IA",
         "sub": "Claude ou outro agente lê e organiza suas finanças"},
    ]


@app.get("/investimentos", response_class=HTMLResponse)
def investments_page(request: Request):
    """Resumo do hub Investimentos: quanto está investido, onde, e para onde vai o próximo aporte."""
    member = _member(request)
    book = analytics.get_book(member)
    assets = book.assets()
    kpis = book.portfolio_kpis(assets)
    series = book.series(full_history=True)
    fixed = sum(p["gross"] for p in book.fixed_income())
    pension_total = book.pension_at(book.today) or 0
    snap = targets.snapshot(book, assets)
    flow = analytics.cash_flow(analytics.cash_transactions(member=member) + book.yield_entries())
    suggested = targets.suggested_amount(flow)
    classes = [a for a in book.allocation(assets) if a["label"] != "Caixa"]
    total = sum(a["value"] for a in classes)
    for a in classes:
        a["pct"] = a["value"] / total if total else 0
    movers = sorted((a for a in assets if a["day_pct"] is not None and a["qty"] > 0), key=lambda a: -abs(a["day_pct"]))[:5]
    return _page(
        request, "investments.html", kpis=kpis, total=total, fixed=fixed, pension=pension_total, classes=classes,
        snap=snap, plan=targets.contribution_plan(snap, suggested) if snap["configured"] else [], suggested=suggested,
        movers=movers, has_assets=bool(total), frase=frases.investimentos(total, kpis["returns"]["12M"]),
        chart_series=[{"d": p["d"], "eq": p["eq"], "fi": p["fi"], "pv": p.get("pv") or 0} for p in series
                      if p["eq"] or p["fi"] or p.get("pv")],
    )


def _by_class(assets: list[dict]) -> list[dict]:
    """Ações, FIIs e ETFs por classe, em % do que está em renda variável."""
    totals: dict[str, int] = {}
    for a in assets:
        if a["value"]:
            totals[a["asset_class"]] = totals.get(a["asset_class"], 0) + a["value"]
    whole = sum(totals.values())
    return [{"label": k, "value": v, "pct": v / whole} for k, v in sorted(totals.items(), key=lambda i: -i[1])]


@app.get("/carteira", response_class=HTMLResponse)
def portfolio(request: Request, vista: str = ""):
    book = analytics.get_book(_member(request))
    assets = book.assets()
    kpis = book.portfolio_kpis(assets)
    series = book.series(full_history=True)
    held = [a for a in assets if a["qty"] > analytics.QTY_EPSILON]
    return _page(
        request, "portfolio.html", frase=frases.carteira(kpis["value"], kpis["unrealized"]), assets=held, closed_assets=[a for a in assets if a["qty"] <= analytics.QTY_EPSILON], kpis=kpis,
        allocation=_by_class(held),
        view_mode="fundamentos" if vista == "fundamentos" else "posicoes",
        fund=fundamentals.portfolio_fundamentals(assets), fund_alerts=fundamentals.alerts(),
        indicator_meta=fundamentals.INDICATORS, fund_synced=db.get_setting("fundamentals_synced_at"),
        chart_returns={
            "series": [{"d": p["d"], "r": p["r"]} for p in series if p["eq"] or p["r"]],
            **analytics.benchmark_payload(book),
        },
        chart_value=[{"d": p["d"], "eq": p["eq"], "cap": p["cap"]} for p in series if p["eq"] or p["cap"]],
        monthly=book.monthly_returns(months=None),
    )


ASSET_TABS = ("visao", "fundamentos", "resultados", "analises", "eventos")


@app.get("/ativo/{ticker}", response_class=HTMLResponse)
def asset_page(request: Request, ticker: str, aba: str = ""):
    normalized = normalize_ticker(ticker)
    book = analytics.get_book(_member(request))
    asset = next((a for a in book.assets() if a["ticker"] == normalized), None)
    if asset is None:
        raise HTTPException(status_code=404, detail="Ativo não encontrado na carteira.")
    history = book.asset_history(asset["iid"])
    ind = fundamentals.indicators(asset["iid"], asset["close"])
    quarters = ind["quarters"][-12:] if ind else []
    found = fundamentals.reports(asset["iid"], limit=50)
    return _page(
        request, "asset.html", asset=asset, events=history["events"], tab=aba if aba in ASSET_TABS else "visao",
        chart_price={"prices": history["prices"], "avg": asset["average_price"]},
        ind=ind, quarters=list(reversed(quarters[-8:])), indicator_meta=fundamentals.INDICATORS,
        fund_alerts=fundamentals.alerts(asset["iid"]), reports=found, analyses=fundamentals.reports_view(found),
        filings=fundamentals.filings(asset["iid"]), agent_metrics=fundamentals.agent_metrics(asset["iid"]),
        chart_quarters=[
            {"m": q["label"],
             "revenue": round(q["revenue"] * 100) if q.get("revenue") is not None else None,
             "net_income": round(q["net_income"] * 100) if q.get("net_income") is not None else None}
            for q in quarters
        ],
    )


@app.get("/metas", response_class=HTMLResponse)
def targets_page(request: Request, aporte: str = ""):
    member = _member(request)
    book = analytics.get_book(member)
    assets = book.assets()
    snap = targets.snapshot(book, assets)
    flow = analytics.cash_flow(analytics.cash_transactions(member=member) + book.yield_entries())
    suggested = targets.suggested_amount(flow)
    try:
        amount = pension.parse_amount(aporte, "o aporte", required=False) if aporte else suggested
    except ValueError as exc:
        _flash(request, "error", str(exc))
        amount = suggested
    return _page(
        request, "targets.html", snap=snap, plan=targets.contribution_plan(snap, amount or 0), amount=amount,
        frase=frases.metas(snap),
        suggested=suggested, recommendation=recommendations.get(), profile=investor_profile.load(member),
        horizons=investor_profile.HORIZONS, goals=investor_profile.GOALS,
    )


@app.post("/metas")
def save_targets(request: Request, csrf_token: str = Form(...), reserve: str = Form(""), fixed_pct: str = Form(""),
                 equity_pct: str = Form(""), intl_pct: str = Form(""), pension_in_fixed: str = Form(""),
                 use_household: str = Form("")):
    _check_csrf(request, csrf_token)
    member = _member(request)
    if use_household == "on" and member is not None:
        targets.clear(member)
        _flash(request, "success", "A visão deste titular voltou a usar as metas da casa.")
        return _redirect(request, "/metas")

    def pct_value(raw: str, label: str) -> float | None:
        text = raw.strip().replace("%", "").replace(",", ".")
        if not text:
            return None
        try:
            return float(text) / 100
        except ValueError as exc:
            raise ValueError(f"Percentual inválido para {label}: {raw}.") from exc

    try:
        targets.save(
            pension.parse_amount(reserve, "a reserva", required=False),
            pct_value(fixed_pct, "renda fixa"), pct_value(equity_pct, "renda variável"),
            pct_value(intl_pct, "internacional"), pension_in_fixed == "on", member=member,
        )
        who = household.member(member)
        _flash(request, "success", f"Metas de {who['name']} salvas." if who else "Metas salvas.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/metas")


@app.post("/metas/perfil")
def save_investor_profile(request: Request, csrf_token: str = Form(...), horizon: str = Form(""), goal: str = Form(""),
                          use_household: str = Form("")):
    _check_csrf(request, csrf_token)
    member = _member(request)
    if use_household == "on" and member is not None:
        investor_profile.clear(member)
        _flash(request, "success", "A visão deste titular voltou a usar o horizonte da casa.")
        return _redirect(request, "/metas")
    try:
        investor_profile.save(horizon, goal, member)
        _flash(request, "success", "Horizonte e objetivo salvos.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/metas")


@app.post("/metas/regiao")
def save_region(request: Request, csrf_token: str = Form(...), ticker: str = Form(...), region: str = Form("")):
    _check_csrf(request, csrf_token)
    try:
        targets.set_region(ticker, region or None)
        _flash(request, "success", f"{ticker}: exposição {region or 'automática'}.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/metas#exposicao")


@app.get("/revisar", response_class=HTMLResponse)
def review_page(request: Request):
    """Tudo o que pede um olhar: a mesma lista do Início, com o caminho para resolver cada item."""
    items = _inbox(_member(request))["items"]
    advice = budgets.latest_advice() if any(i.get("group") == "ia" for i in items) else None
    groups = [(title, [{**i, "action": _review_action(i["href"])} for i in items if i.get("group", "conferir") == key])
              for key, title in (("prazo", "Com prazo"), ("conferir", "Para conferir"), ("ia", "Sugestões da IA"))]
    return _page(request, "review.html", attention=items, groups=[g for g in groups if g[1]], frase=frases.revisar(items),
                 advice=[i for i in advice["items"] if i["applicable"]] if advice else [])


REVIEW_ACTIONS = [  # o texto do botão pelo destino; o primeiro que casar vale
    ("/contas/fixas", "Ver contas"), ("/contas/proximos", "Ver os dias"), ("/contas/orcamento", "Ver metas"),
    ("/conciliacao#avisos", "Ver avisos"), ("/conciliacao", "Conferir"), ("/carteira", "Ver ativos"),
    ("/imposto-de-renda/acoes", "Ver DARF"), ("/imposto-de-renda#previdencia", "Simular"),
    ("/imposto-de-renda/declaracao", "Começar"), ("/configuracoes#dados", "Ver backup"),
    ("/configuracoes#open-finance", "Ver conexão"),
]


def _review_action(href: str) -> str:
    return next((text for start, text in REVIEW_ACTIONS if href.startswith(start)), "Ver")


@app.get("/buscar", response_class=HTMLResponse)
def search_page(request: Request, q: str = ""):
    """Busca geral: a lupa de toda tela (e Ctrl+K) termina aqui. Tudo é procurado na base local."""
    return _page(request, "search.html", result=busca.buscar(q, _member(request)))


@app.get("/recomendacoes", response_class=HTMLResponse)
def recommendations_page(request: Request, id: int | None = None):
    book = analytics.get_book(_member(request))
    assets = book.assets()
    current = recommendations.get(id)
    weights = {a["ticker"]: a["weight"] or 0 for a in assets if a["qty"] > 0}
    if current:
        for portfolio in current["portfolios"]:
            portfolio["compare"] = recommendations.compare_with_holdings(portfolio, weights)
    advice = budgets.latest_advice()
    return _page(
        request, "recommendations.html", current=current,
        frase=frases.sugestoes(sum(1 for i in advice["items"] if i["applicable"]) if advice else 0, bool(advice or current)), history=recommendations.history(), weights=weights,
        advice=advice, advice_history=budgets.advice_history(),
        budget=budgets.status(analytics.cash_transactions()),
        held={a["ticker"] for a in assets if a["qty"] > 0}, labels=recommendations.ACTION_LABELS,
        snap=targets.snapshot(book, assets),
    )


@app.get("/analises", response_class=HTMLResponse)
def reports_page(request: Request, ticker: str = "", tipo: str = ""):
    iid = None
    if ticker:
        found = db.rows("SELECT id FROM instrument WHERE ticker = ?", (ticker.upper(),))
        iid = int(found[0][0]) if found else -1
    return _page(
        request, "reports.html", reports=fundamentals.reports(iid, limit=300, subject_type=tipo or None),
        ticker=ticker.upper(), tipo=tipo, subject_types=fundamentals.SUBJECT_TYPES,
    )


@app.get("/analises/{report_id}", response_class=HTMLResponse)
def report_page(request: Request, report_id: int):
    found = fundamentals.reports(report_id=report_id, limit=1)
    if not found:
        raise HTTPException(status_code=404, detail="Relatório não encontrado.")
    report = found[0]
    siblings = fundamentals.reports(report["instrument_id"], limit=50) if report["instrument_id"] else []
    return _page(request, "report.html", report=report, siblings=siblings)


@app.post("/fundamentos/atualizar")
def fundamentals_sync(request: Request, csrf_token: str = Form(...)):
    _check_csrf(request, csrf_token)
    if blocked := _demo_blocked(request, "atualizar os balanços da CVM", "/carteira"):
        return blocked
    try:
        result = fundamentals.sync_fundamentals()
        _flash(request, "success", result["message"])
    except fundamentals.FundamentalsError as exc:
        _flash(request, "error", f"Fundamentos: {exc}")
    return _redirect(request, "/carteira")


@app.post("/alertas/resolver")
def alert_resolve(request: Request, csrf_token: str = Form(...), alert_id: int = Form(...), back: str = Form("/carteira")):
    _check_csrf(request, csrf_token)
    fundamentals.resolve_alert(alert_id)
    _flash(request, "success", "Aviso marcado como visto.")
    return _redirect(request, back if back.startswith("/") and not back.startswith("//") else "/carteira")


@app.get("/renda-fixa", response_class=HTMLResponse)
def fixed_income_page(request: Request):
    book = analytics.get_book(_member(request))
    products = book.fixed_income()
    by_type: dict[str, int] = {}
    for p in products:
        by_type[p["product_type"]] = by_type.get(p["product_type"], 0) + p["gross"]
    total = sum(by_type.values())
    known = [p for p in products if p["invested"]]
    invested = sum(p["invested"] for p in known)
    gain = sum(p["gain"] for p in known)
    upcoming = sorted(
        (p for p in products if p["days_to_maturity"] is not None and p["days_to_maturity"] >= 0),
        key=lambda p: p["days_to_maturity"],
    )
    return _page(
        request, "fixed_income.html", products=products,
        frase=frases.renda_fixa(total, gain if known else None, upcoming[0]["maturity"] if upcoming else None),
        reports=fundamentals.reports(subject_type="renda_fixa", limit=30),
        allocation=[{"label": k, "value": v, "pct": v / total} for k, v in sorted(by_type.items(), key=lambda i: -i[1])],
        totals={
            "gross": total, "net": sum(p["net"] or p["gross"] for p in products),
            "invested": invested if known else None, "gain": gain if known else None,
            "gain_pct": analytics._pct(gain, invested) if known else None,
            "next": upcoming[0] if upcoming else None, "count": len(products),
        },
    )


@app.get("/rendimentos", response_class=HTMLResponse)
def income_page(request: Request):
    member = _member(request)
    book = analytics.get_book(member)
    transactions = analytics.cash_transactions(member=member)
    credits = analytics.dividend_credits(transactions, member)
    yields = book.yield_by_month()
    year_ago = analytics._shift(book.today, 365)
    months: dict[str, dict[str, int]] = {}
    for c in credits:
        months.setdefault(c["d"][:7], {"prov": 0, "cdi": 0})["prov"] += c["amount"]
    for y in yields:
        months.setdefault(y["m"], {"prov": 0, "cdi": 0})["cdi"] += y["cents"]
    chart = [{"m": m, **v} for m, v in sorted(months.items())]
    first_month = analytics.month_start(11)[:7]
    prov_12m = sum(c["amount"] for c in credits if c["d"] > year_ago)
    cdi_12m = sum(y["cents"] for y in yields if y["m"] >= first_month)
    measured_12m = sum(y["cents"] for y in yields if y["m"] >= first_month and y["measured"])
    by_asset: dict[str, int] = {}
    for c in credits:
        if c["d"] > year_ago:
            label = c["ticker"] or ("Aplicação automática" if "aplic" in c["description"].lower() else "Sem ativo identificado")
            by_asset[label] = by_asset.get(label, 0) + c["amount"]
    total_assets = sum(by_asset.values())
    accounts = [
        {"name": name, "pct": s["cdi_pct"], "pct_text": f"{s['cdi_pct']:g}", "balance": s["values"][-1],
         "institution": s["institution"]}
        for name, s in book.balance_series.items() if s["type"] == "BANK"
    ]
    last_rate = book.cdi[book.cdi_dates[-1]] if book.cdi_dates else None
    per_day = sum(a["balance"] * (last_rate or 0) / 100 * a["pct"] / 100 for a in accounts if a["balance"] > 0)
    return _page(
        request, "income.html", frase=frases.proventos(prov_12m + cdi_12m, (prov_12m + cdi_12m) // 12), credits=credits[:300], yields=list(reversed(yields)), chart=chart,
        accounts=accounts, checks=list(reversed(book.yield_checks))[:12],
        by_asset=[{"label": k, "value": v, "pct": v / total_assets}
                  for k, v in sorted(by_asset.items(), key=lambda i: -i[1]) if total_assets],
        kpis={
            "passive_12m": prov_12m + cdi_12m, "monthly_avg": (prov_12m + cdi_12m) // 12,
            "prov_12m": prov_12m, "cdi_12m": cdi_12m, "measured_share": analytics._pct(measured_12m, cdi_12m),
            "per_day": int(per_day), "per_month": int(per_day * 21),
            "cdi_rate": last_rate, "cdi_date": book.cdi_dates[-1] if book.cdi_dates else None,
            "cdi_annual": (1 + last_rate / 100) ** 252 - 1 if last_rate else None,
        },
    )


@app.post("/rendimentos/config")
async def save_income_config(request: Request):
    form = await request.form()
    _check_csrf(request, str(form.get("csrf_token", "")))
    saved = 0
    for key, value in form.items():
        if not key.startswith("pct:"):
            continue
        text = str(value).strip().replace("%", "").replace(",", ".")
        try:
            pct_value = float(text) if text else 0.0
        except ValueError:
            _flash(request, "error", f"Percentual inválido para {key[4:]}: {value}.")
            continue
        if not 0 <= pct_value <= 300:
            _flash(request, "error", f"{key[4:]}: use um percentual entre 0 e 300% do CDI.")
            continue
        db.set_setting("cdi_pct:" + key[4:], f"{pct_value:g}")
        saved += 1
    if saved:
        _flash(request, "success", "Percentuais do CDI salvos.")
    return _redirect(request, "/rendimentos")


@app.get("/previdencia", response_class=HTMLResponse)
def pension_page(request: Request):
    member = _member(request)
    book = analytics.get_book(member)
    year = analytics.date.today().year
    ir_member = member if member is not None else household.PRIMARY_ID
    estimate = ir_estimador.estimar(ir_member, year)
    summary = book.pension()
    return _page(
        request, "pension.html", summary=summary,
        frase=frases.previdencia(summary["total"], summary["gain"], summary["as_of"]) if summary["plans"] else None, entries=pension.entries(), plans=pension.plans(),
        plan_types=pension.PLAN_TYPES, regimes=pension.TAX_REGIMES, today=analytics.date.today().isoformat(),
        contributions=ir_estimador.aportes(member, year), suggestions=ir_estimador.sugestoes_aporte(member, year),
        pgbl=estimate["previdencia"], pgbl_sources=estimate["tem_fontes"], year=year,
        ir_member_name=next((m["name"] for m in household.members() if m["id"] == ir_member), ""),
    )


@app.post("/previdencia")
async def save_pension(request: Request):
    form = await request.form()
    _check_csrf(request, str(form.get("csrf_token", "")))
    try:
        name = pension.save_entry({key: str(value) for key, value in form.items()})
        _flash(request, "success", f"Saldo de {name} registrado.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/previdencia")


@app.post("/previdencia/excluir")
def delete_pension(request: Request, csrf_token: str = Form(...), entry_id: int = Form(...)):
    _check_csrf(request, csrf_token)
    pension.delete_entry(entry_id)
    _flash(request, "success", "Lançamento excluído.")
    return _redirect(request, "/previdencia")


@app.post("/previdencia/aporte")
async def save_pension_contribution(request: Request):
    form = await request.form()
    _check_csrf(request, str(form.get("csrf_token", "")))
    try:
        result = ir_estimador.registrar_aporte(
            str(form.get("product_key") or ""), str(form.get("paid_on") or ""),
            pension.parse_amount(str(form.get("amount") or ""), "o valor do aporte") or 0,
            str(form.get("payer") or "participante"), bool(form.get("payroll")),
            repetir_ate_dezembro=bool(form.get("repeat")))
        quem = "da empresa" if result["pagador"] == "empresa" else "seu"
        _flash(request, "success", f"{plural(result['aportes'], 'aporte', 'aportes')} {quem} em {result['plano']} registrado(s).")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, _local_path(str(form.get("back") or ""), "/previdencia"))


@app.post("/previdencia/aporte/excluir")
def delete_pension_contribution(request: Request, csrf_token: str = Form(...), aporte_id: int = Form(...),
                                back: str = Form("/previdencia")):
    _check_csrf(request, csrf_token)
    ir_estimador.remover_aporte(aporte_id)
    _flash(request, "success", "Aporte excluído.")
    return _redirect(request, _local_path(back, "/previdencia"))


# ---------------------------------------------------------------- imposto de renda

def _ir_member(request: Request) -> int:
    """O IR é por pessoa: na visão da casa, vale o titular principal."""
    member = _member(request)
    return member if member is not None else household.PRIMARY_ID


def _ir_year(raw: str, default: int | None = None) -> int:
    today = analytics.date.today()
    try:
        year = int(raw)
    except (TypeError, ValueError):
        return default or today.year
    return year if 2020 <= year <= today.year + 1 else (default or today.year)


def _ir_common(request: Request, ano: int, tab: str) -> dict[str, object]:
    member = _ir_member(request)
    years = sorted(set(ir_parametros.anos()) | {ano, analytics.date.today().year})
    return {
        "ir_tab": tab, "ano": ano, "anos": years, "ir_member": member,
        "ir_member_name": next((m["name"] for m in household.members() if m["id"] == member), ""),
        "ir_house_view": household.is_shared() and _member(request) is None,
        "ir_alert": ir_parametros.alerta_calendario(), "ir_params": ir_parametros.para(ano),
        "ir_projected": ir_parametros.projetado(ano),
    }


def _ir_who(common: dict[str, object]) -> str | None:
    """O nome entra na frase só quando a casa tem mais de um titular: o imposto é por pessoa."""
    return str(common["ir_member_name"]) if household.is_shared() else None


def _cents_field(form, key: str, label: str, required: bool = False) -> int | None:
    return pension.parse_amount(str(form.get(key) or ""), label, required=required)


@app.get("/imposto-de-renda", response_class=HTMLResponse)
def ir_estimate_page(request: Request, ano: str = "", pgbl_extra: str = ""):
    common = _ir_common(request, _ir_year(ano), "estimativa")
    member, year = common["ir_member"], common["ano"]
    try:
        extra = pension.parse_amount(pgbl_extra, "o aporte simulado", required=False) or 0
    except ValueError:
        extra = 0
    estimate = ir_estimador.estimar(member, year, extra)
    return _page(
        request, "ir_estimate.html", **common, est=estimate, frase=frases.imposto(estimate, _ir_who(common)), sources=ir_estimador.fontes(member, year),
        dependents=ir_estimador.dependentes(member, year), profile=ir_estimador.perfil(member, year),
        source_kinds=ir_estimador.TIPOS_FONTE, regimes=ir_estimador.REGIMES_PJ, kinships=ir_estimador.PARENTESCOS,
        previous_sources=bool(ir_estimador.fontes(member, year - 1)), pgbl_extra=extra,
    )


@app.get("/imposto-de-renda/acoes", response_class=HTMLResponse)
def ir_stocks_page(request: Request, ano: str = ""):
    common = _ir_common(request, _ir_year(ano), "acoes")
    result = ir_renda_variavel.apurar(common["ir_member"], common["ano"])
    return _page(request, "ir_stocks.html", **common, frase=frases.imposto_bolsa(result, common["ano"]), rv=result, classes=ir_renda_variavel.CLASSES,
                 groups=ir_renda_variavel.GRUPO_NOMES, info=ir_renda_variavel.informacoes(common["ir_member"]))


@app.get("/imposto-de-renda/deducoes", response_class=HTMLResponse)
def ir_deductions_page(request: Request, ano: str = ""):
    common = _ir_common(request, _ir_year(ano), "deducoes")
    member, year = common["ir_member"], common["ano"]
    deductions = ir_estimador.deducoes(member, year)
    estimate = ir_estimador.estimar(member, year)
    totals: dict[str, int] = {}
    for item in deductions["itens"]:
        totals[item["tipo"]] = totals.get(item["tipo"], 0) + item["conta"]
    return _page(
        request, "ir_deductions.html", **common, ded=deductions, est=estimate, totals=totals,
        frase=frases.deducoes(estimate, totals, year),
        kinds=ir_estimador.TIPOS_DEDUCAO, health_kinds=ir_estimador.SUBTIPOS_SAUDE,
        dependents=ir_estimador.dependentes(member, year), categories=_spend_categories(),
        grouped=ir_estimador.por_prestador(deductions["itens"]),
        today=analytics.date.today().isoformat(),
    )


@app.get("/imposto-de-renda/declaracao", response_class=HTMLResponse)
def ir_declaration_page(request: Request, ano: str = ""):
    common = _ir_common(request, _ir_year(ano, analytics.date.today().year - 1), "declaracao")
    dec = ir_declaracao.montar(common["ir_member"], common["ano"])
    return _page(request, "ir_declaration.html", **common, dec=dec, frase=frases.declaracao(dec))


def _ir_back(request: Request, form, default: str = "/imposto-de-renda") -> RedirectResponse:
    return _redirect(request, _local_path(str(form.get("back") or ""), default))


@app.post("/imposto-de-renda/fonte")
async def ir_save_source(request: Request):
    form = await request.form()
    _check_csrf(request, str(form.get("csrf_token", "")))
    year = _ir_year(str(form.get("ano") or ""))
    try:
        kind = str(form.get("kind") or "clt")
        source_id = int(form.get("source_id") or 0) or None
        ir_estimador.salvar_fonte(_ir_member(request), year, {
            "kind": kind, "payer": form.get("payer"), "payer_doc": form.get("payer_doc"),
            "gross_monthly_cents": _cents_field(form, "gross", "o valor bruto mensal", True),
            "first_month": form.get("first_month") or 1, "last_month": form.get("last_month") or 12,
            "thirteenth": bool(form.get("thirteenth")), "vacation_month": form.get("vacation_month") or None,
            "inss_monthly_cents": _cents_field(form, "inss", "o INSS"), "irrf_year_cents": _cents_field(form, "irrf", "o IRRF"),
            "payroll_deductions_monthly_cents": _cents_field(form, "payroll", "a pensão em folha") or 0,
            "pj_revenue_monthly_cents": _cents_field(form, "revenue", "o faturamento"), "pj_regime": form.get("regime") or None,
            "pj_profit_monthly_cents": _cents_field(form, "profit", "o lucro distribuído"),
        }, source_id)
        _flash(request, "success", "Fonte de renda salva.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _ir_back(request, form, f"/imposto-de-renda?ano={year}")


@app.post("/imposto-de-renda/fonte/excluir")
def ir_delete_source(request: Request, csrf_token: str = Form(...), source_id: int = Form(...), ano: str = Form("")):
    _check_csrf(request, csrf_token)
    ir_estimador.remover_fonte(_ir_member(request), source_id)
    _flash(request, "success", "Fonte de renda excluída.")
    return _redirect(request, f"/imposto-de-renda?ano={_ir_year(ano)}")


@app.post("/imposto-de-renda/copiar")
def ir_copy_profile(request: Request, csrf_token: str = Form(...), ano: str = Form("")):
    _check_csrf(request, csrf_token)
    year = _ir_year(ano)
    try:
        n = ir_estimador.copiar_perfil(_ir_member(request), year - 1, year)
        _flash(request, "success", f"{plural(n, 'fonte copiada', 'fontes copiadas')} de {year - 1}. Confira os valores de {year}.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, f"/imposto-de-renda?ano={year}")


@app.post("/imposto-de-renda/dependente")
def ir_save_dependent(request: Request, csrf_token: str = Form(...), ano: str = Form(""), name: str = Form(""),
                      kinship: str = Form("filho"), birth_year: str = Form(""), remove_id: str = Form("")):
    _check_csrf(request, csrf_token)
    year = _ir_year(ano)
    try:
        if remove_id:
            ir_estimador.remover_dependente(_ir_member(request), int(remove_id))
            _flash(request, "success", "Dependente removido.")
        else:
            ir_estimador.salvar_dependente(_ir_member(request), year, name, kinship, int(birth_year) if birth_year.isdigit() else None)
            _flash(request, "success", f"{name.strip()} incluído como dependente.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, f"/imposto-de-renda?ano={year}#dependentes")


@app.post("/imposto-de-renda/previdencia-oficial")
def ir_official_pension(request: Request, csrf_token: str = Form(...), ano: str = Form(""), value: str = Form("auto")):
    _check_csrf(request, csrf_token)
    year = _ir_year(ano)
    ir_estimador.definir_perfil(_ir_member(request), year, None if value == "auto" else value == "sim")
    _flash(request, "success", "Previdência oficial atualizada.")
    return _redirect(request, f"/imposto-de-renda?ano={year}#previdencia")


@app.post("/imposto-de-renda/categoria")
def ir_category_kind(request: Request, csrf_token: str = Form(...), category: str = Form(...), kind: str = Form(""),
                     ano: str = Form("")):
    _check_csrf(request, csrf_token)
    try:
        ir_estimador.definir_categoria(category, kind or None)
        _flash(request, "success", f"{category}: " + (f"conta como {ir_estimador.TIPOS_DEDUCAO[kind].lower()}." if kind
                                                       else "não conta mais como dedução."))
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, f"/imposto-de-renda/deducoes?ano={_ir_year(ano)}")


@app.post("/imposto-de-renda/deducao")
async def ir_mark_deduction(request: Request):
    form = await request.form()
    _check_csrf(request, str(form.get("csrf_token", "")))
    year = _ir_year(str(form.get("ano") or ""))
    try:
        ids = [int(v) for v in form.getlist("transaction_id") if str(v).isdigit()]
        kind = str(form.get("kind") or "")
        if kind == "categoria":
            ir_estimador.desmarcar_lancamentos(ids)
        else:
            ir_estimador.marcar_lancamentos(
                ids, kind, str(form.get("beneficiary") or "titular"), str(form.get("provider") or "") or None,
                str(form.get("provider_doc") or "") or None, str(form.get("subkind") or "") or None,
                _cents_field(form, "reimbursed", "o reembolso") or 0)
        _flash(request, "success", "Dedução atualizada.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, f"/imposto-de-renda/deducoes?ano={year}")


@app.post("/imposto-de-renda/deducao/manual")
async def ir_manual_deduction(request: Request):
    form = await request.form()
    _check_csrf(request, str(form.get("csrf_token", "")))
    year = _ir_year(str(form.get("ano") or ""))
    try:
        ir_estimador.adicionar_manual(_ir_member(request), {
            "kind": form.get("kind"), "paid_on": form.get("paid_on"), "provider_name": form.get("provider"),
            "provider_doc": form.get("provider_doc"), "beneficiary": form.get("beneficiary"), "subkind": form.get("subkind"),
            "amount_cents": _cents_field(form, "amount", "o valor pago", True),
            "reimbursed_cents": _cents_field(form, "reimbursed", "o reembolso") or 0, "note": form.get("note")})
        _flash(request, "success", "Despesa dedutível incluída.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, f"/imposto-de-renda/deducoes?ano={year}")


@app.post("/imposto-de-renda/deducao/manual/excluir")
def ir_delete_manual_deduction(request: Request, csrf_token: str = Form(...), deduction_id: int = Form(...),
                               ano: str = Form("")):
    _check_csrf(request, csrf_token)
    ir_estimador.remover_manual(_ir_member(request), deduction_id)
    _flash(request, "success", "Despesa excluída.")
    return _redirect(request, f"/imposto-de-renda/deducoes?ano={_ir_year(ano)}")


@app.post("/imposto-de-renda/pendencia")
async def ir_resolve_pending(request: Request):
    form = await request.form()
    _check_csrf(request, str(form.get("csrf_token", "")))
    year = _ir_year(str(form.get("ano") or ""))
    member = _ir_member(request)
    kind = str(form.get("kind") or "")
    try:
        if kind == "classe":
            ir_renda_variavel.definir_classe(str(form.get("ticker") or ""), str(form.get("tax_class") or "") or None)
        elif kind == "prejuizo_anterior":
            for group in ir_renda_variavel.GRUPOS:
                ir_renda_variavel.informar(member, kind, _cents_field(form, f"loss_{group}", "o prejuízo") or 0,
                                           period=str(form.get("period") or year), grupo=group)
        elif kind == "remover":
            ir_renda_variavel.remover_informacao(member, int(form.get("info_id") or 0))
        elif kind in {"custo_bonificacao", "irrf", "taxa", "darf_pago"}:
            ir_renda_variavel.informar(
                member, kind, _cents_field(form, "amount", "o valor", True) or 0, period=str(form.get("period") or ""),
                grupo=str(form.get("group") or ""), conta=str(form.get("account") or ""),
                ref_id=int(form.get("ref_id") or 0), pago_em=str(form.get("paid_on") or "") or None)
        else:
            raise ValueError("Pendência desconhecida.")
        _flash(request, "success", "Informação registrada. A apuração foi refeita.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, f"/imposto-de-renda/acoes?ano={year}")


def _spend_categories() -> list[str]:
    return [c for c in spending.known_categories()
            if c not in INTERNAL_CATEGORIES and (c not in INCOME_CATEGORIES or c in ("Outros", "Pix e transferências"))]


def _chosen_month(flow: list[dict], raw: str) -> tuple[str, list[str]]:
    """Mês do seletor de Gastos: um dos meses com movimento (padrão: o corrente)."""
    current = analytics.month_start(0)[:7]
    months = sorted({row["m"] for row in flow} | {current})
    return (raw if raw in months else current), months


@app.get("/contas", response_class=HTMLResponse)
def accounts_page(request: Request, mes: str = ""):
    """Gastos › Resumo: quanto já foi no mês, contra o orçamento, por categoria e o que mudou."""
    member = _member(request)
    book = analytics.get_book(member)
    transactions = analytics.cash_transactions(member=member)
    house = _household_transactions(member, transactions)
    flow = analytics.cash_flow(transactions + book.yield_entries(), months=None)
    month, months = _chosen_month(flow, mes)
    current = month == analytics.month_start(0)[:7]
    year, number = (int(x) for x in month.split("-"))
    last_day = analytics.date(year, number, calendar.monthrange(year, number)[1])
    budget = budgets.status(house, today=None if current else last_day)
    month_tx = [t for t in transactions if t["transaction_date"][:7] == month]
    by_month = {row["m"]: row for row in flow}
    index = months.index(month)
    previous = months[index - 1] if index > 0 else None
    now, before = by_month.get(month), by_month.get(previous) if previous else None
    return _page(
        request, "accounts.html", accounts=book.accounts(), month=month, current=current,
        frase=frases.gastos(month, current, budget, now["out"] if now else 0, before["out"] if before else None, previous,
                            da_casa=member is not None),
        prev_month=previous, next_month=months[index + 1] if index + 1 < len(months) else None,
        month_flow=now,
        categories=analytics.spending_by_category(month_tx, month + "-01"), budget=budget,
        trends=spending.category_trends(transactions), chart_flow=[r for r in flow if r["m"] <= month],
        has_data=bool(transactions or book.accounts()),
    )


@app.get("/contas/relatorio", response_class=HTMLResponse)
def export_report(request: Request, periodo: str = "mes", ref: str = "", enviado: str = "", mascarar: str = "",
                  extrato: str = "", baixar: str = ""):
    """Relatório do período num HTML só. Sem o formulário (enviado), mascara e traz o extrato, como o padrão."""
    try:
        data = relatorio.montar(periodo, ref or None, _member(request),
                                mascarar=mascarar == "1" if enviado else True, extrato=extrato == "1" if enviado else True)
    except ValueError as exc:
        _flash(request, "error", str(exc))
        return _redirect(request, "/contas")
    nonce = secrets.token_urlsafe(16)
    response = HTMLResponse(relatorio.renderizar(data, nonce))
    response.headers["Content-Security-Policy"] = relatorio.csp(nonce)
    if baixar == "1":
        response.headers["Content-Disposition"] = f'attachment; filename="{relatorio.nome_arquivo(data["periodo"])}"'
    return response


def _attachments_by_tx(tx_list: list[dict]) -> dict[int, list[dict]]:
    if not tx_list or not any(t.get("attachment_count") for t in tx_list):
        return {}
    ids = [int(t["id"]) for t in tx_list if t.get("attachment_count")]
    marks = ",".join("?" * len(ids))
    out: dict[int, list[dict]] = {}
    for r in db.rows(
        f"SELECT id, transaction_id, filename, mime_type, size_bytes FROM transaction_attachment "
        f"WHERE deleted_at IS NULL AND transaction_id IN ({marks}) ORDER BY id DESC",
        tuple(ids),
    ):
        out.setdefault(int(r["transaction_id"]), []).append(dict(r))
    return out


def _transaction_filters(params) -> tuple[dict[str, str], dict[str, object]]:
    """Filtros da URL: como foram digitados (para o formulário e os links) e prontos para filter_transactions.
    Data ou valor inválido é ignorado, para um endereço antigo ou editado à mão não derrubar a tela."""
    typed = {k: str(params.get(k, "")).strip()[:120] for k in ("busca", "categoria", "conta", "de", "ate", "minimo", "maximo")}
    for key in ("de", "ate"):
        try:
            typed[key] = date.fromisoformat(typed[key]).isoformat() if typed[key] else ""
        except ValueError:
            typed[key] = ""
    limits: dict[str, int | None] = {}
    for key in ("minimo", "maximo"):
        try:
            limits[key] = pension.parse_amount(typed[key], "o valor", required=False)
        except ValueError:
            typed[key], limits[key] = "", None
    return typed, {
        "search": typed["busca"], "category": typed["categoria"], "account": typed["conta"], "start": typed["de"],
        "end": typed["ate"], "minimum": limits["minimo"], "maximum": limits["maximo"],
    }


@app.get("/contas/lancamentos", response_class=HTMLResponse)
def transactions_page(request: Request, todos: str = "", ignorados: str = ""):
    """Gastos › Lançamentos: busca e filtros no histórico inteiro; lista por dia, seleção em lote e painel lateral."""
    member = _member(request)
    show_ignored = ignorados == "1"
    typed, wanted = _transaction_filters(request.query_params)
    everything = analytics.cash_transactions(member=member, include_ignored=show_ignored)
    found = tx_service.filter_transactions(everything, **wanted)
    shown = found[:3000 if todos else 150]
    active = {k: v for k, v in typed.items() if v}

    def url(path: str = "/contas/lancamentos", **changes: str) -> str:
        query = {**active, **({"ignorados": "1"} if show_ignored else {}), **changes}
        query = {k: v for k, v in query.items() if v}
        return path + ("?" + urlencode(query) if query else "")

    return _page(
        request, "transactions.html", transactions=shown, total=len(found), has_transactions=bool(everything),
        filters=typed, active_filters=active, list_url=url, all_shown=bool(todos),
        categories=sorted({t["category"] for t in everything if t["category"]}, key=spending.normalize),
        accounts=sorted({t["account_name"] for t in everything}, key=spending.normalize),
        category_groups=spending.category_groups(),
        show_ignored=show_ignored,
        cash_accounts=tx_service.cash_accounts(member=member),
        desc_suggestions=tx_service.description_suggestions(limit=40),
        attachments_by_tx=_attachments_by_tx(shown),
        today=date.today().isoformat(),
    )


@app.post("/contas/lancamentos/novo")
def create_manual_transaction(
    request: Request,
    csrf_token: str = Form(...),
    account_id: str = Form("dinheiro"),
    transaction_date: str = Form(...),
    description: str = Form(...),
    amount: str = Form(...),
    kind: str = Form("out"),
    category: str = Form(""),
    note: str = Form(""),
    exclude_from_pnl: str = Form(""),
    back: str = Form("/contas/lancamentos"),
):
    _check_csrf(request, csrf_token)
    try:
        cents = pension.parse_amount(amount, "o valor")
        signed = -abs(cents) if kind == "out" else abs(cents)
        created = tx_service.create_transaction(
            account_id=account_id,
            transaction_date=transaction_date,
            description=description,
            amount_cents=signed,
            category=category or None,
            note=note or None,
            exclude_from_pnl=exclude_from_pnl == "on",
            member=_member(request),
        )
        _flash(request, "success", f"Lançamento \"{created['description']}\" registrado ({brl(abs(created['amount_cents']))}).")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, _local_path(back, "/contas/lancamentos"))


@app.post("/contas/lancamentos/editar")
def edit_transaction(
    request: Request,
    csrf_token: str = Form(...),
    transaction_id: int = Form(...),
    transaction_date: str = Form(""),
    description: str = Form(""),
    amount: str = Form(""),
    kind: str = Form(""),
    category: str = Form(""),
    create_rule: str = Form(""),
    note: str = Form(""),
    is_ignored: str = Form(""),
    exclude_from_pnl: str = Form(""),
    back: str = Form("/contas/lancamentos"),
):
    _check_csrf(request, csrf_token)
    try:
        signed_cents = None
        if amount.strip():
            cents = pension.parse_amount(amount, "o valor")
            signed_cents = -abs(cents) if kind == "out" else abs(cents) if kind == "in" else cents
        updated = tx_service.update_transaction(
            transaction_id,
            transaction_date=transaction_date.strip() or None,
            description=description.strip() or None,
            amount_cents=signed_cents,
            category=category,
            note=note,
            is_ignored=is_ignored == "on",
            exclude_from_pnl=exclude_from_pnl == "on",
        )
        if create_rule == "on" and category.strip() and updated["description"]:
            rule = spending.add_rule(updated["description"].split("|")[0], category)
            _flash(request, "success", f"Salvo e regra criada: '{rule['pattern']}' → {rule['category']} ({rule['matches']} lançamento(s)).")
        elif category.strip():
            _flash(request, "success", f"Categoria alterada para {category.strip()}.")
        else:
            _flash(request, "success", "Lançamento atualizado.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, _local_path(back, "/contas/lancamentos"))


@app.post("/contas/lancamentos/excluir")
def delete_manual_transaction(
    request: Request,
    csrf_token: str = Form(...),
    transaction_id: int = Form(...),
    back: str = Form("/contas/lancamentos"),
):
    _check_csrf(request, csrf_token)
    try:
        r = tx_service.delete_transaction(transaction_id)
        if r["excluido"]:
            _flash(request, "success", f"Lançamento \"{r['descricao']}\" excluído.")
        else:
            _flash(request, "warning", "Lançamento já estava excluído.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, _local_path(back, "/contas/lancamentos"))


@app.get("/contas/lancamentos/{tx_id}/reembolso", response_class=HTMLResponse)
def refund_page(request: Request, tx_id: str, busca: str = "", voltar: str = "/contas/lancamentos"):
    """Liga um reembolso à compra (a partir de qualquer um dos dois lados) ou desfaz a ligação."""
    back = _local_path(voltar, "/contas/lancamentos")
    try:
        if not tx_id.isdigit():
            raise ValueError("Lançamento não encontrado.")
        t = refunds.get(int(tx_id))
    except ValueError as exc:
        _flash(request, "error", str(exc))
        return _redirect(request, back)
    search = busca.strip()[:120]
    can_add = refunds.can_link(t) and bool(t["net_cents"])
    return _page(
        request, "refund.html", t=t, back=back, search=search, is_refund=t["amount_cents"] > 0, can_add=can_add,
        links=t.get("refund_of") or t.get("refunds") or [],
        candidates=refunds.candidates(t, search) if can_add else [],
    )


@app.post("/contas/lancamentos/{tx_id}/reembolso")
def save_refund(
    request: Request,
    tx_id: int,
    csrf_token: str = Form(...),
    other_id: int = Form(...),
    action: str = Form("ligar"),
    voltar: str = Form("/contas/lancamentos"),
):
    _check_csrf(request, csrf_token)
    try:
        refund_id, purchase_id = (tx_id, other_id) if refunds.get(tx_id)["amount_cents"] > 0 else (other_id, tx_id)
        if action == "desligar":
            refunds.unlink(refund_id, purchase_id)
            _flash(request, "success", "Ligação desfeita. Os dois lançamentos voltaram a contar pelo valor cheio.")
        else:
            purchase = refunds.link(refund_id, purchase_id)["purchase"]
            _flash(request, "success", f"Reembolso ligado. {tx_title(purchase['description'])} agora conta como "
                                       f"{brl(-purchase['net_cents'])}.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    query = urlencode({"voltar": _local_path(voltar, "/contas/lancamentos")})
    return _redirect(request, f"/contas/lancamentos/{tx_id}/reembolso?{query}")


@app.post("/contas/lancamentos/lote")
async def batch_transactions(request: Request):
    form = await request.form()
    _check_csrf(request, str(form.get("csrf_token", "")))
    back = _local_path(str(form.get("back", "/contas/lancamentos")), "/contas/lancamentos")
    ids = [int(v) for v in form.getlist("ids") if str(v).isdigit()]
    action = str(form.get("action", "")).strip()
    if not ids:
        _flash(request, "warning", "Selecione ao menos um lançamento.")
        return _redirect(request, back)
    try:
        if action == "recategorizar":
            cat = str(form.get("category", "")).strip()
            count = spending.set_category(ids, cat)
            _flash(request, "success", f"{plural(count, 'lançamento atualizado', 'lançamentos atualizados')} para {cat or 'automática'}.")
        elif action == "ignorar":
            count = tx_service.set_flags(ids, is_ignored=True)
            _flash(request, "success", f"{plural(count, 'lançamento ignorado', 'lançamentos ignorados')}.")
        elif action == "restaurar_ignorar":
            count = tx_service.set_flags(ids, is_ignored=False)
            _flash(request, "success", f"{plural(count, 'lançamento reativado', 'lançamentos reativados')}.")
        elif action == "fora_resultado":
            count = tx_service.set_flags(ids, exclude_from_pnl=True)
            _flash(request, "success", f"{plural(count, 'lançamento tirado', 'lançamentos tirados')} do resultado.")
        elif action == "no_resultado":
            count = tx_service.set_flags(ids, exclude_from_pnl=False)
            _flash(request, "success", f"{plural(count, 'lançamento incluído', 'lançamentos incluídos')} no resultado.")
        elif action == "csv":
            all_tx = analytics.cash_transactions(member=_member(request), include_ignored=True)
            wanted = set(ids)
            selected = [t for t in all_tx if int(t["id"]) in wanted]
            payload = tx_service.export_csv(selected)
            return Response(
                payload,
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="lancamentos-selecionados-{date.today().isoformat()}.csv"'},
            )
        else:
            raise ValueError("Ação em lote desconhecida.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, back)


@app.get("/csv/lancamentos.csv")
def export_transactions_csv(request: Request, ignorados: str = ""):
    tx_list = analytics.cash_transactions(member=_member(request), include_ignored=ignorados == "1")
    tx_list = tx_service.filter_transactions(tx_list, **_transaction_filters(request.query_params)[1])
    payload = tx_service.export_csv(tx_list)
    return Response(
        payload,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="lancamentos-{date.today().isoformat()}.csv"'},
    )


@app.post("/contas/lancamentos/{tx_id}/comprovantes")
async def upload_attachment(
    request: Request,
    tx_id: int,
    csrf_token: str = Form(...),
    file: UploadFile = File(...),
    back: str = Form("/contas/lancamentos"),
):
    _check_csrf(request, csrf_token)
    try:
        content = await file.read()
        att = tx_service.add_attachment(tx_id, file.filename or "comprovante.pdf", content, file.content_type)
        _flash(request, "success", f"Comprovante \"{att['filename']}\" anexado.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, _local_path(back, "/contas/lancamentos"))


@app.get("/comprovantes/{att_id}")
def download_attachment(att_id: str):
    if not att_id.isdigit():
        raise HTTPException(status_code=404, detail="Comprovante não encontrado.")
    try:
        row, path = tx_service.get_attachment(int(att_id))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path, media_type=row["mime_type"], filename=row["filename"])


@app.post("/comprovantes/{att_id}/excluir")
def delete_attachment(
    request: Request,
    att_id: int,
    csrf_token: str = Form(...),
    back: str = Form("/contas/lancamentos"),
):
    _check_csrf(request, csrf_token)
    try:
        r = tx_service.delete_attachment(att_id)
        _flash(request, "success", f"Comprovante \"{r['filename']}\" removido.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, _local_path(back, "/contas/lancamentos"))


@app.get("/contas/proximos", response_class=HTMLResponse)
def upcoming_page(request: Request, dias: str = "30"):
    """Gastos › Próximos dias: quanto do saldo está livre até o salário e o que ainda vai sair."""
    member = _member(request)
    recurring.match_recurring()  # o que já caiu no extrato não pode aparecer como previsto
    f = upcoming.forecast(member)
    period = dias if dias in ("salario", "60") else "30"
    last = {"salario": f["until"], "60": f["days"][-1]["d"]}.get(period) or f["days"][upcoming.HORIZONS[0]]["d"]
    last = max(last, f["until"])
    first_due = min((i["due"] for i in f["installments"]), default=None)
    return _page(
        request, "upcoming.html", f=f, period=period,
        periods=[("salario", "Até o salário" if f["salary"] else "Até 30 dias"), ("30", "30 dias"), ("60", "60 dias")],
        events=[e for e in f["events"] if e["date"] <= last], days=[d for d in f["days"] if d["d"] <= last],
        next_installments=[i for i in f["installments"] if i["due"] == first_due or i["due"] <= last],
    )


@app.post("/contas/proximos/ciente")
def acknowledge_rise_route(request: Request, csrf_token: str = Form(...), rise_id: str = Form(...), back: str = Form("/contas/proximos")):
    _check_csrf(request, csrf_token)
    try:
        upcoming.acknowledge_rise(rise_id)
        _flash(request, "success", "Certo, este preço passa a ser o normal. Se subir de novo, o app avisa.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, _local_path(back, "/contas/proximos"))


@app.post("/contas/proximos/cartao")
def card_days_route(request: Request, csrf_token: str = Form(...), account_id: int = Form(...), due_day: str = Form(""),
                    close_day: str = Form("")):
    _check_csrf(request, csrf_token)
    try:
        for value in (due_day, close_day):
            if value.strip() and not value.strip().isdigit():
                raise ValueError("O dia precisa ser um número de 1 a 31.")
        upcoming.set_card_days(account_id, int(due_day) if due_day.strip() else None, int(close_day) if close_day.strip() else None)
        _flash(request, "success", "Vencimento do cartão salvo." if due_day.strip() else "O vencimento voltou ao automático.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/contas/proximos#cartoes")


@app.get("/contas/fixas", response_class=HTMLResponse)
def recurring_page(request: Request, mes: str = ""):
    """Gastos › Planejamento › Contas fixas: recorrências com baixa automática no extrato."""
    member = _member(request)
    schedule = recurring.month_schedule(mes or None, member=member)
    return _page(
        request, "recurring.html",
        schedule=schedule, frase=frases.fixas(schedule),
        recurring_list=recurring.list_recurring(member=member, include_inactive=True),
        frequencies=recurring.FREQUENCIES,
        cash_accounts=tx_service.cash_accounts(member=member),
        category_groups=spending.category_groups(),
        today=date.today().isoformat(),
    )


@app.post("/contas/fixas")
def save_recurring_route(
    request: Request,
    csrf_token: str = Form(...),
    recurring_id: str = Form(""),
    account_id: str = Form("dinheiro"),
    description: str = Form(...),
    amount: str = Form(...),
    kind: str = Form("out"),
    category: str = Form(""),
    frequency: str = Form("monthly"),
    day_of_month: str = Form(""),
    start_date: str = Form(""),
    end_date: str = Form(""),
    adjust_business_day: str = Form(""),
    match_pattern: str = Form(""),
    note: str = Form(""),
    variable_amount: str = Form(""),
):
    _check_csrf(request, csrf_token)
    try:
        cents = pension.parse_amount(amount, "o valor")
        signed = -abs(cents) if kind == "out" else abs(cents)
        saved = recurring.save_recurring(
            account_id=account_id,
            description=description,
            amount_cents=signed,
            frequency=frequency,
            start_date=start_date or None,
            day_of_month=int(day_of_month) if day_of_month.strip().isdigit() else None,
            end_date=end_date or None,
            category=category or None,
            adjust_business_day=adjust_business_day == "on",
            variable_amount=variable_amount == "on",
            match_pattern=match_pattern or None,
            note=note or None,
            recurring_id=int(recurring_id) if recurring_id.strip().isdigit() else None,
            member=_member(request),
        )
        _flash(request, "success", f"Conta fixa \"{saved['description']}\" salva.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/contas/fixas")


@app.post("/contas/fixas/excluir")
def delete_recurring_route(request: Request, csrf_token: str = Form(...), recurring_id: int = Form(...)):
    _check_csrf(request, csrf_token)
    try:
        r = recurring.delete_recurring(recurring_id)
        _flash(request, "success", f"Conta fixa \"{r['descricao']}\" excluída.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/contas/fixas")


@app.post("/contas/fixas/baixar")
def settle_recurring_route(
    request: Request,
    csrf_token: str = Form(...),
    recurring_id: int = Form(...),
    due_date: str = Form(...),
):
    _check_csrf(request, csrf_token)
    try:
        tx = recurring.settle_occurrence(recurring_id, due_date)
        _flash(request, "success", f"Baixa registrada: \"{tx['description']}\" em {date_br(tx['transaction_date'])}.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/contas/fixas")


@app.post("/contas/fixas/conciliar")
def match_recurring_route(request: Request, csrf_token: str = Form(...)):
    _check_csrf(request, csrf_token)
    count = recurring.match_recurring()
    if count:
        _flash(request, "success", f"{plural(count, 'conta fixa baixada', 'contas fixas baixadas')} automaticamente.")
    else:
        _flash(request, "warning", "Nenhum lançamento novo casou com as contas fixas.")
    return _redirect(request, "/contas/fixas")


@app.get("/contas/orcamento", response_class=HTMLResponse)
def budget_page(request: Request):
    """Gastos › Planejamento: metas de gasto do mês, sugestões da IA e edição em diálogo."""
    member = _member(request)
    house = _household_transactions(member, analytics.cash_transactions(member=member))
    budget = budgets.status(house)
    return _page(
        request, "budget.html", budget=budget, frase=frases.orcamento(budget), budget_list=budgets.budgets(),
        budget_suggestions=budgets.suggestions(house), advice=budgets.latest_advice(),
        spend_categories=_spend_categories(),
    )


@app.get("/contas/gastos/{category:path}", response_class=HTMLResponse)
def category_page(request: Request, category: str):
    member = _member(request)
    transactions = analytics.cash_transactions(member=member)
    detail = spending.category_detail(transactions, category)
    if detail is None:
        _flash(request, "warning", f"Nenhum gasto na categoria {category}.")
        return _redirect(request, "/contas")
    budget = budgets.status(_household_transactions(member, transactions))
    trends = spending.category_trends(transactions)
    return _page(
        request, "category.html", detail=detail,
        budgets=[b for b in budget["items"] if category in b["categories"] or b.get("is_total")],
        other_categories=[c["category"] for c in trends["categories"]],
        category_groups=spending.category_groups(),
        attachments_by_tx=_attachments_by_tx(detail["transactions"]),
    )


def _local_path(back: str, fallback: str) -> str:
    return back if back.startswith("/") and not back.startswith("//") else fallback


@app.post("/orcamento")
async def save_budget(request: Request):
    form = await request.form()
    _check_csrf(request, str(form.get("csrf_token", "")))
    try:
        limit = pension.parse_amount(str(form.get("limit", "")), "o limite mensal")
        alert_text = str(form.get("alert_pct", "") or "80").replace("%", "").replace(",", ".").strip()
        budget_id = str(form.get("budget_id", "")).strip()
        categories = [str(c) for c in form.getlist("categories")]
        if str(form.get("total", "")) == "on":
            categories = [budgets.TOTAL]
        saved = budgets.save_budget(
            str(form.get("name", "")), categories, limit, float(alert_text) / 100,
            budget_id=int(budget_id) if budget_id.isdigit() else None,
        )
        _flash(request, "success", f"Meta \"{saved['name']}\" salva: {brl(limit)} por mês.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/contas/orcamento")


@app.post("/orcamento/excluir")
def delete_budget(request: Request, csrf_token: str = Form(...), budget_id: int = Form(...)):
    _check_csrf(request, csrf_token)
    budgets.delete_budget(budget_id)
    _flash(request, "success", "Meta de gasto excluída.")
    return _redirect(request, "/contas/orcamento")


@app.post("/orcamento/sugeridas")
def create_suggested_budgets(request: Request, csrf_token: str = Form(...)):
    _check_csrf(request, csrf_token)
    try:
        created = budgets.create_suggested(analytics.cash_transactions())
        _flash(request, "success", f"{created} meta(s) criada(s) pela média dos últimos 3 meses. Ajuste o que quiser.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/contas/orcamento")


@app.post("/orcamento/aplicar")
def apply_budget_advice(request: Request, csrf_token: str = Form(...), item_id: int = Form(...),
                        back: str = Form("/contas/orcamento")):
    _check_csrf(request, csrf_token)
    try:
        _flash(request, "success", budgets.apply_advice(item_id))
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, _local_path(back, "/contas"))


@app.post("/contas/categoria")
def recategorize(request: Request, csrf_token: str = Form(...), transaction_id: int = Form(...),
                 category: str = Form(""), create_rule: str = Form(""), description: str = Form(""),
                 back: str = Form("/contas/lancamentos")):
    _check_csrf(request, csrf_token)
    try:
        spending.set_category([transaction_id], category)
        if create_rule == "on" and category.strip() and description.strip():
            rule = spending.add_rule(description.split("|")[0], category)
            _flash(request, "success", f"Regra criada: '{rule['pattern']}' → {rule['category']} ({rule['matches']} lançamento(s)).")
        else:
            _flash(request, "success", f"Categoria alterada para {category.strip() or 'automática'}.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, _local_path(back, "/contas/lancamentos"))


@app.post("/contas/categorias")
def create_category(request: Request, csrf_token: str = Form(...), name: str = Form(...), icon: str = Form("")):
    _check_csrf(request, csrf_token)
    try:
        result = spending.create_category(name, icon=icon or None)
        if result["criada"]:
            _flash(request, "success", f"Categoria {result['categoria']} criada.")
        else:
            _flash(request, "warning", f"A categoria {result['categoria']} já existe.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/configuracoes#categorias")


@app.post("/contas/categorias/icone")
def change_category_icon(request: Request, csrf_token: str = Form(...), name: str = Form(...), icon: str = Form("")):
    _check_csrf(request, csrf_token)
    try:
        spending.set_category_icon(name, icon or None)
        _flash(request, "success", f"Ícone de {name} trocado.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/configuracoes#categorias")


@app.post("/contas/categorias/excluir")
def delete_category(request: Request, csrf_token: str = Form(...), name: str = Form(...),
                    destination: str | None = Form(None)):
    _check_csrf(request, csrf_token)
    try:
        r = spending.delete_category(name, destination)
        if not r["excluida"]:
            _flash(request, "warning", f"A categoria {r['categoria']} {r['motivo']}.")
        else:
            moved = []
            if r["lancamentos"]:
                moved.append(f"{r['lancamentos']} lançamento(s)")
            if r["regras_movidas"] or r["regras_removidas"]:
                moved.append(f"{r['regras_movidas'] + r['regras_removidas']} regra(s)")
            if r["metas_ajustadas"] or r["metas_removidas"]:
                moved.append(f"{r['metas_ajustadas'] + len(r['metas_removidas'])} meta(s)")
            where = f" {', '.join(moved)} foram para {r['destino']}." if moved else ""
            _flash(request, "success", f"Categoria {r['categoria']} excluída.{where} Dá para restaurar em Categorias.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/configuracoes#categorias")


@app.post("/contas/categorias/restaurar")
def restore_category(request: Request, csrf_token: str = Form(...), name: str = Form(...)):
    _check_csrf(request, csrf_token)
    r = spending.restore_category(name)
    if r["restaurada"]:
        _flash(request, "success", f"Categoria {r['categoria']} restaurada: {r['lancamentos']} lançamento(s), "
                                   f"{r['regras']} regra(s) e {r['metas']} meta(s) voltaram.")
    else:
        _flash(request, "warning", f"A categoria {r['categoria']} {r['motivo']}.")
    return _redirect(request, "/configuracoes#categorias")


@app.post("/contas/regras")
def add_category_rule(request: Request, csrf_token: str = Form(...), pattern: str = Form(...),
                      category: str = Form(...), account_name: str = Form("")):
    _check_csrf(request, csrf_token)
    try:
        rule = spending.add_rule(pattern, category, account_name or None)
        _flash(request, "success", f"Regra '{rule['pattern']}' → {rule['category']}: {rule['matches']} lançamento(s) afetado(s).")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/configuracoes#regras")


@app.post("/contas/regras/excluir")
def delete_category_rule(request: Request, csrf_token: str = Form(...), rule_id: int = Form(...)):
    _check_csrf(request, csrf_token)
    spending.delete_rule(rule_id)
    _flash(request, "success", "Regra excluída.")
    return _redirect(request, "/configuracoes#regras")


@app.get("/conciliacao", response_class=HTMLResponse)
def reconciliation_page(request: Request):
    transactions = analytics.cash_transactions()
    since = analytics.month_start(2)
    orphan_since = (date.today() - timedelta(days=tx_service.PENDING_EXPIRY_DAYS)).isoformat()
    dismissed_orphans = tx_service.dismissed_keys("transfer_orphan")
    dismissed_positions = tx_service.dismissed_keys("position")
    dismissed_banks = tx_service.dismissed_keys("bank")
    position_alerts = [
        r for r in db.rows("SELECT * FROM v_position_reconciliation WHERE status <> 'OK' ORDER BY status, ticker")
        if f"{r['account_name']}|{r['ticker']}" not in dismissed_positions
    ]
    bank_alerts = [
        r for r in db.rows("SELECT * FROM v_bank_balance_reconciliation WHERE status <> 'OK' ORDER BY status, account_name")
        if r["account_name"] not in dismissed_banks
    ]
    orphans = analytics.unmatched_transfers(transactions, orphan_since, dismissed=dismissed_orphans)
    fund_alerts = fundamentals.alerts()
    alerts = [*position_alerts, *bank_alerts]
    return _page(
        request, "reconciliation.html",
        frase=frases.pendencias(sum(1 for a in alerts if a["status"] == "DIVERGENT"), len(alerts), len(orphans), len(fund_alerts)),
        transfer_pairs=[t for t in transactions if t.get("transfer_with") and t["amount_cents"] < 0 and t["transaction_date"] >= since],
        transfer_orphans=orphans,
        position_alerts=position_alerts,
        bank_alerts=bank_alerts,
        reconciliation_notes=db.rows("SELECT * FROM reconciliation_note WHERE resolved_at IS NULL ORDER BY id DESC LIMIT 50"),
        recent_runs=db.rows("SELECT * FROM sync_run ORDER BY id DESC LIMIT 15"),
        fund_alerts=fund_alerts,
    )


@app.post("/conciliacao/dispensar")
def dismiss_reconciliation_pending(
    request: Request,
    csrf_token: str = Form(...),
    kind: str = Form(...),
    entity_key: str = Form(...),
):
    _check_csrf(request, csrf_token)
    try:
        tx_service.dismiss_pending(kind, entity_key)
        _flash(request, "success", "Pendência dispensada; ela não será sugerida novamente.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/conciliacao")


@app.post("/importar/{run_id}/desfazer")
def undo_import_route(request: Request, run_id: int, csrf_token: str = Form(...), back: str = Form("/importar")):
    _check_csrf(request, csrf_token)
    try:
        r = tx_service.undo_import(run_id)
        _flash(request, "success", f"Importação #{run_id} desfeita ({plural(r['total_desfeito'], 'registro removido', 'registros removidos')}).")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, _local_path(back, "/importar"))


@app.get("/configuracoes", response_class=HTMLResponse)
def settings_page(request: Request):
    connections = household.connections()
    for connection in connections:
        id_key, secret_key = household.secret_names(connection["id"])
        connection["id_status"] = _secret_configured(id_key)
        connection["secret_status"] = _secret_configured(secret_key)
    health = conexoes.overview()
    return _page(
        request, "settings.html",
        brapi_token_status=_secret_configured("brapi_token"),
        connections=connections, members=household.members(), health=health,
        pluggy_auto=conexoes.auto_enabled(), copies=copias.summary(),
        pluggy_accounts=db.rows(
            "SELECT a.institution, a.account_name, a.account_type, a.external_key, m.name AS member_name "
            "FROM financial_account a JOIN household_member m ON m.id = COALESCE(a.member_id, 1) "
            "WHERE a.provider = 'pluggy' ORDER BY m.id, a.institution, a.account_type, a.account_name"
        ),
        daily_quotes_enabled=db.get_setting("daily_quotes_enabled", "1") == "1",
        display_name=db.get_setting("display_name"),
        update_info={**updates.summary(), "last_attempt": atualizador.summary()},
        ia=_ia_context(request),
        rules=spending.rules(), category_overview=spending.categories_overview(analytics.cash_transactions()),
        deleted_categories=spending.deleted_categories(), category_options=spending.known_categories(),
        accounts=analytics.get_book().accounts(), icon_choices=CATEGORY_ICON_CHOICES, database_path=db.database_path(),
    )


def _ago(iso: str | None) -> str:
    """'há 5 min', 'há 3 h', 'há 2 dias' para o último uso de cada agente."""
    from datetime import datetime

    if not iso:
        return ""
    try:
        seconds = (datetime.now().astimezone() - datetime.fromisoformat(iso)).total_seconds()
    except ValueError:
        return ""
    if seconds < 90:
        return "agora há pouco"
    if seconds < 3600:
        return f"há {int(seconds // 60)} min"
    if seconds < 86400:
        return f"há {int(seconds // 3600)} h"
    days = int(seconds // 86400)
    return f"há {days} dia{'s' if days > 1 else ''}"


def _ia_context(request: Request) -> dict:
    """Aba Conectar à IA: situação de cada agente, como conectar à mão e o texto para colar na IA."""
    if _in_demo(request):
        # na demo, a situação é inventada: nada das configurações do usuário é lido nem aparece
        from datetime import datetime, timedelta

        agora = datetime.now().astimezone()
        fake = {"claude-desktop": ("claude-ai", timedelta(days=2)), "claude-code": ("claude-code", timedelta(minutes=5))}
        clientes = []
        for cliente, info in mcp_instalar.CLIENTES.items():
            uso = fake.get(cliente)
            clientes.append({
                "cliente": cliente, "nome": info["nome"], "modo": info["modo"],
                "detectado": cliente != "outro" or None, "conectado": bool(uso),
                "em_dia": True if uso else None, "demo_conectada": False, "erro": None,
                "pode_instalar": info["modo"] == "arquivo" or cliente == "claude-code",
                "ultimo_uso": {"cliente": uso[0], "quando": (agora - uso[1]).isoformat(timespec="seconds"),
                               "versao_app": __version__, "executavel_existe": True} if uso else None,
            })
    else:
        clientes = mcp_instalar.situacao()
    for c in clientes:
        c["ultimo_uso_texto"] = _ago((c.get("ultimo_uso") or {}).get("quando"))
    return {"clientes": clientes, "configs": {c["cliente"]: mcp_instalar.configuracao(c["cliente"]) for c in clientes},
            "texto": mcp_instalar.texto_para_ia(), "texto_demo": mcp_instalar.texto_para_ia(demo=True)}


@app.post("/configuracoes/ia/conectar")
def connect_ai(request: Request, csrf_token: str = Form(...), cliente: str = Form(...), demo_entry: str = Form("")):
    _check_csrf(request, csrf_token)
    if blocked := _demo_blocked(request, "conectar a IA", "/configuracoes#ia"):
        return blocked
    try:
        done = mcp_instalar.instalar(cliente, demo=demo_entry == "on")
    except (ValueError, OSError) as exc:
        _flash(request, "error", f"Não deu para conectar automaticamente: {exc} Use o texto para colar na IA, "
                                 "logo abaixo: a própria IA faz a configuração.")
        return _redirect(request, "/configuracoes#ia")
    what = "a demonstração do Tabimoney" if demo_entry == "on" else "o Tabimoney"
    _flash(request, "success", f"Pronto: {what} está conectado ao {done['nome']}. {done['depois']}")
    return _redirect(request, "/configuracoes#ia")


@app.post("/configuracoes/ia/desconectar")
def disconnect_ai(request: Request, csrf_token: str = Form(...), cliente: str = Form(...), demo_entry: str = Form("")):
    _check_csrf(request, csrf_token)
    if blocked := _demo_blocked(request, "desconectar a IA", "/configuracoes#ia"):
        return blocked
    try:
        mcp_instalar.remover(cliente, demo=demo_entry == "on")
    except (ValueError, OSError) as exc:
        _flash(request, "error", f"Não deu para desconectar: {exc}")
        return _redirect(request, "/configuracoes#ia")
    _flash(request, "success", f"O Tabimoney foi desconectado do {mcp_instalar.CLIENTES[cliente]['nome']}.")
    return _redirect(request, "/configuracoes#ia")


@app.get("/importar", response_class=HTMLResponse)
def imports_page(request: Request):
    return _page(request, "imports.html", recent_runs=db.rows("SELECT * FROM sync_run ORDER BY id DESC LIMIT 8"))


@app.get("/importacoes")
def imports_legacy():
    return RedirectResponse("/importar", status_code=301)


@app.post("/atualizacao/verificar")
def check_update(request: Request, csrf_token: str = Form(...)):
    _check_csrf(request, csrf_token)
    if blocked := _demo_blocked(request, "verificar versão nova", "/configuracoes#atualizacoes"):
        return blocked
    info = updates.check(force=True)
    summary = updates.summary()
    if summary["error"]:
        _flash(request, "warning", f"Não deu para verificar agora: {summary['error']}.")
    elif summary["outdated"]:
        _flash(request, "success", f"Tem versão nova: Tabimoney {info['version']}. O aviso aparece no Início e em Revisar.")
    else:
        _flash(request, "success", f"Você está na versão mais recente ({summary['current']}).")
    return _redirect(request, "/configuracoes#atualizacoes")


@app.post("/atualizacao/instalar")
def install_update(request: Request, csrf_token: str = Form(...), back: str = Form("/")):
    _check_csrf(request, csrf_token)
    if blocked := _demo_blocked(request, "atualizar o app", "/configuracoes#atualizacoes"):
        return blocked
    server = getattr(request.app.state, "server", None)
    try:
        if server is None:
            raise atualizador.UpdateError("Este Tabimoney foi aberto pelo terminal: atualize pelo git pull.")
        atualizador.start(lambda: setattr(server, "should_exit", True))
    except atualizador.UpdateError as exc:
        _flash(request, "warning", f"Não deu para atualizar: {exc}")
        return _redirect(request, _local_path(back, "/"))
    return _redirect(request, "/atualizacao")


@app.get("/atualizacao", response_class=HTMLResponse)
def update_progress(request: Request):
    """Página de progresso. Fica de pé sozinha (sem menu): o servidor que a serviu reinicia no meio."""
    response = templates.TemplateResponse(request=request, name="atualizacao.html",
                                          context={"state": atualizador.current(), "current": __version__,
                                                   "ui": _ui_prefs()})
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
        "form-action 'self'; frame-ancestors 'none'; base-uri 'self'; object-src 'none'"
    )
    return response


@app.get("/atualizacao/estado")
def update_state():
    """Consultada pela página de progresso. Faz parte do contrato entre versões: quem responde depois do
    reinício é a versão nova (ou a antiga, se houve reversão), lendo o mesmo atualizacao.json."""
    state = atualizador.current()
    return {"estado": state.get("estado"), "de": state.get("de"), "para": state.get("para"),
            "progresso": state.get("progresso"), "baixado": state.get("baixado"), "total": state.get("total"),
            "motivo": state.get("motivo"), "versao_em_uso": __version__}


@app.post("/atualizacao/dispensar")
def dismiss_update(request: Request, csrf_token: str = Form(...), version: str = Form(...), back: str = Form("/")):
    _check_csrf(request, csrf_token)
    updates.dismiss(version)
    return _redirect(request, _local_path(back, "/"))


# Cada seção de Configurações salva só o que é dela (secao); sem secao, salva tudo, como o formulário antigo.
SETTINGS_SECTIONS = {"geral": "geral", "brapi": "mercado", "cotacoes": "mercado", "bancos": "open-finance", "semanal": "dados",
                     "atualizacoes": "atualizacoes",
                     "tema": "aparencia", "discreto": "aparencia"}


@app.post("/configuracoes")
def save_settings(
    request: Request,
    csrf_token: str = Form(...),
    secao: str = Form(""),
    brapi_token: str = Form(""),
    daily_quotes: str = Form(""),
    pluggy_auto: str = Form(""),
    backup_auto: str = Form(""),
    update_check: str = Form(""),
    display_name: str = Form(""),
    remove_brapi: str = Form(""),
    ui_theme: str = Form(""),
    ui_discreet: str = Form(""),
):
    _check_csrf(request, csrf_token)
    every = secao not in SETTINGS_SECTIONS
    back = "/configuracoes" + ("" if every else f"#{SETTINGS_SECTIONS[secao]}")
    try:
        if brapi_token.strip():
            save_secret("brapi_token", brapi_token.strip())
        if remove_brapi == "on":
            delete_secret("brapi_token")
    except Exception:
        _flash(request, "error", f"Não foi possível acessar o {vault_name()}. Revise as configurações e tente novamente.")
        return _redirect(request, back)
    if every or secao == "cotacoes":
        db.set_setting("daily_quotes_enabled", "1" if daily_quotes == "on" else "0")
    if secao == "bancos":
        db.set_setting(conexoes.AUTO_KEY, "1" if pluggy_auto == "on" else "0")
    if secao == "semanal":
        db.set_setting(copias.KEY_ENABLED, "1" if backup_auto == "on" else "0")
    if every or secao == "atualizacoes":
        updates.set_enabled(update_check == "on")
    if every or secao == "geral":
        db.set_setting("display_name", " ".join(display_name.split())[:40])
    if secao == "tema" and ui_theme in UI_THEMES:
        db.set_setting("ui_theme", ui_theme)
    if secao == "discreto":
        db.set_setting("ui_discreet", "1" if ui_discreet == "on" else "0")
    _flash(request, "success", "Configurações salvas." if every or secao != "brapi" else f"Token salvo no {vault_name()}.")
    return _redirect(request, back)


def _vault_error(request: Request) -> RedirectResponse:
    _flash(request, "error", f"Não foi possível acessar o {vault_name()}. Revise as configurações e tente novamente.")
    return _redirect(request, "/configuracoes#open-finance")


@app.post("/configuracoes/pluggy")
def save_pluggy_connection(
    request: Request,
    csrf_token: str = Form(...),
    connection_id: str = Form(""),
    label: str = Form(""),
    client_id: str = Form(""),
    client_secret: str = Form(""),
    item_ids: str = Form(""),
    member_id: int = Form(household.PRIMARY_ID),
    remove_credentials: str = Form(""),
):
    """Cria (sem connection_id) ou atualiza uma conexão: nome, credenciais e Item IDs novos com o titular deles."""
    _check_csrf(request, csrf_token)
    try:
        if connection_id.strip().isdigit():
            current = int(connection_id)
            if label.strip():
                household.rename_connection(current, label)
        else:
            if not (client_id.strip() and client_secret.strip()):
                raise ValueError("Para uma conexão nova, informe Client ID e Client Secret.")
            current = household.create_connection(label or "Nova conexão")
        result = household.add_items(current, item_ids, member_id) if item_ids.strip() else None
    except ValueError as exc:
        _flash(request, "error", str(exc))
        return _redirect(request, "/configuracoes#open-finance")
    id_key, secret_key = household.secret_names(current)
    try:
        if client_id.strip():
            save_secret(id_key, client_id.strip())
        if client_secret.strip():
            save_secret(secret_key, client_secret.strip())
        if remove_credentials == "on":
            delete_secret(id_key)
            delete_secret(secret_key)
    except Exception:
        return _vault_error(request)
    conexoes.retry_now(i["item_id"] for i in household.items() if i["connection_id"] == current)
    if result and result["ignored"]:
        _flash(request, "warning", "Ignorado por não ser um Item ID válido: " + ", ".join(result["ignored"][:5]) + ".")
    parts = ["Conexão salva."]
    if result and (result["added"] or result["moved"]):
        parts.append(f"{result['added'] + result['moved']} Item ID(s) nesta conexão.")
    _flash(request, "success", " ".join(parts))
    return _redirect(request, "/configuracoes#open-finance")


@app.post("/configuracoes/pluggy/excluir")
def delete_pluggy_connection(request: Request, csrf_token: str = Form(...), connection_id: int = Form(...)):
    _check_csrf(request, csrf_token)
    try:
        for name in household.delete_connection(connection_id):
            try:
                delete_secret(name)
            except Exception:
                return _vault_error(request)
        _flash(request, "success", "Conexão excluída. As contas e o histórico que ela trouxe continuam no app.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/configuracoes#open-finance")


@app.post("/configuracoes/pluggy/item")
def update_pluggy_item(request: Request, csrf_token: str = Form(...), item_id: str = Form(...),
                       member_id: int = Form(household.PRIMARY_ID), remove: str = Form("")):
    _check_csrf(request, csrf_token)
    try:
        if remove == "on":
            household.remove_item(item_id)
            _flash(request, "success", "Item removido da sincronização. As contas e o histórico dele continuam no app.")
        else:
            renamed = household.set_item_member(item_id, member_id)
            who = household.member(member_id)
            _flash(request, "success", f"Item agora é de {who['name']}; {renamed} conta(s) atualizada(s).")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/configuracoes#open-finance")


@app.post("/configuracoes/titulares")
def add_household_member(request: Request, csrf_token: str = Form(...), name: str = Form(""), cpf: str = Form("")):
    _check_csrf(request, csrf_token)
    try:
        created = household.add_member(name, cpf)
        _flash(request, "success", f"{created['name']} cadastrado(a) como titular.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/configuracoes#titulares")


@app.post("/configuracoes/titulares/editar")
def edit_household_member(request: Request, csrf_token: str = Form(...), member_id: int = Form(...),
                          name: str = Form(""), cpf: str = Form(""), remove_document: str = Form("")):
    _check_csrf(request, csrf_token)
    try:
        updated = household.update_member(member_id, name, cpf, remove_document == "on")
        _flash(request, "success", f"Titular {updated['name']} salvo.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/configuracoes#titulares")


@app.post("/configuracoes/titulares/excluir")
def delete_household_member(request: Request, csrf_token: str = Form(...), member_id: int = Form(...)):
    _check_csrf(request, csrf_token)
    try:
        household.delete_member(member_id)
        targets.clear(member_id)
        if request.session.get("member") == member_id:
            request.session.pop("member", None)
        _flash(request, "success", "Titular excluído.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/configuracoes#titulares")


def _read_upload(file: UploadFile, max_bytes: int = 10 * 1024 * 1024) -> bytes:
    content = file.file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise ValueError(f"O arquivo excede o limite local de {max_bytes // (1024 * 1024)} MB.")
    return content


@app.post("/importar")
def upload_any(request: Request, csrf_token: str = Form(...), files: list[UploadFile] = File(...)):
    _check_csrf(request, csrf_token)
    for upload in files[:20]:
        name = upload.filename or "arquivo"
        try:
            result = import_file(name, _read_upload(upload, 25 * 1024 * 1024))
            _flash(request, "success", f"{name} · {result.kind} · {result.message}")
        except ValueError as exc:
            _flash(request, "error", f"{name} · {exc}")
        except Exception:
            _flash(request, "error", f"{name} · falha inesperada; nada foi gravado deste arquivo.")
    return _redirect(request, "/importar")


@app.post("/importar/ofx")
def upload_ofx(request: Request, csrf_token: str = Form(...), file: UploadFile = File(...)):
    _check_csrf(request, csrf_token)
    if Path(file.filename or "").suffix.lower() not in {".ofx", ".qfx", ".ofc"}:
        _flash(request, "error", "Envie um extrato OFX/QFX exportado pelo Nubank.")
        return _redirect(request, "/importar")
    try:
        count = import_ofx(_read_upload(file))
        _flash(request, "success", f"Extrato importado. {count} movimentação(ões) processada(s); reimportar não duplica registros.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    except Exception:
        _flash(request, "error", "Falha ao importar o OFX; a base anterior foi preservada.")
    return _redirect(request, "/importar")


@app.post("/importar/posicoes")
def upload_positions(request: Request, csrf_token: str = Form(...), file: UploadFile = File(...)):
    _check_csrf(request, csrf_token)
    try:
        count = import_positions_csv(_read_upload(file))
        _flash(request, "success", f"{count} posição(ões) importada(s). Quantidades são mantidas em milionésimos.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    except Exception:
        _flash(request, "error", "Falha ao importar posições; a base anterior foi preservada.")
    return _redirect(request, "/importar")


@app.post("/importar/cotacoes")
def upload_quotes(request: Request, csrf_token: str = Form(...), file: UploadFile = File(...)):
    _check_csrf(request, csrf_token)
    try:
        count = import_quotes_csv(_read_upload(file))
        _flash(request, "success", f"{count} fechamento(s) importado(s) no SQLite.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    except Exception:
        _flash(request, "error", "Falha ao importar cotações; a base anterior foi preservada.")
    return _redirect(request, "/importar")


@app.post("/sincronizar")
def sync_everything(request: Request, csrf_token: str = Form(...), back: str = Form("/")):
    """O Sincronizar do menu Casa: Open Finance (se houver banco conectado) e depois o mercado."""
    _check_csrf(request, csrf_token)
    back = _local_path(back, "/")
    if blocked := _demo_blocked(request, "sincronizar", back):
        return blocked
    if household.items():
        try:
            result = sync_pluggy()
            _flash(request, "warning" if result["status"] == "partial" else "success", result["message"])
        except SyncError as exc:
            _flash(request, "error", str(exc))
    try:
        result = sync_daily_quotes()
        kind = "error" if result["status"] == "failed" else "warning" if result["status"] == "partial" else "success"
        _flash(request, kind, result["message"])
    except SyncError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, back)


@app.post("/sincronizar/pluggy")
def pluggy_sync(request: Request, csrf_token: str = Form(...)):
    _check_csrf(request, csrf_token)
    if blocked := _demo_blocked(request, "sincronizar o Open Finance"):
        return blocked
    try:
        result = sync_pluggy()
        kind = "warning" if result["status"] == "partial" else "success"
        _flash(request, kind, result["message"])
    except SyncError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request)


@app.post("/sincronizar/cotacoes")
def quote_sync(request: Request, csrf_token: str = Form(...)):
    _check_csrf(request, csrf_token)
    if blocked := _demo_blocked(request, "atualizar o mercado"):
        return blocked
    try:
        result = sync_daily_quotes()
        kind = "error" if result["status"] == "failed" else "warning" if result["status"] == "partial" else "success"
        _flash(request, kind, result["message"])
    except SyncError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request)


@app.post("/conciliacao/nota")
def add_reconciliation_note(
    request: Request,
    csrf_token: str = Form(...),
    entity_type: str = Form(...),
    entity_key: str = Form(...),
    note: str = Form(...),
):
    _check_csrf(request, csrf_token)
    normalized_type = entity_type.strip().lower()
    normalized_key = entity_key.strip()
    normalized_note = note.strip()
    if (
        normalized_type not in {"position", "bank"}
        or not normalized_key
        or len(normalized_key) > 250
        or not normalized_note
        or len(normalized_note) > 1000
    ):
        _flash(request, "error", "Informe uma pendência e uma observação válida.")
        return _redirect(request, "/conciliacao")
    with db.transaction() as connection:
        connection.execute(
            "INSERT INTO reconciliation_note(entity_type, entity_key, note) VALUES (?, ?, ?)",
            (normalized_type, normalized_key, normalized_note),
        )
    _flash(request, "success", "Observação registrada.")
    return _redirect(request, "/conciliacao")


@app.post("/conciliacao/resolver")
def resolve_reconciliation_note(
    request: Request,
    csrf_token: str = Form(...),
    note_id: int = Form(...),
):
    _check_csrf(request, csrf_token)
    with db.transaction() as connection:
        updated = connection.execute(
            "UPDATE reconciliation_note SET resolved_at = CURRENT_TIMESTAMP WHERE id = ? AND resolved_at IS NULL",
            (note_id,),
        ).rowcount
    if updated:
        _flash(request, "success", "Observação marcada como resolvida.")
    else:
        _flash(request, "warning", "A observação já foi resolvida ou não foi encontrada.")
    return _redirect(request, "/conciliacao")


@app.get("/csv/modelo-posicoes.csv")
def positions_template():
    return Response(
        "ticker;quantity;as_of_date;average_price;account_name;asset_class;currency\r\n"
        "PETR4;100;2026-01-02;32,50;Nubank / NuInvest;Ação;BRL\r\n",
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="modelo-posicoes.csv"'},
    )


@app.get("/csv/modelo-cotacoes.csv")
def quotes_template():
    return Response(
        "ticker;trade_date;close;asset_class\r\n",
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="modelo-cotacoes.csv"'},
    )


@app.get("/csv/modelo-operacoes.csv")
def operations_template():
    return Response(
        "date;ticker;type;quantity;price;fees;account_name\r\n"
        "2026-01-02;ITSA4;BUY;100;10,25;0;Nubank / NuInvest\r\n"
        "2026-02-15;ITSA4;DIVIDEND;100;0,05;0;Nubank / NuInvest\r\n",
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="modelo-operacoes.csv"'},
    )


@app.get("/csv/modelo-renda-fixa.csv")
def fixed_income_template():
    return Response(
        "name;type;as_of_date;gross_value;invested;net_value;issuer;indexer;rate;maturity;account_name\r\n"
        "Caixinha Reserva;Caixinha;2026-09-22;5230,10;5000;5190,00;Nubank;CDI;100%;;Nubank\r\n",
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="modelo-renda-fixa.csv"'},
    )


@app.post("/backup")
def download_backup(request: Request, csrf_token: str = Form(...)):
    _check_csrf(request, csrf_token)
    if blocked := _demo_blocked(request, "o backup", "/configuracoes#dados"):
        return blocked
    password = copias.saved_password()
    if not password:
        path = db.create_backup()
        return FileResponse(path, filename=path.name, media_type="application/vnd.sqlite3")
    name = copias.file_name()
    try:
        copias.default_folder().mkdir(parents=True, exist_ok=True)
        path = copias.write_portable(copias.default_folder() / f"{secrets.token_hex(4)}-{name}", password)
    except Exception:  # noqa: BLE001 - disco cheio, pasta sem permissão
        logging.getLogger("tabimoney").exception("Falha ao gerar o backup com senha")
        _flash(request, "error", "Não deu para gerar o backup. Confira o espaço em disco e tente de novo.")
        return _redirect(request, "/configuracoes#dados")
    # o arquivo é da pessoa: depois do download, a cópia de trabalho sai da pasta do app
    return FileResponse(path, filename=name, media_type="application/octet-stream",
                        background=BackgroundTask(path.unlink, missing_ok=True))


@app.post("/backup/senha")
def save_backup_password(request: Request, csrf_token: str = Form(...), password: str = Form(""),
                         repeat: str = Form("")):
    _check_csrf(request, csrf_token)
    back = "/configuracoes#dados"
    if blocked := _demo_blocked(request, "a senha do backup", back):
        return blocked
    if password != repeat:
        _flash(request, "error", "As duas senhas não são iguais. Digite de novo.")
        return _redirect(request, back)
    changed = bool(copias.saved_password())
    try:
        copias.set_password(password)
    except ValueError as exc:
        _flash(request, "error", str(exc))
        return _redirect(request, back)
    except Exception:  # noqa: BLE001 - cofre indisponível
        _flash(request, "error", f"Não foi possível acessar o {vault_name()}. A senha não foi salva.")
        return _redirect(request, back)
    _flash(request, "success", "Senha do backup salva. Anote em um lugar seguro: sem ela, o backup não abre em outro "
           "computador." + (" Os backups antigos continuam com a senha anterior." if changed else ""))
    return _redirect(request, back)


@app.post("/backup/pasta")
def save_backup_folder(request: Request, csrf_token: str = Form(...), folder: str = Form("")):
    _check_csrf(request, csrf_token)
    if blocked := _demo_blocked(request, "a pasta do backup", "/configuracoes#dados"):
        return blocked
    try:
        chosen = copias.set_folder(folder)
        _flash(request, "success", f"O backup semanal vai para {chosen or copias.default_folder()}.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/configuracoes#dados")


@app.post("/backup/agora")
def run_weekly_backup(request: Request, csrf_token: str = Form(...)):
    _check_csrf(request, csrf_token)
    if blocked := _demo_blocked(request, "o backup", "/configuracoes#dados"):
        return blocked
    try:
        _flash(request, "success", f"Backup salvo em {copias.run_weekly()}.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/configuracoes#dados")


MAX_RESTORE_BYTES = 2 * 1024 ** 3  # o backup com senha leva os comprovantes junto


@app.post("/restaurar")
def restore_backup(
    request: Request,
    csrf_token: str = Form(...),
    confirmed: str = Form(""),
    password: str = Form(""),
    file: UploadFile = File(...),
):
    _check_csrf(request, csrf_token)
    if blocked := _demo_blocked(request, "restaurar backup", "/configuracoes#dados"):
        return blocked
    if confirmed != "on":
        _flash(request, "error", "Marque a confirmação para substituir os dados atuais por um backup.")
        return _redirect(request, "/configuracoes#dados")
    try:
        if (file.size or 0) > MAX_RESTORE_BYTES:
            raise ValueError("O arquivo passa do limite de 2 GB.")
        with paused():
            previous = db.restore_database(file.file, password)
        _flash(request, "success", f"Backup restaurado. Cópia preventiva salva em {previous}.")
    except (ValueError, SyncError) as exc:
        _flash(request, "error", str(exc))
    except Exception:
        logging.getLogger("tabimoney").exception("Falha ao restaurar um backup")
        _flash(request, "error", "Não foi possível restaurar o arquivo; os dados atuais foram preservados.")
    return _redirect(request)


# ---------------------------------------------------------------- Patrimônio (bens físicos)

def _parse_money_opt(raw: str) -> int:
    s = (raw or "").strip()
    if not s:
        return 0
    return pension.parse_amount(s, "o valor")


def _parse_float_opt(raw: str) -> float | None:
    s = (raw or "").strip().replace(",", ".")
    if not s:
        return None
    return float(s)


def _parse_int_opt(raw: str) -> int | None:
    s = (raw or "").strip()
    if not s:
        return None
    return int(s)


@app.get("/patrimonio", response_class=HTMLResponse)
def patrimonio_page(request: Request, bem: int | None = None):
    member = _member(request)
    s = patrimonio.summary(member=member)
    fin_nw = 0
    if s["count"]:
        book = analytics.get_book(member)
        fin_nw = book.net_worth_today()
    total_patrimonio_cents = fin_nw + s["total_cents"]
    selected = None
    if bem:
        selected = patrimonio.get_asset(bem)
    if selected is None and s["assets"]:
        selected = patrimonio.get_asset(s["assets"][0]["id"])
    return _page(
        request,
        "patrimonio.html",
        summary=s,
        frase=frases.bens(s["total_cents"], s["assets"]),
        selected=selected,
        total_patrimonio_cents=total_patrimonio_cents,
        asset_types=patrimonio.ASSET_TYPES,
        asset_subtypes=patrimonio.ASSET_SUBTYPES,
        valuation_methods=patrimonio.VALUATION_METHODS,
        growth_periods=patrimonio.GROWTH_PERIODS,
        property_standards=patrimonio.PROPERTY_STANDARDS,
        property_conservation=patrimonio.PROPERTY_CONSERVATION,
        property_uses=patrimonio.PROPERTY_USES,
    )


@app.post("/patrimonio/salvar")
def patrimonio_save_route(
    request: Request,
    csrf_token: str = Form(...),
    asset_id: str = Form(""),
    name: str = Form(...),
    asset_type: str = Form("imovel"),
    subtype: str = Form(""),
    current_value: str = Form(""),
    acquisition_value: str = Form(""),
    acquisition_date: str = Form(""),
    valuation_method: str = Form("manual"),
    growth_rate_pct: str = Form(""),
    growth_period: str = Form("anual"),
    bairro: str = Form(""),
    cidade: str = Form(""),
    uf: str = Form(""),
    area_construida_m2: str = Form(""),
    area_terreno_m2: str = Form(""),
    quartos: str = Form(""),
    vagas: str = Form(""),
    padrao: str = Form("medio"),
    conservacao: str = Form("original_bom"),
    uso: str = Form("moradia"),
    marca: str = Form(""),
    modelo: str = Form(""),
    ano: str = Form(""),
    codigo_fipe: str = Form(""),
    uf_veiculo: str = Form(""),
    condominio_mensal: str = Form(""),
    estimated_annual_tax: str = Form(""),
    estimated_annual_insurance: str = Form(""),
    estimated_monthly_rent: str = Form(""),
    note: str = Form(""),
):
    _check_csrf(request, csrf_token)
    member = _member(request) or household.PRIMARY_ID
    try:
        rate_f = _parse_float_opt(growth_rate_pct) or 0.0
        details: dict[str, object] = {}
        if asset_type == "imovel":
            for k, v in (
                ("bairro", bairro.strip()), ("cidade", cidade.strip()), ("uf", uf.strip().upper()),
                ("padrao", padrao), ("conservacao", conservacao), ("uso", uso),
            ):
                if v:
                    details[k] = v
            if (v := _parse_float_opt(area_construida_m2)) is not None:
                details["area_construida_m2"] = v
            if (v := _parse_float_opt(area_terreno_m2)) is not None:
                details["area_terreno_m2"] = v
            if (v := _parse_int_opt(quartos)) is not None:
                details["quartos"] = v
            if (v := _parse_int_opt(vagas)) is not None:
                details["vagas"] = v
            if (v := _parse_float_opt(condominio_mensal)) is not None:
                details["condominio_mensal"] = v
        elif asset_type == "veiculo":
            for k, v in (
                ("marca", marca.strip()), ("modelo", modelo.strip()),
                ("codigo_fipe", codigo_fipe.strip()), ("uf", (uf_veiculo or uf).strip().upper()),
            ):
                if v:
                    details[k] = v
            if (v := _parse_int_opt(ano)) is not None:
                details["ano"] = v

        saved = patrimonio.save_asset(
            name=name,
            asset_type=asset_type,
            subtype=subtype,
            current_value_cents=_parse_money_opt(current_value),
            acquisition_cents=_parse_money_opt(acquisition_value),
            acquisition_date=acquisition_date or None,
            valuation_method=valuation_method,
            growth_rate_bps=int(round(rate_f * 100)),
            growth_period=growth_period,
            details=details,
            estimated_annual_tax_cents=_parse_money_opt(estimated_annual_tax),
            estimated_annual_insurance_cents=_parse_money_opt(estimated_annual_insurance),
            estimated_monthly_rent_cents=_parse_money_opt(estimated_monthly_rent),
            note=note or None,
            member_id=member,
            asset_id=int(asset_id) if asset_id.strip().isdigit() else None,
            author="usuario",
        )
        _flash(request, "success", f"Bem '{saved['name']}' salvo.")
        return _redirect(request, f"/patrimonio?bem={saved['id']}")
    except ValueError as exc:
        _flash(request, "error", str(exc))
        return _redirect(request, "/patrimonio")


@app.post("/patrimonio/remover")
def patrimonio_remove_route(request: Request, csrf_token: str = Form(...), asset_id: int = Form(...)):
    _check_csrf(request, csrf_token)
    try:
        res = patrimonio.delete_asset(asset_id)
        _flash(request, "success", f"Bem '{res['name']}' removido.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, "/patrimonio")


@app.post("/patrimonio/conta-fixa")
def patrimonio_conta_fixa_route(
    request: Request,
    csrf_token: str = Form(...),
    asset_id: int = Form(...),
    kind: str = Form("imposto"),
    frequency: str = Form("yearly"),
):
    _check_csrf(request, csrf_token)
    try:
        rec = patrimonio.criar_conta_fixa_do_bem(asset_id, kind=kind, frequency=frequency, author="usuario")
        _flash(request, "success", f"Conta fixa '{rec['description']}' criada em Gastos › Planejamento › Contas fixas.")
    except ValueError as exc:
        _flash(request, "error", str(exc))
    return _redirect(request, f"/patrimonio?bem={asset_id}")
