"""A frase que abre cada tela: responde à pergunta principal dela antes de qualquer número.

Cada função devolve (resposta, complemento). Os valores saem com a classe .money, que o modo discreto borra; por isso
as partes são Markup e todo texto que vem do usuário passa pelo escape do format().
"""
from __future__ import annotations

from datetime import date
from typing import Any

from markupsafe import Markup

from .formatting import brl, brl_whole, date_br, day_month, month_long, pct, plural

Frase = tuple[Markup, Markup]
NUMEROS = {1: "uma", 2: "duas", 3: "três", 4: "quatro", 5: "cinco", 6: "seis", 7: "sete", 8: "oito", 9: "nove", 10: "dez"}
POUCO = 0.05  # até 5% acima do orçamento ainda é "por pouco"


def _m(cents: int | None, cheio: bool = False) -> Markup:
    return Markup('<span class="money">{}</span>').format((brl if cheio else brl_whole)(abs(cents or 0)))


def _f(texto: str, **valores: Any) -> Markup:
    return Markup(texto).format(**valores)


def _maiuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


def _dia(iso: str, hoje: date | None = None) -> str:
    """'17 de março' no ano corrente; com o ano, quando é outro."""
    return day_month(iso) + ("" if iso[:4] == str((hoje or date.today()).year) else f" de {iso[:4]}")


def inicio(total: int | None, mudou: int | None, nome: str | None = None, bens: int = 0) -> Frase:
    if total is None:
        return (_f("Seus bens valem {v}.", v=_m(bens)) if bens else _f("Ainda falta um saldo para somar."),
                _f("Importe um extrato ou uma posição para ver o patrimônio financeiro."))
    quem = nome or "Você"
    lead = (_f("{q} tem {v}.", q=quem, v=_m(total, True)) if total >= 0
            else _f("{q} deve {v} a mais do que tem.", q=quem, v=_m(total, True)))
    if mudou is None:
        return lead, _f("Em 30 dias, dá para comparar com hoje.")
    if abs(mudou) < 100:
        return lead, _f("Igualzinho a 30 dias atrás.")
    return lead, _f("São {v} a {s} que há 30 dias.", v=_m(mudou), s="mais" if mudou > 0 else "menos")


def gastos(mes: str, corrente: bool, orcamento: dict[str, Any], saiu: int, antes: int | None, mes_antes: str | None,
           da_casa: bool = False) -> Frase:
    """`da_casa`: na visão de um titular, o orçamento continua sendo o da casa e a frase diz isso."""
    nome, quem = month_long(mes), "A casa" if da_casa else "Você"
    limite, gasto = orcamento.get("total_limit") or 0, orcamento.get("total_spent") or 0
    if orcamento.get("items") and limite:
        sobra = limite - gasto
        if sobra < 0:
            pouco = -sobra <= limite * POUCO
            faltam = orcamento.get("days_left") or 0
            lead = _f("{n} passou {v} do orçamento{c}.", n=_maiuscula(nome), v=_m(sobra), c=" da casa" if da_casa else "")
            if not corrente:
                return lead, _f("Foram {v} no mês.", v=_m(gasto))
            resto = f"faltam {plural(faltam, 'dia', 'dias')}" if faltam != 1 else "falta um dia"
            return lead, _f("Foi por pouco, mas ainda {r}.", r=resto) if pouco else _f("E ainda {r} de mês.", r=resto)
        if not corrente:
            return (_f("{q} gastou {v} em {n}.", q=quem, v=_m(gasto), n=nome), _f("Sobraram {v} do orçamento. Boi na linha.", v=_m(sobra)))
        lead = _f("{q} gastou {v} em {n}.", q=quem, v=_m(gasto), n=nome)
        if orcamento.get("per_day") is not None:
            return lead, _f("Cabem {v} por dia até o fim do mês.", v=_m(orcamento["per_day"]))
        return lead, _f("O orçamento é de {v}.", v=_m(limite))
    if not saiu:
        return _f("Nenhum gasto em {n}.", n=nome), _f("O boi agradece." if corrente else "Mês de boi magro.")
    lead = _f("Você gastou {v} em {n}.", v=_m(saiu), n=nome)
    if not antes or not mes_antes:
        return lead, _f("É o primeiro mês por aqui.")
    if corrente:  # mês incompleto contra mês fechado não é comparação justa: só informa
        return lead, _f("Em {n}, o mês todo, foram {v}.", n=month_long(mes_antes), v=_m(antes))
    return lead, _f("São {v} a {s} que em {n}.", v=_m(saiu - antes), s="mais" if saiu >= antes else "menos", n=month_long(mes_antes))


