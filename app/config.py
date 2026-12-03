"""Configuração da aplicação, lida de variáveis de ambiente (ver .env.example).

Nenhuma chave de API é escrita no código (NF06): o valor vem sempre do ambiente.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("Europe/Lisbon")


def today() -> date:
    """Data de hoje no fuso horário de Portugal (o planeador nunca lê o relógio)."""
    return datetime.now(TIMEZONE).date()


def now_time() -> time:
    """Hora atual em Portugal, usada para não agendar sessões no passado."""
    return datetime.now(TIMEZONE).time().replace(second=0, microsecond=0)


def _load_dotenv(path: Path = Path(".env")) -> None:
    """Carrega um ficheiro .env simples (CHAVE=valor) sem sobrepor o ambiente."""
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    database_url: str
    upload_dir: Path
    max_upload_mb: int
    llm_provider: str
    llm_api_key: str | None
    llm_base_url: str
    llm_model: str
    llm_timeout_seconds: float
    max_document_chars: int
    api_base_url: str

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


def get_settings() -> Settings:
    _load_dotenv()
    api_key = os.getenv("LLM_API_KEY")
    if api_key in (None, "", "replace_me"):
        api_key = None
    return Settings(
        database_url=os.getenv("DATABASE_URL", "sqlite:///studypilot.db"),
        upload_dir=Path(os.getenv("UPLOAD_DIR", "data/uploads")),
        max_upload_mb=int(os.getenv("MAX_UPLOAD_MB", "10")),
        llm_provider=os.getenv("LLM_PROVIDER", "rules").lower(),
        llm_api_key=api_key,
        llm_base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
        llm_timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "60")),
        max_document_chars=int(os.getenv("MAX_DOCUMENT_CHARS", "60000")),
        api_base_url=os.getenv("STUDYPILOT_API_URL", "http://127.0.0.1:8000").rstrip("/"),
    )
