from __future__ import annotations

from uuid import uuid4

import pytest

from app.adapters.models.local_gateway import LocalModelGateway
from app.assistant.types import AskRequest, RoutePlan, SourcePassage


@pytest.mark.asyncio
async def test_local_gateway_verifies_with_pastoral_scripture_answer():
    gateway = LocalModelGateway()
    request = AskRequest(question="What does the Bible say about the Eucharist?")
    passages = (
        SourcePassage(
            id=uuid4(),
            source_title="Douay-Rheims Bible",
            section_ref="John 6:53-56",
            content="For my flesh is meat indeed: and my blood is drink indeed.",
            domain="scripture",
        ),
    )
    draft = await gateway.draft("scripture", request, passages)

    answer, citations, confidence, status, explanation = await gateway.verify(
        request=request,
        route=RoutePlan.default(),
        passages=passages,
        drafts=(draft,),
    )

    assert citations[0].section_ref == "John 6:53-56"
    assert confidence == "medium"
    assert status == "pastoral_guidance"
    # Pastoral specialist should produce warm, accessible language
    assert "eucharist" in answer.lower() or "body" in answer.lower() or "bread" in answer.lower()
    assert "Specialists consulted" not in answer


@pytest.mark.asyncio
async def test_local_gateway_produces_pastoral_answer_with_multiple_sources():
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
            source_title="The Writings of the Apostolic Fathers",
            section_ref="The Epistle Of Ignatius To The Smyrnaeans",
            content="They abstain from the Eucharist and from prayer.",
            domain="church_fathers",
        ),
    )
    drafts = (
        await gateway.draft("catechism", request, passages),
        await gateway.draft("scripture", request, passages),
        await gateway.draft("church_fathers", request, passages),
    )

    answer, citations, confidence, status, explanation = await gateway.verify(
        request=request,
        route=RoutePlan(
            intent="doctrinal_question",
            risk_level="normal",
            domains=("catechism", "scripture", "church_fathers"),
            specialists=("catechism", "scripture", "church_fathers"),
        ),
        passages=passages,
        drafts=drafts,
    )

    assert citations[0].section_ref == "CCC 1324"
    assert {citation.section_ref for citation in citations} >= {
        "CCC 1324",
        "John 6:53-56",
        "The Epistle Of Ignatius To The Smyrnaeans",
    }
    # Three corroborating sources should boost confidence to high
    assert confidence == "high"
    assert status == "pastoral_guidance"
    # Pastoral language should be warm and accessible
    assert "question" in answer.lower() or "eucharist" in answer.lower()


@pytest.mark.asyncio
async def test_pastoral_specialist_synthesizes_accessible_language():
    gateway = LocalModelGateway()
    request = AskRequest(question="Why do Catholics confess sins to a priest?")
    passages = (
        SourcePassage(
            id=uuid4(),
            source_title="Douay-Rheims Bible",
            section_ref="John 20:21-23",
            content=(
                "He said therefore to them again: Peace be to you. As the Father "
                "hath sent me, I also send you. When he had said this, he breathed "
                "on them; and he said to them: Receive ye the Holy Ghost. Whose sins "
                "you shall forgive, they are forgiven them; and whose sins you shall "
                "retain, they are retained."
            ),
            domain="scripture",
        ),
    )
    draft = await gateway.draft("scripture", request, passages)

    answer, citations, confidence, status, explanation = await gateway.verify(
        request=request,
        route=RoutePlan.default(),
        passages=passages,
        drafts=(draft,),
    )

    assert status == "pastoral_guidance"
    # Should use everyday language about confession
    assert "confession" in answer.lower() or "reconciliation" in answer.lower() or "forgive" in answer.lower()
    assert citations[0].section_ref == "John 20:21-23"


