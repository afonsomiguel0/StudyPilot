"""Erros de domínio. A camada API converte-os em respostas HTTP com mensagens
compreensíveis (NF01)."""


class StudyPilotError(Exception):
    """Erro base: a mensagem é mostrada ao estudante, por isso deve ser clara."""


class NotFoundError(StudyPilotError):
    """O recurso pedido não existe (HTTP 404)."""


class InvalidInputError(StudyPilotError):
    """Os dados enviados não são válidos (HTTP 422)."""


class ConflictError(StudyPilotError):
    """O pedido entra em conflito com o estado atual (HTTP 409)."""


class ExternalServiceError(StudyPilotError):
    """O serviço LLM falhou ou devolveu uma resposta inutilizável (HTTP 502)."""
