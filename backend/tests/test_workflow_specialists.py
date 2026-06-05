from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from app.assistant.types import AskRequest, Citation, ConversationTurn, RoutePlan, SourcePassage, SpecialistDraft
from app.assistant.workflow import AssistantWorkflow


class RecordingStore:
    def __init__(self, passages: tuple[SourcePassage, ...]):
        self.passages = passages
        self.recorded_route: RoutePlan | None = None
        self.retrieval_domains: tuple[str, ...] | None = None

    async def record_question(self, request: AskRequest, route: RoutePlan | None = None) -> UUID:
        self.recorded_route = route
        return uuid4()

    async def find_passages(
        self,
        question: str,
        domains: tuple[str, ...],
        limit: int = 8,
    ) -> tuple[SourcePassage, ...]:
        self.retrieval_domains = domains
        return self.passages

    async def record_answer(
        self,
        query_id: UUID,
        answer: str,
        citations: tuple[Citation, ...],
        confidence_level: str,
        doctrinal_status: str,
    ) -> UUID:
        return uuid4()

    async def ensure_conversation(self, conversation_id: str, user_id: str | None = None) -> UUID:
        return UUID(conversation_id)

    async def get_conversation_history(
        self, conversation_id: UUID, limit: int = 5
    ) -> tuple[ConversationTurn, ...]:
        return ()


class RecordingGateway:
    def __init__(self, route: RoutePlan):
        self._route = route
        self.draft_calls: list[tuple[str, tuple[SourcePassage, ...]]] = []
        self.verify_drafts: tuple[SpecialistDraft, ...] = ()

    async def route(self, request: AskRequest) -> RoutePlan:
        return self._route

    async def draft(
        self,
        specialist: str,
        request: AskRequest,
        passages: tuple[SourcePassage, ...],
        history: tuple[ConversationTurn, ...] = (),
    ) -> SpecialistDraft:
        self.draft_calls.append((specialist, passages))
        return SpecialistDraft(
            specialist=specialist,
            content=f"{specialist} draft",
            citations=(
                Citation(
                    source_title=specialist,
                    section_ref=f"{specialist} ref",
                    quote=f"{specialist} quote",
                ),
            ),
        )

    async def verify(
        self,
        request: AskRequest,
        route: RoutePlan,
        passages: tuple[SourcePassage, ...],
        drafts: tuple[SpecialistDraft, ...],
        history: tuple[ConversationTurn, ...] = (),
    ):
        self.verify_drafts = drafts
        citations = tuple(citation for draft in drafts for citation in draft.citations)
        return "verified local answer", citations, "medium", "tested", "verified local answer"


@pytest.mark.asyncio
async def test_workflow_fans_question_out_to_all_routed_specialists():
    passages = (
        SourcePassage(
            id=uuid4(),
            source_title="Catechism of the Catholic Church",
            section_ref="CCC 1324",
            content="The Eucharist is the source and summit of the Christian life.",
            domain="catechism",
        ),
        SourcePassage(
            id=uuid4(),
            source_title="Douay-Rheims Bible",
            section_ref="John 6:53",
            content="Except you eat the flesh of the Son of man...",
            domain="scripture",
        ),
        SourcePassage(
            id=uuid4(),
            source_title="The Writings of the Apostolic Fathers",
            section_ref="Ignatius To The Smyrnaeans",
            content="They abstain from the Eucharist...",
            domain="church_fathers",
        ),
    )
    route = RoutePlan(
        intent="doctrinal_question",
        risk_level="normal",
        domains=("catechism", "scripture", "church_fathers"),
        specialists=("catechism", "scripture", "church_fathers"),
    )
    store = RecordingStore(passages)
    gateway = RecordingGateway(route)
    workflow = AssistantWorkflow(store, gateway)

    result = await workflow.answer(
        AskRequest(question="What does the Church teach about Eucharist?")
    )

    assert store.retrieval_domains == ("catechism", "scripture", "church_fathers")
    assert [specialist for specialist, _ in gateway.draft_calls] == [
        "catechism",
        "scripture",
        "church_fathers",
    ]
    assert all(call_passages == passages for _, call_passages in gateway.draft_calls)
    assert tuple(d.specialist for d in gateway.verify_drafts) == (
        "catechism",
        "scripture",
        "church_fathers",
    )
    assert result.answer == "verified local answer"
    assert len(result.citations) == 3
