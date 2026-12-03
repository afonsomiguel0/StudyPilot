"""Dados e funções de apoio partilhados pelos testes."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

FIXTURES = Path(__file__).parent / "fixtures" / "enunciados"

SAMPLE_TEXT = (FIXTURES / "bd_projeto.txt").read_text(encoding="utf-8")


SAMPLE_EXTRACTION = {
    "course_name": "Bases de Dados",
    "deliverables": [
        {
            "title": "Modelo conceptual e lógico",
            "deadline": "2026-11-20",
            "weight_percent": 15,
            "evidence": "Modelo conceptual e lógico (diagrama ER e esquema relacional)",
            "tasks": [
                {"title": "Desenhar o diagrama ER", "estimated_minutes": 120},
                {"title": "Converter para o esquema relacional", "estimated_minutes": 90},
            ],
        },
        {
            "title": "Implementação em SQL",
            "deadline": "2026-12-18",
            "weight_percent": 25,
            "evidence": "Implementação em SQL com consultas e procedimentos",
            "tasks": [
                {"title": "Criar as tabelas e restrições", "estimated_minutes": 120},
                {"title": "Escrever consultas e procedimentos", "estimated_minutes": 240},
            ],
        },
        {
            "title": "Apresentação oral",
            "deadline": "2027-01-08",
            "weight_percent": 10,
            "evidence": "Apresentação oral do projeto",
            "tasks": [{"title": "Preparar os diapositivos", "estimated_minutes": 90}],
        },
    ],
}


class FakeLLM:
    """Cliente LLM falso: devolve sempre a mesma resposta e regista as chamadas."""

    name = "fake"

    def __init__(self, response: dict | str | None = None):
        if response is None:
            response = SAMPLE_EXTRACTION
        self.response = response if isinstance(response, str) else json.dumps(response, ensure_ascii=False)
        self.calls: list[str] = []

    def extract(self, document_text: str) -> str:
        self.calls.append(document_text)
        return self.response


# Ajudas para os testes de integração -------------------------------------------
def create_project(client: TestClient, title: str = "Projeto de BD") -> int:
    course = client.post("/api/courses", json={"name": "Bases de Dados"}).json()
    return client.post("/api/projects", json={"course_id": course["id"], "title": title}).json()["id"]


def upload(client: TestClient, project_id: int, data: bytes, filename: str = "enunciado.pdf"):
    return client.post(
        f"/api/projects/{project_id}/documents",
        files={"file": (filename, data, "application/pdf")},
    )


def add_week_of_free_time(client: TestClient) -> None:
    """Segunda a sexta: aulas 09–13, livre 14–18 e 18–20 livre; fins de semana livres 10–13."""
    for weekday in range(5):
        client.post("/api/availability", json={"kind": "aula", "weekday": weekday, "start": "09:00", "end": "13:00"})
        client.post("/api/availability", json={"kind": "livre", "weekday": weekday, "start": "14:00", "end": "20:00"})
    for weekday in (5, 6):
        client.post("/api/availability", json={"kind": "livre", "weekday": weekday, "start": "10:00", "end": "13:00"})


START = date(2026, 11, 2)  # segunda-feira; data fixa para os testes serem reprodutíveis
