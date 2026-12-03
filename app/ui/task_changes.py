"""Converte as linhas do editor de tarefas em operações para a API (sem Streamlit, testável)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

DEFAULT_MINUTES = 60


def is_blank(value) -> bool:
    """Célula vazia do editor: None, NaN (pandas) ou texto só com espaços."""
    return (
        value is None
        or (isinstance(value, float) and math.isnan(value))
        or (isinstance(value, str) and not value.strip())
    )


@dataclass
class TaskChanges:
    create: list[tuple[str, int]] = field(default_factory=list)
    update: list[tuple[int, str, int]] = field(default_factory=list)
    delete: list[int] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def diff_tasks(original: dict[int, dict], rows: list[dict]) -> TaskChanges:
    """Compara as tarefas guardadas com as linhas editadas.

    * linha nova sem título é ignorada; sem minutos usa 60;
    * linha existente que ficou sem título é um problema (não se apaga por engano);
    * tarefas que desapareceram da tabela são apagadas.
    """
    changes = TaskChanges()
    kept: set[int] = set()
    for row in rows:
        task_id = None if is_blank(row.get("id")) else int(row["id"])
        title = "" if is_blank(row.get("Tarefa")) else " ".join(str(row["Tarefa"]).split())
        minutes = DEFAULT_MINUTES if is_blank(row.get("Minutos")) else int(row["Minutos"])
        if task_id in original:
            kept.add(task_id)
            old = original[task_id]
            if not title:
                changes.problems.append(f"A tarefa «{old['title']}» ficou sem título; escreva um ou apague a linha.")
            elif (title, minutes) != (old["title"], old["estimated_minutes"]):
                changes.update.append((task_id, title, minutes))
        elif title:
            changes.create.append((title, minutes))
    changes.delete = sorted(set(original) - kept)
    return changes
