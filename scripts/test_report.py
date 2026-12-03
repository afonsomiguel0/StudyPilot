"""Corre os testes e gera docs/registo-testes.md com os resultados REAIS.

Uso:  python scripts/test_report.py

Cada linha do plano de testes (T01…) agrupa um ou mais testes automáticos. O
resultado é "Passou" só se todos os testes do grupo passaram nesta execução.
Os testes manuais (UI, LLM real) são registados à parte, em MANUAL.
"""

from __future__ import annotations

import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports" / "junit.xml"
OUTPUT = ROOT / "docs" / "registo-testes.md"

# (ID, US, tipo, prefixos dos testes, descrição, passos, resultado esperado)
PLAN = [
    (
        "T01",
        "US01",
        "Unitário",
        ["test_US01_extrai_texto"],
        "Extrair o texto de um PDF válido com acentos",
        "Gerar PDF de 2 páginas com o enunciado de BD; chamar `extract_text`",
        "2 páginas; texto contém «Implementação em SQL» e «18/12/2026»",
    ),
    (
        "T02",
        "US01",
        "Unitário",
        [
            "test_US01_rejeita_ficheiro_sem_extensao",
            "test_US01_rejeita_ficheiro_vazio",
            "test_US01_rejeita_ficheiro_que_nao_e_pdf",
            "test_US01_rejeita_ficheiro_acima",
        ],
        "Validar o ficheiro antes de o guardar",
        "Enviar .docx; ficheiro vazio; ZIP com extensão .pdf; ficheiro acima do limite",
        "Erro com mensagem específica em cada caso (extensão, vazio, assinatura %PDF, tamanho máximo)",
    ),
    (
        "T03",
        "US01",
        "Unitário",
        ["test_US01_rejeita_pdf_digitalizado", "test_US01_rejeita_pdf_corrompido", "test_US01_rejeita_pdf_protegido"],
        "Rejeitar PDF ilegíveis com mensagem compreensível (NF01)",
        "PDF sem texto; PDF corrompido; PDF com palavra-passe",
        "Mensagens «não tem texto extraível», «corrompido», «protegido por palavra-passe»",
    ),
    (
        "T04",
        "US01",
        "Integração",
        ["test_INT_US01_"],
        "Carregar o enunciado pela API",
        "POST /api/projects/{id}/documents com .txt, PDF digitalizado, projeto 999 e PDF válido",
        "422 «O ficheiro tem de ter a extensão .pdf.»; 422; 404 «Projeto 999 não existe.»; 201 e ficheiro guardado",
    ),
    (
        "T05",
        "US02",
        "Unitário",
        ["test_US02_esquema_"],
        "Validar a resposta do LLM contra o esquema JSON (NF03)",
        "Validar 1 resposta correta e 6 variantes inválidas",
        "Aceita a correta; rejeita minutos <15 e >1200, peso >100, data não ISO, campo extra e título em falta",
    ),
    (
        "T06",
        "US02",
        "Unitário",
        ["test_US02_reconhece_formatos", "test_US02_ignora_datas", "test_US02_reconhece_percentagens"],
        "Reconhecer datas e pesos escritos em português",
        "04-12-2026, 20/11/2026, 2027-01-10, «8 de janeiro de 2027», «4 dez. 2026», «1 de Março de 2027»; 31-02-2026",
        "Datas corretas; data impossível ignorada; percentagens [15; 12,5; 30]",
    ),
    (
        "T07",
        "US02",
        "Unitário",
        ["test_US02_mantem_prazos", "test_US02_anula_prazo", "test_US02_avisa_quando"],
        "Não inventar prazos nem pesos (NF02)",
        "Extração com prazo 2027-01-15 e peso 20% que não constam do enunciado",
        "Prazo e peso passam a null com 2 avisos; valores presentes no texto mantêm-se sem avisos",
    ),
    (
        "T08",
        "US02",
        "Unitário",
        ["test_US02_cliente_llm_"],
        "Cliente LLM (sem rede, com MockTransport)",
        "Simular respostas 200, 401, 429, 500, tempo esgotado e corpo inesperado",
        "Pedido com json_schema e temperatura 0, chave só no cabeçalho (NF06); erro claro em cada falha",
    ),
    (
        "T09",
        "US02",
        "Integração",
        ["test_INT_US02_resposta_fora_do_esquema", "test_INT_US02_resposta_que_nao_e_json"],
        "Rejeitar resposta inválida do LLM pela API",
        "LLM falso devolve JSON fora do esquema e texto livre",
        "502 «não respeita o esquema»; documento em erro_extracao; extração guardada como inválida",
    ),
    (
        "T10",
        "US02",
        "Integração",
        ["test_INT_US02_prazo_inventado", "test_INT_US02_reextrair"],
        "Fundamentação e reextração pela API",
        "LLM inventa o prazo 2026-11-27; reextrair com resposta diferente",
        "Prazo null com aviso; a nova extração substitui a anterior",
    ),
    (
        "T11",
        "US02",
        "Unitário",
        ["test_US02_extrator_por_regras"],
        "Extrator offline e exatidão face à anotação manual",
        "Correr o extrator por regras nos 3 enunciados anotados (tests/fixtures/enunciados/gold.json)",
        "Precisão 100%, cobertura ≥ 80%, prazo correto 100%",
    ),
    (
        "T12",
        "US03",
        "Unitário",
        ["test_US03_"],
        "Rever, corrigir e confirmar a extração",
        "Editar título/prazo/peso; confirmar sem prazo; sem tarefas; peso 150; duração 10 min; remover última tarefa; "
        "editor de tarefas com linha sem minutos",
        "Alterações guardadas; confirmações inválidas recusadas com mensagem; valores fora do intervalo recusados",
    ),
    (
        "T13",
        "US03",
        "Integração",
        ["test_INT_US03_"],
        "Revisão pela API e plano desatualizado",
        "POST/PATCH/DELETE de tarefas e entregáveis; PATCH com campo desconhecido; alterar uma tarefa depois de "
        "gerar o plano",
        "201/200/204; confirmar sem prazo → 422 «Indique o prazo»; campo desconhecido → 422; plano passa a "
        "«desatualizado» e volta a «ativo» ao gerar de novo",
    ),
    (
        "T14",
        "US04",
        "Unitário",
        ["test_US04_aceita_periodo_valido", "test_US04_rejeita_periodo_invalido"],
        "Validar períodos de disponibilidade",
        "Fim antes do início; duração zero; tipo desconhecido; sem dia; dia e data; dia 7",
        "Erro com mensagem específica em cada caso",
    ),
    (
        "T15",
        "US04",
        "Unitário",
        [
            "test_US04_rejeita_sobreposicao",
            "test_US04_aceita_periodos_encostados",
            "test_US04_aceita_excecao",
            "test_US04_janelas_livres",
        ],
        "Sobreposições e janelas livres (NF05)",
        "Aula seg 9–11 + livre seg 10:30–12; períodos encostados; exceção pontual; "
        "livre 9–20 − aula 11–13 − indisp. 15–16",
        "Sobreposição recusada; encostados e exceção aceites; janelas 9–11, 13–15, 16–20",
    ),
    (
        "T16",
        "US04",
        "Integração",
        ["test_INT_US04_"],
        "Horário e limite diário pela API",
        "Criar, listar e apagar; criar sobreposto; hora de fim antes do início; mudar o horário depois do plano; "
        "guardar limite diário",
        "201/204; 409 «sobrepõe-se»; 422; plano «desatualizado»; limite guardado (422 se < 30)",
    ),
    (
        "T17",
        "US05",
        "Unitário",
        ["test_US05_sessoes_ficam_sempre", "test_US05_sessoes_nunca", "test_US05_respeita_sessoes_ja"],
        "Sessões só em tempo livre e sem sobreposição, também entre projetos (NF05)",
        "5 entregáveis × 200 min com o horário do wireframe 4; sessão de outro projeto marcada das 14 às 16",
        "Todas as sessões dentro de janelas livres e sem sobreposições; nada entre as 14 e as 16 e limite diário "
        "partilhado",
    ),
    (
        "T18",
        "US05",
        "Unitário",
        [
            "test_US05_round_up",
            "test_US05_aplica_margem",
            "test_US05_respeita_o_limite",
            "test_US05_sessoes_tem",
            "test_US05_reparte",
            "test_US05_termina_antes",
            "test_US05_entregavel_sem_prazo",
            "test_US05_rejeita_limite",
        ],
        "Regras do planeador: margem, limite diário, sessões e prazo",
        "Limite 120 min/dia; tarefa de 600 min; tarefa de 120 min; 240 min a 10 dias; prazo a 4 dias; sem prazo",
        "≤120 min/dia; sessões ≤90 min; 150 min (=120×1,25); 4 sessões em 4 dias; "
        "nada no dia do prazo; horizonte 28 dias",
    ),
    (
        "T19",
        "US05",
        "Unitário",
        ["test_US05_agenda_primeiro", "test_US05_respeita_a_ordem"],
        "Ordem do plano: prioridade e ordem das tarefas",
        "Entregável urgente (20%, 3 dias) vs. pesado e tardio (50%, 20 dias); Analisar → Desenvolver → Rever",
        "O urgente é agendado primeiro; tarefas do mesmo entregável pela ordem do enunciado",
    ),
    (
        "T20",
        "US05",
        "Unitário",
        ["test_US05_plano_e_deterministico", "test_US05_plano_nao_depende"],
        "Determinismo do plano (NF04)",
        "Gerar duas vezes com os mesmos dados; gerar com os dados baralhados",
        "Planos idênticos",
    ),
    (
        "T21",
        "US05",
        "Unitário",
        ["test_US05_avisa_quando", "test_US05_nao_agenda", "test_US05_sem_not_before"],
        "Capacidade insuficiente, prazo passado e horas já passadas",
        "Tarefa de 900 min com 2 dias até ao prazo; prazo ontem; plano gerado hoje às 16:50",
        "Minutos em falta reportados com aviso; tarefa com prazo passado não agendada; nenhuma sessão antes das "
        "17:00 do próprio dia",
    ),
    (
        "T22",
        "US05",
        "Integração",
        ["test_INT_US05_"],
        "Gerar o plano pela API",
        "Gerar sem confirmações; sem período livre; limite 5 min; gerar 2 vezes; limite 60 min",
        "409; 409; 422; versões 1 e 2 (v1 substituída, sessões iguais); ≤60 min por dia",
    ),
    (
        "T23",
        "US06",
        "Unitário",
        ["test_US06_"],
        "Justificação das prioridades",
        "Tarefa com peso 30% e prazo a 7 dias; 3 entregáveis; peso em falta; empate",
        "Urgência 0,125 e pontuação 0,0375 no texto; rótulos Alta/Média/Baixa; peso neutro 50% assinalado",
    ),
    (
        "T24",
        "US06",
        "Integração",
        ["test_INT_US06_"],
        "Prioridade visível no plano e nas tarefas",
        "Gerar o plano do enunciado de BD",
        "1.º lugar = entregável com prazo mais próximo, rótulo Alta; todas as tarefas com prioridade",
    ),
    (
        "T25",
        "US01–US06",
        "Integração",
        ["test_INT_percurso_completo"],
        "Percurso principal de ponta a ponta",
        "PDF → extração (LLM falso e extrator por regras) → revisão → horário → plano → justificação",
        "3 entregáveis; plano v1 só em janelas livres; 5 justificações; projeto «planeado»",
    ),
    (
        "T26",
        "Modelo de dados",
        "Integração",
        ["test_INT_repositorio_"],
        "Cardinalidades, cascata e versões",
        "Apagar um projeto com documento, extração, entregável e tarefa; criar planos em 2 projetos",
        "Tudo apagado em cascata; versões numeradas por projeto",
    ),
]

