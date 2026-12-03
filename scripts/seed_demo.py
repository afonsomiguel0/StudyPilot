"""Carrega dados de demonstração através da API (plano B do Sprint Review).

Uso (com a API a correr):  python scripts/seed_demo.py
Cria uma UC, um projeto, carrega demo/enunciado_demo.pdf (gerado a partir do
.txt), extrai, confirma os entregáveis e regista um horário semelhante ao
wireframe 4 do Sprint 1. No fim gera o plano.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.ui.api_client import ApiClient, ApiError  # noqa: E402
from tests.pdf_factory import make_pdf  # noqa: E402

DEMO_TXT = ROOT / "demo" / "enunciado_demo.txt"
DEMO_PDF = ROOT / "demo" / "enunciado_demo.pdf"

# Horário do wireframe 4: aulas de manhã, tardes livres, noites indisponíveis.
WEEK = [
    *({"kind": "aula", "weekday": d, "start": "09:00", "end": "13:00"} for d in (0, 2, 4)),
    *({"kind": "livre", "weekday": d, "start": "14:00", "end": "18:00"} for d in (0, 2, 4)),
    *({"kind": "indisponivel", "weekday": d, "start": "18:00", "end": "20:00"} for d in (0, 2, 4)),
    *({"kind": "livre", "weekday": d, "start": "09:00", "end": "14:00"} for d in (1, 3)),
    *({"kind": "aula", "weekday": d, "start": "14:00", "end": "18:00"} for d in (1, 3)),
    *({"kind": "livre", "weekday": d, "start": "18:00", "end": "20:00"} for d in (1, 3)),
    {"kind": "livre", "weekday": 5, "start": "10:00", "end": "13:00"},
]


def main() -> None:
    DEMO_PDF.write_bytes(make_pdf(DEMO_TXT.read_text(encoding="utf-8")))
    api = ApiClient(get_settings().api_base_url)
    try:
        api.health()
    except ApiError as exc:
        sys.exit(exc.detail)

    course = api.create_course("Sistemas Distribuídos", "2026/2027")
    project = api.create_project(course["id"], "Trabalho prático de SD")
    document = api.upload(project["id"], DEMO_PDF.name, DEMO_PDF.read_bytes())
    extraction = api.extract(document["id"])
    for deliverable in extraction["deliverables"]:
        api.patch_deliverable(deliverable["id"], confirmed=True)
    for period in WEEK:
        try:
            api.add_availability(**period)
        except ApiError as exc:
            if exc.status != 409:  # períodos já existentes são ignorados
                raise
    plan = api.generate_plan(project["id"], 180, None)
    print(f"Projeto {project['id']} criado com {len(extraction['deliverables'])} entregáveis.")
    print(f"Plano v{plan['version']}: {len(plan['sessions'])} sessões, {plan['total_minutes']} min.")
    for warning in plan["warnings"]:
        print(f"Aviso: {warning}")


if __name__ == "__main__":
    main()
