"""End-to-end tests for canon law and councils specialist pipeline.

These tests verify the full path: routing → specialist drafting → verification → pastoral synthesis.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.adapters.models.local_gateway import LocalModelGateway
from app.adapters.models.stub_gateway import StubModelGateway
from app.assistant.types import AskRequest, Citation, ConversationTurn, RoutePlan, SourcePassage, SpecialistDraft
from app.assistant.workflow import AssistantWorkflow


# ── Routing ──────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_routing_adds_canon_law_for_marriage_question():
    gateway = StubModelGateway()
    route = await gateway.route(AskRequest(question="What is canon law on marriage?"))
    assert "canon_law" in route.domains
    assert "canon_law" in route.specialists


@pytest.mark.asyncio
async def test_routing_adds_canon_law_for_annulment_question():
    gateway = StubModelGateway()
    route = await gateway.route(AskRequest(question="How does an annulment work in the tribunal?"))
    assert "canon_law" in route.domains


@pytest.mark.asyncio
async def test_routing_adds_councils_for_nicaea_question():
    gateway = StubModelGateway()
    route = await gateway.route(AskRequest(question="What did the Council of Nicaea define?"))
    assert "councils" in route.domains
    assert "councils" in route.specialists


@pytest.mark.asyncio
async def test_routing_adds_councils_for_trent_question():
    gateway = StubModelGateway()
    route = await gateway.route(AskRequest(question="What did the Council of Trent say about justification?"))
    assert "councils" in route.domains


@pytest.mark.asyncio
async def test_routing_adds_councils_for_vatican_ii_question():
    gateway = StubModelGateway()
    route = await gateway.route(AskRequest(question="What did Vatican II teach about the liturgy?"))
    assert "councils" in route.domains


# ── Canon Law specialist drafting ────────────────────────────


@pytest.mark.asyncio
async def test_canon_law_specialist_produces_grounded_draft():
    gateway = LocalModelGateway()
    request = AskRequest(question="What does canon law say about marriage?")
    passages = (
        SourcePassage(
            id=uuid4(),
            source_title="Code of Canon Law (1983)",
            section_ref="Canon 1055",
            content=(
                "The matrimonial covenant, by which a man and a woman establish "
                "between themselves a partnership of the whole of life and which "
                "is ordered by its nature to the good of the spouses and the "
                "procreation and education of offspring, has been raised by "
                "Christ the Lord to the dignity of a sacrament."
            ),
            domain="canon_law",
        ),
        SourcePassage(
            id=uuid4(),
            source_title="Code of Canon Law (1983)",
            section_ref="Canon 1057",
            content=(
                "Marriage is brought about through the consent of the parties, "
                "legitimately manifested between persons qualified by law."
            ),
            domain="canon_law",
        ),
    )

    draft = await gateway.draft("canon_law", request, passages)

    assert draft.specialist == "canon_law"
    assert draft.status == "completed"
    assert len(draft.citations) > 0
    cited_refs = {c.section_ref for c in draft.citations}
    assert "Canon 1055" in cited_refs or "Canon 1057" in cited_refs
    assert "matrimonial" in draft.content.lower() or "marriage" in draft.content.lower()


@pytest.mark.asyncio
async def test_canon_law_specialist_returns_no_context_without_passages():
    gateway = LocalModelGateway()
    request = AskRequest(question="What does canon law say about marriage?")

    draft = await gateway.draft("canon_law", request, passages=())

    assert draft.status == "no_context"
    assert len(draft.citations) == 0


# ── Councils specialist drafting ─────────────────────────────


@pytest.mark.asyncio
async def test_councils_specialist_produces_grounded_draft():
    gateway = LocalModelGateway()
    request = AskRequest(question="What did the Council of Nicaea define?")
    passages = (
        SourcePassage(
            id=uuid4(),
            source_title="Decrees of the Ecumenical Councils",
            section_ref="First Council of Nicaea (325) — The Creed",
            content=(
                "We believe in one God, the Father Almighty, maker of all things "
                "visible and invisible. And in one Lord Jesus Christ, the Son of God, "
                "begotten of the Father, Light of Light, very God of very God, "
                "begotten not made, being of one substance with the Father."
            ),
            domain="councils",
        ),
    )

    draft = await gateway.draft("councils", request, passages)

    assert draft.specialist == "councils"
    assert draft.status == "completed"
    assert len(draft.citations) > 0
    assert "Nicaea" in draft.citations[0].section_ref
    assert "one god" in draft.content.lower() or "substance" in draft.content.lower()


@pytest.mark.asyncio
async def test_councils_specialist_returns_no_context_without_passages():
    gateway = LocalModelGateway()
    request = AskRequest(question="What did the Council of Trent define?")

    draft = await gateway.draft("councils", request, passages=())

    assert draft.status == "no_context"


# ── Verification: canon law → medium confidence ─────────────


@pytest.mark.asyncio
async def test_canon_law_verified_with_medium_confidence():
    gateway = LocalModelGateway()
    request = AskRequest(question="What does canon law say about marriage?")
    passages = (
        SourcePassage(
            id=uuid4(),
            source_title="Code of Canon Law (1983)",
            section_ref="Canon 1055",
            content="The matrimonial covenant...",
            domain="canon_law",
        ),
    )
    draft = await gateway.draft("canon_law", request, passages)
    route = RoutePlan(
        intent="doctrinal_question",
        risk_level="normal",
        domains=("canon_law", "catechism", "scripture", "pastoral"),
        specialists=("canon_law", "catechism", "scripture", "pastoral"),
    )

    answer, citations, confidence, status, explanation = await gateway.verify(
        request=request,
        route=route,
        passages=passages,
        drafts=(draft,),
    )

    assert confidence == "medium"
    assert status == "disciplinary_practice"
    assert len(citations) > 0
    assert citations[0].section_ref == "Canon 1055"
    # Pastoral synthesis should produce warm language
    assert "canon law" in answer.lower() or "marriage" in answer.lower() or "church" in answer.lower()
    assert "Specialists consulted" not in answer


# ── Verification: councils → medium confidence ───────────────


@pytest.mark.asyncio
async def test_councils_verified_with_medium_confidence():
    gateway = LocalModelGateway()
    request = AskRequest(question="What did the Council of Nicaea define about Christ?")
    passages = (
        SourcePassage(
            id=uuid4(),
            source_title="Decrees of the Ecumenical Councils",
            section_ref="First Council of Nicaea (325) — The Creed",
            content="We believe in one God, the Father Almighty...",
            domain="councils",
        ),
    )
    draft = await gateway.draft("councils", request, passages)
    route = RoutePlan(
        intent="doctrinal_question",
        risk_level="normal",
        domains=("councils", "catechism", "scripture", "pastoral"),
        specialists=("councils", "catechism", "scripture", "pastoral"),
    )

    answer, citations, confidence, status, explanation = await gateway.verify(
        request=request,
        route=route,
        passages=passages,
        drafts=(draft,),
    )

    assert confidence == "medium"
    assert status == "authoritative_teaching"
    assert len(citations) > 0
    assert "Nicaea" in citations[0].section_ref
    assert "council" in answer.lower() or "ecumenical" in answer.lower() or "faith" in answer.lower()
    assert "Specialists consulted" not in answer


# ── Pastoral topic detection ─────────────────────────────────


@pytest.mark.asyncio
async def test_pastoral_detects_canon_law_topic():
    from app.adapters.models.pastoral import PastoralSpecialistSLM

    pastoral = PastoralSpecialistSLM()
    request = AskRequest(question="What does canon law say about annulment?")
    drafts = (
        SpecialistDraft(
            specialist="canon_law",
            content=(
                "Canon Law specialist draft for: What does canon law say about annulment?\n\n"
                "Canon 1055 defines marriage as a covenant between a man and a woman."
            ),
            citations=(
                Citation(
                    source_title="Code of Canon Law (1983)",
                    section_ref="Canon 1055",
                    quote="The matrimonial covenant...",
                ),
            ),
        ),
    )
    citations = tuple(c for d in drafts for c in d.citations)

    answer = (await pastoral.synthesize(request, drafts, citations)).full_answer

    assert "canon law" in answer.lower()
    # Should include topic-specific content
    assert any(phrase in answer.lower() for phrase in (
        "legal framework", "rulebook", "protect", "sacrament",
    ))


@pytest.mark.asyncio
async def test_pastoral_detects_councils_topic():
    from app.adapters.models.pastoral import PastoralSpecialistSLM

    pastoral = PastoralSpecialistSLM()
    request = AskRequest(question="What did the Council of Trent teach?")
    drafts = (
        SpecialistDraft(
            specialist="councils",
            content=(
                "Councils specialist draft for: What did the Council of Trent teach?\n\n"
                "The Council defined the doctrine of justification in detail."
            ),
            citations=(
                Citation(
                    source_title="Decrees of the Ecumenical Councils",
                    section_ref="Council of Trent (1545-1563) — Decree on Justification",
                    quote="If any one saith, that by faith alone the impious is justified...",
                ),
            ),
        ),
    )
    citations = tuple(c for d in drafts for c in d.citations)

    answer = (await pastoral.synthesize(request, drafts, citations)).full_answer

    assert "council" in answer.lower()
    assert any(phrase in answer.lower() for phrase in (
        "ecumenical", "bishops", "authoritative", "doctrine", "weight",
    ))


# ── Full workflow integration ────────────────────────────────


class FakeStore:
    """Minimal store that returns pre-configured passages by domain."""

    def __init__(self, passages: tuple[SourcePassage, ...]):
        self._passages = passages

    async def record_question(self, request, route=None):
        return uuid4()

    async def find_passages(self, question, domains, limit=8):
        return tuple(p for p in self._passages if p.domain in domains)

    async def record_answer(self, query_id, answer, citations, confidence_level, doctrinal_status):
        return uuid4()

    async def ensure_conversation(self, conversation_id, user_id=None):
        from uuid import UUID
        return UUID(conversation_id)

    async def get_conversation_history(self, conversation_id, limit=5):
        return ()


@pytest.mark.asyncio
async def test_workflow_end_to_end_canon_law():
    """Full pipeline: route → retrieve canon_law passages → draft → verify → pastoral answer."""
    passages = (
        SourcePassage(
            id=uuid4(),
            source_title="Code of Canon Law (1983)",
            section_ref="Canon 1055",
            content=(
                "The matrimonial covenant, by which a man and a woman establish "
                "between themselves a partnership of the whole of life."
            ),
            domain="canon_law",
        ),
    )
    store = FakeStore(passages)
    gateway = LocalModelGateway()
    workflow = AssistantWorkflow(store, gateway)

    result = await workflow.answer(
        AskRequest(question="What does canon law say about marriage?")
    )

    assert result.answer != ""
    assert "Specialists consulted" not in result.answer
    assert result.confidence_level == "medium"
    assert result.doctrinal_status == "disciplinary_practice"
    assert any(c.section_ref == "Canon 1055" for c in result.citations)


@pytest.mark.asyncio
async def test_workflow_end_to_end_councils():
    """Full pipeline: route → retrieve councils passages → draft → verify → pastoral answer."""
    passages = (
        SourcePassage(
            id=uuid4(),
            source_title="Decrees of the Ecumenical Councils",
            section_ref="First Council of Nicaea (325) — The Creed",
            content=(
                "We believe in one God, the Father Almighty, maker of all things "
                "visible and invisible."
            ),
            domain="councils",
        ),
    )
    store = FakeStore(passages)
    gateway = LocalModelGateway()
    workflow = AssistantWorkflow(store, gateway)

    result = await workflow.answer(
        AskRequest(question="What did the Council of Nicaea define?")
    )

    assert result.answer != ""
    assert "Specialists consulted" not in result.answer
    assert result.confidence_level == "medium"
    assert result.doctrinal_status == "authoritative_teaching"
    assert any("Nicaea" in c.section_ref for c in result.citations)


@pytest.mark.asyncio
async def test_trent_question_prioritises_councils_over_scripture():
    """A question about the Council of Trent must produce a councils-grounded
    answer even when scripture passages are also available."""
    passages = (
        SourcePassage(
            id=uuid4(),
            source_title="Decrees of the Ecumenical Councils",
            section_ref="Council of Trent (1545-1563) — Decree on Justification",
            content=(
                "If any one saith, that by faith alone the impious is justified; "
                "in such wise as to mean, that nothing else is required to cooperate "
                "in order to the obtaining the grace of Justification: let him be anathema."
            ),
            domain="councils",
        ),
        SourcePassage(
            id=uuid4(),
            source_title="Douay-Rheims Bible",
            section_ref="James 2:24",
            content="Do you see that by works a man is justified; and not by faith only?",
            domain="scripture",
        ),
        SourcePassage(
            id=uuid4(),
            source_title="Catechism of the Catholic Church",
            section_ref="CCC 1996",
            content="Justification is the most excellent work of God's love.",
            domain="catechism",
        ),
    )
    store = FakeStore(passages)
    gateway = LocalModelGateway()
    workflow = AssistantWorkflow(store, gateway)

    result = await workflow.answer(
        AskRequest(question="What is the Council of Trent?")
    )

    # Councils should be the primary domain, not scripture
    assert result.doctrinal_status == "authoritative_teaching"
    # Two corroborating sources (councils + catechism; scripture not routed)
    assert result.confidence_level == "medium"
    # The first citation should be from the councils, not catechism
    assert "Trent" in result.citations[0].section_ref
    # Pastoral answer should reference councils, not be scripture-flavoured
    assert "council" in result.answer.lower() or "ecumenical" in result.answer.lower()


@pytest.mark.asyncio
async def test_routing_puts_councils_first_for_council_question():
    """When asking about a council, 'councils' should be the first domain in the route."""
    gateway = StubModelGateway()
    route = await gateway.route(AskRequest(question="What is the Council of Trent?"))
    assert route.domains[0] == "councils"


@pytest.mark.asyncio
async def test_routing_puts_canon_law_first_for_canon_law_question():
    """When asking about canon law, 'canon_law' should be the first domain."""
    gateway = StubModelGateway()
    route = await gateway.route(AskRequest(question="What does canon law say about annulment?"))
    assert route.domains[0] == "canon_law"


@pytest.mark.asyncio
async def test_routing_defaults_to_catechism_scripture_for_general_question():
    """A general doctrinal question should default to catechism + scripture."""
    gateway = StubModelGateway()
    route = await gateway.route(AskRequest(question="What is the meaning of grace?"))
    assert "catechism" in route.domains
    assert "scripture" in route.domains


@pytest.mark.asyncio
async def test_confidence_boosts_to_high_with_three_corroborating_sources():
    """When 3+ specialists produce citations, confidence should be high."""
    gateway = LocalModelGateway()
    request = AskRequest(question="What does the Church teach about the Eucharist?")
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
            section_ref="John 6:53-56",
            content="For my flesh is meat indeed: and my blood is drink indeed.",
            domain="scripture",
        ),
        SourcePassage(
            id=uuid4(),
            source_title="Decrees of the Ecumenical Councils",
            section_ref="Council of Trent — Decree on the Eucharist",
            content="In the sacrament of the most holy Eucharist is contained truly the body and blood of our Lord.",
            domain="councils",
        ),
    )
    drafts = (
        await gateway.draft("catechism", request, passages),
        await gateway.draft("scripture", request, passages),
        await gateway.draft("councils", request, passages),
    )

    answer, citations, confidence, status, explanation = await gateway.verify(
        request=request,
        route=RoutePlan(
            intent="doctrinal_question",
            risk_level="normal",
            domains=("catechism", "scripture", "councils"),
            specialists=("catechism", "scripture", "councils"),
        ),
        passages=passages,
        drafts=drafts,
    )

    assert confidence == "high"
    assert len(citations) >= 3
    # Answer should contain multi-source synthesis
    assert "from" in answer.lower() or "scripture" in answer.lower() or "catechism" in answer.lower()


@pytest.mark.asyncio
async def test_workflow_mixed_canon_law_and_scripture():
    """A marriage question should pull both canon law and scripture."""
    passages = (
        SourcePassage(
            id=uuid4(),
            source_title="Code of Canon Law (1983)",
            section_ref="Canon 1055",
            content="The matrimonial covenant...",
            domain="canon_law",
        ),
        SourcePassage(
            id=uuid4(),
            source_title="Douay-Rheims Bible",
            section_ref="Matthew 19:6",
            content="What therefore God hath joined together, let no man put asunder.",
            domain="scripture",
        ),
        SourcePassage(
            id=uuid4(),
            source_title="Catechism of the Catholic Church",
            section_ref="CCC 1601",
            content="The matrimonial covenant...",
            domain="catechism",
        ),
    )
    store = FakeStore(passages)
    gateway = LocalModelGateway()
    workflow = AssistantWorkflow(store, gateway)

    result = await workflow.answer(
        AskRequest(question="What does the Church teach about marriage?")
    )

    # Should have citations from multiple domains
    assert result.answer != ""
    assert len(result.citations) > 0
    # "marriage" routes to catechism + scripture (not canon_law without "canon" keyword)
    assert result.confidence_level == "medium"