def orcamento(status: dict[str, Any]) -> Frase:
    limite, gasto = status.get("total_limit") or 0, status.get("total_spent") or 0
    risco = status.get("at_risk") or 0
    tail = _f("Foram {g} dos {l} do mês.", g=_m(gasto), l=_m(limite))
    if risco:
        return _f("{n} {s} em risco.", n=_maiuscula(NUMEROS.get(risco, str(risco))), s="meta está" if risco == 1 else "metas estão"), tail
    return _f("Todas as metas estão no ritmo."), tail


def fixas(agenda: dict[str, Any]) -> Frase:
    mes, falta = month_long(agenda["month"]), agenda["total_pending_cents"]
    atraso = agenda["count_overdue"]
    if not agenda["items"]:
        return _f("Nenhuma conta fixa em {m}.", m=mes), _f("Mês raro. Aproveite.")
    if not falta:
        return _f("As contas de {m} estão pagas.", m=mes), _f("Foram {v}. Pode respirar.", v=_m(agenda["total_paid_cents"]))
    lead = _f("Faltam {v} de contas em {m}.", v=_m(falta), m=mes)
    if atraso:
        return lead, _f("{n}.", n=_maiuscula(plural(atraso, "conta está atrasada", "contas estão atrasadas")))
    return lead, _f("Nenhuma está atrasada.")


def investimentos(total: int, r12: dict[str, Any]) -> Frase:
    lead = _f("Você tem {v} investidos.", v=_m(total))
    twr, cdi = r12.get("twr"), r12.get("cdi")
    if twr is None:
        return lead, _f("Ações e FIIs ainda não têm 12 meses de histórico.")
    verbo = "renderam" if twr >= 0 else "caíram"
    return lead, _f("Ações e FIIs {b} {p} em 12 meses{c}.", b=verbo, p=pct(abs(twr), 1, False),
                    c=f", contra {pct(cdi, 1, False)} do CDI" if cdi is not None else "")


def carteira(valor: int, resultado: int | None) -> Frase:
    lead = _f("Suas ações e FIIs valem {v}.", v=_m(valor))
    if resultado is None:
        return lead, _f("Importe as negociações para saber o lucro.")
    if not resultado:
        return lead, _f("É o que você pagou por eles.")
    return lead, _f("São {v} a {s} do que você pagou.", v=_m(resultado), s="mais" if resultado > 0 else "menos")


def renda_fixa(total: int, ganho: int | None, vencimento: str | None, hoje: date | None = None) -> Frase:
    partes = []
    if ganho is not None:
        partes.append(_f("{v} vieram de rendimento.", v=_m(ganho)) if ganho >= 0 else _f("Hoje vale {v} a menos do que foi aplicado.", v=_m(ganho)))
    if vencimento:
        partes.append(_f("O próximo vencimento é em {d}.", d=_dia(vencimento, hoje)))
    return _f("Você tem {v} em renda fixa.", v=_m(total)), Markup(" ").join(partes)


def previdencia(total: int, ganho: int | None, extrato: str) -> Frase:
    lead = _f("Sua previdência soma {v}.", v=_m(total))
    if ganho is None:
        return lead, _f("É o saldo do extrato de {d}.", d=date_br(extrato))
    return lead, _f("{v} vieram de rendimento.", v=_m(ganho)) if ganho >= 0 else _f("São {v} a menos do que você aportou.", v=_m(ganho))


