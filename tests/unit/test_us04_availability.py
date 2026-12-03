"""US04 — Registar aulas e disponibilidade (validação e sobreposições, NF05)."""

from datetime import date, time

import pytest

from app.domain.availability import Period, check_no_overlap, free_windows, validate_period
from app.domain.errors import ConflictError, InvalidInputError

MONDAY = date(2026, 11, 2)


def P(kind, start, end, weekday=None, specific_date=None, id=None):
    return Period(kind=kind, start=time(*start), end=time(*end), weekday=weekday, specific_date=specific_date, id=id)


def test_US04_aceita_periodo_valido():
    validate_period(P("aula", (9, 0), (11, 0), weekday=0))


@pytest.mark.parametrize(
    "period, message",
    [
        (P("aula", (11, 0), (9, 0), weekday=0), "posterior à hora de início"),
        (P("aula", (9, 0), (9, 0), weekday=0), "posterior à hora de início"),
        (P("ferias", (9, 0), (11, 0), weekday=0), "Tipo de período inválido"),
        (P("aula", (9, 0), (11, 0)), "dia da semana ou uma data"),
        (P("aula", (9, 0), (11, 0), weekday=0, specific_date=MONDAY), "dia da semana ou uma data"),
        (P("aula", (9, 0), (11, 0), weekday=7), "entre 0"),
    ],
    ids=["fim_antes_do_inicio", "duracao_zero", "tipo_desconhecido", "sem_dia", "dia_e_data", "dia_7"],
)
def test_US04_rejeita_periodo_invalido(period, message):
    with pytest.raises(InvalidInputError, match=message):
        validate_period(period)


def test_US04_rejeita_sobreposicao_no_mesmo_dia_da_semana():
    existing = [P("aula", (9, 0), (11, 0), weekday=0, id=1)]
    with pytest.raises(ConflictError, match="sobrepõe-se"):
        check_no_overlap(P("livre", (10, 30), (12, 0), weekday=0), existing)


def test_US04_aceita_periodos_encostados_e_noutros_dias():
    existing = [P("aula", (9, 0), (11, 0), weekday=0, id=1)]
    check_no_overlap(P("livre", (11, 0), (13, 0), weekday=0), existing)
    check_no_overlap(P("livre", (9, 0), (11, 0), weekday=1), existing)


def test_US04_aceita_excecao_pontual_sobre_periodo_semanal():
    existing = [P("livre", (14, 0), (18, 0), weekday=0, id=1)]
    check_no_overlap(P("indisponivel", (15, 0), (16, 0), specific_date=MONDAY), existing)


def test_US04_janelas_livres_descontam_aulas_e_indisponibilidades():
    periods = [
        P("livre", (9, 0), (20, 0), weekday=0),
        P("aula", (11, 0), (13, 0), weekday=0),
        P("indisponivel", (15, 0), (16, 0), specific_date=MONDAY),
    ]
    assert free_windows(MONDAY, periods) == [(540, 660), (780, 900), (960, 1200)]
    assert free_windows(date(2026, 11, 9), periods) == [(540, 660), (780, 1200)]  # exceção só no dia 2
    assert free_windows(date(2026, 11, 3), periods) == []  # terça sem períodos livres
