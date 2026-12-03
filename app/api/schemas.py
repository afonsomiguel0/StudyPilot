"""Modelos de entrada e saída da API (contrato "as built" — docs/api.md)."""

from __future__ import annotations

from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# Pedidos ---------------------------------------------------------------------
class CourseIn(Strict):
    name: str
    academic_year: str = "2026/2027"


class ProjectIn(Strict):
    course_id: int
    title: str


class DeliverablePatch(Strict):
    title: str | None = None
    deadline: date | None = None
    weight_percent: float | None = None
    confirmed: bool | None = None


class DeliverableIn(Strict):
    title: str
    deadline: date | None = None
    weight_percent: float | None = None


class TaskIn(Strict):
    title: str
    estimated_minutes: int


class TaskPatch(Strict):
    title: str | None = None
    estimated_minutes: int | None = None


class AvailabilityIn(Strict):
    kind: str = Field(description="aula | livre | indisponivel")
    start: time
    end: time
    weekday: int | None = Field(default=None, description="0 = segunda … 6 = domingo")
    specific_date: date | None = None


class DailyLimitIn(Strict):
    daily_limit_minutes: int


class PlanRequest(Strict):
    daily_limit_minutes: int = 180
    start_date: date | None = None


# Respostas -------------------------------------------------------------------
class CourseOut(ORM):
    id: int
    name: str
    academic_year: str


class TaskOut(ORM):
    id: int
    title: str
    estimated_minutes: int
    priority: str | None
    status: str


class DeliverableOut(ORM):
    id: int
    title: str
    deadline: date | None
    weight_percent: float | None
    confirmed: bool
    evidence: str | None
    tasks: list[TaskOut]


class ExtractionOut(ORM):
    id: int
    document_id: int
    validation_status: str
    provider: str
    course_name: str | None
    warnings: list[str]
    created_at: datetime
    deliverables: list[DeliverableOut]


class DocumentOut(ORM):
    id: int
    project_id: int
    filename: str
    status: str
    page_count: int
    imported_at: datetime
    text_preview: str
    has_extraction: bool


class ProjectOut(ORM):
    id: int
    course_id: int
    course_name: str
    title: str
    status: str
    created_at: datetime
    documents: list[DocumentOut] = []
    next_deadline: date | None = None
    active_plan_id: int | None = None


class AvailabilityOut(ORM):
    id: int
    kind: str
    start: time
    end: time
    weekday: int | None
    specific_date: date | None


class AvailabilityList(BaseModel):
    daily_limit_minutes: int
    periods: list[AvailabilityOut]


class SessionOut(BaseModel):
    id: int
    day: date
    start: time
    end: time
    minutes: int
    task_id: int
    task_title: str
    deliverable_title: str
    priority: str | None


class ExplanationOut(BaseModel):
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
    text: str


class AgendaItemOut(BaseModel):
    kind: str  # estudo | aula | indisponivel
    start: time
    end: time
    minutes: int
    title: str
    deliverable_title: str | None = None
    deadline: date | None = None
    project_id: int | None = None
    project_title: str | None = None
    course_name: str | None = None
    priority: str | None = None


class NextSessionOut(BaseModel):
    day: date
    start: time
    end: time
    title: str
    project_title: str


class AgendaOut(BaseModel):
    day: date
    daily_limit_minutes: int
    study_minutes: int
    items: list[AgendaItemOut]
    next_session: NextSessionOut | None
    outdated_projects: list[str]


class PlanOut(BaseModel):
    id: int
    project_id: int
    version: int
    status: str
    generated_at: datetime
    start_date: date
    daily_limit_minutes: int
    total_minutes: int
    sessions: list[SessionOut]
    explanations: list[ExplanationOut]
    warnings: list[str]