def proventos(em_12m: int, por_mes: int) -> Frase:
    if em_12m <= 0:
        return _f("Nada rendeu sozinho em 12 meses."), _f("Dividendos e saldo em conta que rende aparecem aqui.")
    return (_f("Seu dinheiro rendeu {v} sozinho em 12 meses.", v=_m(em_12m)),
            _f("Dá {v} por mês, sem levantar da cadeira.", v=_m(por_mes)))


def metas(snap: dict[str, Any]) -> Frase:
    if not snap["configured"]:
        return _f("Falta dizer aonde você quer chegar."), _f("Defina a reserva e a divisão da carteira.")
    reserva = snap["reserve"]
    if reserva.get("gap") and reserva["gap"] > 0:
        return (_f("Primeiro, a reserva de emergência."), _f("Faltam {v} para completar.", v=_m(reserva["gap"])))
    fora = [b for b in snap["buckets"] if b["drift"] is not None and b["drift"] <= -0.05]
    if fora:
        pior = min(fora, key=lambda b: b["drift"])
        return (_f("O próximo aporte vai para {n}.", n=pior["label"][:1].lower() + pior["label"][1:]),
                _f("Está em {p} e a meta é {m}.", p=pct(pior["pct"], 1, False), m=pct(pior["target_pct"], 0, False)))
    return _f("Sua carteira está dentro das metas."), _f("Agora é só não mexer demais.")


def bens(total: int, ativos: list[dict[str, Any]]) -> Frase:
    lead = _f("Seus bens valem {v}.", v=_m(total))
    partes: list[Markup] = []
    for tipo in ("imovel", "veiculo"):
        grupo = [a for a in ativos if a["asset_type"] == tipo and a.get("gain_cents") is not None]
        soma = sum(a["gain_cents"] for a in grupo)
        if not soma:
            continue
        subiu, um = soma > 0, len(grupo) == 1
        if tipo == "imovel":
            partes.append(_f("O imóvel {v}." if um else "Os imóveis {v}.", v=("subiu" if subiu else "caiu") if um else ("subiram" if subiu else "caíram")))
        elif um:
            carro = grupo[0].get("subtype") == "carro"
            nome = "O carro" if carro else "O veículo"
            partes.append(_f("{n} subiu, acredite.", n=nome) if subiu else _f("{n}, como todo {t}, caiu.", n=nome, t="carro" if carro else "veículo"))
        else:
            partes.append(_f("Os veículos subiram, acredite.") if subiu else _f("Os veículos, como sempre, caíram."))
    return lead, Markup(" ").join(partes) or _f("Atualize a avaliação para acompanhar o valor.")


def imposto(est: dict[str, Any], nome: str | None = None) -> Frase:
    """`nome`: de quem é a estimativa, quando a casa tem mais de um titular."""
    quem, pago = nome or "Você", est["irrf"] + est["carne_leao"]
    conta = _f("O Leão ficou com {p}, e o imposto do ano é {d}.", p=_m(pago), d=_m(est["devido"]))
    if est["resultado"] == "restituir":
        return _f("{q} deve receber {v} de volta.", q=quem, v=_m(est["saldo"])), conta
    if est["resultado"] == "pagar":
        return _f("{q} deve pagar {v} ao Leão.", q=quem, v=_m(est["saldo"])), conta
    return _f("{q} está quite com o Leão.", q=quem), _f("Nada a pagar nem a receber pela estimativa.")


