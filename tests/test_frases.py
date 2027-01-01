"""A frase que abre cada tela: o que ela diz em cada situação."""
from __future__ import annotations

from datetime import date

import pytest

from app.services import frases

ANO = date.today().year  # no ano corrente a frase diz só o mês


def _texto(frase) -> str:
    from markupsafe import Markup

    return " ".join(Markup(p).striptags().replace("\xa0", " ") for p in frase if p)


ORC = {"items": [1], "total_limit": 900_000, "total_spent": 92_200, "per_day": 26_100, "days_left": 30}


@pytest.mark.parametrize(("args", "esperado"), [
    ((40_703_389, 493_800), "Você tem R$ 407.033,89. São R$ 4.938 a mais que há 30 dias."),
    ((40_703_389, -493_800), "Você tem R$ 407.033,89. São R$ 4.938 a menos que há 30 dias."),
    ((1000, 0), "Você tem R$ 10,00. Igualzinho a 30 dias atrás."),
    ((-100_000, None), "Você deve R$ 1.000,00 a mais do que tem. Em 30 dias, dá para comparar com hoje."),
])
def test_inicio(args, esperado):
    assert _texto(frases.inicio(*args)) == esperado


def test_inicio_sem_saldo_fala_dos_bens():
    assert _texto(frases.inicio(None, None, bens=5_000_000)).startswith("Seus bens valem R$ 50.000.")


def test_gastos_dentro_do_orcamento_diz_quanto_cabe_por_dia():
    assert _texto(frases.gastos(f"{ANO}-02", True, ORC, 92_200, None, None)) == (
        "Você gastou R$ 922 em fevereiro. Cabem R$ 261 por dia até o fim do mês.")


@pytest.mark.parametrize(("gasto", "fim"), [(920_000, "Foi por pouco, mas ainda falta um dia."), (1_200_000, "E ainda falta um dia de mês.")])
def test_gastos_acima_do_orcamento(gasto, fim):
    texto = _texto(frases.gastos(f"{ANO}-02", True, {**ORC, "total_spent": gasto, "days_left": 1}, gasto, None, None))
    assert texto.startswith("Fevereiro passou R$ ") and texto.endswith(fim)


def test_gastos_do_titular_diz_que_o_orcamento_e_da_casa():
    assert _texto(frases.gastos(f"{ANO}-02", True, ORC, 92_200, None, None, da_casa=True)).startswith("A casa gastou")


def test_gastos_sem_orcamento_compara_so_mes_fechado():
    corrente = _texto(frases.gastos(f"{ANO}-02", True, {}, 50_000, 100_000, f"{ANO}-01"))
    fechado = _texto(frases.gastos(f"{ANO}-02", False, {}, 50_000, 100_000, f"{ANO}-01"))
    assert corrente == "Você gastou R$ 500 em fevereiro. Em janeiro, o mês todo, foram R$ 1.000."
    assert fechado == "Você gastou R$ 500 em fevereiro. São R$ 500 a menos que em janeiro."


@pytest.mark.parametrize(("itens", "esperado"), [
    ([], "Nada pede sua atenção. Pode fechar o app e ir viver."),
    ([{"group": "prazo"}], "Uma coisa pede sua atenção. Não morde, mas tem prazo."),
    ([{"group": "prazo"}, {}, {}], "Três coisas pedem sua atenção. Nenhuma morde, mas uma tem prazo."),
    ([{}, {}], "Duas coisas pedem sua atenção. Nenhuma morde e nenhuma tem prazo."),
])
def test_revisar(itens, esperado):
    assert _texto(frases.revisar(itens)) == esperado


def test_nome_com_html_sai_escapado_e_valor_pode_ser_escondido():
    lead, _ = frases.inicio(100, None, nome="<b>Ana</b>")
    assert "&lt;b&gt;Ana" in lead and '<span class="money">' in lead
