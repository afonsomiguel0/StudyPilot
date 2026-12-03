"""Mede a exatidão da extração face a entregáveis anotados manualmente.

Cumpre o compromisso do artigo do Sprint 0 (secção 7): "medir a exatidão da
extração face a tarefas anotadas manualmente".

Uso:
    python scripts/evaluate_extraction.py                 # extrator definido em LLM_PROVIDER (.env)
    LLM_PROVIDER=rules python scripts/evaluate_extraction.py
    LLM_PROVIDER=openai python scripts/evaluate_extraction.py   # requer LLM_API_KEY

Métricas (por entregável):
* Precisão  = entregáveis extraídos corretos / entregáveis extraídos
* Cobertura = entregáveis anotados encontrados / entregáveis anotados
* Exatidão do prazo e do peso: entre os pares correspondidos, % com valor igual
  ao anotado (null anotado conta como acerto se a extração também devolver null,
  o que mede o requisito NF02 de não inventar).

A correspondência é feita pelo prazo quando ele existe e, caso contrário, por
semelhança do título (palavras em comum).
"""

from __future__ import annotations

import json
import sys
import unicodedata
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.domain.extraction_schema import ExtractionResult  # noqa: E402
from app.domain.grounding import ground_extraction  # noqa: E402
from app.infrastructure.llm import build_llm_client  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "enunciados"


def _words(text: str) -> set[str]:
    norm = unicodedata.normalize("NFKD", text.lower())
    norm = "".join(c for c in norm if not unicodedata.combining(c))
    return {w for w in "".join(c if c.isalnum() else " " for c in norm).split() if len(w) > 3}


def _match(gold: dict, predicted: list[dict], used: set[int]) -> int | None:
    if gold["deadline"]:
        for i, p in enumerate(predicted):
            if i not in used and p["deadline"] == gold["deadline"]:
                return i
    best, best_overlap = None, 0
    for i, p in enumerate(predicted):
        overlap = len(_words(gold["title"]) & _words(p["title"]))
        if i not in used and overlap > best_overlap:
            best, best_overlap = i, overlap
    return best


def evaluate(client) -> dict:
    gold_all = json.loads((FIXTURES / "gold.json").read_text(encoding="utf-8"))
    totals = {"gold": 0, "predicted": 0, "matched": 0, "deadline_ok": 0, "weight_ok": 0}
    per_file = []
    for filename, gold in gold_all.items():
        if filename.startswith("_"):
            continue
        text = (FIXTURES / filename).read_text(encoding="utf-8")
        result = ground_extraction(ExtractionResult.model_validate_json(client.extract(text)), text).result
        predicted = [
            {
                "title": d.title,
                "deadline": d.deadline.isoformat() if isinstance(d.deadline, date) else None,
                "weight_percent": d.weight_percent,
            }
            for d in result.deliverables
        ]
        used: set[int] = set()
        matched = deadline_ok = weight_ok = 0
        for g in gold:
            index = _match(g, predicted, used)
            if index is None:
                continue
            used.add(index)
            matched += 1
            p = predicted[index]
            deadline_ok += p["deadline"] == g["deadline"]
            weight_ok += (p["weight_percent"] is None and g["weight_percent"] is None) or (
                p["weight_percent"] is not None
                and g["weight_percent"] is not None
                and abs(p["weight_percent"] - g["weight_percent"]) < 0.01
            )
        per_file.append((filename, len(gold), len(predicted), matched))
        totals["gold"] += len(gold)
        totals["predicted"] += len(predicted)
        totals["matched"] += matched
        totals["deadline_ok"] += deadline_ok
        totals["weight_ok"] += weight_ok

    def pct(a: int, b: int) -> float:
        return round(100 * a / b, 1) if b else 0.0

    return {
        "provider": client.name,
        "files": per_file,
        "precision": pct(totals["matched"], totals["predicted"]),
        "recall": pct(totals["matched"], totals["gold"]),
        "deadline_accuracy": pct(totals["deadline_ok"], totals["matched"]),
        "weight_accuracy": pct(totals["weight_ok"], totals["matched"]),
        **totals,
    }


def main() -> None:
    report = evaluate(build_llm_client(get_settings()))
    print(f"Extrator: {report['provider']}")
    print(f"{'Enunciado':<20} {'Anotados':>8} {'Extraídos':>9} {'Corretos':>8}")
    for name, gold, predicted, matched in report["files"]:
        print(f"{name:<20} {gold:>8} {predicted:>9} {matched:>8}")
    print(f"\nPrecisão:  {report['precision']}%   ({report['matched']}/{report['predicted']})")
    print(f"Cobertura: {report['recall']}%   ({report['matched']}/{report['gold']})")
    print(f"Prazo correto (nos correspondidos): {report['deadline_accuracy']}%")
    print(f"Peso correto (nos correspondidos):  {report['weight_accuracy']}%")


if __name__ == "__main__":
    main()
