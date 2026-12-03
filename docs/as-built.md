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

| 03-12-2026 | Um plano gerado às 17h agendava sessões às 9h do próprio dia (no passado) | O planeador recebe a hora atual e não agenda antes dela no primeiro dia; a UI não aceita datas de início passadas | `test_US05_nao_agenda_sessoes_no_passado_no_primeiro_dia` |
| 03-12-2026 | Reextrair o enunciado deixava o plano «ativo» com 0 sessões; alterar a revisão ou o horário não avisava que o plano já não correspondia aos dados | Novo estado de plano «desatualizado», marcado por extração, revisão, horário e limite diário; a UI mostra um aviso e o botão «Gerar de novo» | `test_INT_US02_reextrair_marca…`, `test_INT_US03_alterar_a_revisao…`, `test_INT_US04_mudar_o_horario…` |
| 03-12-2026 | Guardar uma tarefa nova sem minutos rebentava a interface (`ValueError: NaN`) | Lógica do editor isolada em `app/ui/task_changes.py` (60 min por omissão; tarefa sem título não é apagada por engano) | `tests/unit/test_ui_task_changes.py` |
| 03-12-2026 | Botões «Remover» não distinguiam sucesso de erro e o erro desaparecia ao recarregar a página | A API cliente devolve `True` nas respostas 204; mensagens passam a sobreviver ao recarregamento | Ensaio manual da UI (T28) |
| 03-12-2026 | O limite diário do horário só era guardado ao gerar o plano | Novo endpoint `PUT /api/availability/daily-limit`; guardado automaticamente ao alterar | `test_INT_US04_limite_diario_fica_guardado_no_perfil` |
| 03-12-2026 | Upload falhado deixava um projeto sem enunciado e sem forma de o completar | O passo 1 permite carregar o PDF para um projeto que ficou sem enunciado | Ensaio manual da UI (T28) |

| 03-12-2026 | Com dois projetos, cada plano ignorava o outro: sessões à mesma hora e dias acima do limite diário (12 sobreposições e 300 min num dia com limite de 180, no cenário de teste) | O planeador recebe as sessões dos outros projetos (`busy`) como tempo ocupado que conta para o limite | `test_US05_respeita_sessoes_ja_marcadas…`, `test_INT_US05_dois_projetos…` |

### Melhorias de usabilidade (03-12-2026)

* Fluxo guiado em 4 passos (Enunciado → Rever → Horário → Plano) com o progresso do projeto na barra lateral
  e um botão «Próximo passo».
* Projeto escolhido uma vez, na barra lateral; página inicial com cartões e botão «Abrir».
* Revisão: estado de cada entregável («falta o prazo», «não tem tarefas», «confirmado»), prazo e peso
  podem ficar vazios em vez de caixas «Tem prazo», «Confirmar os completos» no topo, confirmação antes de
  remover ou reanalisar.
* Horário: vários dias de uma vez, limite diário guardado automaticamente, aviso quando não há tempo livre.
* Plano: avisos quando faltam passos, entregáveis por confirmar e plano desatualizado; não aceita datas
  passadas; colunas legíveis.
* **«📅 O meu dia»:** linha do tempo de cada dia com aulas, indisponibilidades e as sessões de estudo de todos os
  projetos, «agora» e «a seguir», navegação entre dias e resumo de hoje na página inicial
  (`GET /api/agenda?day=`).
* Novo projeto: nome sugerido a partir do ficheiro e criação da UC no mesmo ecrã.
* Arranque com um clique (`iniciar_studypilot.py`) e botão «Deploy» do Streamlit escondido
  (`.streamlit/config.toml`).

## 4. Limitações conhecidas

* **Exatidão do LLM real ainda por medir.** O cliente está implementado e testado com respostas simuladas.
  Falta correr `scripts/evaluate_extraction.py` com `LLM_PROVIDER=openai` e a chave do fornecedor escolhido.
* **Extrator por regras:** precisão 100% e cobertura 83,3% nos 3 enunciados anotados. Falha entregáveis sem
  data escrita ("em data a anunciar") e, em enunciados com tabelas (ex.: Modelo de Entregáveis do Sprint 2),
  produz títulos fracos e pode tomar o fim do sprint por prazo. A revisão (US03) existe para corrigir isso.
* **PDF digitalizados** (sem texto) são rejeitados com mensagem clara; não há OCR.
* **Utilizador único**, sem autenticação.
