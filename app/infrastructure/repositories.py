"""Padrão Repository (Sprint 1, secção 5): a camada de aplicação não escreve SQL
nem conhece o SQLAlchemy diretamente; pede e guarda entidades através destas
classes. Trocar SQLite por outro motor só exige alterar este ficheiro e
database.py.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import TypeVar
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.errors import NotFoundError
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
    User,
)

T = TypeVar("T")

ENTITY_NAMES = {
    Course: "Unidade curricular",
    Project: "Projeto",
    Document: "Documento",
    Extraction: "Extração",
    Deliverable: "Entregável",
    Task: "Tarefa",
    Availability: "Período de disponibilidade",
    Plan: "Plano",
    User: "Utilizador",
}


class Repository:
    def __init__(self, session: Session):
        self.session = session

    # Genéricos -----------------------------------------------------------------
    def get(self, model: type[T], entity_id: int) -> T:
        entity = self.session.get(model, entity_id)
        if entity is None:
            raise NotFoundError(f"{ENTITY_NAMES.get(model, model.__name__)} {entity_id} não existe.")
        return entity

    def add(self, entity: T) -> T:
        self.session.add(entity)
        self.session.flush()
        return entity

    def delete(self, entity: object) -> None:
        self.session.delete(entity)
        self.session.flush()

    def commit(self) -> None:
        self.session.commit()

    # Utilizador (protótipo de utilizador único) ---------------------------------
    def default_user(self) -> User:
        user = self.session.scalar(select(User).order_by(User.id).limit(1))
        if user is None:
            user = self.add(User(name="Estudante", email=None, daily_limit_minutes=180))
        return user

    # Consultas específicas ----------------------------------------------------
    def list_courses(self, user_id: int) -> list[Course]:
        return list(self.session.scalars(select(Course).where(Course.user_id == user_id).order_by(Course.id)))

    def list_projects(self) -> list[Project]:
        return list(self.session.scalars(select(Project).order_by(Project.id)))

    def list_availability(self, user_id: int) -> list[Availability]:
        stmt = (
            select(Availability)
            .where(Availability.user_id == user_id)
            .order_by(Availability.specific_date, Availability.weekday, Availability.start)
        )
        return list(self.session.scalars(stmt))

    def next_plan_version(self, project_id: int) -> int:
        current = self.session.scalar(select(func.max(Plan.version)).where(Plan.project_id == project_id))
        return (current or 0) + 1

    def confirmed_deliverables(self, project_id: int) -> list[Deliverable]:
        stmt = (
            select(Deliverable)
            .join(Extraction)
            .join(Document)
            .where(Document.project_id == project_id, Deliverable.confirmed.is_(True))
            .order_by(Deliverable.id)
        )
        return list(self.session.scalars(stmt))

    def project_deliverables(self, project_id: int) -> list[Deliverable]:
        stmt = (
            select(Deliverable)
            .join(Extraction)
            .join(Document)
            .where(Document.project_id == project_id)
            .order_by(Deliverable.deadline.is_(None), Deliverable.deadline, Deliverable.id)
        )
        return list(self.session.scalars(stmt))

    def active_plan(self, project_id: int) -> Plan | None:
        """Plano em vigor: a versão mais recente que não foi substituída (pode estar desatualizada)."""
        stmt = (
            select(Plan)
            .where(Plan.project_id == project_id, Plan.status.in_(("ativo", "desatualizado")))
            .order_by(Plan.version.desc())
            .limit(1)
        )
        return self.session.scalar(stmt)

    def sessions_in_force(self, from_day: date, exclude_project_id: int | None = None) -> list[PlannedSession]:
        """Sessões dos planos em vigor (ativos ou desatualizados) a partir de um dia."""
        stmt = (
            select(PlannedSession)
            .join(Plan)
            .where(Plan.status.in_(("ativo", "desatualizado")), PlannedSession.day >= from_day)
            .order_by(PlannedSession.day, PlannedSession.start)
        )
        if exclude_project_id is not None:
            stmt = stmt.where(Plan.project_id != exclude_project_id)
        return list(self.session.scalars(stmt))

    def mark_plans_outdated(self, project_id: int | None = None) -> None:
        """Marca como «desatualizado» o plano ativo de um projeto (ou de todos, se None).

        Chamado sempre que mudam os dados de que o plano depende: extração, revisão ou horário.
        """
        stmt = select(Plan).where(Plan.status == "ativo")
        if project_id is not None:
            stmt = stmt.where(Plan.project_id == project_id)
        for plan in self.session.scalars(stmt):
            plan.status = "desatualizado"


class FileStorage:
    """Guarda os PDF carregados em disco, com nome aleatório (evita colisões e
    caminhos controlados pelo utilizador)."""

    def __init__(self, base_dir: Path):
        self.base_dir = base_dir

    def save(self, data: bytes) -> Path:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        path = self.base_dir / f"{uuid4().hex}.pdf"
        path.write_bytes(data)
        return path
