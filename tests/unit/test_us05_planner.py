"""US05 — Gerar o plano semanal (NF04 determinismo, NF05 sem sobreposições)."""

import random
from datetime import date, time, timedelta
from itertools import pairwise

import pytest

from app.domain.availability import Period, free_windows
from app.domain.planner import PlannerConfig, PlanTask, generate_plan, round_up, split_into_sessions

START = date(2026, 11, 2)  # segunda-feira


def week_periods() -> list[Period]:
    """Horário igual ao wireframe 4 do Sprint 1: aulas de manhã, tardes livres, noites indisponíveis."""
    periods = []
    for weekday in range(5):
        periods.append(Period("aula", time(9), time(13), weekday=weekday))
        periods.append(Period("livre", time(14), time(18), weekday=weekday))
        periods.append(Period("indisponivel", time(18), time(20), weekday=weekday))
    return periods


def task(id, minutes, deadline_days, weight=30.0, deliverable=1):
    return PlanTask(
        id=id,
        title=f"Tarefa {id}",
        deliverable_id=deliverable,
        deliverable_title=f"Entregável {deliverable}",
        deadline=START + timedelta(days=deadline_days) if deadline_days is not None else None,
        weight_percent=weight,
        estimated_minutes=minutes,
    )


def to_min(t: time) -> int:
    return t.hour * 60 + t.minute


def test_US05_round_up_e_divisao_em_sessoes_equilibradas():
    assert round_up(100) == 105
    assert split_into_sessions(150, 90) == [75, 75]
    assert split_into_sessions(225, 90) == [75, 75, 75]
    assert split_into_sessions(60, 90) == [60]
    assert split_into_sessions(0, 90) == []


def test_US05_aplica_margem_de_25_por_cento_a_estimativa():
    result = generate_plan([task(1, 120, 10)], week_periods(), START)
    assert result.explanations[0].buffered_minutes == 150
    assert result.total_scheduled_minutes == 150


def test_US05_sessoes_ficam_sempre_dentro_dos_periodos_livres():
    periods = week_periods()
    tasks = [task(i, 200, 12, weight=10 * i, deliverable=i) for i in range(1, 6)]
    result = generate_plan(tasks, periods, START)
    assert result.sessions
    for session in result.sessions:
        windows = free_windows(session.day, periods)
        assert any(s <= to_min(session.start) and to_min(session.end) <= e for s, e in windows), session


def test_US05_sessoes_nunca_se_sobrepoem_entre_si():
    tasks = [task(i, 300, 14, deliverable=i) for i in range(1, 5)]
    result = generate_plan(tasks, week_periods(), START)
    by_day = {}
    for session in result.sessions:
        by_day.setdefault(session.day, []).append((to_min(session.start), to_min(session.end)))
    for intervals in by_day.values():
        intervals.sort()
        for (_, end), (next_start, _) in pairwise(intervals):
            assert end <= next_start


def test_US05_respeita_o_limite_diario():
    tasks = [task(i, 400, 14, deliverable=i) for i in range(1, 4)]
    result = generate_plan(tasks, week_periods(), START, PlannerConfig(daily_limit_minutes=120))
    per_day = {}
    for session in result.sessions:
        per_day[session.day] = per_day.get(session.day, 0) + session.minutes
    assert max(per_day.values()) <= 120


def test_US05_sessoes_tem_no_maximo_90_minutos():
    result = generate_plan([task(1, 600, 20)], week_periods(), START)
    assert all(session.minutes <= 90 for session in result.sessions)


def test_US05_reparte_a_mesma_tarefa_por_dias_diferentes():
    result = generate_plan([task(1, 240, 10)], week_periods(), START)  # 300 min -> 4 sessões de 75
    days = [s.day for s in result.sessions]
    assert len(days) == 4
    assert len(set(days)) == 4  # prática distribuída: uma sessão por dia


def test_US05_termina_antes_do_dia_do_prazo():
    result = generate_plan([task(1, 120, 4)], week_periods(), START)
    deadline = START + timedelta(days=4)
    assert all(session.day < deadline for session in result.sessions)


def test_US05_agenda_primeiro_o_entregavel_com_maior_prioridade():
    urgent = task(1, 60, 3, weight=20, deliverable=1)  # 0,2 × 1/4 = 0,05
    heavy_late = task(2, 60, 20, weight=50, deliverable=2)  # 0,5 × 1/21 ≈ 0,024
    result = generate_plan([heavy_late, urgent], week_periods(), START)
    assert [e.task_id for e in result.explanations] == [1, 2]
    first = min(result.sessions, key=lambda s: (s.day, s.start))
    assert first.task_id == 1


