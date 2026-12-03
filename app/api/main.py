"""API REST do StudyPilot (FastAPI).

Arranque:  uvicorn app.api.main:app --reload
Documentação interativa: http://127.0.0.1:8000/docs
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date

from fastapi import Depends, FastAPI, File, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session, sessionmaker

from app.api import schemas
from app.application.services import (
    AgendaService,
    AvailabilityService,
    DeliverableChanges,
    DocumentService,
    ExtractionService,
    PlanningService,
    ProjectService,
    ReviewService,
)
from app.config import Settings, get_settings, now_time, today
from app.domain.errors import (
    ConflictError,
    ExternalServiceError,
    InvalidInputError,
    NotFoundError,
    StudyPilotError,
)
from app.infrastructure.database import Document, Plan, Project, build_engine, build_session_factory
from app.infrastructure.llm import LLMClient, build_llm_client
from app.infrastructure.repositories import FileStorage, Repository

STATUS_BY_ERROR = {
    NotFoundError: 404,
    InvalidInputError: 422,
    ConflictError: 409,
    ExternalServiceError: 502,
}


# Conversão entidade → resposta --------------------------------------------------
def document_out(document: Document) -> schemas.DocumentOut:
    preview = " ".join(document.text.split())[:300]
    return schemas.DocumentOut(
        id=document.id,
        project_id=document.project_id,
        filename=document.filename,
        status=document.status,
        page_count=document.page_count,
        imported_at=document.imported_at,
        text_preview=preview,
        has_extraction=document.extraction is not None,
    )


def project_out(project: Project, repo: Repository) -> schemas.ProjectOut:
    upcoming = [d.deadline for d in repo.project_deliverables(project.id) if d.deadline and d.deadline >= today()]
    active = repo.active_plan(project.id)
    return schemas.ProjectOut(
        id=project.id,
        course_id=project.course_id,
        course_name=project.course.name,
        title=project.title,
        status=project.status,
        created_at=project.created_at,
        documents=[document_out(d) for d in project.documents],
        next_deadline=min(upcoming) if upcoming else None,
        active_plan_id=active.id if active else None,
    )


def plan_out(plan: Plan) -> schemas.PlanOut:
    sessions = [
        schemas.SessionOut(
            id=s.id,
            day=s.day,
            start=s.start,
            end=s.end,
            minutes=(s.end.hour * 60 + s.end.minute) - (s.start.hour * 60 + s.start.minute),
            task_id=s.task_id,
            task_title=s.task.title,
            deliverable_title=s.task.deliverable.title,
            priority=s.task.priority,
        )
        for s in plan.sessions
    ]
    return schemas.PlanOut(
        id=plan.id,
        project_id=plan.project_id,
        version=plan.version,
        status=plan.status,
        generated_at=plan.generated_at,
        start_date=plan.start_date,
        daily_limit_minutes=plan.daily_limit_minutes,
        total_minutes=sum(s.minutes for s in sessions),
        sessions=sessions,
        explanations=[schemas.ExplanationOut(**e) for e in plan.explanations],
        warnings=plan.warnings,
    )


# Fábrica da aplicação -----------------------------------------------------------
def create_app(settings: Settings | None = None, llm_client: LLMClient | None = None) -> FastAPI:
    settings = settings or get_settings()
    session_factory: sessionmaker = build_session_factory(build_engine(settings.database_url))
    storage = FileStorage(settings.upload_dir)

    app = FastAPI(
        title="StudyPilot API",
        version="0.2.0",
        description="Do enunciado ao plano semanal: extração com LLM e planeamento determinístico.",
    )
    app.state.settings = settings
    app.state.session_factory = session_factory

    @app.exception_handler(StudyPilotError)
    async def handle_domain_error(_request: Request, exc: StudyPilotError) -> JSONResponse:
        status = next((code for kind, code in STATUS_BY_ERROR.items() if isinstance(exc, kind)), 400)
        return JSONResponse(status_code=status, content={"detail": str(exc)})

    def get_repo() -> Iterator[Repository]:
        session: Session = session_factory()
        try:
            yield Repository(session)
        finally:
            session.close()

    def get_llm() -> LLMClient:
        return llm_client or build_llm_client(settings)

    # Saúde -------------------------------------------------------------------
    @app.get("/api/health", tags=["sistema"])
    def health() -> dict:
        return {"status": "ok", "llm_provider": "custom" if llm_client else settings.llm_provider}

    # UC e projetos -------------------------------------------------------------
    @app.get("/api/courses", response_model=list[schemas.CourseOut], tags=["projetos"])
    def list_courses(repo: Repository = Depends(get_repo)):
        return ProjectService(repo).list_courses()

    @app.post("/api/courses", response_model=schemas.CourseOut, status_code=201, tags=["projetos"])
    def create_course(body: schemas.CourseIn, repo: Repository = Depends(get_repo)):
        return ProjectService(repo).create_course(body.name, body.academic_year)

    @app.get("/api/projects", response_model=list[schemas.ProjectOut], tags=["projetos"])
    def list_projects(repo: Repository = Depends(get_repo)):
        return [project_out(p, repo) for p in ProjectService(repo).list_projects()]

    @app.post("/api/projects", response_model=schemas.ProjectOut, status_code=201, tags=["projetos"])
    def create_project(body: schemas.ProjectIn, repo: Repository = Depends(get_repo)):
        return project_out(ProjectService(repo).create_project(body.course_id, body.title), repo)

    @app.get("/api/projects/{project_id}", response_model=schemas.ProjectOut, tags=["projetos"])
    def get_project(project_id: int, repo: Repository = Depends(get_repo)):
        return project_out(ProjectService(repo).get_project(project_id), repo)

    @app.get("/api/projects/{project_id}/deliverables", response_model=list[schemas.DeliverableOut], tags=["revisão"])
    def project_deliverables(project_id: int, repo: Repository = Depends(get_repo)):
        repo.get(Project, project_id)
        return repo.project_deliverables(project_id)

    # US01 — documentos ---------------------------------------------------------
    @app.post(
        "/api/projects/{project_id}/documents",
        response_model=schemas.DocumentOut,
        status_code=201,
        tags=["US01 documentos"],
    )
    async def upload_document(project_id: int, file: UploadFile = File(...), repo: Repository = Depends(get_repo)):
        data = await file.read(settings.max_upload_bytes + 1)
        document = DocumentService(repo, storage, settings).upload(project_id, file.filename or "", data)
        return document_out(document)

    @app.get("/api/documents/{document_id}", response_model=schemas.DocumentOut, tags=["US01 documentos"])
    def get_document(document_id: int, repo: Repository = Depends(get_repo)):
        return document_out(DocumentService(repo, storage, settings).get(document_id))

    # US02 — extração -------------------------------------------------------------
    @app.post("/api/documents/{document_id}/extract", response_model=schemas.ExtractionOut, tags=["US02 extração"])
    def extract(document_id: int, repo: Repository = Depends(get_repo), llm: LLMClient = Depends(get_llm)):
        return ExtractionService(repo, llm, settings).extract(document_id)

    @app.get("/api/documents/{document_id}/extraction", response_model=schemas.ExtractionOut, tags=["US02 extração"])
    def get_extraction(document_id: int, repo: Repository = Depends(get_repo)):
        return ExtractionService(repo, _NullClient(), settings).get_for_document(document_id)

    # US03 — revisão ---------------------------------------------------------------
    @app.patch("/api/deliverables/{deliverable_id}", response_model=schemas.DeliverableOut, tags=["US03 revisão"])
    def patch_deliverable(deliverable_id: int, body: schemas.DeliverablePatch, repo: Repository = Depends(get_repo)):
        sent = body.model_fields_set
        changes = DeliverableChanges(
            title=body.title,
            deadline=body.deadline,
            clear_deadline="deadline" in sent and body.deadline is None,
            weight_percent=body.weight_percent,
            clear_weight="weight_percent" in sent and body.weight_percent is None,
            confirmed=body.confirmed,
        )
        return ReviewService(repo).update_deliverable(deliverable_id, changes)

    @app.post(
        "/api/extractions/{extraction_id}/deliverables",
        response_model=schemas.DeliverableOut,
        status_code=201,
        tags=["US03 revisão"],
    )
    def add_deliverable(extraction_id: int, body: schemas.DeliverableIn, repo: Repository = Depends(get_repo)):
        return ReviewService(repo).add_deliverable(extraction_id, body.title, body.deadline, body.weight_percent)

    @app.delete("/api/deliverables/{deliverable_id}", status_code=204, tags=["US03 revisão"])
    def delete_deliverable(deliverable_id: int, repo: Repository = Depends(get_repo)):
        ReviewService(repo).delete_deliverable(deliverable_id)
        return Response(status_code=204)

    @app.post(
        "/api/deliverables/{deliverable_id}/tasks",
        response_model=schemas.TaskOut,
        status_code=201,
        tags=["US03 revisão"],
    )
    def add_task(deliverable_id: int, body: schemas.TaskIn, repo: Repository = Depends(get_repo)):
        return ReviewService(repo).add_task(deliverable_id, body.title, body.estimated_minutes)

    @app.patch("/api/tasks/{task_id}", response_model=schemas.TaskOut, tags=["US03 revisão"])
    def patch_task(task_id: int, body: schemas.TaskPatch, repo: Repository = Depends(get_repo)):
        return ReviewService(repo).update_task(task_id, body.title, body.estimated_minutes)

    @app.delete("/api/tasks/{task_id}", status_code=204, tags=["US03 revisão"])
    def delete_task(task_id: int, repo: Repository = Depends(get_repo)):
        ReviewService(repo).delete_task(task_id)
        return Response(status_code=204)

    # US04 — disponibilidade --------------------------------------------------------
    @app.get("/api/availability", response_model=schemas.AvailabilityList, tags=["US04 disponibilidade"])
    def list_availability(repo: Repository = Depends(get_repo)):
        service = AvailabilityService(repo)
        return schemas.AvailabilityList(daily_limit_minutes=service.daily_limit(), periods=service.list())

    @app.post(
        "/api/availability",
        response_model=schemas.AvailabilityOut,
        status_code=201,
        tags=["US04 disponibilidade"],
    )
    def create_availability(body: schemas.AvailabilityIn, repo: Repository = Depends(get_repo)):
        return AvailabilityService(repo).create(body.kind, body.start, body.end, body.weekday, body.specific_date)

    @app.put("/api/availability/daily-limit", response_model=schemas.AvailabilityList, tags=["US04 disponibilidade"])
    def set_daily_limit(body: schemas.DailyLimitIn, repo: Repository = Depends(get_repo)):
        service = AvailabilityService(repo)
        service.set_daily_limit(body.daily_limit_minutes)
        return schemas.AvailabilityList(daily_limit_minutes=service.daily_limit(), periods=service.list())

    @app.delete("/api/availability/{availability_id}", status_code=204, tags=["US04 disponibilidade"])
    def delete_availability(availability_id: int, repo: Repository = Depends(get_repo)):
        AvailabilityService(repo).delete(availability_id)
        return Response(status_code=204)

    # US05/US06 — plano --------------------------------------------------------------
    @app.post(
        "/api/projects/{project_id}/plans", response_model=schemas.PlanOut, status_code=201, tags=["US05/US06 plano"]
    )
    def create_plan(project_id: int, body: schemas.PlanRequest, repo: Repository = Depends(get_repo)):
        plan = PlanningService(repo).generate(project_id, body.daily_limit_minutes, body.start_date)
        return plan_out(plan)

    @app.get("/api/projects/{project_id}/plans/active", response_model=schemas.PlanOut, tags=["US05/US06 plano"])
    def active_plan(project_id: int, repo: Repository = Depends(get_repo)):
        return plan_out(PlanningService(repo).active_for_project(project_id))

    @app.get("/api/plans/{plan_id}", response_model=schemas.PlanOut, tags=["US05/US06 plano"])
    def get_plan(plan_id: int, repo: Repository = Depends(get_repo)):
        return plan_out(PlanningService(repo).get(plan_id))

    # O meu dia -----------------------------------------------------------------------
    @app.get("/api/agenda", response_model=schemas.AgendaOut, tags=["O meu dia"])
    def agenda(day: date | None = None, repo: Repository = Depends(get_repo)):
        """Aulas, indisponibilidades e sessões de estudo de todos os projetos num dia (hoje por omissão)."""
        target = day or today()
        return AgendaService(repo).day(target, now_time() if target == today() else None)

    return app


class _NullClient:
    """Usado apenas em leituras, onde nenhum pedido ao LLM é feito."""

    name = "nenhum"

    def extract(self, document_text: str) -> str:  # pragma: no cover - nunca chamado
        raise ExternalServiceError("Operação de leitura não deve invocar o LLM.")


app = create_app()
