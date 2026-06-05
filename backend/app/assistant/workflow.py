from __future__ import annotations

import asyncio
from dataclasses import replace

from app.assistant.dependencies import KnowledgeStore, ModelGateway
from app.assistant.types import AskRequest, ConversationTurn, FinalAnswer, RoutePlan, SpecialistDraft


class AssistantWorkflow:
    """Runs the full answer workflow.

    This is the system's deep module: callers ask a question and get an answer.
    The ugly sequencing details stay hidden here: routing, retrieval, specialist
    drafting, verification, fallback handling, and persistence. That is the point.
    """

    def __init__(self, store: KnowledgeStore, models: ModelGateway):
        self.store = store
        self.models = models

    async def answer(self, request: AskRequest) -> FinalAnswer:
        route = await self._route(request)
        if request.preferred_domains:
            route = replace(route, domains=request.preferred_domains)

        query_id = await self.store.record_question(request, route)
        history = await self._load_history(request)
        # Prayer composition benefits from more passages so the composer has
        # richer material to weave into the prayer across all three domains.
        passage_limit = 12 if route.intent == "prayer_composition" else 8
        passages = await self.store.find_passages(request.question, route.domains, limit=passage_limit)
        drafts = await self._draft_with_specialists(route, request, passages, history)

        answer, citations, confidence, status, explanation = await self._verify(
            request=request,
            route=route,
            passages=passages,
            drafts=drafts,
            history=history,
        )

        answer_id = await self.store.record_answer(
            query_id=query_id,
            answer=answer,
            citations=citations,
            confidence_level=confidence,
            doctrinal_status=status,
        )

        return FinalAnswer(
            answer=answer,
            explanation=explanation,
            citations=citations,
            confidence_level=confidence,
            doctrinal_status=status,
            route=route,
            specialist_drafts=drafts,
            answer_id=answer_id,
            query_id=query_id,
        )

    async def _load_history(self, request: AskRequest) -> tuple[ConversationTurn, ...]:
        if not request.conversation_id:
            return ()
        try:
            from uuid import UUID

            conv_uuid = UUID(request.conversation_id)
            return await self.store.get_conversation_history(conv_uuid, limit=5)
        except Exception:
            return ()

    async def _route(self, request: AskRequest) -> RoutePlan:
        try:
            return await self.models.route(request)
        except Exception:
            return RoutePlan.default()

    async def _draft_with_specialists(
        self,
        route: RoutePlan,
        request: AskRequest,
        passages,
        history: tuple[ConversationTurn, ...] = (),
    ) -> tuple[SpecialistDraft, ...]:
        specialists = route.specialists or RoutePlan.default().specialists

        async def run_one(specialist: str) -> SpecialistDraft:
            try:
                return await self.models.draft(specialist, request, passages, history)
            except Exception as exc:  # noqa: BLE001 - saga-style partial progress
                return SpecialistDraft(
                    specialist=specialist,
                    content=f"Specialist failed: {exc}",
                    status="failed",
                )

        return tuple(await asyncio.gather(*(run_one(s) for s in specialists)))

    async def _verify(self, request: AskRequest, route: RoutePlan, passages, drafts,
                      history: tuple[ConversationTurn, ...] = ()):
        try:
            return await self.models.verify(request, route, passages, drafts, history)
        except Exception:
            citations = tuple(c for draft in drafts for c in draft.citations)
            answer = (
                "I could not complete full verification for this answer. "
                "Based on the available source passages and specialist drafts, "
                "the system should treat this as a cautious draft rather than a final doctrinal answer."
            )
            return answer, citations, "low", "unverified_draft", answer
