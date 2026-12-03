"""US01 — Carregar um enunciado em PDF (validação e extração de texto)."""

import io

import pytest
from pypdf import PdfReader, PdfWriter

from app.domain.errors import InvalidInputError
from app.infrastructure.pdf_reader import extract_text, validate_pdf_bytes
from tests.helpers import SAMPLE_TEXT
from tests.pdf_factory import make_blank_pdf, make_pdf

ONE_MB = 1024 * 1024


def test_US01_extrai_texto_de_pdf_valido_com_acentos():
    result = extract_text(make_pdf(SAMPLE_TEXT, pages=2))
    assert result.page_count == 2
    assert "Implementação em SQL" in result.text
    assert "18/12/2026" in result.text


def test_US01_rejeita_ficheiro_sem_extensao_pdf():
    with pytest.raises(InvalidInputError, match=r"extensão \.pdf"):
        validate_pdf_bytes(make_pdf("texto"), "enunciado.docx", ONE_MB)


def test_US01_rejeita_ficheiro_vazio():
    with pytest.raises(InvalidInputError, match="vazio"):
        validate_pdf_bytes(b"", "enunciado.pdf", ONE_MB)


def test_US01_rejeita_ficheiro_que_nao_e_pdf_apesar_da_extensao():
    with pytest.raises(InvalidInputError, match="não é um PDF válido"):
        validate_pdf_bytes(b"PK\x03\x04 isto e um zip", "enunciado.pdf", ONE_MB)


def test_US01_rejeita_ficheiro_acima_do_limite_de_tamanho():
    with pytest.raises(InvalidInputError, match="máximo permitido é 1 MB"):
        validate_pdf_bytes(b"%PDF-" + b"0" * ONE_MB, "enunciado.pdf", ONE_MB)


def test_US01_rejeita_pdf_digitalizado_sem_texto():
    with pytest.raises(InvalidInputError, match="não tem texto extraível"):
        extract_text(make_blank_pdf())


def test_US01_rejeita_pdf_corrompido_com_mensagem_compreensivel():
    with pytest.raises(InvalidInputError, match="corrompido"):
        extract_text(b"%PDF-1.4\n isto nao e um pdf verdadeiro")


def test_US01_rejeita_pdf_protegido_por_palavra_passe():
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(make_pdf(SAMPLE_TEXT))))
    writer.encrypt("segredo")
    buffer = io.BytesIO()
    writer.write(buffer)
    with pytest.raises(InvalidInputError, match="palavra-passe"):
        extract_text(buffer.getvalue())
