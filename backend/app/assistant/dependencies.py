from __future__ import annotations

from typing import Protocol
from uuid import UUID

from app.assistant.types import (
    AskRequest,
    Citation,
    ConversationTurn,
    RoutePlan,
    SourcePassage,
    SpecialistDraft,
)


class KnowledgeStore(Protocol):
    """Persistence boundary for questions, answers, and source retrieval.

    This intentionally combines related storage operations instead of exposing one
    tiny repository per table. The workflow needs a knowledge store, not a filing
    cabinet full of toy interfaces.
    """

    async def record_question(
        self, request: AskRequest, route: RoutePlan | None = None
    ) -> UUID: ...

    async def find_passages(
        self,
        question: str,
        domains: tuple[str, ...],
        limit: int = 8,
    ) -> tuple[SourcePassage, ...]: ...

    async def record_answer(
        self,
        query_id: UUID,
        answer: str,
        citations: tuple[Citation, ...],
        confidence_level: str,
        doctrinal_status: str,
    ) -> UUID: ...

    async def ensure_conversation(self, conversation_id: str, user_id: str | None = None) -> UUID:
        """Create a conversation if it doesn't exist, return its UUID."""
        ...

    async def get_conversation_history(
        self, conversation_id: UUID, limit: int = 5
    ) -> tuple[ConversationTurn, ...]:
        """Return recent Q&A turns for the conversation, oldest first."""
        ...


class ModelGateway(Protocol):
    """One boundary for model behavior: route, draft, verify.

    The app should not know whether this is OpenAI, local SLMs, a model farm,
    or a hamster with an unusually doctrinal wheel.
    """

    async def route(self, request: AskRequest) -> RoutePlan: ...

    async def draft(
        self,
        specialist: str,
        request: AskRequest,
        passages: tuple[SourcePassage, ...],
        history: tuple[ConversationTurn, ...] = (),
    ) -> SpecialistDraft: ...

    async def verify(
        self,
        request: AskRequest,
        route: RoutePlan,
        passages: tuple[SourcePassage, ...],
        drafts: tuple[SpecialistDraft, ...],
        history: tuple[ConversationTurn, ...] = (),
    ) -> tuple[str, tuple[Citation, ...], str, str, str]:
        """Return (answer, citations, confidence, doctrinal_status, explanation).

        answer       — full response text (narrative + sources); for single-string consumers.
        citations    — structured citations for separate rendering.
        confidence   — low / medium / high.
        doctrinal_status — e.g. pastoral_guidance, defined_doctrine.
        explanation  — narrative-only prose; no raw source dumps. Use this as
                       the primary display text when citations are shown separately.
        """
        ...
