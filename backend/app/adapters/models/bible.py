from __future__ import annotations

from app.assistant.types import AskRequest, Citation, SourcePassage, SpecialistDraft


class BibleSpecialistSLM:
    """Local deterministic Bible specialist for the MVP.

    This is intentionally small and source-bound. It does not invent theology;
    it turns retrieved Scripture passages into a cautious draft that the workflow
    can later synthesize with catechism, magisterial, and pastoral specialists.
    """

    name = "scripture"

    async def draft(
        self,
        request: AskRequest,
        passages: tuple[SourcePassage, ...],
    ) -> SpecialistDraft:
        scripture = tuple(p for p in passages if p.domain in {"scripture", "bible"})
        selected = _rank_passages(request.question, scripture)[:4]

        if not selected:
            return SpecialistDraft(
                specialist=self.name,
                content=(
                    "Bible specialist draft: I do not have an indexed Scripture passage "
                    "that directly supports an answer to this question yet."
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

        summary = _scripture_summary(request.question, selected)
        context = "\n".join(f"- {p.section_ref}: {p.content}" for p in selected)

        return SpecialistDraft(
            specialist=self.name,
            content=(
                f"Bible specialist draft for: {request.question}\n\n"
                f"{summary}\n\n"
                "Retrieved Scripture:\n"
                f"{context}"
            ),
            citations=citations,
        )


def _rank_passages(question: str, passages: tuple[SourcePassage, ...]) -> tuple[SourcePassage, ...]:
    terms = _terms(question)
    topic_terms = _topic_terms(question)

    def score(passage: SourcePassage) -> tuple[int, float]:
        haystack = f"{passage.section_ref} {passage.content}".lower()
        matched = sum(1 for term in terms if term in haystack)
        topic_matched = sum(3 for term in topic_terms if term in haystack)
        exact_ref_bonus = 2 if any(term in passage.section_ref.lower() for term in terms) else 0
        return matched + topic_matched + exact_ref_bonus, passage.score or 0.0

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


def _topic_terms(question: str) -> tuple[str, ...]:
    q = question.lower()
    terms: list[str] = []
    if any(term in q for term in ("eucharist", "communion", "bread of life")):
        terms.extend(("flesh", "blood", "eateth", "drinketh", "meat", "drink"))
    if any(term in q for term in ("mary", "blessed mother", "hail mary", "mother of god")):
        terms.extend(("grace", "blessed", "mother", "womb"))
    if any(term in q for term in ("church", "peter", "pope", "keys", "bind", "loose")):
        terms.extend(("peter", "rock", "church", "keys", "bind", "loose"))
    if any(term in q for term in ("faith", "works", "justification")):
        terms.extend(("works", "justified", "faith"))
    if any(term in q for term in ("pentecost", "holy spirit", "spirit", "tongues")):
        terms.extend(("spirit", "pentecost", "tongues", "fire", "comforter", "advocate"))
    if any(term in q for term in ("resurrection", "risen", "rise again", "easter")):
        terms.extend(("risen", "resurrection", "tomb", "alive", "death"))
    if any(term in q for term in ("baptism", "baptize", "baptised")):
        terms.extend(("baptize", "baptism", "water", "spirit", "born again"))
    if any(term in q for term in ("creation", "genesis", "beginning")):
        terms.extend(("beginning", "created", "heaven", "earth", "god said"))
    if any(term in q for term in ("sin", "original sin", "fall", "adam")):
        terms.extend(("sin", "adam", "fall", "death", "disobedience"))
    if any(term in q for term in ("heaven", "hell", "judgment", "eternal life")):
        terms.extend(("eternal", "life", "death", "judgment", "kingdom"))
    if any(term in q for term in ("suffering", "cross", "passion")):
        terms.extend(("cross", "suffer", "crucified", "passion", "death"))
    if any(term in q for term in ("love", "charity", "commandment")):
        terms.extend(("love", "commandment", "neighbor", "charity"))
    if any(term in q for term in ("prayer", "pray", "ask")):
        terms.extend(("pray", "prayer", "ask", "seek", "knock"))
    return tuple(terms)


def _scripture_summary(question: str, passages: tuple[SourcePassage, ...]) -> str:
    q = question.lower()
    refs = ", ".join(p.section_ref for p in passages[:3])

    if any(term in q for term in ("eucharist", "communion", "bread of life", "body", "blood")):
        return (
            "The strongest retrieved biblical grounding is eucharistic: Jesus speaks of "
            "his flesh and blood as true food and drink, and the answer should connect "
            f"that claim to the cited passage(s): {refs}."
        )

    if any(term in q for term in ("mary", "blessed mother", "hail mary", "mother of god")):
        return (
            "The strongest retrieved biblical grounding concerns Mary's grace-filled "
            f"vocation and blessedness, especially: {refs}."
        )

    if any(term in q for term in ("church", "peter", "pope", "keys", "bind", "loose")):
        return (
            "The strongest retrieved biblical grounding concerns Christ founding his "
            f"Church and entrusting authority to Peter, especially: {refs}."
        )

    if any(term in q for term in ("faith", "works", "justification")):
        return (
            "The strongest retrieved biblical grounding concerns the relationship of "
            f"faith and works, especially: {refs}."
        )

    if any(term in q for term in ("pentecost", "holy spirit", "spirit", "tongues")):
        return (
            "The strongest retrieved biblical grounding concerns the coming of the "
            "Holy Spirit at Pentecost, when the Apostles were filled with the Spirit "
            f"and began to proclaim the Gospel, especially: {refs}."
        )

    if any(term in q for term in ("resurrection", "risen", "rise again", "easter")):
        return (
            "The strongest retrieved biblical grounding concerns the Resurrection "
            "of Jesus Christ from the dead, the central event of the Christian "
            f"faith, especially: {refs}."
        )

    if any(term in q for term in ("baptism", "baptize")):
        return (
            "The strongest retrieved biblical grounding concerns Baptism as the "
            "sacrament of rebirth in water and the Holy Spirit, "
            f"especially: {refs}."
        )

    if any(term in q for term in ("suffering", "cross", "passion")):
        return (
            "The strongest retrieved biblical grounding concerns the Passion and "
            "suffering of Christ, by which he accomplished the redemption of the "
            f"world, especially: {refs}."
        )

    return (
        "The retrieved biblical passages provide source material for a Scripture-bound "
        f"draft. The answer should cite the text directly and avoid claims beyond: {refs}."
    )
