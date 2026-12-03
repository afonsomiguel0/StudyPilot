"""Fixtures partilhadas pelos testes.

Os testes nunca chamam um LLM real: usam FakeLLM (tests/helpers.py), que
devolve um JSON conhecido. Assim são rápidos, gratuitos, determinísticos e
correm no CI sem chaves de API.
"""

from __future__ import annotations

import dataclasses

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.infrastructure.database import build_engine, build_session_factory
from app.infrastructure.repositories import Repository
from tests.helpers import SAMPLE_TEXT, FakeLLM
from tests.pdf_factory import make_pdf


@pytest.fixture
def settings(tmp_path):
    return dataclasses.replace(
        get_settings(),
        database_url="sqlite://",
        upload_dir=tmp_path / "uploads",
        llm_provider="rules",
        llm_api_key=None,
        max_upload_mb=1,
    )


@pytest.fixture
def fake_llm():
    return FakeLLM()


@pytest.fixture
def client(settings, fake_llm):
    from app.api.main import create_app  # importação tardia: só os testes de API precisam dela

    with TestClient(create_app(settings, llm_client=fake_llm)) as test_client:
        yield test_client


@pytest.fixture
def repo():
    session = build_session_factory(build_engine("sqlite://"))()
    yield Repository(session)
    session.close()


@pytest.fixture
def sample_pdf() -> bytes:
    return make_pdf(SAMPLE_TEXT)
