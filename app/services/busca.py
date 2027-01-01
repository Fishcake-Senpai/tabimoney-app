"""Busca geral (lupa em toda tela e Ctrl+K): telas, ativos, lançamentos, categorias, contas fixas, bens e análises.

Só lê o que as telas já mostram, respeitando o titular escolhido, e nada sai desta máquina.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import quote, urlencode

from . import analytics, fundamentals, patrimonio, recurring, spending, transactions as tx_service
from .formatting import brl, brl_signed, brl_whole, date_br, plural, tx_title

POR_GRUPO = 5
MINIMO = 2  # uma letra só casa com quase tudo

# (título, endereço, ícone, outras palavras que levam à tela)
TELAS = [
    ("Início", "/", "house", "patrimonio financeiro resumo total evolucao"),
    ("Gastos", "/contas", "wallet", "despesas receitas mes categorias contas cartoes fatura entrou saiu"),
    ("Próximos dias", "/contas/proximos", "calendar-clock", "livre salario saldo previsto assinaturas parcelas vencimento cartao"),
    ("Lançamentos", "/contas/lancamentos", "receipt", "extrato transacoes compras csv exportar"),
    ("Orçamento", "/contas/orcamento", "target", "metas de gasto limite planejamento"),
    ("Contas fixas", "/contas/fixas", "repeat", "recorrentes aluguel agenda boletos planejamento"),
    ("Investimentos", "/investimentos", "trending-up", "alocacao aporte evolucao"),
    ("Ações e FIIs", "/carteira", "chart-line", "carteira bolsa posicoes rentabilidade fundamentos etf ibovespa"),
    ("Renda fixa", "/renda-fixa", "landmark", "cdb tesouro lci caixinha vencimento"),
    ("Previdência", "/previdencia", "shield-check", "pgbl vgbl aposentadoria aporte"),
    ("Proventos", "/rendimentos", "coins", "dividendos jcp rendimentos cdi renda passiva"),
    ("Metas de investimento", "/metas", "target", "alocacao reserva de emergencia horizonte onde aportar"),
    ("Bens", "/patrimonio", "building-2", "imovel casa apartamento carro veiculo fipe iptu ipva"),
    ("Impostos", "/imposto-de-renda", "landmark", "imposto de renda ir restituicao leao salario estimativa"),
    ("Imposto da bolsa", "/imposto-de-renda/acoes", "receipt", "darf ir acoes fundos prejuizo"),
    ("Deduções", "/imposto-de-renda/deducoes", "heart-pulse", "ir saude educacao medico dependente"),
    ("Declaração", "/imposto-de-renda/declaracao", "file-text", "ir receita fichas ajuste anual"),
    ("Revisar", "/revisar", "inbox", "atencao pendencias avisos"),
    ("Pendências", "/conciliacao", "scale", "conciliacao divergencia transferencias"),
    ("Sugestões da IA", "/recomendacoes", "sparkles", "recomendacoes carteira modelo agente"),
    ("Análises", "/analises", "file-text", "relatorios teses ia"),
    ("Importar arquivo", "/importar", "upload", "ofx csv xlsx b3 extrato fatura"),
    ("Configurações", "/configuracoes", "settings", "nome ajustes preferencias"),
    ("Tema claro ou escuro", "/configuracoes#aparencia", "palette", "aparencia cores discreto"),
    ("Open Finance", "/configuracoes#open-finance", "landmark", "pluggy banco conexao sincronizar"),
    ("Titulares", "/configuracoes#titulares", "users-round", "familia casal pessoa cpf"),
    ("Categorias", "/configuracoes#categorias", "tag", "icones regras"),
    ("Conectar à IA", "/configuracoes#ia", "sparkles", "claude mcp agente"),
    ("Dados e backup", "/configuracoes#dados", "database", "copia restaurar senha exportar"),
    ("Atualizações", "/configuracoes#atualizacoes", "refresh-cw", "versao nova"),
]


def _nota(texto: str, termo: str) -> int | None:
    """Quanto menor, melhor: começa com o termo, tem uma palavra que começa com ele, ou só contém."""
    alvo = spending.normalize(texto)
    if alvo.startswith(termo):
        return 0
    if f" {termo}" in alvo:
        return 1
    return 2 if termo in alvo else None


def _melhores(candidatos: list[tuple[int | None, dict[str, Any]]]) -> list[dict[str, Any]]:
    achados = [(nota, item) for nota, item in candidatos if nota is not None]
    return [item for _, item in sorted(achados, key=lambda par: par[0])][:POR_GRUPO]


def _telas(termo: str) -> list[dict[str, Any]]:
    candidatos = []
    for titulo, href, icone, extra in TELAS:
        nota = _nota(titulo, termo)
        if nota is None and len(termo) >= 3 and f" {termo}" in f" {extra}":
            nota = 3
        candidatos.append((nota, {"title": titulo, "sub": "", "href": href, "icon": icone}))
    return _melhores(candidatos)


def _ativos(termo: str, member: int | None) -> list[dict[str, Any]]:
    candidatos = []
    for a in analytics.get_book(member).assets():
        nota = min((n for n in (_nota(a["ticker"], termo), _nota(a["name"] or "", termo)) if n is not None), default=None)
        tem = a["qty"] > analytics.QTY_EPSILON
        candidatos.append((nota, {"title": a["ticker"], "sub": a["name"] if a["name"] != a["ticker"] else a["asset_class"],
                                  "href": "/ativo/" + quote(a["ticker"]), "icon": "chart-line",
                                  "value": brl(a["value"]) if tem else "", "end": "" if tem else "Encerrada"}))
    return _melhores(candidatos)


def buscar(texto: str, member: int | None = None) -> dict[str, Any]:
    """{"termo", "grupos": [{"title", "items", "more"?}], "total"}. Cada item tem title, sub, href, icon, value e end."""
    digitado = " ".join((texto or "").split())[:120]
    termo = spending.normalize(digitado)
    if len(termo) < MINIMO:
        return {"termo": digitado, "grupos": [], "total": 0}

    grupos: list[dict[str, Any]] = [
        {"title": "Ir para", "items": _telas(termo)},
        {"title": "Ativos", "items": _ativos(termo, member)},
    ]

    tudo = analytics.cash_transactions(member=member)
    gastas = {t["category"] for t in tudo if t["category"] and t["amount_cents"] < 0}
    grupos.append({"title": "Categorias", "items": _melhores([
        (_nota(c, termo), {"title": c, "sub": "Gastos por mês", "href": "/contas/gastos/" + quote(c), "category": c})
        for c in sorted(gastas & set(spending.known_categories()), key=spending.normalize)])})

    achados = tx_service.filter_transactions(tudo, search=digitado)
    grupo = {"title": "Lançamentos", "items": [
        {"title": tx_title(t["description"]), "sub": f"{t['category'] or 'Sem categoria'} · {t['account_name']}",
         "href": f"/contas/lancamentos?{urlencode({'busca': digitado})}#tx-{t['id']}", "category": t["category"] or "",
         "value": brl_signed(t["amount_cents"]), "up": t["amount_cents"] > 0, "end": date_br(t["transaction_date"])}
        for t in achados[:POR_GRUPO]]}
    if len(achados) > POR_GRUPO:
        grupo["more"] = {"href": "/contas/lancamentos?" + urlencode({"busca": digitado}),
                         "text": f"Ver os {plural(len(achados), 'lançamento', 'lançamentos')}"}
    grupos.append(grupo)

    grupos.append({"title": "Contas fixas", "items": _melhores([
        (_nota(r["description"], termo), {"title": r["description"], "sub": r["frequency_label"], "href": "/contas/fixas",
                                          "category": r["category"] or "", "value": brl(abs(r["amount_cents"]))})
        for r in recurring.list_recurring(member=member)])})

    livro = analytics.get_book(member)
    grupos.append({"title": "Renda fixa", "items": _melhores([
        (_nota(f"{p['name']} {p['issuer'] or ''}", termo),
         {"title": p["name"], "sub": p["issuer"] or p["account"], "href": "/renda-fixa", "icon": "landmark", "value": brl(p["gross"])})
        for p in livro.fixed_income()])})
    grupos.append({"title": "Bens", "items": _melhores([
        (_nota(f"{b['name']} {b['subtype_label']}", termo),
         {"title": b["name"], "sub": b["subtype_label"], "href": f"/patrimonio?bem={b['id']}",
          "icon": {"imovel": "house", "veiculo": "car"}.get(b["asset_type"], "layers"), "value": brl_whole(b["effective_value_cents"])})
        for b in patrimonio.summary(member=member)["assets"]])})
    grupos.append({"title": "Análises da IA", "items": _melhores([
        (_nota(f"{r['title']} {r['ticker'] or ''}", termo),
         {"title": r["title"], "sub": " · ".join(x for x in (r["ticker"] or r["subject"], r["period"]) if x),
          "href": f"/analises/{r['id']}", "icon": "file-text"})
        for r in fundamentals.reports(limit=200)])})

    grupos = [g for g in grupos if g["items"]]
    return {"termo": digitado, "grupos": grupos, "total": sum(len(g["items"]) for g in grupos)}
