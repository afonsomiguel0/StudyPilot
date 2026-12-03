"""Clientes de extração: LLM real (compatível com OpenAI) e alternativa por regras."""

from app.infrastructure.llm.base import LLMClient
from app.infrastructure.llm.factory import build_llm_client

__all__ = ["LLMClient", "build_llm_client"]
