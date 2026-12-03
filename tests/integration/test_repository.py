"""Integração com a base de dados: cardinalidades e eliminação em cascata do modelo do Sprint 1."""

from datetime import date

from sqlalchemy import func, select

from app.infrastructure.database import Course, Deliverable, Document, Extraction, Plan, Project, Task


def test_INT_repositorio_cria_utilizador_por_omissao_uma_unica_vez(repo):
    assert repo.default_user().id == repo.default_user().id


def test_INT_repositorio_numera_versoes_do_plano_por_projeto(repo):
    user = repo.default_user()
    course = repo.add(Course(user_id=user.id, name="LP", academic_year="2026/2027"))
    a = repo.add(Project(course_id=course.id, title="A"))
    b = repo.add(Project(course_id=course.id, title="B"))
    assert repo.next_plan_version(a.id) == 1
    repo.add(Plan(project_id=a.id, version=1, start_date=date(2026, 11, 2), daily_limit_minutes=180))
    assert repo.next_plan_version(a.id) == 2
    assert repo.next_plan_version(b.id) == 1


def test_INT_repositorio_elimina_em_cascata_do_projeto_ate_as_tarefas(repo):
    user = repo.default_user()
    course = repo.add(Course(user_id=user.id, name="LP", academic_year="2026/2027"))
    project = repo.add(Project(course_id=course.id, title="A"))
    document = repo.add(Document(project_id=project.id, filename="e.pdf", stored_path="x", text="texto"))
    extraction = repo.add(Extraction(document_id=document.id, raw_json="{}", validation_status="valida", provider="t"))
    deliverable = repo.add(Deliverable(extraction_id=extraction.id, title="Relatório"))
    repo.add(Task(deliverable_id=deliverable.id, title="Escrever", estimated_minutes=60))
    repo.commit()
    repo.delete(project)
    repo.commit()
    for model in (Document, Extraction, Deliverable, Task):
        assert repo.session.scalar(select(func.count()).select_from(model)) == 0
