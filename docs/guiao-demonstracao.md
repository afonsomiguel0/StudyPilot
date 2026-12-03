# Guião da demonstração — Sprint Review do Sprint 2 (12 minutos)

Regra da UC: demonstração **ao vivo**, com código e testes em execução, **sem diapositivos**.
Responsáveis propostos (a confirmar pela equipa).

## Preparação (antes da aula, no computador que vai ser usado e na rede da escola)

```bash
source .venv/bin/activate
rm -f studypilot.db                       # começar limpo
uvicorn app.api.main:app                  # terminal 1
streamlit run app/ui/streamlit_app.py     # terminal 2
python scripts/seed_demo.py               # terminal 3: plano B já carregado
```

Ter abertos: o browser em `http://localhost:8501`, um terminal na raiz do projeto, o GitHub (Actions e
histórico de commits) e um PDF de enunciado real da UC para carregar ao vivo.

## Guião

| Ordem | O que será demonstrado | Responsável | Tempo |
|---|---|---|---|
| 1 | **Visão geral desde o Sprint 1.** Sprint Goal; US01–US06 concluídas; arquitetura em camadas tal como as pastas do repositório e o diagrama de sequência de `docs/arquitetura.md` (fronteira LLM / planeador); o que mudou face ao desenho ("as built"); histórico de commits e CI verde no GitHub. | Pedro Ferreira | 2 min |
| 2 | **Demonstração ao vivo.** *Novo projeto*: carregar o PDF do enunciado → extração (mostrar os avisos de fundamentação). *Revisão*: corrigir um título, confirmar entregáveis. *Horário*: grelha igual ao wireframe; tentar criar um período sobreposto (erro 409 explicado). *Plano*: gerar, ver o calendário e o separador «Porquê esta ordem?»; gerar de novo e mostrar que sai igual (NF04). | Afonso Constâncio | 5 min |
| 3 | **Testes em direto.** `pytest -v` (102 testes, ~2 s); mostrar a rastreabilidade NF → testes em `docs/registo-testes.md`; abrir `tests/unit/test_us05_planner.py` e explicar um teste de NF05; `python scripts/evaluate_extraction.py` (exatidão vs. anotação manual); mostrar `docs/registo-testes.md`, incluindo o teste T28 que falhou no ensaio e a regressão T19. | Vasco Silva | 3 min |
| 4 | **User Stories reprogramadas.** US07–US10 para o Sprint 3, como previsto no plano do Sprint 1, e porquê; o que já ficou preparado (estado da tarefa, versões do plano, eliminação em cascata, `icalendar`); a medição da exatidão com o LLM real fica para o início do Sprint 3. | Pedro Ferreira | 2 min |

## Plano B

* **Sem rede ou sem chave de LLM:** `LLM_PROVIDER=rules` (é o valor por omissão), tudo funciona offline.
* **O upload ao vivo falha:** usar o projeto «Trabalho prático de SD» já criado pelo `seed_demo.py`.
* **A interface não arranca:** demonstrar pela API em `http://127.0.0.1:8000/docs` e correr os testes.
* **Algo falha durante a demo:** explicar com calma o que falhou; não improvisar funcionalidades fora do guião.

## Ensaio

Cronometrar pelo menos um ensaio completo antes de 04-12-2026 e anotar aqui a duração real:

| Data | Duração | Problemas encontrados |
|---|---|---|
| 03-12-2026 | — | Ensaio técnico do percurso: a revisão final de um entregável ficava antes do desenvolvimento → corrigido (T19/T28) |
