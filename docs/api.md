# Contrato da API — as built (Sprint 2)

Base: `http://127.0.0.1:8000`. Documentação interativa gerada pelo FastAPI em `/docs` (OpenAPI em
`/openapi.json`). Os erros devolvem sempre `{"detail": "mensagem em português"}` (NF01):
404 (não existe), 409 (conflito com o estado), 422 (dados inválidos), 502 (falha do serviço de IA).

## Endpoints do contrato do Sprint 1

| Endpoint | Método | Corpo | Resposta obtida | Estado |
|---|---|---|---|---|
| `/api/projects` | POST | `course_id`, `title` | 201 Projeto criado | Igual |
| `/api/projects/{id}/documents` | POST | PDF (multipart, campo `file`) | 201 Documento (`status: texto_extraido`, `page_count`, `text_preview`) | Igual |
| `/api/documents/{id}/extract` | POST | — | 200 Extração (`validation_status`, `warnings`, `deliverables[]` com `tasks[]`) | Sem corpo: o `document_id` já vai no URL |
| `/api/deliverables/{id}` | PATCH | `title`, `deadline`, `weight_percent`, `confirmed` (todos opcionais; `null` apaga) | 200 Entregável atualizado | Igual |
| `/api/availability` | POST | `kind`, `start`, `end`, `weekday` **ou** `specific_date` | 201 Período criado; 409 se houver sobreposição | Igual |
| `/api/projects/{id}/plans` | POST | `daily_limit_minutes`, `start_date` (opcional) | 201 Plano (`version`, `sessions[]`, `explanations[]`, `warnings[]`) | + `start_date` |
| `/api/tasks/{id}` | PATCH | `title`, `estimated_minutes` | 200 Tarefa atualizada | Edição do estado → US07, Sprint 3 |
| `/api/plans/{id}/replan` | POST | — | — | Sprint 3 (US08) |
| `/api/plans/{id}/export.ics` | GET | — | — | Sprint 3 (US09) |
| `/api/projects/{id}` | DELETE | — | — | Sprint 3 (US10) |

## Endpoints acrescentados no Sprint 2 (divergências)

| Endpoint | Método | Motivo |
|---|---|---|
| `/api/health` | GET | A interface verifica se a API está ligada e qual o extrator ativo |
| `/api/courses` | GET, POST | O contrato pressupunha UC existentes; é preciso criá-las e listá-las |
| `/api/projects` | GET | Página inicial (lista de projetos e próximos prazos) |
| `/api/projects/{id}` | GET | Detalhe do projeto (documentos, próximo prazo, plano ativo) |
| `/api/projects/{id}/deliverables` | GET | Entregáveis do projeto, para o plano e o dashboard |
| `/api/documents/{id}` | GET | Estado do documento |
| `/api/documents/{id}/extraction` | GET | Reabrir a revisão sem voltar a chamar o LLM |
| `/api/extractions/{id}/deliverables` | POST | US03: acrescentar um entregável que a extração falhou |
| `/api/deliverables/{id}` | DELETE | US03: remover um falso positivo |
| `/api/deliverables/{id}/tasks` | POST | US03: acrescentar uma tarefa |
| `/api/tasks/{id}` | DELETE | US03: remover uma tarefa |
| `/api/availability` | GET | Listar períodos e limite diário |
| `/api/availability/{id}` | DELETE | Corrigir o horário |
| `/api/agenda?day=AAAA-MM-DD` | GET | «O meu dia»: aulas, indisponibilidades e sessões de todos os projetos num dia (hoje por omissão), com a próxima sessão (03-12) |
| `/api/availability/daily-limit` | PUT | Guardar o limite diário no perfil sem gerar o plano (03-12) |
| `/api/projects/{id}/plans/active` | GET | Plano em vigor (a versão mais recente) |
| `/api/plans/{id}` | GET | Consultar uma versão do plano e a sua justificação (US06) |

Estados do plano: `ativo` (em vigor), `desatualizado` (em vigor, mas a extração, a revisão ou o horário mudaram
depois de ser gerado) e `substituido` (existe uma versão mais recente).

## Exemplo — resposta de `POST /api/projects/1/plans` (resumida)

```json
{
  "id": 1, "project_id": 1, "version": 1, "status": "ativo",
  "start_date": "2026-12-03", "daily_limit_minutes": 180, "total_minutes": 1350,
  "sessions": [
    {"day": "2026-12-03", "start": "09:00:00", "end": "10:15:00", "minutes": 75,
     "task_title": "Analisar o enunciado e planear o trabalho",
     "deliverable_title": "Entrega 1 Relatório intercalar com a arquitetura proposta", "priority": "Alta"}
  ],
  "explanations": [
    {"rank": 1, "priority_label": "Alta", "weight_used": 20.0, "days_left": 15, "urgency": 0.0625,
     "score": 0.0125, "estimated_minutes": 60, "buffered_minutes": 75, "sessions": 1,
     "text": "Prioridade Alta (1.º de 9): peso 20% × urgência 0,062 (prazo 18-12-2026 em 15 dias) = 0,013. ..."}
  ],
  "warnings": []
}
```
