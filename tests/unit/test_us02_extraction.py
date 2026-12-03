"""US02 — Extrair entregáveis, prazos e pesos (NF02 não inventar, NF03 esquema JSON)."""

import json
from datetime import date

import httpx
import pytest
from pydantic import ValidationError

from app.domain.errors import ExternalServiceError
from app.domain.extraction_schema import ExtractionResult
from app.domain.grounding import find_dates, find_percentages, ground_extraction
from app.infrastructure.llm.openai_compatible import OpenAICompatibleClient
from app.infrastructure.llm.rule_based import RuleBasedExtractor
from tests.helpers import FIXTURES, SAMPLE_EXTRACTION, SAMPLE_TEXT


# Esquema (NF03) ------------------------------------------------------------------
def test_US02_esquema_aceita_extracao_valida():
    result = ExtractionResult.model_validate(SAMPLE_EXTRACTION)
    assert len(result.deliverables) == 3
    assert result.deliverables[1].deadline == date(2026, 12, 18)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda d: d["deliverables"][0]["tasks"][0].update(estimated_minutes=5),
        lambda d: d["deliverables"][0]["tasks"][0].update(estimated_minutes=5000),
        lambda d: d["deliverables"][0].update(weight_percent=130),
        lambda d: d["deliverables"][0].update(deadline="20 de novembro"),
        lambda d: d["deliverables"][0].update(campo_inventado="x"),
        lambda d: d["deliverables"][0].pop("title"),
    ],
    ids=[
        "minutos_abaixo_de_15",
        "minutos_acima_de_1200",
        "peso_acima_de_100",
        "data_nao_iso",
        "campo_extra",
        "titulo_em_falta",
    ],
)
def test_US02_esquema_rejeita_resposta_invalida(mutation):
    data = json.loads(json.dumps(SAMPLE_EXTRACTION))
    mutation(data)
    with pytest.raises(ValidationError):
        ExtractionResult.model_validate(data)


# Deteção de datas e pesos no texto ----------------------------------------------------
@pytest.mark.parametrize(
    "text, expected",
    [
        ("entrega a 04-12-2026", date(2026, 12, 4)),
        ("até 20/11/2026", date(2026, 11, 20)),
        ("até 2027-01-10", date(2027, 1, 10)),
        ("em 8 de janeiro de 2027", date(2027, 1, 8)),
        ("Sexta, 4 dez. 2026", date(2026, 12, 4)),
        ("até 1 de Março de 2027", date(2027, 3, 1)),
    ],
)
def test_US02_reconhece_formatos_de_data_portugueses(text, expected):
    assert find_dates(text) == [expected]


def test_US02_ignora_datas_impossiveis():
    assert find_dates("prazo 31-02-2026") == []


def test_US02_reconhece_percentagens():
    assert find_percentages("peso 15% e depois 12,5 % e 30%") == [15.0, 12.5, 30.0]


# Fundamentação (NF02) -----------------------------------------------------------------
def test_US02_mantem_prazos_e_pesos_presentes_no_enunciado():
    result = ExtractionResult.model_validate(SAMPLE_EXTRACTION)
    report = ground_extraction(result, SAMPLE_TEXT)
    assert [d.deadline for d in report.result.deliverables] == [
        date(2026, 11, 20),
        date(2026, 12, 18),
        date(2027, 1, 8),
    ]
    assert [d.weight_percent for d in report.result.deliverables] == [15, 25, 10]
    assert report.warnings == []


def test_US02_anula_prazo_e_peso_inventados_pelo_llm():
    data = json.loads(json.dumps(SAMPLE_EXTRACTION))
    data["deliverables"][2]["deadline"] = "2027-01-15"  # não existe no texto
    data["deliverables"][2]["weight_percent"] = 20  # não existe no texto
    report = ground_extraction(ExtractionResult.model_validate(data), SAMPLE_TEXT)
    oral = report.result.deliverables[2]
    assert oral.deadline is None
    assert oral.weight_percent is None
    assert any("2027-01-15 não aparece" in w for w in report.warnings)
    assert any("20% não aparece" in w for w in report.warnings)


