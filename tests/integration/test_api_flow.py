"""Testes de integração: o percurso real do estudante pela API (US01 → US06),
com base de dados SQLite em memória, PDF verdadeiro e LLM falso."""

import dataclasses
from datetime import date
from itertools import pairwise

from fastapi.testclient import TestClient

from app.api.main import create_app
from tests.helpers import (
    FIXTURES,
    SAMPLE_EXTRACTION,
    FakeLLM,
    add_week_of_free_time,
    create_project,
    upload,
)
from tests.pdf_factory import make_blank_pdf, make_pdf

START = "2026-11-02"


def extract(client, document_id):
    return client.post(f"/api/documents/{document_id}/extract")


def confirm_all(client, extraction):
    for deliverable in extraction["deliverables"]:
        response = client.patch(f"/api/deliverables/{deliverable['id']}", json={"confirmed": True})
        assert response.status_code == 200, response.text


# Percurso principal --------------------------------------------------------------
def test_INT_percurso_completo_pdf_extracao_revisao_horario_plano(client, sample_pdf, fake_llm):
    project_id = create_project(client)

    uploaded = upload(client, project_id, sample_pdf)  # US01
    assert uploaded.status_code == 201, uploaded.text
    document = uploaded.json()
    assert document["status"] == "texto_extraido"
    assert "Implementação em SQL" in document["text_preview"]

    extraction = extract(client, document["id"]).json()  # US02
    assert extraction["validation_status"] == "valida"
    assert len(extraction["deliverables"]) == 3
    assert "Implementação em SQL" in fake_llm.calls[0]  # o LLM recebeu o texto do PDF

    first = extraction["deliverables"][0]  # US03: corrigir e confirmar
    patched = client.patch(f"/api/deliverables/{first['id']}", json={"title": "Modelo ER", "confirmed": True})
    assert patched.json()["title"] == "Modelo ER"
    confirm_all(client, extraction)

    add_week_of_free_time(client)  # US04
    assert len(client.get("/api/availability").json()["periods"]) == 12

    plan = client.post(f"/api/projects/{project_id}/plans", json={"daily_limit_minutes": 180, "start_date": START})
    assert plan.status_code == 201, plan.text  # US05
    plan = plan.json()
    assert plan["version"] == 1
    assert plan["sessions"]
    assert plan["total_minutes"] == sum(s["minutes"] for s in plan["sessions"])
    for session in plan["sessions"]:  # NF05: só nas janelas livres (14–20 dias úteis, 10–13 fins de semana)
        weekday = date.fromisoformat(session["day"]).weekday()
        window = ("14:00:00", "20:00:00") if weekday < 5 else ("10:00:00", "13:00:00")
        assert window[0] <= session["start"] and session["end"] <= window[1]

    assert len(plan["explanations"]) == 5  # US06: uma justificação por tarefa
    assert all("Prioridade" in e["text"] for e in plan["explanations"])
    assert client.get(f"/api/plans/{plan['id']}").json() == plan

    project = client.get(f"/api/projects/{project_id}").json()
    assert project["status"] == "planeado"
    assert project["active_plan_id"] == plan["id"]


def test_INT_percurso_completo_com_extrator_por_regras_sem_chave_de_api(settings):
    app = create_app(dataclasses.replace(settings, llm_provider="rules"))
    with TestClient(app) as client:
        project_id = create_project(client)
        text = (FIXTURES / "bd_projeto.txt").read_text(encoding="utf-8")
        document = upload(client, project_id, make_pdf(text)).json()
        extraction = extract(client, document["id"]).json()
        assert extraction["provider"] == "regras"
        assert [d["deadline"] for d in extraction["deliverables"]] == ["2026-11-20", "2026-12-18", "2027-01-08"]
        confirm_all(client, extraction)
        add_week_of_free_time(client)
        plan = client.post(f"/api/projects/{project_id}/plans", json={"start_date": START})
        assert plan.status_code == 201
        assert plan.json()["sessions"]


