from __future__ import annotations

from app.adapters.models.bible import BibleSpecialistSLM
from app.adapters.models.pastoral import PastoralSpecialistSLM, SynthesisResult
from app.adapters.models.prayer_composer import PrayerComposerSLM, is_prayer_composition_request
from app.adapters.models.source_specialist import SourceBoundSpecialistSLM
from app.adapters.models.stub_gateway import StubModelGateway
from app.assistant.types import AskRequest, Citation, ConversationTurn, RoutePlan, SourcePassage, SpecialistDraft


class LocalModelGateway(StubModelGateway):
    """Local specialist gateway for MVP development."""

    def __init__(self) -> None:
        self.bible = BibleSpecialistSLM()
        self.catechism = SourceBoundSpecialistSLM("catechism", "catechism", "Catechism")
        self.church_fathers = SourceBoundSpecialistSLM(
            "church_fathers", "church_fathers", "Church Fathers"
        )
        self.canon_law = SourceBoundSpecialistSLM("canon_law", "canon_law", "Canon Law")
        self.councils = SourceBoundSpecialistSLM("councils", "councils", "Councils")
        self.pastoral = PastoralSpecialistSLM()
        self.prayer_composer = PrayerComposerSLM()

    async def draft(
        self,
        specialist: str,
        request: AskRequest,
        passages: tuple[SourcePassage, ...],
        history: tuple[ConversationTurn, ...] = (),
    ) -> SpecialistDraft:
        if specialist in {"scripture", "bible"}:
            return await self.bible.draft(request, passages)
        if specialist == "catechism":
            return await self.catechism.draft(request, passages)
        if specialist == "church_fathers":
            return await self.church_fathers.draft(request, passages)
        if specialist == "canon_law":
            return await self.canon_law.draft(request, passages)
        if specialist == "councils":
            return await self.councils.draft(request, passages)
        if specialist == "pastoral":
            return await self.pastoral.draft(request, passages)
        if specialist == "prayer_composer":
            return await self.prayer_composer.draft(request, passages)
        return await super().draft(specialist, request, passages, history)

    async def verify(
        self,
        request: AskRequest,
        route: RoutePlan,
        passages: tuple[SourcePassage, ...],
        drafts: tuple[SpecialistDraft, ...],
        history: tuple[ConversationTurn, ...] = (),
    ) -> tuple[str, tuple[Citation, ...], str, str, str]:
        # If the prayer composer ran and produced a prayer, return it directly.
        composer_draft = next(
            (d for d in drafts if d.specialist == "prayer_composer" and d.status == "completed"),
            None,
        )
        if composer_draft:
            return (
                composer_draft.content,
                composer_draft.citations,
                "medium",
                "pastoral_guidance",
                composer_draft.content,
            )

        completed = tuple(d for d in drafts if d.status == "completed")
        # Separate the source-grounded drafts from the pastoral draft
        grounded = tuple(d for d in completed if d.specialist != "pastoral")

        # Build a lookup of grounded drafts that actually have citations
        cited: dict[str, SpecialistDraft] = {}
        for d in grounded:
            if d.citations:
                cited[d.specialist] = d

        if not cited:
            if grounded:
                citations = _unique_citations(tuple(c for d in completed for c in d.citations))
                result = await self.pastoral.synthesize(request, grounded, citations, history)
                return result.full_answer, citations[:4], "low", "pastoral_guidance", result.explanation
            return await super().verify(request, route, passages, drafts)

        # Order citations so the primary domain's citations appear first.
        # The route's domain order reflects the question's intent — the first
        # domain is what the user is actually asking about.
        ordered_citations = _order_citations_by_route(
            tuple(c for d in completed for c in d.citations), route.domains
        )
        citations = _unique_citations(ordered_citations)

        # Determine confidence and doctrinal status from the primary domain.
        # The primary domain is the first routed domain that produced citations.
        primary = _primary_specialist(route.domains, cited)

        status_map = {
            "canon_law": ("medium", "disciplinary_practice"),
            "councils": ("medium", "authoritative_teaching"),
            "catechism": ("medium", "pastoral_guidance"),
            "scripture": ("medium", "pastoral_guidance"),
            "church_fathers": ("medium", "pastoral_guidance"),
        }
        confidence, status = status_map.get(primary, ("low", "pastoral_guidance"))

        # Boost confidence when multiple sources corroborate
        if len(cited) >= 3:
            confidence = "high"
        elif len(cited) >= 2 and confidence == "low":
            confidence = "medium"

        max_citations = 4 + len(cited)  # more sources → more citations shown

        result = await self.pastoral.synthesize(request, grounded, citations, history)
        return result.full_answer, citations[:max_citations], confidence, status, result.explanation



def _primary_specialist(
    domains: tuple[str, ...], cited: dict[str, SpecialistDraft]
) -> str:
    """Return the first routed domain that actually produced citations."""
    for domain in domains:
        if domain in cited:
            return domain
        # scripture specialist is keyed as "scripture" or "bible"
        if domain == "scripture" and "bible" in cited:
            return "scripture"
    # Fallback: first cited specialist
    return next(iter(cited))


def _order_citations_by_route(
    citations: tuple[Citation, ...], domains: tuple[str, ...]
) -> tuple[Citation, ...]:
    """Re-order citations so that the primary domain's citations come first."""
    # Map source titles to a rough domain for ordering
    domain_rank = {d: i for i, d in enumerate(domains)}

    def rank(citation: Citation) -> int:
        title = citation.source_title.lower()
        if "canon law" in title:
            return domain_rank.get("canon_law", 50)
        if "council" in title or "ecumenical" in title:
            return domain_rank.get("councils", 50)
        if "catechism" in title:
            return domain_rank.get("catechism", 50)
        if "bible" in title or "douay" in title:
            return domain_rank.get("scripture", 50)
        if "fathers" in title or "apostolic" in title:
            return domain_rank.get("church_fathers", 50)
        return 99

    return tuple(sorted(citations, key=rank))


def _unique_citations(citations: tuple[Citation, ...]) -> tuple[Citation, ...]:
    seen: set[tuple[str, str]] = set()
    unique: list[Citation] = []
    for citation in citations:
        key = (citation.source_title, citation.section_ref)
        if key in seen:
            continue
        seen.add(key)
        unique.append(citation)
    return tuple(unique)


def _draft_priority(draft: SpecialistDraft) -> int:
    return {
        "catechism": 0,
        "scripture": 1,
        "bible": 1,
        "church_fathers": 2,
        "councils": 3,
        "magisterium": 4,
        "canon_law": 5,
        "pastoral": 6,
    }.get(draft.specialist, 10)