def test_US02_avisa_quando_nao_ha_entregaveis():
    report = ground_extraction(ExtractionResult(deliverables=[]), SAMPLE_TEXT)
    assert report.warnings == ["Não foram identificados entregáveis no documento."]


# Extrator por regras (modo offline / plano B) -----------------------------------------------
def test_US02_extrator_por_regras_encontra_os_tres_entregaveis_de_bd():
    raw = RuleBasedExtractor().extract(SAMPLE_TEXT)
    result = ExtractionResult.model_validate_json(raw)
    assert [(d.deadline, d.weight_percent) for d in result.deliverables] == [
        (date(2026, 11, 20), 15.0),
        (date(2026, 12, 18), 25.0),
        (date(2027, 1, 8), 10.0),
    ]
    assert all(len(d.tasks) == 3 for d in result.deliverables)


def test_US02_extrator_por_regras_usa_linha_anterior_quando_linha_so_tem_a_data():
    text = (FIXTURES / "lp_sprint2.txt").read_text(encoding="utf-8")
    result = ExtractionResult.model_validate_json(RuleBasedExtractor().extract(text))
    assert result.deliverables[0].title.startswith("Entregável (iii) Codificação e testes")
    assert result.deliverables[0].weight_percent == 30


# Cliente LLM compatível com OpenAI (sem rede: MockTransport) -------------------------------------
def _client(handler) -> OpenAICompatibleClient:
    return OpenAICompatibleClient(
        api_key="chave-de-teste",
        base_url="https://llm.exemplo/v1",
        model="modelo-x",
        transport=httpx.MockTransport(handler),
    )


def test_US02_cliente_llm_envia_esquema_json_e_temperatura_zero():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers["authorization"]
        captured["body"] = json.loads(request.content)
        content = json.dumps(SAMPLE_EXTRACTION)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    raw = _client(handler).extract("texto do enunciado")
    assert json.loads(raw) == SAMPLE_EXTRACTION
    assert captured["url"] == "https://llm.exemplo/v1/chat/completions"
    assert captured["auth"] == "Bearer chave-de-teste"
    body = captured["body"]
    assert body["temperature"] == 0
    assert body["response_format"]["type"] == "json_schema"
    assert "deliverables" in body["response_format"]["json_schema"]["schema"]["properties"]
    assert "texto do enunciado" in body["messages"][1]["content"]
    assert "chave-de-teste" not in json.dumps(body)  # NF06: a chave só vai no cabeçalho


@pytest.mark.parametrize(
    "status, message",
    [(401, "chave do serviço de IA é inválida"), (429, "excesso de utilização"), (500, "HTTP 500")],
)
def test_US02_cliente_llm_converte_erros_http_em_mensagens_claras(status, message):
    client = _client(lambda request: httpx.Response(status, json={"error": "x"}))
    with pytest.raises(ExternalServiceError, match=message):
        client.extract("texto")


def test_US02_cliente_llm_trata_tempo_esgotado():
    def handler(request):
        raise httpx.ReadTimeout("lento", request=request)

    with pytest.raises(ExternalServiceError, match="demorou demasiado"):
        _client(handler).extract("texto")


def test_US02_cliente_llm_trata_resposta_com_formato_inesperado():
    client = _client(lambda request: httpx.Response(200, json={"resultado": "sem choices"}))
    with pytest.raises(ExternalServiceError, match="formato inesperado"):
        client.extract("texto")


# Avaliação contra anotações manuais (Sprint 0, secção 7) ---------------------------------------------
def test_US02_extrator_por_regras_atinge_linha_de_base_nas_anotacoes_manuais():
    from scripts.evaluate_extraction import evaluate

    report = evaluate(RuleBasedExtractor())
    assert report["precision"] == 100.0
    assert report["recall"] >= 80.0
    assert report["deadline_accuracy"] == 100.0
