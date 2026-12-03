"""Escolha do extrator a partir da configuração (LLM_PROVIDER)."""

from __future__ import annotations

from app.config import Settings
from app.domain.errors import ConflictError
from app.infrastructure.llm.base import LLMClient
from app.infrastructure.llm.openai_compatible import OpenAICompatibleClient
from app.infrastructure.llm.rule_based import RuleBasedExtractor


def build_llm_client(settings: Settings) -> LLMClient:
    if settings.llm_provider == "rules":
        return RuleBasedExtractor()
    if settings.llm_provider in ("openai", "llm"):
        if not settings.llm_api_key:
            raise ConflictError(
                "LLM_PROVIDER=openai mas LLM_API_KEY não está definida no .env. "
                "Defina a chave ou use LLM_PROVIDER=rules."
            )
        return OpenAICompatibleClient(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    raise ConflictError(f"LLM_PROVIDER desconhecido: {settings.llm_provider!r}. Use 'rules' ou 'openai'.")