PLAN.append(
    (
        "T30",
        "NF06",
        "Unitário",
        ["test_NF06_"],
        "Sem chaves de API nem segredos no repositório",
        "Verificar o .gitignore e o .env.example; procurar padrões de chaves (sk-…, ghp_…, api_key=…) em todos os "
        "ficheiros de texto do repositório",
        ".env ignorado; .env.example só com replace_me; nenhum segredo encontrado",
    )
)

PLAN.append(
    (
        "T31",
        "US05 · O meu dia",
        "Integração",
        ["test_INT_meu_dia_"],
        "Vista «O meu dia»: aulas e sessões de todos os projetos",
        "Aula seg 9–13, livre 14–18, dois projetos planeados; pedir GET /api/agenda para segunda e para um dia "
        "sem sessões",
        "Aula primeiro, sessões dos dois projetos por ordem de hora, estudo ≤ limite; num dia sem sessões indica "
        "a próxima",
    )
)

# Rastreabilidade dos requisitos não funcionais do Sprint 1 → testes que os verificam.
NF_TRACE = [
    (
        "NF01",
        "Indicar progresso e concluir com resultado ou erro compreensível",
        [
            "test_US01_rejeita",
            "test_INT_US01_",
            "test_US02_cliente_llm_converte",
            "test_US02_cliente_llm_trata",
            "test_INT_US02_resposta",
            "test_INT_US04_sobreposicao",
            "test_INT_US05_sem_",
        ],
        "T02–T04, T08, T09, T16, T22 (mensagens) + T28 (indicador de progresso na UI)",
    ),
    (
        "NF02",
        "Não inventar datas, pesos ou entregáveis ausentes",
        [
            "test_US02_mantem_prazos",
            "test_US02_anula_prazo",
            "test_US02_avisa_quando",
            "test_INT_US02_prazo_inventado",
            "test_US03_nao_confirma_entregavel_sem_prazo",
        ],
        "T07, T10, T12",
    ),
    (
        "NF03",
        "Validar a resposta do LLM contra um esquema JSON",
        ["test_US02_esquema_", "test_INT_US02_resposta_fora", "test_INT_US02_resposta_que_nao"],
        "T05, T09",
    ),
    (
        "NF04",
        "Produzir o mesmo plano com os mesmos dados e regras",
        ["test_US05_plano_e_deterministico", "test_US05_plano_nao_depende", "test_INT_US05_novo_plano"],
        "T20, T22",
    ),
    (
        "NF05",
        "Impedir sobreposições com aulas e indisponibilidades",
        [
            "test_US04_rejeita_sobreposicao",
            "test_US04_janelas",
            "test_US05_sessoes_ficam",
            "test_US05_sessoes_nunca",
            "test_INT_percurso_completo_pdf",
            "test_US05_respeita_sessoes_ja",
            "test_INT_US05_dois_projetos",
        ],
        "T15, T17, T22, T25",
    ),
    (
        "NF06",
        "Não guardar chaves de API ou segredos no repositório",
        ["test_NF06_", "test_US02_cliente_llm_envia"],
        "T30, T08",
    ),
    (
        "NF07",
        "Permitir eliminar os dados associados ao projeto",
        ["test_INT_repositorio_elimina"],
        "T26 (cascata pronta); funcionalidade US10 no Sprint 3",
    ),
    ("NF08", "Funcionar num navegador atual em computador", [], "T28 (manual, Chrome)"),
]

