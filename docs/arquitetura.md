# Arquitetura as built — fronteira entre o LLM e o planeamento determinístico

O StudyPilot segue uma arquitetura «LLM-Modulo» (Kambhampati et al., 2024): o LLM **só interpreta** o enunciado
e tudo o que ele devolve passa por verificadores determinísticos antes de chegar ao planeador.

| Zona | Componentes | Garantias |
|---|---|---|
| Não determinística (interpretação) | `LLMClient` → `OpenAICompatibleClient` ou `RuleBasedExtractor` | Nenhuma: o resultado é tratado como **não confiável** |
| Fronteira de verificação | `ExtractionResult` (esquema JSON), `ground_extraction()`, revisão pelo estudante (US03) | NF03: esquema validado · NF02: prazos e pesos têm de existir no texto · só dados confirmados passam |
| Determinística | `PlanningService` → `generate_plan()` (função pura) | NF04: mesmos dados → mesmo plano · NF05: só janelas livres |

O `PlanningService` e o `planner` **não importam nem chamam** o `LLMClient`: a única ligação entre as duas zonas
são os entregáveis guardados na base de dados com `confirmed = true`.

As imagens PNG/SVG de cada diagrama estão em [`docs/diagramas/`](diagramas/) (geradas a partir dos ficheiros `.mmd`).

## 1. Diagrama de sequência — do PDF ao plano

```mermaid
sequenceDiagram
    autonumber
    actor E as Estudante
    participant UI as Interface (Streamlit)
    participant API as API (FastAPI)
    participant ES as ExtractionService
    box MistyRose Zona não determinística (interpretação)
        participant LLM as LLMClient<br/>(LLM real ou regras)
    end
    box Honeydew Zona determinística e verificável
        participant V as Validação<br/>esquema JSON + fundamentação
        participant PS as PlanningService
        participant PL as generate_plan()<br/>planeador puro
    end
    participant DB as SQLite (Repository)

    E->>UI: Carrega o enunciado em PDF (US01)
    UI->>API: POST /api/projects/{id}/documents
    API->>DB: Guarda o PDF e o texto extraído (pypdf)
    UI->>API: POST /api/documents/{id}/extract (US02)
    API->>ES: extract(document_id)
    ES->>LLM: extract(texto do enunciado)
    LLM-->>ES: JSON — não confiável
    ES->>V: ExtractionResult.model_validate_json() (NF03)
    alt JSON fora do esquema
        V-->>ES: ValidationError
        ES->>DB: Extração guardada como «inválida»
        ES-->>API: 502 + mensagem clara (NF01)
    else JSON válido
        V->>V: ground_extraction(): o prazo e o peso existem no texto? (NF02)
        V-->>ES: Resultado + avisos (valores inventados passam a null)
        ES->>DB: Entregáveis com confirmed = false
    end
    E->>UI: Revê, corrige e confirma (US03)
    UI->>API: PATCH /api/deliverables/{id} {confirmed: true}
    E->>UI: Gera o plano (US05)
    UI->>API: POST /api/projects/{id}/plans
    API->>PS: generate(projeto, limite diário)
    PS->>DB: Lê só entregáveis confirmados + horário (US04)
    PS->>PL: generate_plan(tarefas, períodos, data, config)
    Note over PS,PL: Sem LLM, sem aleatoriedade, sem ler o relógio:<br/>mesmos dados → mesmo plano (NF04) · só janelas livres (NF05)
    PL-->>PS: Sessões + justificação de cada prioridade (US06)
    PS->>DB: Plano versão N (a anterior fica «substituída»)
    API-->>UI: Plano + «Porquê esta ordem?»
```

## 2. Diagrama de classes — as três zonas

