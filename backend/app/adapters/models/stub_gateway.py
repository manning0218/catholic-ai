from __future__ import annotations

from app.adapters.models.prayer_composer import is_prayer_composition_request
from app.assistant.types import AskRequest, Citation, ConversationTurn, RoutePlan, SourcePassage, SpecialistDraft


class StubModelGateway:
    """Deterministic model adapter for local MVP development."""

    async def route(self, request: AskRequest) -> RoutePlan:
        # Prayer composition is a special intent — route directly to the composer
        # with scripture for context. Skip the normal doctrinal routing.
        if is_prayer_composition_request(request.question):
            # Include church_fathers alongside scripture and catechism so the
            # composer has patristic wisdom available to weave into the prayer.
            return RoutePlan(
                intent="prayer_composition",
                risk_level="normal",
                domains=("scripture", "catechism", "church_fathers"),
                specialists=("prayer_composer",),
            )

        q = request.question.lower()

        # Detect which specialist domains the question targets.
        # Order matters: the *primary* domain should appear first so that
        # retrieval and verification give it priority.
        primary: list[str] = []
        secondary: list[str] = []

        is_scripture = any(
            term in q
            for term in (
                "bible",
                "scripture",
                "gospel",
                "john",
                "matthew",
                "mark",
                "luke",
                "romans",
                "james",
            )
        )
        is_canon_law = any(
            term in q
            for term in (
                "canon law",
                "canon",
                "annul",
                "annulment",
                "tribunal",
                "impediment",
                "dispensation",
                "ecclesiastical",
            )
        )
        is_councils = any(
            term in q
            for term in (
                "council",
                "nicaea",
                "trent",
                "vatican ii",
                "vatican i",
                "chalcedon",
                "constantinople",
                "lateran",
                "ephesus",
                "ecumenical council",
                "conciliar",
            )
        )
        is_fathers = any(
            term in q
            for term in (
                "father",
                "fathers",
                "augustine",
                "confessions",
                "city of god",
                "ignatius",
                "clement",
                "polycarp",
                "didache",
                "hermas",
                "chrysostom",
                "ambrose",
                "hippolytus",
                "apostolic",
                "patristic",
                "early church",
                "ante-nicene",
                "ante nicene",
            )
        )
        is_doctrinal = any(
            term in q
            for term in (
                "eucharist",
                "mary",
                "peter",
                "baptism",
                "confession",
                "trinity",
                "sin",
                "prayer",
                "faith",
                "works",
                "salvation",
            )
        )

        # Primary domains: what the question is specifically about
        if is_councils:
            primary.append("councils")
        if is_canon_law:
            primary.append("canon_law")
        if is_fathers:
            primary.append("church_fathers")
        if is_scripture:
            primary.append("scripture")

        # Secondary domains: always useful for context
        if "catechism" not in primary:
            secondary.append("catechism")
        if "scripture" not in primary and is_doctrinal:
            secondary.append("scripture")

        # If no specific domain was detected, default to catechism + scripture
        if not primary:
            primary = ["catechism", "scripture"]

        # Pastoral is always included for synthesis
        domains = primary + secondary + ["pastoral"]
        specialists = list(domains)

        return RoutePlan(
            intent="doctrinal_question",
            risk_level="normal",
            domains=tuple(dict.fromkeys(domains)),
            specialists=tuple(dict.fromkeys(specialists)),
        )

    async def draft(
        self,
        specialist: str,
        request: AskRequest,
        passages: tuple[SourcePassage, ...],
        history: tuple[ConversationTurn, ...] = (),
    ) -> SpecialistDraft:
        relevant = tuple(p for p in passages if p.domain == specialist) or passages[:3]
        citations = tuple(
            Citation(
                source_title=p.source_title,
                section_ref=p.section_ref,
                quote=p.content[:240],
                url=p.url,
            )
            for p in relevant[:2]
        )
        context = "\n".join(f"- {p.section_ref}: {p.content[:220]}" for p in relevant[:3])
        history_section = _format_history(history) if history else ""
        content = (
            f"{specialist} specialist draft for: {request.question}\n\n"
            f"{history_section}"
            f"Relevant context:\n{context if context else 'No indexed context found yet.'}"
        )
        return SpecialistDraft(specialist=specialist, content=content, citations=citations)

    async def verify(
        self,
        request: AskRequest,
        route: RoutePlan,
        passages: tuple[SourcePassage, ...],
        drafts: tuple[SpecialistDraft, ...],
        history: tuple[ConversationTurn, ...] = (),
    ):
        citations = tuple(dict.fromkeys(c for draft in drafts for c in draft.citations))
        answer = (
            "This MVP produced a source-grounded draft through the assistant workflow. "
            "The real verifier will synthesize specialist SLM outputs, reject unsupported claims, "
            "and label whether the answer is doctrine, discipline, theological opinion, or pastoral guidance.\n\n"
            f"Question: {request.question}\n\n"
            "Specialists consulted: " + ", ".join(d.specialist for d in drafts)
        )
        return answer, citations, "low", "mvp_stub", answer


def _format_history(history: tuple[ConversationTurn, ...]) -> str:
    lines = ["Conversation history:"]
    for turn in history:
        lines.append(f"  Q: {turn.question}")
        lines.append(f"  A: {turn.answer[:200]}")
    lines.append("")
    return "\n".join(lines) + "\n"
