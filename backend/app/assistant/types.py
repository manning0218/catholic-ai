from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID


class DoctrinalStatus(StrEnum):
    DEFINED_DOCTRINE = "defined_doctrine"
    AUTHORITATIVE_TEACHING = "authoritative_teaching"
    DISCIPLINARY_PRACTICE = "disciplinary_practice"
    THEOLOGICAL_OPINION = "theological_opinion"
    PASTORAL_GUIDANCE = "pastoral_guidance"
    UNKNOWN = "unknown"
    MVP_STUB = "mvp_stub"


@dataclass(frozen=True)
class AskRequest:
    question: str
    user_id: str | None = None
    conversation_id: str | None = None
    preferred_domains: tuple[str, ...] = ()
    language: str = "en"


@dataclass(frozen=True)
class ConversationTurn:
    question: str
    answer: str
    doctrinal_status: str | None = None


@dataclass(frozen=True)
class SourcePassage:
    id: UUID
    source_title: str
    section_ref: str
    content: str
    domain: str
    score: float | None = None
    url: str | None = None


@dataclass(frozen=True)
class Citation:
    source_title: str
    section_ref: str
    quote: str | None = None
    url: str | None = None


@dataclass(frozen=True)
class RoutePlan:
    intent: str
    risk_level: str
    domains: tuple[str, ...]
    specialists: tuple[str, ...]

    @classmethod
    def default(cls) -> "RoutePlan":
        return cls(
            intent="doctrinal_question",
            risk_level="normal",
            domains=("catechism", "scripture", "pastoral"),
            specialists=("catechism", "scripture", "pastoral"),
        )


@dataclass(frozen=True)
class SpecialistDraft:
    specialist: str
    content: str
    citations: tuple[Citation, ...] = ()
    status: str = "completed"


@dataclass(frozen=True)
class FinalAnswer:
    answer: str
    citations: tuple[Citation, ...]
    confidence_level: str
    doctrinal_status: DoctrinalStatus | str
    route: RoutePlan
    explanation: str = ""
    specialist_drafts: tuple[SpecialistDraft, ...] = field(default_factory=tuple)
    answer_id: UUID | None = None
    query_id: UUID | None = None