# US01 ------------------------------------------------------------------------------------
def test_INT_US01_rejeita_upload_que_nao_e_pdf(client):
    project_id = create_project(client)
    response = upload(client, project_id, b"ola", filename="notas.txt")
    assert response.status_code == 422
    assert response.json()["detail"] == "O ficheiro tem de ter a extensão .pdf."


def test_INT_US01_rejeita_pdf_digitalizado(client):
    project_id = create_project(client)
    response = upload(client, project_id, make_blank_pdf())
    assert response.status_code == 422
    assert "digitalizado" in response.json()["detail"]


def test_INT_US01_rejeita_upload_para_projeto_inexistente(client, sample_pdf):
    response = upload(client, 999, sample_pdf)
    assert response.status_code == 404
    assert response.json()["detail"] == "Projeto 999 não existe."


def test_INT_US01_guarda_o_ficheiro_em_disco(client, sample_pdf, settings):
    project_id = create_project(client)
    upload(client, project_id, sample_pdf)
    stored = list(settings.upload_dir.glob("*.pdf"))
    assert len(stored) == 1
    assert stored[0].read_bytes() == sample_pdf


# US02 -------------------------------------------------------------------------------------
def test_INT_US02_resposta_fora_do_esquema_e_rejeitada_e_guardada_como_invalida(settings, sample_pdf):
    app = create_app(settings, llm_client=FakeLLM('{"deliverables": "isto não é uma lista"}'))
    with TestClient(app) as client:
        project_id = create_project(client)
        document = upload(client, project_id, sample_pdf).json()
        response = extract(client, document["id"])
        assert response.status_code == 502
        assert "não respeita o esquema" in response.json()["detail"]
        assert client.get(f"/api/documents/{document['id']}").json()["status"] == "erro_extracao"
        assert client.get(f"/api/documents/{document['id']}/extraction").json()["validation_status"] == "invalida"


def test_INT_US02_resposta_que_nao_e_json_e_rejeitada(settings, sample_pdf):
    app = create_app(settings, llm_client=FakeLLM("Claro! Aqui está a extração: ..."))
    with TestClient(app) as client:
        document = upload(client, create_project(client), sample_pdf).json()
        assert extract(client, document["id"]).status_code == 502


def test_INT_US02_prazo_inventado_e_removido_e_assinalado(settings, sample_pdf):
    hallucinated = {**SAMPLE_EXTRACTION, "deliverables": [dict(SAMPLE_EXTRACTION["deliverables"][0])]}
    hallucinated["deliverables"][0]["deadline"] = "2026-11-27"
    app = create_app(settings, llm_client=FakeLLM(hallucinated))
    with TestClient(app) as client:
        document = upload(client, create_project(client), sample_pdf).json()
        extraction = extract(client, document["id"]).json()
        assert extraction["deliverables"][0]["deadline"] is None
        assert any("2026-11-27 não aparece" in w for w in extraction["warnings"])


def test_INT_US02_reextrair_substitui_a_extracao_anterior(client, sample_pdf, fake_llm):
    # Nota: o SQLite pode reutilizar o id apagado, por isso compara-se o conteúdo e não o id.
    document = upload(client, create_project(client), sample_pdf).json()
    first = extract(client, document["id"]).json()
    assert len(first["deliverables"]) == 3
    only_first = {**SAMPLE_EXTRACTION, "deliverables": SAMPLE_EXTRACTION["deliverables"][:1]}
    fake_llm.response = FakeLLM(only_first).response
    extract(client, document["id"])
    current = client.get(f"/api/documents/{document['id']}/extraction").json()
    assert [d["title"] for d in current["deliverables"]] == ["Modelo conceptual e lógico"]


