"""Saúde das conexões do Open Finance: o que aconteceu na última sincronização de cada Item ID.

Cada sincronização, manual ou automática, grava um estado por item (app_setting `pluggy_item_status:<item>`). Dele
saem duas coisas: quais itens a rotina diária ainda precisa buscar hoje e os avisos de Revisar. Uma autorização
vencida não dá erro na API da Pluggy: o item continua respondendo, só que com dados parados ou listas vazias. Por
isso o aviso olha também a situação do item, a data dos dados e o vencimento da autorização.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from app.db import get_setting, set_setting
from app.services import household
from app.services.formatting import date_br

LOCAL = ZoneInfo("America/Sao_Paulo")
KEY = "pluggy_item_status:"
AUTO_KEY = "pluggy_auto_enabled"
DAY_STARTS_AT = 6         # o dia da rotina vira às 6h: antes disso o Meu Pluggy pode não ter renovado os dados
RETRY_AFTER = timedelta(hours=3)
MAX_TRIES = 3             # tentativas automáticas por dia para um item que falha
FAILURE_GRACE = timedelta(hours=48)  # internet fora por pouco tempo não vira aviso
STALE_DAYS = 4            # o Meu Pluggy renova todo dia; passou disso, o banco parou de responder
CONSENT_WARNING_DAYS = 15

RENEW = "Autorize o banco de novo no Meu Pluggy e, se o Item ID mudar, troque em Configurações."

# https://docs.pluggy.ai/docs/item-lifecycle: situações que só andam com uma ação da pessoa
_ACTIONS = {
    "INVALID_CREDENTIALS": "O banco recusou o acesso. " + RENEW,
    "ACCOUNT_LOCKED": "O banco bloqueou o acesso. Desbloqueie a conta no banco e autorize de novo no Meu Pluggy.",
    "ACCOUNT_CREDENTIALS_RESET": "O banco pediu para trocar a senha. Troque no banco e autorize de novo no Meu Pluggy.",
    "USER_AUTHORIZATION_EXPIRED": "A autorização venceu. " + RENEW,
    "USER_AUTHORIZATION_REVOKED": "A autorização foi cancelada. " + RENEW,
    "ACCOUNT_NEEDS_ACTION": "O banco espera uma ação sua, como aceitar novos termos. Abra o app do banco.",
    "USER_AUTHORIZATION_PENDING": "Falta aprovar o acesso no app do banco.",
}
_ACTION_STATUS = {"LOGIN_ERROR", "WAITING_USER_INPUT", "WAITING_USER_ACTION"}


def access_problem(item: dict[str, Any]) -> str:
    """O que a pessoa precisa fazer para o item voltar a atualizar, ou "" se ele não depende dela."""
    status = str(item.get("status") or "").upper()
    execution = str(item.get("executionStatus") or "").upper()
    if status == "UPDATED":
        return ""
    if execution in _ACTIONS:
        return _ACTIONS[execution]
    return "O banco pede uma nova autorização. " + RENEW if status in _ACTION_STATUS else ""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse(value: object) -> datetime | None:
    try:
        found = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def _routine_day(now: datetime) -> str:
    return (now.astimezone(LOCAL) - timedelta(hours=DAY_STARTS_AT)).date().isoformat()


def state(item_id: str) -> dict[str, Any]:
    try:
        found = json.loads(get_setting(KEY + item_id) or "{}")
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def record(item_id: str, status: str, message: str = "", item: dict[str, Any] | None = None,
           transient: bool = False, whole_connection: bool = False) -> None:
    """Guarda o resultado da sincronização de um item. Sem `item` (falha), mantém o que já se sabia dele."""
    now, previous = _now(), state(item_id)
    day = _routine_day(now)
    failed = status == "failed"
    current = {
        **previous, "status": status, "at": now.isoformat(timespec="seconds"), "message": message[:300],
        "transient": transient, "whole_connection": whole_connection, "day": day,
        "tries": (int(previous.get("tries") or 0) if previous.get("day") == day else 0) + 1,
    }
    if not failed:
        current["ok_at"] = current["at"]
    if item is not None:
        current.update(
            access=access_problem(item), consent=str(item.get("consentExpiresAt") or ""),
            data_at=str(item.get("lastUpdatedAt") or ""),
        )
    set_setting(KEY + item_id, json.dumps(current, ensure_ascii=False))


def retry_now(item_ids: Iterable[str]) -> None:
    """A pessoa mexeu na conexão: a rotina pode tentar de novo já, sem esperar o intervalo nem o dia seguinte."""
    for item_id in item_ids:
        found = state(item_id)
        if found.get("status") == "failed":
            set_setting(KEY + item_id, json.dumps({**found, "at": "", "tries": 0}, ensure_ascii=False))


def auto_enabled() -> bool:
    return get_setting(AUTO_KEY, "1") == "1"


def due_items(now: datetime | None = None) -> list[str]:
    """Itens que a rotina diária ainda precisa buscar: os que não sincronizaram hoje, com intervalo entre falhas."""
    now = now or _now()
    today = _routine_day(now)
    due = []
    for item_id in household.item_ids():
        found = state(item_id)
        last, ok = _parse(found.get("at")), _parse(found.get("ok_at"))
        if ok and _routine_day(ok) == today:
            continue
        if found.get("day") == today and int(found.get("tries") or 0) >= MAX_TRIES:
            continue
        if last and timedelta(0) <= now - last < RETRY_AFTER:
            continue
        due.append(item_id)
    return due


def _local_date(value: object) -> date | None:
    found = _parse(value)
    return found.astimezone(LOCAL).date() if found else None


def _problem(found: dict[str, Any], name: str, now: datetime) -> dict[str, str] | None:
    today = now.astimezone(LOCAL).date()
    consent, data_at, ok = _local_date(found.get("consent")), _local_date(found.get("data_at")), _parse(found.get("ok_at"))
    if consent and consent < today:
        return {"tone": "down", "title": f"{name}: autorização vencida",
                "sub": f"Venceu em {date_br(consent.isoformat())}. {RENEW}"}
    if found.get("access"):
        return {"tone": "down", "title": f"{name}: conexão parada", "sub": found["access"]}
    if found.get("status") == "failed" and not (found.get("transient") and ok and now - ok < FAILURE_GRACE):
        return {"tone": "down", "title": f"{name}: a sincronização falhou", "sub": found.get("message") or ""}
    if data_at and (today - data_at).days >= STALE_DAYS:
        return {"tone": "warn", "title": f"{name}: sem dados novos desde {date_br(data_at.isoformat())}",
                "sub": "O Meu Pluggy costuma renovar todo dia. Confira a conexão deste banco em meu.pluggy.ai."}
    if consent and (consent - today).days <= CONSENT_WARNING_DAYS:
        return {"tone": "warn", "title": f"{name}: autorização vence em {date_br(consent.isoformat())}",
                "sub": "Renove no Meu Pluggy antes disso para o banco não parar de atualizar."}
    return None


def overview() -> dict[str, dict[str, Any]]:
    """Situação de cada Item ID, para Configurações: última sincronização que deu certo e o problema, se houver."""
    now, output = _now(), {}
    for connection in household.connections():
        for item in connection["items"]:
            found = state(item["item_id"])
            name = (item["institution"] or f"Item {item['item_id'][:8]}") + household.suffix(
                item["member_id"], item["member_name"])
            output[item["item_id"]] = {
                "item_id": item["item_id"], "name": name, "connection_id": connection["id"], "connection": connection["label"],
                "ok_at": found.get("ok_at") or "", "whole_connection": bool(found.get("whole_connection")),
                "problem": _problem(found, name, now) if found else None,
            }
    return output


def problems() -> list[dict[str, str]]:
    """Um aviso por banco. Credencial recusada derruba todos os bancos da conexão e vira um aviso só."""
    items: list[dict[str, str]] = []
    seen: set[int] = set()
    for info in overview().values():
        problem = info["problem"]
        if not problem:
            continue
        if info["whole_connection"] and problem["title"].endswith("a sincronização falhou"):
            if info["connection_id"] in seen:
                continue
            seen.add(info["connection_id"])
            problem = {**problem, "title": f"Conexão {info['connection']}: a sincronização falhou"}
        items.append(problem)
    return items
