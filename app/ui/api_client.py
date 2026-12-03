"""Cliente HTTP usado pela interface. A UI não contém lógica de negócio: só
apresenta dados e envia as ações do estudante para a API."""

from __future__ import annotations

import httpx


class ApiError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


class ApiClient:
    def __init__(self, base_url: str, timeout: float = 120, transport: httpx.BaseTransport | None = None):
        self._client = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)

    def _request(self, method: str, path: str, **kwargs):
        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise ApiError(
                0, "Não foi possível contactar a API do StudyPilot. Confirme que o backend está a correr."
            ) from exc
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            if isinstance(detail, list):  # erros de validação do FastAPI
                detail = "; ".join(f"{'.'.join(map(str, e.get('loc', [])[1:]))}: {e.get('msg')}" for e in detail)
            raise ApiError(response.status_code, str(detail))
        if response.status_code == 204:
            return True  # sucesso sem corpo (ex.: DELETE); None fica reservado para erro na UI
        return response.json()

    # Projetos
    def health(self):
        return self._request("GET", "/api/health")

    def courses(self):
        return self._request("GET", "/api/courses")

    def create_course(self, name: str, academic_year: str):
        return self._request("POST", "/api/courses", json={"name": name, "academic_year": academic_year})

    def projects(self):
        return self._request("GET", "/api/projects")

    def project(self, project_id: int):
        return self._request("GET", f"/api/projects/{project_id}")

    def create_project(self, course_id: int, title: str):
        return self._request("POST", "/api/projects", json={"course_id": course_id, "title": title})

    def project_deliverables(self, project_id: int):
        return self._request("GET", f"/api/projects/{project_id}/deliverables")

    # US01 / US02
    def upload(self, project_id: int, filename: str, data: bytes):
        files = {"file": (filename, data, "application/pdf")}
        return self._request("POST", f"/api/projects/{project_id}/documents", files=files)

    def extract(self, document_id: int):
        return self._request("POST", f"/api/documents/{document_id}/extract")

    def extraction(self, document_id: int):
        return self._request("GET", f"/api/documents/{document_id}/extraction")

    # US03
    def patch_deliverable(self, deliverable_id: int, **fields):
        return self._request("PATCH", f"/api/deliverables/{deliverable_id}", json=fields)

    def add_deliverable(self, extraction_id: int, **fields):
        return self._request("POST", f"/api/extractions/{extraction_id}/deliverables", json=fields)

    def delete_deliverable(self, deliverable_id: int):
        return self._request("DELETE", f"/api/deliverables/{deliverable_id}")

    def add_task(self, deliverable_id: int, title: str, minutes: int):
        payload = {"title": title, "estimated_minutes": minutes}
        return self._request("POST", f"/api/deliverables/{deliverable_id}/tasks", json=payload)

    def patch_task(self, task_id: int, **fields):
        return self._request("PATCH", f"/api/tasks/{task_id}", json=fields)

    def delete_task(self, task_id: int):
        return self._request("DELETE", f"/api/tasks/{task_id}")

    # US04
    def availability(self):
        return self._request("GET", "/api/availability")

    def add_availability(self, **fields):
        return self._request("POST", "/api/availability", json=fields)

    def set_daily_limit(self, minutes: int):
        return self._request("PUT", "/api/availability/daily-limit", json={"daily_limit_minutes": minutes})

    def delete_availability(self, availability_id: int):
        return self._request("DELETE", f"/api/availability/{availability_id}")

    # US05 / US06
    def generate_plan(self, project_id: int, daily_limit: int, start_date: str | None):
        payload = {"daily_limit_minutes": daily_limit, "start_date": start_date}
        return self._request("POST", f"/api/projects/{project_id}/plans", json=payload)

    def agenda(self, day: str | None = None):
        return self._request("GET", "/api/agenda", params={"day": day} if day else None)

    def active_plan(self, project_id: int):
        return self._request("GET", f"/api/projects/{project_id}/plans/active")