def imposto_bolsa(rv: dict[str, Any], ano: int) -> Frase:
    if rv["bloqueado"]:
        tail = _f("Resolva as pendências antes de confiar neste número.")
    elif rv["darfs"]:
        aberto = [d for d in rv["darfs"] if d["pago"] is None]
        tail = _f("{n} sem pagamento registrado.", n=plural(len(aberto), "DARF", "DARFs")) if aberto else _f("Todos os DARFs estão pagos.")
    else:
        tail = _f("Nenhum DARF para pagar.")
    if rv["imposto_ano"]:
        return _f("A bolsa gerou {v} de imposto em {a}.", v=_m(rv["imposto_ano"], True), a=ano), tail
    return _f("A bolsa não gerou imposto em {a}.", a=ano), tail


def deducoes(est: dict[str, Any], totais: dict[str, int], ano: int) -> Frase:
    lead = _f("Você tem {v} em despesas dedutíveis.", v=_m(sum(totais.values()))) if sum(totais.values()) else _f("Nenhuma despesa dedutível em {a}.", a=ano)
    if not est["tem_fontes"]:
        return lead, _f("Cadastre sua renda para ver quanto elas valem.")
    completo, simples = est["modelos"]["completo"]["devido"], est["modelos"]["simplificado"]["devido"]
    if est["melhor"] == "completo":
        return lead, _f("Com elas, o modelo completo sai {v} mais barato.", v=_m(simples - completo)) if simples > completo else _f("Os dois modelos dão no mesmo.")
    return lead, _f("Por enquanto, o modelo simplificado ainda compensa.")


def declaracao(dec: dict[str, Any]) -> Frase:
    fichas, pendencias = len(dec["secoes"]), dec["resumo"]["pendencias_bolsa"]
    if not fichas:
        return _f("Nada para declarar ainda."), _f("Cadastre a renda e importe as operações da bolsa.")
    lead = _f("A declaração de {a} tem {n}.", a=dec["exercicio"], n=plural(fichas, "ficha", "fichas"))
    if pendencias:
        return lead, _f("Antes de copiar, resolva {n} na bolsa.", n=plural(pendencias, "pendência", "pendências"))
    return lead, _f("Copie uma por uma, na ordem do programa da Receita.")


def revisar(itens: list[dict[str, Any]]) -> Frase:
    if not itens:
        return _f("Nada pede sua atenção."), _f("Pode fechar o app e ir viver.")
    n, prazo = len(itens), sum(1 for i in itens if i.get("group") == "prazo")
    lead = _f("{q} {s} sua atenção.", q=_maiuscula(NUMEROS.get(n, str(n))), s="coisa pede" if n == 1 else "coisas pedem")
    if prazo:
        return lead, _f("Nenhuma morde, mas {q} {v} prazo." if n > 1 else "Não morde, mas tem prazo.",
                        q=NUMEROS.get(prazo, str(prazo)), v="tem" if prazo == 1 else "têm")
    return lead, _f("Nenhuma morde e nenhuma tem prazo." if n > 1 else "Não morde e não tem prazo.")


def pendencias(divergencias: int, conferir: int, transferencias: int, avisos: int) -> Frase:
    if not (conferir or transferencias or avisos):
        return _f("Tudo bate."), _f("Saldos e posições conferem com as movimentações.")
    lead = (_f("{n} para resolver.", n=_maiuscula(plural(divergencias, "divergência", "divergências"))) if divergencias
            else _f("Nenhuma divergência."))
    if avisos:
        return lead, _f("Seus ativos têm {n} para olhar com calma.", n=plural(avisos, "aviso", "avisos"))
    return lead, _f("{n} para conferir.", n=_maiuscula(plural(conferir - divergencias + transferencias, "item", "itens")))


def sugestoes(abertas: int, tem_alguma: bool) -> Frase:
    if abertas:
        return (_f("A IA tem {n} para o orçamento.", n=plural(abertas, "sugestão", "sugestões")), _f("São sugestões, não ordens. Quem manda é você."))
    if tem_alguma:
        return _f("Nenhuma sugestão esperando resposta."), _f("As recomendações abaixo são para ler, não para obedecer.")
    return _f("A IA ainda não sugeriu nada."), _f("Peça uma análise ao seu agente e ela aparece aqui.")