# US03 -----------------------------------------------------------------------------------------
def test_INT_US03_revisao_completa_por_api(client, sample_pdf):
    document = upload(client, create_project(client), sample_pdf).json()
    extraction = extract(client, document["id"]).json()
    deliverable = extraction["deliverables"][2]

    task = client.post(
        f"/api/deliverables/{deliverable['id']}/tasks",
        json={"title": "Ensaiar a apresentação", "estimated_minutes": 45},
    )
    assert task.status_code == 201
    patched = client.patch(f"/api/tasks/{task.json()['id']}", json={"estimated_minutes": 60})
    assert patched.json()["estimated_minutes"] == 60
    assert client.delete(f"/api/tasks/{task.json()['id']}").status_code == 204

    cleared = client.patch(f"/api/deliverables/{deliverable['id']}", json={"weight_percent": None})
    assert cleared.json()["weight_percent"] is None

    no_deadline = client.patch(f"/api/deliverables/{deliverable['id']}", json={"deadline": None})
    assert no_deadline.json()["deadline"] is None
    refused = client.patch(f"/api/deliverables/{deliverable['id']}", json={"confirmed": True})
    assert refused.status_code == 422
    assert "Indique o prazo" in refused.json()["detail"]

    added = client.post(
        f"/api/extractions/{extraction['id']}/deliverables",
        json={"title": "Relatório individual", "deadline": "2027-01-05", "weight_percent": 5},
    )
    assert added.status_code == 201
    assert client.delete(f"/api/deliverables/{added.json()['id']}").status_code == 204


def test_INT_US03_rejeita_campos_desconhecidos_no_pedido(client, sample_pdf):
    document = upload(client, create_project(client), sample_pdf).json()
    deliverable = extract(client, document["id"]).json()["deliverables"][0]
    response = client.patch(f"/api/deliverables/{deliverable['id']}", json={"nota": 20})
    assert response.status_code == 422


# US04 -------------------------------------------------------------------------------------------
def test_INT_US04_regista_lista_e_remove_periodos(client):
    created = client.post("/api/availability", json={"kind": "aula", "weekday": 0, "start": "09:00", "end": "11:00"})
    assert created.status_code == 201
    assert client.get("/api/availability").json()["periods"][0]["kind"] == "aula"
    assert client.delete(f"/api/availability/{created.json()['id']}").status_code == 204
    assert client.get("/api/availability").json()["periods"] == []


def test_INT_US04_sobreposicao_devolve_409(client):
    client.post("/api/availability", json={"kind": "aula", "weekday": 0, "start": "09:00", "end": "11:00"})
    response = client.post("/api/availability", json={"kind": "livre", "weekday": 0, "start": "10:00", "end": "12:00"})
    assert response.status_code == 409
    assert "sobrepõe-se" in response.json()["detail"]


def test_INT_US04_periodo_invalido_devolve_422(client):
    response = client.post("/api/availability", json={"kind": "aula", "weekday": 0, "start": "11:00", "end": "09:00"})
    assert response.status_code == 422


# US05 -----------------------------------------------------------------------------------------------
def test_INT_US05_sem_entregaveis_confirmados_devolve_409(client, sample_pdf):
    project_id = create_project(client)
    extract(client, upload(client, project_id, sample_pdf).json()["id"])
    add_week_of_free_time(client)
    response = client.post(f"/api/projects/{project_id}/plans", json={"start_date": START})
    assert response.status_code == 409
    assert "Confirme pelo menos um entregável" in response.json()["detail"]


def test_INT_US05_sem_periodos_livres_devolve_409(client, sample_pdf):
    project_id = create_project(client)
    confirm_all(client, extract(client, upload(client, project_id, sample_pdf).json()["id"]).json())
    response = client.post(f"/api/projects/{project_id}/plans", json={"start_date": START})
    assert response.status_code == 409
    assert "período livre" in response.json()["detail"]


def test_INT_US05_limite_diario_fora_do_intervalo_devolve_422(client):
    project_id = create_project(client)
    response = client.post(f"/api/projects/{project_id}/plans", json={"daily_limit_minutes": 5})
    assert response.status_code == 422