MANUAL = [
    (
        "T27",
        "Qualidade",
        "Estático",
        "Ruff (lint + formatação)",
        "`ruff check .` e `ruff format --check .`",
        "0 erros",
        "Passou",
    ),
    (
        "T28",
        "US01–US06",
        "Manual (UI)",
        "Percurso completo na interface Streamlit (Chrome)",
        "Início → Novo projeto (upload) → Revisão (confirmar) → Horário → Plano → «Porquê esta ordem?»",
        "Fluxo completo sem erros; plano coerente",
        "Falhou na 1.ª execução (03-12): «Rever e submeter» ficou antes de «Desenvolver». Corrigido; passou na 2.ª "
        "execução (ver T19)",
    ),
    (
        "T29",
        "US02",
        "Manual",
        "Extração com LLM real e medição da exatidão",
        "`LLM_PROVIDER=openai python scripts/evaluate_extraction.py` com a chave do fornecedor",
        "Precisão e cobertura ≥ linha de base do extrator por regras",
        "Não executado: fornecedor e chave por confirmar. Reprogramado para o início do Sprint 3",
    ),
]


def run_pytest() -> int:
    REPORT.parent.mkdir(exist_ok=True)
    return subprocess.call([sys.executable, "-m", "pytest", "-q", f"--junitxml={REPORT}"], cwd=ROOT)


