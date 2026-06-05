from __future__ import annotations

import importlib

from app.adapters.db.store import PostgresKnowledgeStore
from app.adapters.models.local_gateway import LocalModelGateway
from app.assistant.types import AskRequest, Citation, FinalAnswer
from app.assistant.workflow import AssistantWorkflow

catholic_ai_pb2 = importlib.import_module("app.adapters.grpc.catholic_ai_pb2")
catholic_ai_pb2_grpc = importlib.import_module("app.adapters.grpc.catholic_ai_pb2_grpc")


class CatholicAiGrpcService(catholic_ai_pb2_grpc.CatholicAiServiceServicer):  # type: ignore[name-defined]
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def AskQuestion(self, request, context):
        async with self.session_factory() as session:
            answer = await _workflow(session).answer(_request_from_grpc(request))
            return _response_from_answer(answer)

    async def StreamAnswer(self, request, context):
        async with self.session_factory() as session:
            answer = await _workflow(session).answer(_request_from_grpc(request))
            yield catholic_ai_pb2.AnswerChunk(
                answer_id=str(answer.answer_id),
                query_id=str(answer.query_id),
                content_delta=answer.answer,
                citations=[_citation(c) for c in answer.citations],
                done=True,
                explanation=answer.explanation,
            )


def _workflow(session) -> AssistantWorkflow:
    return AssistantWorkflow(
        store=PostgresKnowledgeStore(session),
        models=LocalModelGateway(),
    )


def _request_from_grpc(request) -> AskRequest:
    return AskRequest(
        question=request.question,
        user_id=request.user_id or None,
        conversation_id=request.conversation_id or None,
        preferred_domains=tuple(request.preferred_domains),
        language=request.language or "en",
    )


def _citation(citation: Citation):
    return catholic_ai_pb2.Citation(
        source_title=citation.source_title,
        section_ref=citation.section_ref,
        quote=citation.quote or "",
        url=citation.url or "",
    )


def _response_from_answer(answer: FinalAnswer):
    return catholic_ai_pb2.AskQuestionResponse(
        answer_id=str(answer.answer_id),
        query_id=str(answer.query_id),
        answer=answer.answer,
        explanation=answer.explanation,
        citations=[_citation(c) for c in answer.citations],
        confidence_level=answer.confidence_level,
        doctrinal_status=str(answer.doctrinal_status),
    )