def test_US05_avisa_quando_nao_ha_tempo_suficiente_antes_do_prazo():
    result = generate_plan([task(1, 900, 2)], week_periods(), START)  # só 2 dias até ao prazo
    explanation = result.explanations[0]
    assert explanation.unscheduled_minutes > 0
    assert explanation.scheduled_minutes + explanation.unscheduled_minutes == explanation.buffered_minutes
    assert any("sem lugar antes do prazo" in w for w in result.warnings)


def test_US05_nao_agenda_tarefas_com_prazo_ja_passado():
    result = generate_plan([task(1, 60, -1)], week_periods(), START)
    assert result.sessions == []
    assert "prazo já passou" in result.warnings[0]


def test_US05_entregavel_sem_prazo_usa_horizonte_de_28_dias():
    result = generate_plan([task(1, 60, None)], week_periods(), START)
    assert result.explanations[0].days_left == 28
    assert result.sessions


def test_US05_plano_e_deterministico_para_os_mesmos_dados():
    tasks = [task(i, 90 + 15 * i, 5 + i, weight=5 * i, deliverable=i) for i in range(1, 8)]
    first = generate_plan(tasks, week_periods(), START)
    second = generate_plan(tasks, week_periods(), START)
    assert first == second


def test_US05_plano_nao_depende_da_ordem_dos_dados_de_entrada():
    tasks = [task(i, 90, 10, weight=30, deliverable=1 + i % 2) for i in range(1, 9)]
    shuffled = tasks[:]
    random.Random(42).shuffle(shuffled)
    assert generate_plan(tasks, week_periods(), START) == generate_plan(shuffled, week_periods(), START)


def test_US05_rejeita_limite_diario_inferior_a_uma_sessao():
    with pytest.raises(ValueError):
        generate_plan([task(1, 60, 5)], week_periods(), START, PlannerConfig(daily_limit_minutes=15))


def test_US05_respeita_a_ordem_das_tarefas_do_mesmo_entregavel():
    """Regressão: a revisão final não pode ficar antes do desenvolvimento (bug visto na demo de 03-12)."""
    analyse = PlanTask(1, "Analisar", 1, "E1", START + timedelta(days=15), 20.0, 60, position=0)
    develop = PlanTask(2, "Desenvolver", 1, "E1", START + timedelta(days=15), 20.0, 300, position=1)
    review = PlanTask(3, "Rever e submeter", 1, "E1", START + timedelta(days=15), 20.0, 60, position=2)
    result = generate_plan([review, develop, analyse], week_periods(), START)
    by_task = {}
    for s in result.sessions:
        by_task.setdefault(s.task_id, []).append((s.day, to_min(s.start), to_min(s.end)))
    last_end = lambda tid: max((d, e) for d, _, e in by_task[tid])  # noqa: E731
    first_start = lambda tid: min((d, s) for d, s, _ in by_task[tid])  # noqa: E731
    assert last_end(1) <= first_start(2)
    assert last_end(2) <= first_start(3)


def test_US05_nao_agenda_sessoes_no_passado_no_primeiro_dia():
    """Regressão (03-12): um plano gerado às 17h colocava sessões às 9h do próprio dia."""
    periods = [Period("livre", time(9), time(18), weekday=d) for d in range(7)]
    result = generate_plan([task(1, 120, 7)], periods, START, not_before=time(16, 50))
    first_day = [s for s in result.sessions if s.day == START]
    assert all(to_min(s.start) >= 17 * 60 for s in first_day)  # 16:50 arredonda para 17:00
    assert result.total_scheduled_minutes == 150


def test_US05_sem_not_before_o_primeiro_dia_comeca_no_inicio_da_janela():
    periods = [Period("livre", time(9), time(18), weekday=d) for d in range(7)]
    result = generate_plan([task(1, 60, 7)], periods, START)
    assert result.sessions[0].start == time(9)


def test_US05_respeita_sessoes_ja_marcadas_noutros_projetos():
    """Regressão (03-12): dois projetos ficavam com sessões à mesma hora e o limite diário era ultrapassado."""
    from app.domain.planner import ScheduledSession

    periods = [Period("livre", time(14), time(18), weekday=d) for d in range(7)]
    busy = [ScheduledSession(task_id=99, day=START, start=time(14), end=time(16))]
    result = generate_plan([task(1, 60, 7)], periods, START, PlannerConfig(daily_limit_minutes=180), busy=busy)
    first_day = [s for s in result.sessions if s.day == START]
    assert all(to_min(s.start) >= 16 * 60 for s in first_day)  # não se sobrepõe às 14–16
    assert sum(s.minutes for s in first_day) <= 180 - 120  # o limite diário conta com as 2 h já marcadas