def test_INT_US05_novo_plano_cria_versao_e_substitui_a_anterior(client, sample_pdf):
    project_id = create_project(client)
    confirm_all(client, extract(client, upload(client, project_id, sample_pdf).json()["id"]).json())
    add_week_of_free_time(client)
    first = client.post(f"/api/projects/{project_id}/plans", json={"start_date": START}).json()
    second = client.post(f"/api/projects/{project_id}/plans", json={"start_date": START}).json()
    assert (first["version"], second["version"]) == (1, 2)
    assert client.get(f"/api/plans/{first['id']}").json()["status"] == "substituido"
    assert client.get(f"/api/projects/{project_id}/plans/active").json()["id"] == second["id"]
    # NF04: mesmos dados -> mesmas sessões
    strip = lambda plan: [(s["day"], s["start"], s["end"], s["task_id"]) for s in plan["sessions"]]  # noqa: E731
    assert strip(first) == strip(second)


def test_INT_US05_plano_respeita_limite_diario_pedido(client, sample_pdf):
    project_id = create_project(client)
    confirm_all(client, extract(client, upload(client, project_id, sample_pdf).json()["id"]).json())
    add_week_of_free_time(client)
    plan = client.post(f"/api/projects/{project_id}/plans", json={"daily_limit_minutes": 60, "start_date": START})
    per_day = {}
    for session in plan.json()["sessions"]:
        per_day[session["day"]] = per_day.get(session["day"], 0) + session["minutes"]
    assert max(per_day.values()) <= 60
    assert client.get("/api/availability").json()["daily_limit_minutes"] == 60


# US06 --------------------------------------------------------------------------------------------------
def test_INT_US06_prioridade_fica_registada_em_cada_tarefa(client, sample_pdf):
    project_id = create_project(client)
    confirm_all(client, extract(client, upload(client, project_id, sample_pdf).json()["id"]).json())
    add_week_of_free_time(client)
    plan = client.post(f"/api/projects/{project_id}/plans", json={"start_date": START}).json()
    ranks = sorted(plan["explanations"], key=lambda e: e["rank"])
    assert ranks[0]["deliverable_title"] == "Modelo conceptual e lógico"  # prazo mais próximo
    assert ranks[0]["priority_label"] == "Alta"
    assert {s["priority"] for s in plan["sessions"]} <= {"Alta", "Média", "Baixa"}
    deliverables = client.get(f"/api/projects/{project_id}/deliverables").json()
    assert all(t["priority"] for d in deliverables for t in d["tasks"])


# Plano desatualizado (regressões de 03-12) -----------------------------------------------------
def _planned_project(client, sample_pdf):
    project_id = create_project(client)
    extraction = extract(client, upload(client, project_id, sample_pdf).json()["id"]).json()
    confirm_all(client, extraction)
    add_week_of_free_time(client)
    plan = client.post(f"/api/projects/{project_id}/plans", json={"start_date": START}).json()
    return project_id, extraction, plan


def test_INT_US03_alterar_a_revisao_marca_o_plano_como_desatualizado(client, sample_pdf):
    project_id, extraction, plan = _planned_project(client, sample_pdf)
    assert plan["status"] == "ativo"
    task_id = extraction["deliverables"][1]["tasks"][0]["id"]
    client.patch(f"/api/tasks/{task_id}", json={"estimated_minutes": 30})
    assert client.get(f"/api/projects/{project_id}/plans/active").json()["status"] == "desatualizado"
    regenerated = client.post(f"/api/projects/{project_id}/plans", json={"start_date": START}).json()
    assert regenerated["status"] == "ativo"
    assert client.get(f"/api/plans/{plan['id']}").json()["status"] == "substituido"


def test_INT_US02_reextrair_marca_o_plano_como_desatualizado(client, sample_pdf):
    project_id, extraction, _plan = _planned_project(client, sample_pdf)
    extract(client, extraction["document_id"])
    assert client.get(f"/api/projects/{project_id}/plans/active").json()["status"] == "desatualizado"


