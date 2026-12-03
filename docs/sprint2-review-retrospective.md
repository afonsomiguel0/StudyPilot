# Sprint 2 — Sprint Review e Sprint Retrospective

## Sprint Review (04-12-2026)
A preencher depois da apresentação ao docente:
- Participantes:
- Feedback do docente:
- Alterações pedidas:
- Impacto no Product Backlog / Sprint 3:

## Sprint Retrospective (proposta, a validar pela equipa depois do Review)

| O que correu bem | O que correu mal | Ações para o Sprint 3 |
|---|---|---|
| A separação LLM / planeador (ADR-001) tornou o núcleo testável sem rede: 102 testes em ~2 s no CI. | O fornecedor do LLM continuou por decidir, por isso a exatidão com o LLM real não foi medida. | Decidir o fornecedor na 1.ª semana e correr `evaluate_extraction.py` com o LLM real. |
| Testes nomeados por US deram rastreabilidade direta para o registo de testes. | O bug de ordem das tarefas só apareceu no ensaio da UI, tarde no sprint. | Ensaiar a UI a meio do sprint, não só no fim; acrescentar um teste por cada bug encontrado. |
| O extrator por regras deu um modo offline e um plano B para a demo. | A integração em `main` concentrou-se no fim do sprint. | Fundir em `main` a cada 1–2 dias, como recomendado na sessão 8. |
