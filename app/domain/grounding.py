"""Verificação de fundamentação da extração (NF02: não inventar datas, pesos ou
entregáveis ausentes).

O LLM pode "alucinar" valores plausíveis. Por isso, cada prazo e cada peso
devolvidos são procurados no texto original do enunciado; o que não for
encontrado é anulado e assinalado como aviso para o estudante rever (US03).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

from app.domain.extraction_schema import ExtractionResult

MONTHS_PT = {
    "janeiro": 1,
    "jan": 1,
    "fevereiro": 2,
    "fev": 2,
    "marco": 3,
    "mar": 3,
    "abril": 4,
    "abr": 4,
    "maio": 5,
    "mai": 5,
    "junho": 6,
    "jun": 6,
    "julho": 7,
    "jul": 7,
    "agosto": 8,
    "ago": 8,
    "setembro": 9,
    "set": 9,
    "outubro": 10,
    "out": 10,
    "novembro": 11,
    "nov": 11,
    "dezembro": 12,
    "dez": 12,
}

_NUMERIC_DMY = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b")
_NUMERIC_YMD = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_TEXTUAL = re.compile(
    r"\b(\d{1,2})(?:\s+de)?\s+([a-z]{3,9})\.?(?:\s+de)?\s+(\d{4})\b",
)
_PERCENT = re.compile(r"(\d{1,3}(?:[.,]\d{1,2})?)\s?%")


def _normalize(text: str) -> str:
    """Minúsculas e sem acentos, para comparar 'Março' com 'marco'."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def find_dates(text: str) -> list[date]:
    """Devolve as datas presentes no texto, pela ordem em que aparecem (sem repetidos).

    Formatos suportados: 04-12-2026, 04/12/2026, 04.12.2026, 2026-12-04,
    "4 de dezembro de 2026" e "4 dez. 2026".
    """
    normalized = _normalize(text)
    found: list[tuple[int, date]] = []
    for match in _NUMERIC_DMY.finditer(normalized):
        parsed = _safe_date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
        if parsed:
            found.append((match.start(), parsed))
    for match in _NUMERIC_YMD.finditer(normalized):
        parsed = _safe_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        if parsed:
            found.append((match.start(), parsed))
    for match in _TEXTUAL.finditer(normalized):
        month = MONTHS_PT.get(match.group(2))
        if month:
            parsed = _safe_date(int(match.group(3)), month, int(match.group(1)))
            if parsed:
                found.append((match.start(), parsed))
    ordered: list[date] = []
    for _, value in sorted(found, key=lambda item: item[0]):
        if value not in ordered:
            ordered.append(value)
    return ordered


def find_percentages(text: str) -> list[float]:
    """Devolve os valores percentuais (0–100) presentes no texto, sem repetidos."""
    values: list[float] = []
    for match in _PERCENT.finditer(text):
        value = float(match.group(1).replace(",", "."))
        if 0 <= value <= 100 and value not in values:
            values.append(value)
    return values


@dataclass
class GroundingReport:
    result: ExtractionResult
    warnings: list[str] = field(default_factory=list)


def ground_extraction(result: ExtractionResult, source_text: str) -> GroundingReport:
    """Anula prazos e pesos que não constam do texto e devolve os avisos.

    Entregáveis sem prazo nem peso nem evidência encontrada no texto também são
    assinalados, para que o estudante decida se os mantém.
    """
    dates_in_text = set(find_dates(source_text))
    percents_in_text = find_percentages(source_text)
    normalized_text = _normalize(" ".join(source_text.split()))
    warnings: list[str] = []
    grounded = result.model_copy(deep=True)

    for deliverable in grounded.deliverables:
        label = f"«{deliverable.title}»"
        if deliverable.deadline is not None and deliverable.deadline not in dates_in_text:
            warnings.append(
                f"{label}: o prazo {deliverable.deadline.isoformat()} não aparece no enunciado "
                "e foi removido. Confirme-o manualmente."
            )
            deliverable.deadline = None
        if deliverable.weight_percent is not None and not any(
            abs(deliverable.weight_percent - value) < 0.01 for value in percents_in_text
        ):
            warnings.append(
                f"{label}: o peso {deliverable.weight_percent:g}% não aparece no enunciado "
                "e foi removido. Confirme-o manualmente."
            )
            deliverable.weight_percent = None
        if deliverable.evidence:
            evidence = _normalize(" ".join(deliverable.evidence.split()))
            if evidence not in normalized_text:
                warnings.append(f"{label}: o excerto de evidência não foi encontrado literalmente no enunciado.")
        if deliverable.deadline is None:
            warnings.append(f"{label}: sem prazo identificado. Indique a data limite antes de confirmar.")
        if deliverable.weight_percent is None:
            warnings.append(f"{label}: sem peso identificado na nota final.")
        if not deliverable.tasks:
            warnings.append(f"{label}: sem tarefas propostas. Adicione pelo menos uma tarefa.")

    if not grounded.deliverables:
        warnings.append("Não foram identificados entregáveis no documento.")
    return GroundingReport(result=grounded, warnings=warnings)
