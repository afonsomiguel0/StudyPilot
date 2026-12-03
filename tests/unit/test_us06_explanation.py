"""US06 — Consultar a justificação das prioridades."""

from datetime import date, time

from app.domain.availability import Period
from app.domain.planner import PlanTask, generate_plan

START = date(2026, 11, 2)
PERIODS = [Period("livre", time(14), time(20), weekday=d) for d in range(7)]


def make(id, deadline, weight, deliverable):
    return PlanTask(
        id=id,
        title=f"T{id}",
        deliverable_id=deliverable,
        deliverable_title=f"E{deliverable}",
        deadline=deadline,
        weight_percent=weight,
        estimated_minutes=60,
    )


def test_US06_explicacao_contem_todos_os_fatores_da_prioridade():
    result = generate_plan([make(1, date(2026, 11, 9), 30, 1)], PERIODS, START)
    e = result.explanations[0]
    assert (e.weight_used, e.days_left) == (30, 7)
    assert e.urgency == 0.125  # 1 / (1 + 7)
    assert e.score == 0.0375  # 0,30 × 0,125
    assert (e.rank, e.priority_label) == (1, "Alta")
    assert "peso 30% × urgência 0,125" in e.text
    assert "prazo 09-11-2026 em 7 dias" in e.text
    assert "60 min + margem 25% = 75 min" in e.text


def test_US06_rotula_prioridades_alta_media_baixa_por_comparacao():
    tasks = [
        make(1, date(2026, 11, 5), 40, 1),  # 0,4/4 = 0,100 -> Alta
        make(2, date(2026, 11, 7), 30, 2),  # 0,3/6 = 0,050 -> Média (50% da melhor)
        make(3, date(2026, 11, 30), 20, 3),  # 0,2/29 ≈ 0,007 -> Baixa
    ]
    labels = {e.task_id: e.priority_label for e in generate_plan(tasks, PERIODS, START).explanations}
    assert labels == {1: "Alta", 2: "Média", 3: "Baixa"}


def test_US06_assinala_peso_em_falta_e_usa_valor_neutro():
    result = generate_plan([make(1, date(2026, 11, 9), None, 1)], PERIODS, START)
    e = result.explanations[0]
    assert e.weight_missing is True
    assert e.weight_used == 50
    assert "em falta, valor neutro" in e.text


def test_US06_ranking_desempata_pelo_prazo_mais_proximo():
    tasks = [make(1, date(2026, 11, 12), 10, 1), make(2, date(2026, 11, 12), 10, 2)]
    assert [e.task_id for e in generate_plan(tasks, PERIODS, START).explanations] == [1, 2]
