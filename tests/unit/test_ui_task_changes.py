"""Editor de tarefas da revisão (US03) — regressão do bug B4 de 03-12."""

import math

from app.ui.task_changes import diff_tasks

ORIGINAL = {
    1: {"title": "Desenhar o diagrama ER", "estimated_minutes": 120},
    2: {"title": "Converter para relacional", "estimated_minutes": 90},
}


def test_US03_ui_linha_nova_sem_minutos_usa_60_em_vez_de_rebentar():
    rows = [
        {"id": 1, "Tarefa": "Desenhar o diagrama ER", "Minutos": 120},
        {"id": 2, "Tarefa": "Converter para relacional", "Minutos": 90},
        {"id": math.nan, "Tarefa": "Rever o esquema", "Minutos": math.nan},
    ]
    changes = diff_tasks(ORIGINAL, rows)
    assert changes.create == [("Rever o esquema", 60)]
    assert changes.update == [] and changes.delete == [] and changes.problems == []


def test_US03_ui_linha_nova_vazia_e_ignorada():
    rows = [
        {"id": 1, "Tarefa": "Desenhar o diagrama ER", "Minutos": 120},
        {"id": 2, "Tarefa": "Converter para relacional", "Minutos": 90},
        {"id": None, "Tarefa": None, "Minutos": None},
    ]
    assert diff_tasks(ORIGINAL, rows).create == []


def test_US03_ui_deteta_edicao_e_remocao():
    rows = [{"id": 1, "Tarefa": "  Desenhar   o diagrama ER v2 ", "Minutos": 150}]
    changes = diff_tasks(ORIGINAL, rows)
    assert changes.update == [(1, "Desenhar o diagrama ER v2", 150)]
    assert changes.delete == [2]


def test_US03_ui_tarefa_existente_sem_titulo_nao_e_apagada_por_engano():
    rows = [{"id": 1, "Tarefa": "", "Minutos": 120}, {"id": 2, "Tarefa": "Converter para relacional", "Minutos": 90}]
    changes = diff_tasks(ORIGINAL, rows)
    assert changes.delete == [] and changes.update == []
    assert "ficou sem título" in changes.problems[0]
