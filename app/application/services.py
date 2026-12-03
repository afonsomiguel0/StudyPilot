"""Casos de uso do StudyPilot (camada de aplicação).

Cada serviço corresponde a uma ou mais User Stories do Product Backlog:
    ProjectService      → criação de UC e projetos (suporte a US01)
    DocumentService     → US01 carregar enunciado em PDF
    ExtractionService   → US02 extrair entregáveis, prazos e pesos
    ReviewService       → US03 rever e corrigir a extração
    AvailabilityService → US04 registar aulas e disponibilidade
    PlanningService     → US05 gerar plano semanal + US06 justificar prioridades

Os serviços só conhecem o Repository, o leitor de PDF e a interface LLMClient;
não dependem do FastAPI nem do Streamlit, por isso são testados isoladamente.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, time

from pydantic import ValidationError

from app.config import Settings, now_time, today
from app.domain.availability import Period, check_no_overlap
from app.domain.errors import ConflictError, ExternalServiceError, InvalidInputError
from app.domain.extraction_schema import MAX_TASK_MINUTES, MIN_TASK_MINUTES, ExtractionResult
from app.domain.grounding import ground_extraction
from app.domain.planner import PlannerConfig, PlanTask, ScheduledSession, generate_plan
from app.infrastructure.database import (
    Availability,
    Course,
    Deliverable,
    Document,
    Extraction,
    Plan,
    PlannedSession,
    Project,
    Task,
)
from app.infrastructure.llm.base import LLMClient
from app.infrastructure.pdf_reader import extract_text, validate_pdf_bytes
from app.infrastructure.repositories import FileStorage, Repository

MIN_DAILY_LIMIT = 30
MAX_DAILY_LIMIT = 720


def _require_text(value: str | None, field: str, max_length: int = 200) -> str:
    cleaned = " ".join((value or "").split())
    if len(cleaned) < 3:
        raise InvalidInputError(f"O campo «{field}» tem de ter pelo menos 3 caracteres.")
    if len(cleaned) > max_length:
        raise InvalidInputError(f"O campo «{field}» tem no máximo {max_length} caracteres.")
    return cleaned


def _validate_minutes(minutes: int) -> int:
    if not MIN_TASK_MINUTES <= minutes <= MAX_TASK_MINUTES:
        raise InvalidInputError(
            f"A duração de uma tarefa tem de estar entre {MIN_TASK_MINUTES} e {MAX_TASK_MINUTES} minutos."
        )
    return minutes


def _validate_weight(weight: float | None) -> float | None:
    if weight is not None and not 0 <= weight <= 100:
        raise InvalidInputError("O peso tem de estar entre 0 e 100%.")
    return weight


# ---------------------------------------------------------------------------
class ProjectService:
    def __init__(self, repo: Repository):
        self.repo = repo

    def list_courses(self) -> list[Course]:
        return self.repo.list_courses(self.repo.default_user().id)

    def create_course(self, name: str, academic_year: str) -> Course:
        user = self.repo.default_user()
        course = self.repo.add(
            Course(user_id=user.id, name=_require_text(name, "nome da UC"), academic_year=academic_year.strip())
        )
        self.repo.commit()
        return course

    def create_project(self, course_id: int, title: str) -> Project:
        self.repo.get(Course, course_id)
        project = self.repo.add(Project(course_id=course_id, title=_require_text(title, "título"), status="novo"))
        self.repo.commit()
        return project

    def list_projects(self) -> list[Project]:
        return self.repo.list_projects()

    def get_project(self, project_id: int) -> Project:
        return self.repo.get(Project, project_id)


# ---------------------------------------------------------------------------
class DocumentService:
    """US01 — Carregar um enunciado em PDF."""

    def __init__(self, repo: Repository, storage: FileStorage, settings: Settings):
        self.repo = repo
        self.storage = storage
        self.settings = settings

    def upload(self, project_id: int, filename: str, data: bytes) -> Document:
        project = self.repo.get(Project, project_id)
        validate_pdf_bytes(data, filename, self.settings.max_upload_bytes)
        pdf = extract_text(data)  # lança InvalidInputError com mensagem clara
        path = self.storage.save(data)
        document = self.repo.add(
            Document(
                project_id=project.id,
                filename=filename,
                stored_path=str(path),
                status="texto_extraido",
                page_count=pdf.page_count,
                text=pdf.text,
            )
        )
        project.status = "documento_carregado"
        self.repo.commit()
        return document

    def get(self, document_id: int) -> Document:
        return self.repo.get(Document, document_id)


# ---------------------------------------------------------------------------
class ExtractionService:
    """US02 — Extrair entregáveis, prazos e pesos (NF02, NF03)."""

    def __init__(self, repo: Repository, client: LLMClient, settings: Settings):
        self.repo = repo
        self.client = client
        self.settings = settings

    def extract(self, document_id: int) -> Extraction:
        document = self.repo.get(Document, document_id)
        if not document.text:
            raise ConflictError("O documento não tem texto extraído. Volte a carregar o PDF.")

        text = document.text
        warnings: list[str] = []
        if len(text) > self.settings.max_document_chars:
            text = text[: self.settings.max_document_chars]
            warnings.append(
                f"O enunciado é longo; só os primeiros {self.settings.max_document_chars} caracteres foram analisados."
            )

        raw = self.client.extract(text)  # pode lançar ExternalServiceError

        try:
            result = ExtractionResult.model_validate_json(raw)
        except ValidationError as exc:
            self._replace_extraction(document, raw, "invalida", [f"{len(exc.errors())} erro(s) de esquema"])
            document.status = "erro_extracao"
            self.repo.commit()
            raise ExternalServiceError(
                "A resposta do serviço de IA não respeita o esquema esperado e foi rejeitada "
                f"({len(exc.errors())} erro(s)). Tente extrair novamente."
            ) from exc

        report = ground_extraction(result, document.text)
        extraction = self._replace_extraction(document, raw, "valida", warnings + report.warnings)
        extraction.course_name = report.result.course_name
        for position, item in enumerate(report.result.deliverables):
            deliverable = self.repo.add(
                Deliverable(
                    extraction_id=extraction.id,
                    title=item.title,
                    deadline=item.deadline,
                    weight_percent=item.weight_percent,
                    evidence=item.evidence,
                    confirmed=False,
                    position=position,
                )
            )
            for task_position, task in enumerate(item.tasks):
                self.repo.add(
                    Task(
                        deliverable_id=deliverable.id,
                        title=task.title,
                        estimated_minutes=task.estimated_minutes,
                        position=task_position,
                    )
                )
        document.status = "extraido"
        document.project.status = "em_revisao"
        self.repo.mark_plans_outdated(document.project_id)
        self.repo.commit()
        self.repo.session.refresh(extraction)
        return extraction

    def _replace_extraction(self, document: Document, raw: str, status: str, warnings: list[str]) -> Extraction:
        if document.extraction is not None:
            self.repo.delete(document.extraction)
            self.repo.session.refresh(document)
        return self.repo.add(
            Extraction(
                document_id=document.id,
                raw_json=raw,
                validation_status=status,
                warnings=warnings,
                provider=self.client.name,
            )
        )

    def get_for_document(self, document_id: int) -> Extraction:
        document = self.repo.get(Document, document_id)
        if document.extraction is None:
            raise ConflictError("Este documento ainda não foi analisado. Execute primeiro a extração.")
        return document.extraction


# ---------------------------------------------------------------------------
@dataclass
class DeliverableChanges:
    title: str | None = None
    deadline: date | None = None
    clear_deadline: bool = False
    weight_percent: float | None = None
    clear_weight: bool = False
    confirmed: bool | None = None


class ReviewService:
    """US03 — Rever e corrigir a extração antes de gerar o plano (humano no controlo).

    Qualquer alteração torna desatualizado o plano já gerado para o projeto.
    """

    def __init__(self, repo: Repository):
        self.repo = repo

    def _changed(self, deliverable: Deliverable) -> None:
        self.repo.mark_plans_outdated(deliverable.extraction.document.project_id)
        self.repo.commit()

    def update_deliverable(self, deliverable_id: int, changes: DeliverableChanges) -> Deliverable:
        deliverable = self.repo.get(Deliverable, deliverable_id)
        if changes.title is not None:
            deliverable.title = _require_text(changes.title, "título")
        if changes.clear_deadline:
            deliverable.deadline = None
        elif changes.deadline is not None:
            deliverable.deadline = changes.deadline
        if changes.clear_weight:
            deliverable.weight_percent = None
        elif changes.weight_percent is not None:
            deliverable.weight_percent = _validate_weight(changes.weight_percent)
        if changes.confirmed is not None:
            if changes.confirmed:
                self._check_can_confirm(deliverable)
            deliverable.confirmed = changes.confirmed
        elif deliverable.confirmed:
            self._check_can_confirm(deliverable)
        self._changed(deliverable)
        return deliverable

    @staticmethod
    def _check_can_confirm(deliverable: Deliverable) -> None:
        if deliverable.deadline is None:
            raise InvalidInputError(f"Indique o prazo de «{deliverable.title}» antes de o confirmar.")
        if not deliverable.tasks:
            raise InvalidInputError(f"Adicione pelo menos uma tarefa a «{deliverable.title}» antes de o confirmar.")

    def add_deliverable(
        self, extraction_id: int, title: str, deadline: date | None, weight_percent: float | None
    ) -> Deliverable:
        extraction = self.repo.get(Extraction, extraction_id)
        deliverable = self.repo.add(
            Deliverable(
                extraction_id=extraction.id,
                title=_require_text(title, "título"),
                deadline=deadline,
                weight_percent=_validate_weight(weight_percent),
                confirmed=False,
                evidence="Adicionado manualmente pelo estudante.",
                position=len(extraction.deliverables),
            )
        )
        self._changed(deliverable)
        return deliverable

    def delete_deliverable(self, deliverable_id: int) -> None:
        deliverable = self.repo.get(Deliverable, deliverable_id)
        project_id = deliverable.extraction.document.project_id
        self.repo.delete(deliverable)
        self.repo.mark_plans_outdated(project_id)
        self.repo.commit()

    def add_task(self, deliverable_id: int, title: str, estimated_minutes: int) -> Task:
        deliverable = self.repo.get(Deliverable, deliverable_id)
        task = self.repo.add(
            Task(
                deliverable_id=deliverable.id,
                title=_require_text(title, "título"),
                estimated_minutes=_validate_minutes(estimated_minutes),
                position=len(deliverable.tasks),
            )
        )
        self._changed(deliverable)
        return task

    def update_task(self, task_id: int, title: str | None, estimated_minutes: int | None) -> Task:
        task = self.repo.get(Task, task_id)
        if title is not None:
            task.title = _require_text(title, "título")
        if estimated_minutes is not None:
            task.estimated_minutes = _validate_minutes(estimated_minutes)
        self._changed(task.deliverable)
        return task

    def delete_task(self, task_id: int) -> None:
        task = self.repo.get(Task, task_id)
        deliverable = task.deliverable
        if deliverable.confirmed and len(deliverable.tasks) == 1:
            raise ConflictError(
                f"«{deliverable.title}» está confirmado e precisa de pelo menos uma tarefa. "
                "Anule a confirmação antes de remover a última tarefa."
            )
        self.repo.delete(task)
        self._changed(deliverable)


# ---------------------------------------------------------------------------
class AvailabilityService:
    """US04 — Registar aulas e disponibilidade (NF05)."""

    def __init__(self, repo: Repository):
        self.repo = repo

    @staticmethod
    def _to_period(entity: Availability) -> Period:
        return Period(
            id=entity.id,
            kind=entity.kind,
            start=entity.start,
            end=entity.end,
            weekday=entity.weekday,
            specific_date=entity.specific_date,
        )

    def list(self) -> list[Availability]:
        return self.repo.list_availability(self.repo.default_user().id)

    def periods(self) -> list[Period]:
        return [self._to_period(a) for a in self.list()]

    def daily_limit(self) -> int:
        return self.repo.default_user().daily_limit_minutes

    def create(
        self, kind: str, start: time, end: time, weekday: int | None = None, specific_date: date | None = None
    ) -> Availability:
        new = Period(kind=kind, start=start, end=end, weekday=weekday, specific_date=specific_date)
        check_no_overlap(new, self.periods())  # InvalidInputError / ConflictError
        user = self.repo.default_user()
        entity = self.repo.add(
            Availability(user_id=user.id, kind=kind, start=start, end=end, weekday=weekday, specific_date=specific_date)
        )
        self.repo.mark_plans_outdated()
        self.repo.commit()
        return entity

    def delete(self, availability_id: int) -> None:
        self.repo.delete(self.repo.get(Availability, availability_id))
        self.repo.mark_plans_outdated()
        self.repo.commit()

    def set_daily_limit(self, minutes: int) -> int:
        """Guarda o limite diário no perfil (antes só era guardado ao gerar o plano)."""
        if not MIN_DAILY_LIMIT <= minutes <= MAX_DAILY_LIMIT:
            raise InvalidInputError(
                f"O limite diário tem de estar entre {MIN_DAILY_LIMIT} e {MAX_DAILY_LIMIT} minutos."
            )
        user = self.repo.default_user()
        if user.daily_limit_minutes != minutes:
            user.daily_limit_minutes = minutes
            self.repo.mark_plans_outdated()
        self.repo.commit()
        return minutes


# ---------------------------------------------------------------------------
class PlanningService:
    """US05 — Gerar o plano semanal; US06 — justificar as prioridades (NF04, NF05)."""

    def __init__(self, repo: Repository):
        self.repo = repo

    def generate(self, project_id: int, daily_limit_minutes: int, start_date: date | None = None) -> Plan:
        project = self.repo.get(Project, project_id)
        if not MIN_DAILY_LIMIT <= daily_limit_minutes <= MAX_DAILY_LIMIT:
            raise InvalidInputError(
                f"O limite diário tem de estar entre {MIN_DAILY_LIMIT} e {MAX_DAILY_LIMIT} minutos."
            )
        deliverables = self.repo.confirmed_deliverables(project.id)
        if not deliverables:
            raise ConflictError("Confirme pelo menos um entregável na revisão antes de gerar o plano.")

        availability = AvailabilityService(self.repo)
        periods = availability.periods()
        if not any(p.kind == "livre" for p in periods):
            raise ConflictError("Registe pelo menos um período livre no horário antes de gerar o plano.")

        tasks = [
            PlanTask(
                id=task.id,
                title=task.title,
                deliverable_id=deliverable.id,
                deliverable_title=deliverable.title,
                deadline=deliverable.deadline,
                weight_percent=deliverable.weight_percent,
                estimated_minutes=task.estimated_minutes,
                position=task.position,
            )
            for deliverable in deliverables
            for task in deliverable.tasks
            if task.status != "concluida"
        ]
        start = start_date or today()
        # Nunca agendar no passado: se o plano começa hoje, só a partir da hora atual.
        not_before = now_time() if start == today() else None
        busy = [
            ScheduledSession(task_id=x.task_id, day=x.day, start=x.start, end=x.end)
            for x in self.repo.sessions_in_force(start, exclude_project_id=project.id)
        ]
        result = generate_plan(
            tasks,
            periods,
            start,
            PlannerConfig(daily_limit_minutes=daily_limit_minutes),
            not_before=not_before,
            busy=busy,
        )

        for previous in project.plans:
            if previous.status in ("ativo", "desatualizado"):
                previous.status = "substituido"

        explanations = [
            {**vars(e), "deadline": e.deadline.isoformat() if e.deadline else None} for e in result.explanations
        ]
        plan = self.repo.add(
            Plan(
                project_id=project.id,
                version=self.repo.next_plan_version(project.id),
                status="ativo",
                start_date=start,
                daily_limit_minutes=daily_limit_minutes,
                explanations=json.loads(json.dumps(explanations)),
                warnings=result.warnings,
            )
        )
        for session in result.sessions:
            self.repo.add(
                PlannedSession(
                    plan_id=plan.id, task_id=session.task_id, day=session.day, start=session.start, end=session.end
                )
            )
        labels = {e.task_id: e.priority_label for e in result.explanations}
        for deliverable in deliverables:
            for task in deliverable.tasks:
                task.priority = labels.get(task.id, task.priority)

        self.repo.default_user().daily_limit_minutes = daily_limit_minutes
        project.status = "planeado"
        self.repo.commit()
        self.repo.session.refresh(plan)
        return plan

    def get(self, plan_id: int) -> Plan:
        return self.repo.get(Plan, plan_id)

    def active_for_project(self, project_id: int) -> Plan:
        self.repo.get(Project, project_id)
        plan = self.repo.active_plan(project_id)
        if plan is None:
            raise ConflictError("Este projeto ainda não tem plano gerado.")
        return plan


# ---------------------------------------------------------------------------
class AgendaService:
    """«O meu dia»: aulas, indisponibilidades e sessões de estudo de TODOS os projetos num dia."""

    def __init__(self, repo: Repository):
        self.repo = repo

    def day(self, day: date, now: time | None = None) -> dict:
        user = self.repo.default_user()
        sessions = [s for s in self.repo.sessions_in_force(day) if s.day == day]
        items = []
        outdated = set()
        for s in sessions:
            plan = s.plan
            if plan.status == "desatualizado":
                outdated.add(plan.project.title)
            task = s.task
            items.append(
                {
                    "kind": "estudo",
                    "start": s.start,
                    "end": s.end,
                    "minutes": _minutes_between(s.start, s.end),
                    "title": task.title,
                    "deliverable_title": task.deliverable.title,
                    "deadline": task.deliverable.deadline,
                    "project_id": plan.project_id,
                    "project_title": plan.project.title,
                    "course_name": plan.project.course.name,
                    "priority": task.priority,
                }
            )
        for period in AvailabilityService(self.repo).periods():
            if period.kind != "livre" and period.applies_to(day):
                items.append(
                    {
                        "kind": period.kind,
                        "start": period.start,
                        "end": period.end,
                        "minutes": _minutes_between(period.start, period.end),
                        "title": "Aula" if period.kind == "aula" else "Indisponível",
                    }
                )
        items.sort(key=lambda item: (item["start"], item["kind"] != "estudo"))

        next_session = None
        for s in self.repo.sessions_in_force(day):
            if s.day > day or (now is None or s.end > now):
                next_session = {
                    "day": s.day,
                    "start": s.start,
                    "end": s.end,
                    "title": s.task.title,
                    "project_title": s.plan.project.title,
                }
                break
        return {
            "day": day,
            "daily_limit_minutes": user.daily_limit_minutes,
            "study_minutes": sum(i["minutes"] for i in items if i["kind"] == "estudo"),
            "items": items,
            "next_session": next_session,
            "outdated_projects": sorted(outdated),
        }


def _minutes_between(start: time, end: time) -> int:
    return (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
