"""Cliente para APIs compatíveis com o formato OpenAI Chat Completions.

O fornecedor ficou por confirmar no Sprint 1 (obstáculo da Daily Scrum de
05-11-2026). Este formato é suportado pela OpenAI e por vários outros
fornecedores e servidores locais, bastando alterar LLM_BASE_URL e LLM_MODEL no
.env, sem tocar no código.
"""

from __future__ import annotations

import httpx

from app.domain.errors import ExternalServiceError
from app.domain.extraction_schema import extraction_json_schema
from app.infrastructure.llm.prompt import SYSTEM_PROMPT, build_user_prompt


class OpenAICompatibleClient:
    name = "llm"

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: float = 60,
        transport: httpx.BaseTransport | None = None,
    ):
        self._api_key = api_key
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._model = model
        self._timeout = timeout_seconds
        self._transport = transport
        self.name = f"llm:{model}"

    def build_payload(self, document_text: str) -> dict:
        return {
            "model": self._model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_user_prompt(document_text)},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "studypilot_extraction", "schema": extraction_json_schema()},
            },
        }

    def extract(self, document_text: str) -> str:
        headers = {"Authorization": f"Bearer {self._api_key}"}
        try:
            with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                response = client.post(self._url, json=self.build_payload(document_text), headers=headers)
        except httpx.TimeoutException as exc:
            raise ExternalServiceError(
                "O serviço de IA demorou demasiado a responder. Tente novamente dentro de instantes."
            ) from exc
        except httpx.HTTPError as exc:
            raise ExternalServiceError("Não foi possível contactar o serviço de IA. Verifique a ligação.") from exc

        if response.status_code == 401:
            raise ExternalServiceError("A chave do serviço de IA é inválida. Verifique LLM_API_KEY no ficheiro .env.")
        if response.status_code == 429:
            raise ExternalServiceError("O serviço de IA recusou o pedido por excesso de utilização. Aguarde e repita.")
        if response.status_code >= 400:
            raise ExternalServiceError(f"O serviço de IA devolveu um erro (HTTP {response.status_code}).")

        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ExternalServiceError("O serviço de IA devolveu uma resposta num formato inesperado.") from exc
        if not isinstance(content, str) or not content.strip():
            raise ExternalServiceError("O serviço de IA devolveu uma resposta vazia.")
        return content
