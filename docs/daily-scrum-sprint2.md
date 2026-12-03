# Registo de Daily Scrum — Sprint 2

Registo simulado, permitido pelo modelo oficial, baseado no estado real do trabalho em cada sessão.
Scrum Master do Sprint 2: Pedro Ferreira (rotação: Vasco no Sprint 0, Afonso no Sprint 1).

| Data | O que foi feito | O que será feito | Obstáculos |
|---|---|---|---|
| 13-11-2026 | Sprint 1 entregue; CI a correr Ruff e pytest; estrutura de pastas em camadas criada. | Acordar convenção de ramos (`feature/usNN-…`) e de commits; atribuir responsáveis às US01–US06; começar pelo percurso PDF → extração → revisão → plano. | Fornecedor da API de LLM ainda por confirmar. |
| 20-11-2026 | Leitura de PDF (US01) com validações; esquema JSON e verificação de fundamentação (US02); cliente LLM compatível com OpenAI testado com respostas simuladas; extrator por regras como alternativa offline. | Revisão (US03), disponibilidade (US04) e planeador determinístico (US05/US06) com testes unitários por US. | Sem chave de API: decidido não bloquear o sprint (ADR-002) e testar com LLM falso. |
| 27-11-2026 | Revisão, horário e planeador implementados; API FastAPI com o contrato do Sprint 1 + endpoints em falta; testes de integração do percurso completo. | Interface Streamlit seguindo os wireframes; README; documentação "as built"; guião da demo. | Conflitos de regras do Ruff numa versão nova → configuração fixada em `pyproject.toml`. |
| 03-12-2026 | Interface completa; ensaio técnico da demo; 116 testes a passar; registo de testes gerado automaticamente. | Ensaiar o guião com cronómetro; Sprint Review (04-12); Retrospective. | No ensaio, a revisão final de um entregável ficava antes do desenvolvimento: bug do planeador corrigido com teste de regressão. Medição com LLM real adiada (sem chave). |
