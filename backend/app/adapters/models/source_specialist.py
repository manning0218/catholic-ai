from __future__ import annotations

from app.assistant.types import AskRequest, Citation, SourcePassage, SpecialistDraft


class SourceBoundSpecialistSLM:
    """Deterministic local specialist backed by passages from one source domain."""

    def __init__(self, name: str, domain: str, no_context_label: str):
        self.name = name
        self.domain = domain
        self.no_context_label = no_context_label

    async def draft(
        self,
        request: AskRequest,
        passages: tuple[SourcePassage, ...],
    ) -> SpecialistDraft:
        domain_passages = tuple(p for p in passages if p.domain == self.domain)
        selected = _rank_passages(request.question, domain_passages)[:4]

        if not selected:
            return SpecialistDraft(
                specialist=self.name,
                content=(
                    f"{self.no_context_label} specialist draft: I do not have indexed "
                    "source passages that directly support an answer to this question yet."
                ),
                status="no_context",
            )

        citations = tuple(
            Citation(
                source_title=p.source_title,
                section_ref=p.section_ref,
                quote=p.content[:300],
                url=p.url,
            )
            for p in selected[:3]
        )
        refs = ", ".join(p.section_ref for p in selected[:3])
        context = "\n".join(f"- {p.section_ref}: {p.content}" for p in selected)

        return SpecialistDraft(
            specialist=self.name,
            content=(
                f"{self.no_context_label} specialist draft for: {request.question}\n\n"
                f"The strongest retrieved {self.no_context_label.lower()} grounding is: {refs}.\n\n"
                f"Retrieved {self.no_context_label}:\n"
                f"{context}"
            ),
            citations=citations,
        )


def _rank_passages(question: str, passages: tuple[SourcePassage, ...]) -> tuple[SourcePassage, ...]:
    terms = _terms(question)

    def score(passage: SourcePassage) -> tuple[int, float]:
        haystack = f"{passage.section_ref} {passage.source_title} {passage.content}".lower()
        matched = sum(1 for term in terms if term in haystack)
        ref_bonus = 3 if any(term in passage.section_ref.lower() for term in terms) else 0
        return matched + ref_bonus, passage.score or 0.0

    return tuple(sorted(passages, key=score, reverse=True))


def _terms(question: str) -> tuple[str, ...]:
    return tuple(
        term
        for term in (
            question.lower()
            .replace(":", " ")
            .replace("-", " ")
            .replace("?", " ")
            .replace(",", " ")
            .split()
        )
        if len(term) > 2
    )