def test_INT_US04_mudar_o_horario_marca_o_plano_como_desatualizado(client, sample_pdf):
    project_id, _extraction, _plan = _planned_project(client, sample_pdf)
    client.post("/api/availability", json={"kind": "indisponivel", "weekday": 6, "start": "18:00", "end": "19:00"})
    assert client.get(f"/api/projects/{project_id}/plans/active").json()["status"] == "desatualizado"


def test_INT_US04_limite_diario_fica_guardado_no_perfil(client):
    response = client.put("/api/availability/daily-limit", json={"daily_limit_minutes": 120})
    assert response.status_code == 200
    assert client.get("/api/availability").json()["daily_limit_minutes"] == 120
    assert client.put("/api/availability/daily-limit", json={"daily_limit_minutes": 5}).status_code == 422


# Vários projetos e «O meu dia» -------------------------------------------------------------------
def _confirmed_project(client, sample_pdf, title):
    project_id = create_project(client, title)
    confirm_all(client, extract(client, upload(client, project_id, sample_pdf).json()["id"]).json())
    return project_id


def test_INT_US05_dois_projetos_nunca_ficam_a_mesma_hora_nem_passam_o_limite(client, sample_pdf):
    """Regressão (03-12): cada projeto era planeado sem ver os outros."""
    for weekday in range(7):
        client.post("/api/availability", json={"kind": "livre", "weekday": weekday, "start": "14:00", "end": "18:00"})
    plans = [
        client.post(
            f"/api/projects/{_confirmed_project(client, sample_pdf, t)}/plans",
            json={"start_date": START, "daily_limit_minutes": 180},
        ).json()
        for t in ("Projeto A", "Projeto B")
    ]
    intervals: dict[str, list[tuple[str, str]]] = {}
    per_day: dict[str, int] = {}
    for plan in plans:
        for s in plan["sessions"]:
            intervals.setdefault(s["day"], []).append((s["start"], s["end"]))
            per_day[s["day"]] = per_day.get(s["day"], 0) + s["minutes"]
    for slots in intervals.values():
        slots.sort()
        assert all(end <= nxt for (_, end), (nxt, _) in pairwise(slots))
    assert max(per_day.values()) <= 180


def test_INT_meu_dia_junta_aulas_e_sessoes_de_todos_os_projetos(client, sample_pdf):
    client.post("/api/availability", json={"kind": "aula", "weekday": 0, "start": "09:00", "end": "13:00"})
    client.post("/api/availability", json={"kind": "livre", "weekday": 0, "start": "14:00", "end": "18:00"})
    for t in ("Projeto A", "Projeto B"):
        client.post(f"/api/projects/{_confirmed_project(client, sample_pdf, t)}/plans", json={"start_date": START})
    day = client.get("/api/agenda", params={"day": START}).json()  # segunda-feira
    kinds = [i["kind"] for i in day["items"]]
    assert kinds[0] == "aula" and kinds.count("estudo") >= 2
    assert {i["project_title"] for i in day["items"] if i["kind"] == "estudo"} == {"Projeto A", "Projeto B"}
    assert [i["start"] for i in day["items"]] == sorted(i["start"] for i in day["items"])
    assert day["study_minutes"] <= day["daily_limit_minutes"]
    assert day["next_session"] is not None


def test_INT_meu_dia_sem_sessoes_indica_a_proxima(client, sample_pdf):
    client.post("/api/availability", json={"kind": "livre", "weekday": 2, "start": "14:00", "end": "18:00"})
    client.post(
        f"/api/projects/{_confirmed_project(client, sample_pdf, 'Projeto A')}/plans", json={"start_date": START}
    )
    day = client.get("/api/agenda", params={"day": START}).json()  # segunda: só há tempo livre à quarta
    assert [i for i in day["items"] if i["kind"] == "estudo"] == []
    assert day["next_session"]["day"] == "2026-11-04"
