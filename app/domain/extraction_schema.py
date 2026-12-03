"""Esquema JSON da extração (NF03).

A resposta do LLM é sempre validada contra este esquema antes de ser guardada.
O mesmo esquema é enviado ao LLM como `response_format`, para que o modelo
produza saída estruturada.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator

MIN_TASK_MINUTES = 15
MAX_TASK_MINUTES = 1200


class ExtractedTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200, description="Ação concreta, começada por um verbo.")
    estimated_minutes: int = Field(
        ge=MIN_TASK_MINUTES,
        le=MAX_TASK_MINUTES,
        description="Estimativa de esforço em minutos (15 a 1200).",
    )

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        return " ".join(value.split())


class ExtractedDeliverable(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    deadline: date | None = Field(
        default=None,
        description="Data limite em ISO 8601 (AAAA-MM-DD). null se não constar do documento.",
    )
    weight_percent: float | None = Field(
        default=None,
        ge=0,
        le=100,
        description="Peso na nota final em percentagem. null se não constar do documento.",
    )
    evidence: str | None = Field(
        default=None,
        max_length=500,
        description="Excerto literal do documento que justifica o entregável.",
    )
    tasks: list[ExtractedTask] = Field(default_factory=list, max_length=12)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        return " ".join(value.split())


class ExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_name: str | None = Field(default=None, max_length=200)
    deliverables: list[ExtractedDeliverable] = Field(default_factory=list, max_length=30)


def extraction_json_schema() -> dict:
    """Esquema JSON (dict) enviado ao fornecedor do LLM."""
    return ExtractionResult.model_json_schema()
