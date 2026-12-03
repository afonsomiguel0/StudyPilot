# Documentação "as built" — Sprint 2

Os modelos do Sprint 1 eram a versão *as designed*. Este documento regista o que mudou durante a
implementação e porquê. O documento do Sprint 1 **não foi substituído**.

## 1. Modelo de dados

| Entidade | Sprint 1 (as designed) | Implementado (as built) | Razão |
|---|---|---|---|
| Utilizador | id, nome, email, limite diário | Igual; email opcional; **um único utilizador** criado automaticamente | Autenticação fora do âmbito do protótipo; recolha mínima de dados (RGPD) |
| Unidade Curricular | id, nome, ano letivo | Igual (+ `user_id`) | — |
| Projeto | id, título, estado, data | Igual (+ `course_id`); estados `novo → documento_carregado → em_revisao → planeado` | Estados concretizados durante a implementação do percurso |
| Documento | id, nome, estado, importação | + `stored_path`, `page_count`, `text`, `error` | O texto extraído fica guardado para reextrair sem novo upload e para verificar a fundamentação (NF02) |
| Extração | id, JSON original, validação | + `warnings`, `provider`, `course_name`; validação = `valida`/`invalida` | As respostas inválidas também ficam guardadas (auditoria); os avisos alimentam a revisão (US03) |
| Entregável | id, título, prazo, peso, confirmado | + `evidence` (excerto literal), `position` | Rastreabilidade de cada entregável até ao enunciado (NF02) |
| Tarefa | id, título, duração, prioridade, estado | + `position`; `prioridade` guarda o rótulo Alta/Média/Baixa; `estado` existe mas só será editável no Sprint 3 (US07) | A ordem das tarefas passou a ser respeitada pelo planeador (ver §3) |
| Disponibilidade | id, dia/data, início, fim, tipo | "dia/data" dividido em `weekday` (0–6) **ou** `specific_date`; tipo ∈ `aula`, `livre`, `indisponivel` | Distinguir horário semanal de exceções pontuais |
| Plano | id, versão, estado, geração | + `start_date`, `daily_limit_minutes`, `explanations` (JSON), `warnings` (JSON); estado `ativo`/`substituido`; versão única por projeto | A justificação (US06) é guardada com a versão que a gerou; o versionamento prepara o replaneamento (US08) |
| Sessão Planeada | id, data, início, fim, estado | Igual | — |

As cardinalidades do Sprint 1 foram mantidas. A eliminação é em cascata do Projeto até às Sessões
(testado em `tests/integration/test_repository.py`), o que serve de base à US10 (Sprint 3).

## 2. Arquitetura

| Camada | Sprint 1 | As built | Divergência / razão |
|---|---|---|---|
| Frontend | Streamlit | Streamlit (`app/ui`), comunica com a API por HTTP | Nenhuma |
| Backend | Python + FastAPI | FastAPI (`app/api`) + casos de uso (`app/application`) + domínio (`app/domain`) | Camada de domínio explícita para testar as regras sem framework |
| PDF | pypdf | pypdf, com validação de assinatura, tamanho (10 MB), PDF protegido e PDF sem texto | — |
| LLM | API + Pydantic | Cliente compatível com OpenAI (`httpx`) + Pydantic **e** extrator por regras offline | Fornecedor por confirmar; CI sem rede; plano B da demo (ADR-002) |
| Verificação | — | **Novo:** verificador de fundamentação (`grounding.py`) | NF02, arquitetura LLM-Modulo (ADR-003) |
| Planeador | Python determinístico | Igual (`planner.py`), função pura | Regras documentadas no ADR-004 |
| Base de dados | SQLite + Repository | SQLite + SQLAlchemy 2.0 + `Repository` | — |
| Colaboração | GitHub + Projects + Actions | CI passou a instalar `requirements.txt`, a fixar regras do Ruff em `pyproject.toml`, a publicar o relatório JUnit e a correr a avaliação da extração | O Ruff mais recente ativou novas regras por omissão e o CI deixou de ser reprodutível |

## 3. Correções feitas durante o sprint

| Data | Problema encontrado | Correção | Teste de regressão |
|---|---|---|---|
| 03-12-2026 | No ensaio da demonstração, «Rever e submeter» ficava agendada antes de sessões de «Desenvolver» do mesmo entregável | O planeador passou a respeitar a ordem das tarefas dentro de cada entregável | `test_US05_respeita_a_ordem_das_tarefas_do_mesmo_entregavel` |
| 03-12-2026 | Teste de reextração assumia que o novo registo teria um `id` diferente, mas o SQLite reutiliza o `id` apagado | O teste passou a comparar o conteúdo da extração | `test_INT_US02_reextrair_substitui_a_extracao_anterior` |

## 4. Limitações conhecidas

* **Exatidão do LLM real ainda por medir.** O cliente está implementado e testado com respostas simuladas.
  Falta correr `scripts/evaluate_extraction.py` com `LLM_PROVIDER=openai` e a chave do fornecedor escolhido.
* **Extrator por regras:** precisão 100% e cobertura 83,3% nos 3 enunciados anotados. Falha entregáveis sem
  data escrita ("em data a anunciar") e, em enunciados com tabelas (ex.: Modelo de Entregáveis do Sprint 2),
  produz títulos fracos e pode tomar o fim do sprint por prazo. A revisão (US03) existe para corrigir isso.
* **PDF digitalizados** (sem texto) são rejeitados com mensagem clara; não há OCR.
* **Utilizador único**, sem autenticação.
