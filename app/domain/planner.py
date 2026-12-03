"""Planeador determinístico (US05) com explicação das prioridades (US06).

Decisão de arquitetura (ADR-001, Sprint 1): o LLM só interpreta o enunciado; é
este algoritmo — sem aleatoriedade e sem ler o relógio — que decide o plano.
Com os mesmos dados e a mesma configuração produz sempre o mesmo plano (NF04)
e nunca coloca sessões fora dos períodos livres (NF05).

Regras, todas fundamentadas no artigo do Sprint 0:
* Prioridade = peso × urgência (Pinedo, 2016), com urgência = 1 / (1 + dias até ao prazo).
* Margem sobre a estimativa (fator 1,25 por omissão) contra a falácia do
  planeamento (Buehler et al., 1994).
* Prática distribuída (Dunlosky et al., 2013): cada tarefa é dividida em sessões
  de no máximo 90 minutos e, sempre que possível, no máximo uma sessão da mesma
  tarefa por dia.
* Limite diário de minutos de estudo definido pelo estudante.
* O trabalho tem de terminar antes do dia do prazo (o próprio dia não conta).
* Dentro de um entregável, as tarefas respeitam a ordem do enunciado: uma tarefa
  só começa depois de terminada a última sessão da tarefa anterior.
* As sessões já marcadas por outros projetos (`busy`) contam como tempo ocupado e
  para o limite diário: dois projetos nunca ficam à mesma hora.
* No primeiro dia, nenhuma sessão começa antes de `not_before` (a hora atual,
  quando o plano é gerado para hoje): nunca se agenda trabalho no passado.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, time, timedelta

from app.domain.availability import Period, free_windows

GRANULARITY = 15


@dataclass(frozen=True)
class PlannerConfig:
    daily_limit_minutes: int = 180
    buffer_factor: float = 1.25
    max_session_minutes: int = 90
    min_session_minutes: int = 30
    default_weight_percent: float = 50.0
    horizon_days: int = 28  # usado quando um entregável não tem prazo


@dataclass(frozen=True)
class PlanTask:
    id: int
    title: str
    deliverable_id: int
    deliverable_title: str
    deadline: date | None
    weight_percent: float | None
    estimated_minutes: int
    position: int = 0  # ordem da tarefa dentro do entregável


@dataclass(frozen=True)
class ScheduledSession:
    task_id: int
    day: date
    start: time
    end: time

    @property
    def minutes(self) -> int:
        return (self.end.hour * 60 + self.end.minute) - (self.start.hour * 60 + self.start.minute)


@dataclass
class TaskExplanation:
    task_id: int
    task_title: str
    deliverable_title: str
    rank: int
    priority_label: str
    score: float
    weight_used: float
    weight_missing: bool
    deadline: date | None
    days_left: int
    urgency: float
    estimated_minutes: int
    buffered_minutes: int
    scheduled_minutes: int
    unscheduled_minutes: int
    sessions: int
    text: str = ""


@dataclass
class PlanResult:
    sessions: list[ScheduledSession]
    explanations: list[TaskExplanation]
    warnings: list[str] = field(default_factory=list)

    @property
    def total_scheduled_minutes(self) -> int:
        return sum(s.minutes for s in self.sessions)


def round_up(minutes: float, step: int = GRANULARITY) -> int:
    return int(math.ceil(minutes / step) * step)


def split_into_sessions(total_minutes: int, max_session: int) -> list[int]:
    """Divide o total em sessões equilibradas, múltiplas de 15 minutos."""
    if total_minutes <= 0:
        return []
    count = math.ceil(total_minutes / max_session)
    base = round_up(total_minutes / count)
    chunks: list[int] = []
    remaining = total_minutes
    for _ in range(count):
        size = min(base, remaining)
        chunks.append(size)
        remaining -= size
    return [c for c in chunks if c > 0]


def _fmt(value: float) -> str:
    return f"{value:.3f}".replace(".", ",")


def _to_time(minutes: int) -> time:
    return time(minutes // 60, minutes % 60)


class _Calendar:
    """Estado mutável das janelas livres e dos minutos usados por dia."""

    def __init__(
        self,
        start: date,
        end: date,
        periods: list[Period],
        daily_limit: int,
        first_day_from: int = 0,
        busy: list[ScheduledSession] | None = None,
    ):
        self.daily_limit = daily_limit
        self.windows: dict[date, list[tuple[int, int]]] = {}
        self.used: dict[date, int] = {}
        day = start
        while day <= end:
            windows = free_windows(day, periods)
            if day == start and first_day_from > 0:
                windows = [(max(s, first_day_from), e) for s, e in windows if e > first_day_from]
                windows = [(s, e) for s, e in windows if e > s]
            self.windows[day] = windows
            self.used[day] = 0
            day += timedelta(days=1)
        for session in busy or []:
            if session.day not in self.windows:
                continue
            start_min = session.start.hour * 60 + session.start.minute
            end_min = session.end.hour * 60 + session.end.minute
            remaining = []
            for s, e in self.windows[session.day]:
                if end_min <= s or start_min >= e:
                    remaining.append((s, e))
                    continue
                if start_min > s:
                    remaining.append((s, start_min))
                if end_min < e:
                    remaining.append((end_min, e))
            self.windows[session.day] = remaining
            self.used[session.day] += end_min - start_min

    def days(self, until: date) -> list[date]:
        return [d for d in sorted(self.windows) if d <= until]

    def capacity(self, day: date) -> int:
        return self.daily_limit - self.used[day]

    def find(self, day: date, minutes: int, not_before: int = 0) -> tuple[tuple[int, int], int] | None:
        """Primeira janela do dia com `minutes` livres a partir do minuto `not_before`.

        Devolve (janela original, início efetivo), respeitando o limite diário.
        """
        if self.capacity(day) < minutes:
            return None
        for start, end in self.windows[day]:
            effective = max(start, not_before)
            if end - effective >= minutes:
                return (start, end), effective
        return None

    def largest(self, day: date, not_before: int = 0) -> int:
        biggest = max((end - max(start, not_before) for start, end in self.windows[day]), default=0)
        return min(biggest, self.capacity(day))

    def book(self, day: date, window: tuple[int, int], start: int, minutes: int) -> tuple[int, int]:
        self.windows[day].remove(window)
        if window[0] < start:
            self.windows[day].append((window[0], start))
        if start + minutes < window[1]:
            self.windows[day].append((start + minutes, window[1]))
        self.windows[day].sort()
        self.used[day] += minutes
        return start, start + minutes


def _priority_label(score: float, best: float) -> str:
    if best <= 0:
        return "Baixa"
    ratio = score / best
    if ratio >= 2 / 3:
        return "Alta"
    if ratio >= 1 / 3:
        return "Média"
    return "Baixa"


def generate_plan(
    tasks: list[PlanTask],
    periods: list[Period],
    start_date: date,
    config: PlannerConfig | None = None,
    not_before: time | None = None,
    busy: list[ScheduledSession] | None = None,
) -> PlanResult:
    """Gera o plano. Função pura: o resultado só depende dos argumentos (NF04).

    `not_before` (opcional) é a hora a partir da qual se pode agendar no primeiro dia.
    `busy` (opcional) são sessões já marcadas noutros projetos, tratadas como ocupadas.
    """
    config = config or PlannerConfig()
    if config.daily_limit_minutes < config.min_session_minutes:
        raise ValueError("O limite diário tem de ser pelo menos igual à duração mínima de uma sessão.")

    horizon_end = start_date + timedelta(days=config.horizon_days)
    warnings: list[str] = []

    scored: list[tuple[float, PlanTask, float, bool, int, float, date]] = []
    for task in tasks:
        deadline = task.deadline or horizon_end
        days_left = (deadline - start_date).days
        urgency = 1 / (1 + max(days_left, 0))
        weight_missing = task.weight_percent is None
        weight = config.default_weight_percent if weight_missing else float(task.weight_percent)
        score = (weight / 100) * urgency
        scored.append((score, task, weight, weight_missing, days_left, urgency, deadline))

    # Ordenação estável e total: prioridade ↓, prazo ↑, entregável ↑, ordem da tarefa ↑.
    scored.sort(key=lambda item: (-round(item[0], 9), item[6], item[1].deliverable_id, item[1].position, item[1].id))
    best = scored[0][0] if scored else 0.0

    last_day = max((item[6] for item in scored), default=start_date) - timedelta(days=1)
    first_day_from = round_up(not_before.hour * 60 + not_before.minute) if not_before else 0
    calendar = _Calendar(
        start_date, max(last_day, start_date), periods, config.daily_limit_minutes, first_day_from, busy
    )

    sessions: list[ScheduledSession] = []
    explanations: list[TaskExplanation] = []
    finished_at: dict[int, tuple[date, int]] = {}  # entregável → fim da última sessão agendada

    for rank, (score, task, weight, weight_missing, days_left, urgency, deadline) in enumerate(scored, start=1):
        buffered = round_up(task.estimated_minutes * config.buffer_factor)
        chunks = split_into_sessions(buffered, config.max_session_minutes)
        allowed_days = calendar.days(deadline - timedelta(days=1)) if days_left > 0 else []
        not_before = finished_at.get(task.deliverable_id)
        if not_before is not None:
            allowed_days = [d for d in allowed_days if d >= not_before[0]]
        task_days: set[date] = set()
        scheduled = 0
        unscheduled = 0
        task_sessions = 0

        for chunk_index, chunk in enumerate(chunks):
            remaining = chunk
            while remaining > 0:
                placed = _place(calendar, allowed_days, task_days, remaining, config, not_before, spaced=True)
                if placed is None:
                    placed = _place(calendar, allowed_days, task_days, remaining, config, not_before, spaced=False)
                if placed is None:
                    unscheduled += remaining + sum(chunks[chunk_index + 1 :])
                    break
                day, (start, end) = placed
                sessions.append(ScheduledSession(task.id, day, _to_time(start), _to_time(end)))
                task_days.add(day)
                task_sessions += 1
                scheduled += end - start
                remaining -= end - start
                not_before = max(not_before or (day, end), (day, end))
            if unscheduled:
                break
        if not_before is not None:
            finished_at[task.deliverable_id] = not_before

        label_task = (
            f"«{task.title}»" if task.deliverable_title in task.title else f"«{task.title}» ({task.deliverable_title})"
        )
        if days_left <= 0:
            warnings.append(f"{label_task}: o prazo já passou ou é hoje; a tarefa não foi agendada.")
        elif unscheduled:
            warnings.append(
                f"{label_task}: faltam {unscheduled // 60} h {unscheduled % 60:02d} sem lugar antes do prazo. "
                "Acrescente períodos livres, aumente o limite diário ou reveja a estimativa."
            )

        label = _priority_label(score, best)
        weight_text = f"peso {weight:g}%" + (" (em falta, valor neutro)" if weight_missing else "")
        deadline_text = (
            f"prazo {deadline:%d-%m-%Y} em {days_left} dias"
            if task.deadline
            else f"sem prazo (horizonte de {config.horizon_days} dias)"
        )
        text = (
            f"Prioridade {label} ({rank}.º de {len(scored)}): {weight_text} × urgência {_fmt(urgency)} "
            f"({deadline_text}) = {_fmt(score)}. Estimativa {task.estimated_minutes} min + margem "
            f"{round((config.buffer_factor - 1) * 100)}% = {buffered} min, repartidos em {task_sessions} sessão(ões)."
        )
        explanations.append(
            TaskExplanation(
                task_id=task.id,
                task_title=task.title,
                deliverable_title=task.deliverable_title,
                rank=rank,
                priority_label=label,
                score=round(score, 6),
                weight_used=weight,
                weight_missing=weight_missing,
                deadline=task.deadline,
                days_left=days_left,
                urgency=round(urgency, 6),
                estimated_minutes=task.estimated_minutes,
                buffered_minutes=buffered,
                scheduled_minutes=scheduled,
                unscheduled_minutes=unscheduled,
                sessions=task_sessions,
                text=text,
            )
        )

    sessions.sort(key=lambda s: (s.day, s.start, s.task_id))
    return PlanResult(sessions=sessions, explanations=explanations, warnings=warnings)


def _place(
    calendar: _Calendar,
    allowed_days: list[date],
    task_days: set[date],
    minutes: int,
    config: PlannerConfig,
    not_before: tuple[date, int] | None,
    spaced: bool,
) -> tuple[date, tuple[int, int]] | None:
    """Coloca até `minutes` no primeiro dia possível, depois de `not_before`.

    1.º tenta um bloco inteiro; se não existir, aceita um bloco parcial com pelo
    menos a duração mínima (ou o que falta, se for menor).
    """
    minimum = min(config.min_session_minutes, minutes)

    def earliest(day: date) -> int:
        return not_before[1] if not_before is not None and day == not_before[0] else 0

    for day in allowed_days:
        if spaced and day in task_days:
            continue
        found = calendar.find(day, minutes, earliest(day))
        if found is not None:
            window, start = found
            return day, calendar.book(day, window, start, minutes)
    for day in allowed_days:
        if spaced and day in task_days:
            continue
        size = (calendar.largest(day, earliest(day)) // GRANULARITY) * GRANULARITY
        if size >= minimum:
            size = min(size, minutes)
            found = calendar.find(day, size, earliest(day))
            if found is not None:
                window, start = found
                return day, calendar.book(day, window, start, size)
    return None
