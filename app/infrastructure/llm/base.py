"""Interface comum dos extratores.

Cada cliente recebe o texto do enunciado e devolve uma string JSON. A validação
contra o esquema (NF03) e a verificação de fundamentação (NF02) são feitas na
camada de aplicação, para todos os clientes por igual.
"""

from __future__ import annotations

from typing import Protocol


class LLMClient(Protocol):
    name: str

    def extract(self, document_text: str) -> str:
        """Devolve o JSON (texto) com a extração estruturada do enunciado."""
        ...