```mermaid
classDiagram
    direction LR
    namespace Interpretacao_LLM_nao_deterministica {
        class LLMClient {
            <<interface>>
            +name: str
            +extract(texto) str
        }
        class OpenAICompatibleClient {
            -api_key
            -model
            +build_payload(texto) dict
            +extract(texto) str
        }
        class RuleBasedExtractor {
            +extract(texto) str
        }
    }
    namespace Fronteira_de_verificacao {
        class ExtractionResult {
            <<esquema JSON · NF03>>
            +course_name: str?
            +deliverables: list
        }
        class ExtractedDeliverable {
            +title: str
            +deadline: date?
            +weight_percent: float?
            +evidence: str?
        }
        class ExtractedTask {
            +title: str
            +estimated_minutes: 15..1200
        }
        class grounding {
            <<módulo · NF02>>
            +ground_extraction(resultado, texto) GroundingReport
        }
    }
    namespace Planeamento_deterministico {
        class planner {
            <<módulo · função pura · NF04>>
            +generate_plan(tarefas, periodos, inicio, config) PlanResult
        }
        class PlanTask {
            +deadline: date?
            +weight_percent: float?
            +estimated_minutes: int
            +position: int
        }
        class Period {
            <<US04 · NF05>>
            +kind: aula|livre|indisponivel
            +weekday | specific_date
        }
        class PlannerConfig {
            +daily_limit_minutes = 180
            +buffer_factor = 1.25
            +max_session_minutes = 90
        }
        class PlanResult {
            +sessions: list
            +explanations: list
            +warnings: list
        }
        class TaskExplanation {
            <<US06>>
            +score = peso × urgência
            +priority_label
            +text
        }
    }
    namespace Aplicacao {
        class ExtractionService
        class ReviewService
        class PlanningService
    }
    LLMClient <|.. OpenAICompatibleClient
    LLMClient <|.. RuleBasedExtractor
    ExtractionService --> LLMClient : pede JSON
    ExtractionService --> ExtractionResult : valida
    ExtractionService --> grounding : verifica
    ExtractionResult *-- ExtractedDeliverable
    ExtractedDeliverable *-- ExtractedTask
    ReviewService ..> ExtractedDeliverable : estudante confirma
    PlanningService --> planner : só dados confirmados
    planner ..> PlanTask
    planner ..> Period
    planner ..> PlannerConfig
    planner --> PlanResult
    PlanResult *-- TaskExplanation
```

## 3. Modelo de dados as built

Os atributos marcados «novo» foram acrescentados durante a implementação (ver [`as-built.md`](as-built.md)).

```mermaid
erDiagram
    direction LR
    UTILIZADOR ||--o{ UNIDADE_CURRICULAR : tem
    UTILIZADOR ||--o{ DISPONIBILIDADE : regista
    UNIDADE_CURRICULAR ||--o{ PROJETO : tem
    PROJETO ||--o{ DOCUMENTO : tem
    PROJETO ||--o{ PLANO : tem
    DOCUMENTO ||--o| EXTRACAO : gera
    EXTRACAO ||--o{ ENTREGAVEL : identifica
    ENTREGAVEL ||--o{ TAREFA : decompoe
    PLANO ||--o{ SESSAO_PLANEADA : agenda
    TAREFA ||--o{ SESSAO_PLANEADA : "é agendada em"

    UTILIZADOR { int id string nome string email "opcional" int limite_diario }
    UNIDADE_CURRICULAR { int id string nome string ano_letivo }
    PROJETO { int id string titulo string estado datetime criado_em }
    DOCUMENTO { int id string nome string estado int paginas text texto "novo" }
    EXTRACAO { int id text json_original string validacao json avisos "novo" string extrator "novo" }
    ENTREGAVEL { int id string titulo date prazo float peso bool confirmado text evidencia "novo" }
    TAREFA { int id string titulo int duracao string prioridade string estado int posicao "novo" }
    DISPONIBILIDADE { int id int dia_semana "ou" date data time inicio time fim string tipo }
    PLANO { int id int versao string estado date inicio "novo" json justificacao "novo" }
    SESSAO_PLANEADA { int id date data time inicio time fim string estado }
```
