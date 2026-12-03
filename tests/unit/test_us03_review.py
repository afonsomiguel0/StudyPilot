"""US03 — Rever e corrigir a extração (serviço testado isoladamente, base de dados em memória)."""

from datetime import date

import pytest

from app.application.services import DeliverableChanges, ExtractionService, ReviewService
from app.config import get_settings
from app.domain.errors import ConflictError, InvalidInputError
from app.infrastructure.database import Course, Document, Project
from tests.helpers import SAMPLE_TEXT, FakeLLM


@pytest.fixture
def extraction(repo):
    user = repo.default_user()
    course = repo.add(Course(user_id=user.id, name="Bases de Dados", academic_year="2026/2027"))
    project = repo.add(Project(course_id=course.id, title="Projeto"))
    document = repo.add(Document(project_id=project.id, filename="e.pdf", stored_path="x", text=SAMPLE_TEXT))
    repo.commit()
    return ExtractionService(repo, FakeLLM(), get_settings()).extract(document.id)


def test_US03_entregaveis_extraidos_comecam_por_confirmar(extraction):
    assert [d.confirmed for d in extraction.deliverables] == [False, False, False]


def test_US03_corrige_titulo_prazo_e_peso(repo, extraction):
    target = extraction.deliverables[2]
    updated = ReviewService(repo).update_deliverable(
        target.id, DeliverableChanges(title="Apresentação final", deadline=date(2027, 1, 9), weight_percent=12.5)
    )
    assert (updated.title, updated.deadline, updated.weight_percent) == ("Apresentação final", date(2027, 1, 9), 12.5)


def test_US03_confirma_entregavel_completo(repo, extraction):
    target = extraction.deliverables[0]
    assert ReviewService(repo).update_deliverable(target.id, DeliverableChanges(confirmed=True)).confirmed


def test_US03_nao_confirma_entregavel_sem_prazo(repo, extraction):
    service = ReviewService(repo)
    target = extraction.deliverables[0]
    service.update_deliverable(target.id, DeliverableChanges(clear_deadline=True))
    with pytest.raises(InvalidInputError, match="Indique o prazo"):
        service.update_deliverable(target.id, DeliverableChanges(confirmed=True))


def test_US03_nao_confirma_entregavel_sem_tarefas(repo, extraction):
    service = ReviewService(repo)
    added = service.add_deliverable(extraction.id, "Relatório extra", date(2026, 12, 20), None)
    with pytest.raises(InvalidInputError, match="pelo menos uma tarefa"):
        service.update_deliverable(added.id, DeliverableChanges(confirmed=True))


def test_US03_rejeita_peso_fora_do_intervalo(repo, extraction):
    with pytest.raises(InvalidInputError, match="entre 0 e 100"):
        ReviewService(repo).update_deliverable(extraction.deliverables[0].id, DeliverableChanges(weight_percent=150))


def test_US03_edita_duracao_da_tarefa_dentro_dos_limites(repo, extraction):
    task = extraction.deliverables[0].tasks[0]
    assert ReviewService(repo).update_task(task.id, None, 45).estimated_minutes == 45
    with pytest.raises(InvalidInputError, match="entre 15 e 1200"):
        ReviewService(repo).update_task(task.id, None, 10)


def test_US03_adiciona_entregavel_esquecido_e_remove_falso_positivo(repo, extraction):
    service = ReviewService(repo)
    added = service.add_deliverable(extraction.id, "Relatório de reflexão", date(2027, 1, 5), 5)
    service.add_task(added.id, "Escrever a reflexão", 60)
    service.delete_deliverable(extraction.deliverables[2].id)
    repo.session.refresh(extraction)
    assert [d.title for d in extraction.deliverables] == [
        "Modelo conceptual e lógico",
        "Implementação em SQL",
        "Relatório de reflexão",
    ]


def test_US03_impede_remover_ultima_tarefa_de_entregavel_confirmado(repo, extraction):
    service = ReviewService(repo)
    oral = extraction.deliverables[2]  # tem uma única tarefa
    service.update_deliverable(oral.id, DeliverableChanges(confirmed=True))
    with pytest.raises(ConflictError, match="pelo menos uma tarefa"):
        service.delete_task(oral.tasks[0].id)
