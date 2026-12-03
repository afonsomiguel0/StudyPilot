# StudyPilot

[![CI](https://github.com/afonsomiguel0/StudyPilot/actions/workflows/ci.yml/badge.svg)](https://github.com/afonsomiguel0/StudyPilot/actions/workflows/ci.yml)

Agente que transforma os **enunciados em PDF** das unidades curriculares num **plano semanal de estudo**
realista, explicado e ajustado ao horário do estudante.

> Laboratório de Programação [22356] · ISLA Gaia · 2026/2027
> Equipa: Afonso Constâncio, Pedro Ferreira, Vasco Silva

O LLM **interpreta** o enunciado e um algoritmo **determinístico** decide o plano (ADR-001). Entre os dois,
o estudante revê e confirma tudo o que foi extraído: nada entra no plano sem confirmação.

```
PDF ──► pypdf ──► extrator (LLM ou regras) ──► validação JSON + verificação de fundamentação
                                                         │
                         revisão pelo estudante ◄────────┘
                                   │
         horário ──► planeador determinístico ──► plano semanal + justificação
```

## Estado — Sprint 2 (codificação e testes)

| US | Descrição | Estado |
|----|-----------|--------|
| US01 | Carregar enunciado em PDF | ✅ Concluída |
| US02 | Extrair entregáveis, prazos e pesos | ✅ Concluída |
| US03 | Rever e corrigir a extração | ✅ Concluída |
| US04 | Registar aulas e disponibilidade | ✅ Concluída |
| US05 | Gerar plano semanal | ✅ Concluída |
| US06 | Justificação das prioridades | ✅ Concluída |
| US07–US10 | Progresso, replaneamento, exportação .ics, eliminação de dados | Sprint 3 (planeado desde o Sprint 1) |

Testes: **116 testes automáticos** (unitários + integração), todos a passar, com rastreabilidade para cada
User Story e cada requisito não funcional — ver [`docs/registo-testes.md`](docs/registo-testes.md).
A arquitetura e a fronteira entre o LLM e o planeador estão em [`docs/arquitetura.md`](docs/arquitetura.md)
(diagramas de sequência, de classes e modelo de dados).

## Requisitos

* Python **3.11** ou superior
* Navegador atual (NF08)
* Opcional: chave de uma API de LLM compatível com o formato OpenAI. **Sem chave, o StudyPilot funciona com o
  extrator por regras** (`LLM_PROVIDER=rules`).

## Instalação

```bash
git clone https://github.com/afonsomiguel0/StudyPilot.git
cd StudyPilot
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```

Para usar um LLM real, edite o `.env`:

```dotenv
LLM_PROVIDER=openai
LLM_API_KEY=a-sua-chave
LLM_BASE_URL=https://api.openai.com/v1   # ou outro fornecedor compatível
LLM_MODEL=gpt-4o-mini
```

O `.env` está no `.gitignore`: **nunca** faça commit de chaves (NF06).

## Execução

**Forma mais rápida (Windows, macOS ou Linux):** abrir `iniciar_studypilot.py` no VS Code e carregar no botão
▶ *Run Python File* (ou `python iniciar_studypilot.py`). O script cria o `.venv`, instala as dependências, cria o
`.env`, arranca a API e a interface, carrega os dados de demonstração se a base de dados estiver vazia e abre o
browser em `http://localhost:8501`.

**Manualmente:** são dois processos, cada um no seu terminal (com o ambiente virtual ativo):

```bash
# 1) API (FastAPI) — documentação interativa em http://127.0.0.1:8000/docs
uvicorn app.api.main:app --reload

# 2) Interface (Streamlit) — abre em http://localhost:8501
streamlit run app/ui/streamlit_app.py
```

### Dados de demonstração (plano B do Sprint Review)

Com a API a correr:

```bash
python scripts/seed_demo.py
```

Cria a UC «Sistemas Distribuídos», carrega `demo/enunciado_demo.txt` (convertido em PDF), confirma os
entregáveis, regista um horário igual ao wireframe 4 do Sprint 1 e gera o plano.

## Testes

```bash
pytest                                   # 116 testes, ~2 s, sem rede nem chaves
pytest -v tests/unit/test_us05_planner.py
ruff check . && ruff format --check .    # qualidade de código (igual ao CI)
python scripts/evaluate_extraction.py    # exatidão da extração vs. anotações manuais
```

Os nomes dos testes começam pela User Story que verificam (`test_US05_…`, `test_INT_US03_…`), para
rastreabilidade imediata entre US e teste. O CI (GitHub Actions) corre o Ruff, os testes e a avaliação da
extração em cada push.

## Estrutura do projeto

As pastas seguem as camadas da arquitetura definida no Sprint 1:

```
app/
├── ui/                     Interface Streamlit (apresenta dados e captura ações; sem lógica de negócio)
│   ├── streamlit_app.py    Páginas: Início, Novo projeto, Revisão, Horário, Plano
│   └── api_client.py       Cliente HTTP da API
├── api/                    FastAPI: endpoints, validação de pedidos, conversão de erros em HTTP
│   ├── main.py
│   └── schemas.py
├── application/            Casos de uso, um serviço por User Story
│   └── services.py
├── domain/                 Regras do produto, sem dependências de frameworks (testáveis isoladamente)
│   ├── planner.py          Planeador determinístico (US05) e justificação (US06)
│   ├── availability.py     Períodos, sobreposições e janelas livres (US04)
│   ├── extraction_schema.py  Esquema JSON da extração (NF03)
│   ├── grounding.py        Verificação de que prazos/pesos constam do enunciado (NF02)
│   └── errors.py
├── infrastructure/         Persistência e serviços externos
│   ├── database.py         Modelo de dados (SQLite + SQLAlchemy)
│   ├── repositories.py     Padrão Repository + armazenamento de ficheiros
│   ├── pdf_reader.py       Leitura de PDF (pypdf)
│   └── llm/                Cliente LLM compatível com OpenAI + extrator por regras
└── config.py               Configuração a partir do .env
tests/
├── unit/                   Um ficheiro por User Story (US01–US06) + NF06 (segredos)
├── integration/            Percurso completo pela API e base de dados
└── fixtures/enunciados/    Enunciados de teste + anotação manual (gold.json)
scripts/                    seed_demo.py, evaluate_extraction.py
docs/                       ADRs, documentação "as built", contrato de API, guião da demonstração
```

## Usar no dia a dia

A página **📅 O meu dia** mostra, para cada dia, as aulas, os períodos indisponíveis e as sessões de estudo de
todos os projetos, por ordem de hora, com o que está a decorrer «agora» e o que vem «a seguir». A página inicial
mostra o resumo de hoje.

## Como funciona o plano

* **Prioridade = peso na nota × urgência**, com urgência = 1 / (1 + dias até ao prazo).
* **Margem de 25%** sobre cada estimativa (falácia do planeamento, Buehler et al., 1994).
* **Prática distribuída** (Dunlosky et al., 2013): sessões de no máximo 90 min, uma por tarefa por dia
  sempre que possível.
* Com vários projetos, as sessões nunca ficam à mesma hora e o limite diário é partilhado.
* Respeita o **limite diário**, nunca usa horas de aula ou indisponíveis (NF05) e termina antes do dia do
  prazo.
* Dentro de cada entregável, as tarefas seguem a ordem do enunciado.
* Os mesmos dados produzem sempre o mesmo plano (NF04): o algoritmo não usa aleatoriedade nem lê o relógio.

## Documentação

* [`docs/arquitetura.md`](docs/arquitetura.md) — diagramas de sequência, de classes e modelo de dados
* [`docs/as-built.md`](docs/as-built.md) — divergências face ao desenho do Sprint 1 e justificação
* [`docs/api.md`](docs/api.md) — contrato da API tal como implementado
* [`docs/adr/`](docs/adr/) — decisões de arquitetura
* [`docs/registo-testes.md`](docs/registo-testes.md) — plano e registo dos testes funcionais
* [`docs/guiao-demonstracao.md`](docs/guiao-demonstracao.md) — guião do Sprint Review (12 min)
