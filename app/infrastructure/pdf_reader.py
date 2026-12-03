"""Leitura de enunciados em PDF (US01) com pypdf."""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.domain.errors import InvalidInputError

logging.getLogger("pypdf").setLevel(logging.ERROR)

PDF_MAGIC = b"%PDF-"
MIN_TEXT_CHARS = 20


@dataclass(frozen=True)
class PdfText:
    text: str
    page_count: int


def validate_pdf_bytes(data: bytes, filename: str, max_bytes: int) -> None:
    """Valida o ficheiro antes de o guardar. Mensagens pensadas para o estudante (NF01)."""
    if not filename.lower().endswith(".pdf"):
        raise InvalidInputError("O ficheiro tem de ter a extensão .pdf.")
    if not data:
        raise InvalidInputError("O ficheiro está vazio.")
    if len(data) > max_bytes:
        raise InvalidInputError(
            f"O ficheiro tem {len(data) / 1_048_576:.1f} MB; o máximo permitido é {max_bytes // 1_048_576} MB."
        )
    if not data.lstrip()[:5].startswith(PDF_MAGIC):
        raise InvalidInputError("O ficheiro não é um PDF válido (assinatura %PDF em falta).")


def extract_text(data: bytes) -> PdfText:
    """Extrai o texto de todas as páginas.

    Lança InvalidInputError se o PDF estiver protegido, corrompido ou sem texto
    (por exemplo, um enunciado digitalizado como imagem).
    """
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise InvalidInputError("O PDF está protegido por palavra-passe. Remova a proteção e volte a carregar.")
        pages = [page.extract_text() or "" for page in reader.pages]
    except InvalidInputError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError) as exc:
        raise InvalidInputError("Não foi possível ler o PDF: o ficheiro parece estar corrompido.") from exc

    text = "\n\n".join(page.strip() for page in pages).strip()
    if len(text) < MIN_TEXT_CHARS:
        raise InvalidInputError(
            "O PDF não tem texto extraível (provavelmente é um documento digitalizado). "
            "Carregue uma versão com texto selecionável."
        )
    return PdfText(text=text, page_count=len(pages))