@pytest.mark.asyncio
async def test_pastoral_follow_up_produces_different_response():
    from app.adapters.models.pastoral import PastoralSpecialistSLM
    from app.assistant.types import Citation, ConversationTurn, SpecialistDraft

    pastoral = PastoralSpecialistSLM()
    request_initial = AskRequest(question="What does the Church teach about the Eucharist?")
    drafts = (
        SpecialistDraft(
            specialist="catechism",
            content=(
                "Catechism specialist draft for: What does the Church teach about the Eucharist?\n\n"
                "The Eucharist is the source and summit of the Christian life."
            ),
            citations=(
                Citation(
                    source_title="Catechism of the Catholic Church",
                    section_ref="CCC 1324",
                    quote="The Eucharist is the source and summit of the Christian life.",
                ),
            ),
        ),
    )
    citations = tuple(c for d in drafts for c in d.citations)

    # First answer with no history
    first_answer = (await pastoral.synthesize(request_initial, drafts, citations, history=())).full_answer

    # Follow-up with history
    history = (
        ConversationTurn(
            question="What does the Church teach about the Eucharist?",
            answer=first_answer,
            doctrinal_status="pastoral_guidance",
        ),
    )
    request_followup = AskRequest(question="Can you explain what you mean by that?")
    followup_answer = (await pastoral.synthesize(request_followup, drafts, citations, history=history)).full_answer

    # The follow-up should NOT repeat the same intro
    assert first_answer != followup_answer
    assert "Great question!" not in followup_answer
    # It should use a follow-up connector instead
    assert any(phrase in followup_answer.lower() for phrase in (
        "let me", "put it another way", "clarify", "to be clearer", "explain",
    ))


@pytest.mark.asyncio
async def test_pastoral_follow_up_deepens_on_tell_me_more():
    from app.adapters.models.pastoral import PastoralSpecialistSLM
    from app.assistant.types import Citation, ConversationTurn, SpecialistDraft

    pastoral = PastoralSpecialistSLM()
    drafts = (
        SpecialistDraft(
            specialist="scripture",
            content=(
                "Bible specialist draft for: Tell me more\n\n"
                "The strongest retrieved biblical grounding is eucharistic.\n\n"
                "Retrieved Scripture:\n"
                "- John 6:53-56: For my flesh is meat indeed"
            ),
            citations=(
                Citation(
                    source_title="Douay-Rheims Bible",
                    section_ref="John 6:53-56",
                    quote="For my flesh is meat indeed",
                ),
            ),
        ),
    )
    citations = tuple(c for d in drafts for c in d.citations)
    history = (
        ConversationTurn(
            question="What is the Eucharist?",
            answer="The Eucharist is at the very heart of Catholic life...",
            doctrinal_status="pastoral_guidance",
        ),
    )

    request = AskRequest(question="Tell me more about that")
    answer = (await pastoral.synthesize(request, drafts, citations, history=history)).full_answer

    # Should detect "tell me more" as a deepening follow-up
    assert any(phrase in answer.lower() for phrase in (
        "going deeper", "building on", "more to this", "there's more",
    ))


@pytest.mark.asyncio
async def test_pastoral_specialist_handles_mary_topic():
    from app.adapters.models.pastoral import PastoralSpecialistSLM
    from app.assistant.types import Citation, SpecialistDraft

    pastoral = PastoralSpecialistSLM()
    request = AskRequest(question="Why do Catholics pray to Mary?")
    drafts = (
        SpecialistDraft(
            specialist="scripture",
            content=(
                "Bible specialist draft for: Why do Catholics pray to Mary?\n\n"
                "The strongest retrieved biblical grounding concerns Mary's "
                "grace-filled vocation and blessedness, especially: Luke 1:28.\n\n"
                "Retrieved Scripture:\n"
                "- Luke 1:28: Hail, full of grace, the Lord is with thee"
            ),
            citations=(
                Citation(
                    source_title="Douay-Rheims Bible",
                    section_ref="Luke 1:28",
                    quote="Hail, full of grace, the Lord is with thee",
                ),
            ),
        ),
    )
    citations = tuple(c for d in drafts for c in d.citations)

    answer = (await pastoral.synthesize(request, drafts, citations)).full_answer

    assert "mary" in answer.lower()
    assert "pray" in answer.lower() or "honor" in answer.lower()
    # Should be warm and inviting, not academic
    assert "hail mary" in answer.lower() or "mother" in answer.lower()
