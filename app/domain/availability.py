"""Regras de disponibilidade (US04, NF05).

Um período é semanal (repete-se num dia da semana) ou pontual (numa data
específica). Tipos: "aula", "livre" e "indisponivel". Só os períodos "livre"
recebem sessões de estudo; aulas e indisponibilidades são sempre bloqueios.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time

from app.domain.errors import ConflictError, InvalidInputError

KINDS = ("aula", "livre", "indisponivel")
KIND_NAMES = {"aula": "aula", "livre": "livre", "indisponivel": "indisponível"}
WEEKDAYS_PT = ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo")


@dataclass(frozen=True)
class Period:
    kind: str
    start: time
    end: time
    weekday: int | None = None  # 0 = segunda-feira … 6 = domingo
    specific_date: date | None = None
    id: int | None = None

    def applies_to(self, day: date) -> bool:
        if self.specific_date is not None:
            return self.specific_date == day
        return self.weekday == day.weekday()

    def describe(self) -> str:
        when = (
            self.specific_date.strftime("%d-%m-%Y")
            if self.specific_date is not None
            else WEEKDAYS_PT[self.weekday or 0]
        )
        return f"{when} {self.start:%H:%M}–{self.end:%H:%M} ({KIND_NAMES.get(self.kind, self.kind)})"


def to_minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def validate_period(period: Period) -> None:
    """Valida um período isolado; lança InvalidInputError com mensagem clara."""
    if period.kind not in KINDS:
        raise InvalidInputError(f"Tipo de período inválido: {period.kind!r}. Use aula, livre ou indisponivel.")
    if (period.weekday is None) == (period.specific_date is None):
        raise InvalidInputError("Indique um dia da semana ou uma data específica (apenas um dos dois).")
    if period.weekday is not None and not 0 <= period.weekday <= 6:
        raise InvalidInputError("O dia da semana tem de estar entre 0 (segunda) e 6 (domingo).")
    if to_minutes(period.end) <= to_minutes(period.start):
        raise InvalidInputError("A hora de fim tem de ser posterior à hora de início.")


def _same_scope(a: Period, b: Period) -> bool:
    if a.specific_date is not None or b.specific_date is not None:
        return a.specific_date == b.specific_date
    return a.weekday == b.weekday


def _overlaps(a: Period, b: Period) -> bool:
    return to_minutes(a.start) < to_minutes(b.end) and to_minutes(b.start) < to_minutes(a.end)


def check_no_overlap(new: Period, existing: list[Period]) -> None:
    """Impede sobreposições no mesmo dia da semana (ou na mesma data).

    Um período pontual pode sobrepor-se a um semanal: serve precisamente para
    registar exceções (ex.: indisponível numa segunda-feira concreta).
    """
    validate_period(new)
    for other in existing:
        if other.id is not None and other.id == new.id:
            continue
        if _same_scope(new, other) and _overlaps(new, other):
            raise ConflictError(f"O período {new.describe()} sobrepõe-se a {other.describe()}.")


def _subtract(intervals: list[tuple[int, int]], block: tuple[int, int]) -> list[tuple[int, int]]:
    result: list[tuple[int, int]] = []
    for start, end in intervals:
        if block[1] <= start or block[0] >= end:
            result.append((start, end))
            continue
        if block[0] > start:
            result.append((start, block[0]))
        if block[1] < end:
            result.append((block[1], end))
    return result


def free_windows(day: date, periods: list[Period]) -> list[tuple[int, int]]:
    """Janelas livres de um dia, em minutos desde a meia-noite, ordenadas.

    Livre = união dos períodos "livre" que se aplicam ao dia, menos todas as
    aulas e indisponibilidades desse dia (semanais ou pontuais).
    """
    today = [p for p in periods if p.applies_to(day)]
    windows = sorted((to_minutes(p.start), to_minutes(p.end)) for p in today if p.kind == "livre")
    merged: list[tuple[int, int]] = []
    for start, end in windows:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    for blocker in today:
        if blocker.kind != "livre":
            merged = _subtract(merged, (to_minutes(blocker.start), to_minutes(blocker.end)))
    return [w for w in merged if w[1] > w[0]]
