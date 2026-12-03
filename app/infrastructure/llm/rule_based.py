"""Extrator por regras, sem LLM (modo offline e plano B da demonstração).

Serve três propósitos:
* permite correr e demonstrar o StudyPilot sem chave de API;
* é a linha de base contra a qual se compara a exatidão do LLM
  (scripts/evaluate_extraction.py);
* é determinístico, o que facilita os testes de integração.

É deliberadamente simples: procura linhas com datas e percentagens. O resultado
passa sempre pela revisão do estudante (US03).
"""

from __future__ import annotations

import json
import re

from app.domain.grounding import _PERCENT, _normalize, find_dates, find_percentages

KEYWORDS = (
    "entrega",
    "prazo",
    "data limite",
    "entregavel",
    "submiss",
    "apresenta",
    "teste",
    "exame",
    "relatorio",
    "artigo",
    "frequencia",
    "projeto",
    "trabalho",
    "demonstra",
    "poster",
    "review",
)
_DATE_TOKEN = re.compile(
    r"\b\d{1,2}[-/.]\d{1,2}[-/.]\d{4}\b|\b\d{4}-\d{2}-\d{2}\b"
    r"|\b\d{1,2}(?:\s+de)?\s+[A-Za-zçÇ]{3,9}\.?(?:\s+de)?\s+\d{4}\b"
)


def _clean_title(line: str) -> str:
    text = _DATE_TOKEN.sub(" ", line)
    text = _PERCENT.sub(" ", text)
    text = re.sub(r"(?i)\b(data limite|prazo|ponderação|peso|até)\b[:\s]*", " ", text)
    text = re.sub(r"[\s·|:;,\-–—]+", " ", text).strip(" .:-")
    return text[:120].strip()


class RuleBasedExtractor:
    name = "regras"

    def extract(self, document_text: str) -> str:
        lines = [" ".join(line.split()) for line in document_text.splitlines()]
        lines = [line for line in lines if line]
        candidates: list[tuple[int, str]] = []
        for index, line in enumerate(lines):
            if find_dates(line):
                candidates.append((index, line))

        with_keyword = [c for c in candidates if any(k in _normalize(c[1]) for k in KEYWORDS)]
        if with_keyword:
            candidates = with_keyword

        deliverables = []
        seen_dates = set()
        for index, line in candidates:
            deadline = find_dates(line)[-1]
            if deadline in seen_dates:
                continue
            seen_dates.add(deadline)

            title = _clean_title(line)
            starts_generic = _normalize(line).startswith(("data limite", "prazo", "data de entrega", "ate "))
            if (starts_generic or len(title) < 6) and index > 0:
                title = _clean_title(lines[index - 1]) or title
            if len(title) < 3:
                title = f"Entregável {len(deliverables) + 1}"

            weight = None
            for neighbour in lines[index : index + 3]:
                percents = find_percentages(neighbour)
                if percents:
                    weight = percents[0]
                    break

            develop_minutes = 240 if weight is None else int(min(1200, max(120, round(weight * 12 / 15) * 15)))
            deliverables.append(
                {
                    "title": title,
                    "deadline": deadline.isoformat(),
                    "weight_percent": weight,
                    "evidence": line[:500],
                    "tasks": [
                        {"title": "Analisar o enunciado e planear o trabalho", "estimated_minutes": 60},
                        {"title": f"Desenvolver: {title}"[:200], "estimated_minutes": develop_minutes},
                        {"title": f"Rever e submeter: {title}"[:200], "estimated_minutes": 60},
                    ],
                }
            )
        return json.dumps({"course_name": None, "deliverables": deliverables[:30]}, ensure_ascii=False)