def collect() -> dict[str, bool]:
    results: dict[str, bool] = {}
    for case in ET.parse(REPORT).getroot().iter("testcase"):
        name = case.get("name", "")
        failed = any(child.tag in ("failure", "error") for child in case)
        skipped = any(child.tag == "skipped" for child in case)
        results[name] = not failed and not skipped
    return results


def main() -> None:
    exit_code = run_pytest()
    results = collect()
    now = datetime.now(ZoneInfo("Europe/Lisbon")).strftime("%d-%m-%Y %H:%M")
    passed = sum(results.values())
    lines = [
        "# Plano e registo de testes funcionais — Sprint 2",
        "",
        f"Gerado por `python scripts/test_report.py` em **{now}** (resultados reais desta execução).",
        f"Testes automáticos: **{passed} de {len(results)} passaram**. Relatório JUnit: `reports/junit.xml`.",
        "",
        "| ID | US | Tipo | Descrição | Passos | Resultado esperado | Resultado obtido | N.º testes |",
        "|---|---|---|---|---|---|---|---|",
    ]
    unassigned = set(results)
    rows = []
    for tid, us, kind, prefixes, desc, steps, expected in PLAN:
        group = [n for n in results if any(n.startswith(p) for p in prefixes)]
        unassigned -= set(group)
        if not group:
            status = "Não executado"
        elif all(results[n] for n in group):
            status = "Passou"
        else:
            status = f"Falhou ({sum(not results[n] for n in group)} de {len(group)})"
        rows.append((tid, f"| {tid} | {us} | {kind} | {desc} | {steps} | {expected} | {status} | {len(group)} |"))
    for tid, us, kind, desc, steps, expected, status in MANUAL:
        rows.append((tid, f"| {tid} | {us} | {kind} | {desc} | {steps} | {expected} | {status} | — |"))
    lines += [line for _, line in sorted(rows)]
    lines += [
        "",
        "## Rastreabilidade dos requisitos não funcionais",
        "",
        "| Requisito | Descrição (Sprint 1) | Testes do plano | Testes automáticos | Resultado |",
        "|---|---|---|---|---|",
    ]
    for nf, desc, prefixes, plan_ids in NF_TRACE:
        group = [n for n in results if any(n.startswith(p) for p in prefixes)]
        if not group:
            status = "Verificação manual"
        elif all(results[n] for n in group):
            status = f"Passou ({len(group)}/{len(group)})"
        else:
            status = f"Falhou ({sum(not results[n] for n in group)} de {len(group)})"
        lines.append(f"| {nf} | {desc} | {plan_ids} | {len(group)} | {status} |")
    if unassigned:
        lines += ["", "Testes sem grupo no plano: " + ", ".join(sorted(unassigned))]
    lines += ["", "## Lista completa dos testes automáticos", "", "| Teste | Resultado |", "|---|---|"]
    lines += [f"| `{n}` | {'Passou' if ok else 'Falhou'} |" for n, ok in sorted(results.items())]
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{passed}/{len(results)} testes passaram. Registo escrito em {OUTPUT.relative_to(ROOT)}.")
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
