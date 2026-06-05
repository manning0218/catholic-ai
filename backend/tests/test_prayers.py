"""Tests for prayer text recognition and response."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.adapters.models.local_gateway import LocalModelGateway
from app.adapters.models.pastoral import PastoralSpecialistSLM, _match_prayer
from app.assistant.types import AskRequest, Citation, SourcePassage, SpecialistDraft


# ── Prayer matching ──────────────────────────────────────────


def test_match_apostles_creed():
    result = _match_prayer("what is the apostles creed")
    assert result is not None
    title, text, _ = result
    assert title == "The Apostles' Creed"
    assert "I believe in God" in text
    assert "life everlasting" in text


def test_match_nicene_creed():
    result = _match_prayer("what is the nicene creed")
    assert result is not None
    assert "consubstantial" in result[1]


def test_match_hail_mary():
    result = _match_prayer("how do you pray the hail mary")
    assert result is not None
    assert "full of grace" in result[1]


def test_match_our_father():
    result = _match_prayer("what is the lord's prayer")
    assert result is not None
    assert "Our Father" in result[1]


def test_match_glory_be():
    result = _match_prayer("what is the glory be")
    assert result is not None
    assert "Glory be to the Father" in result[1]


def test_match_act_of_contrition():
    result = _match_prayer("what is the act of contrition")
    assert result is not None
    assert "heartily sorry" in result[1]


def test_match_hail_holy_queen():
    result = _match_prayer("recite the salve regina")
    assert result is not None
    assert "Mother of mercy" in result[1]


def test_match_memorare():
    result = _match_prayer("what is the memorare")
    assert result is not None
    assert "gracious Virgin Mary" in result[1]


def test_match_angelus():
    result = _match_prayer("how do you say the angelus")
    assert result is not None
    assert "Angel of the Lord" in result[1]


def test_match_st_michael():
    result = _match_prayer("what is the prayer to saint michael")
    assert result is not None
    assert "defend us in battle" in result[1]


def test_match_fatima_prayer():
    result = _match_prayer("what is the fatima prayer")
    assert result is not None
    assert "forgive us our sins" in result[1]


# ── New prayers ───────────────────────────────────────────────


def test_match_sign_of_the_cross():
    result = _match_prayer("what is the sign of the cross")
    assert result is not None
    assert "In the name of the Father" in result[1]


def test_match_grace_before_meals():
    result = _match_prayer("what is the grace before meals")
    assert result is not None
    assert "Bless us, O Lord" in result[1]


def test_match_guardian_angel():
    result = _match_prayer("what is the guardian angel prayer")
    assert result is not None
    assert "Angel of God" in result[1]


def test_match_morning_offering():
    result = _match_prayer("what is the morning offering")
    assert result is not None
    assert "prayers, works, joys" in result[1]


def test_match_eternal_rest():
    result = _match_prayer("what is the eternal rest prayer")
    assert result is not None
    assert "Eternal rest grant" in result[1]


def test_match_anima_christi():
    result = _match_prayer("what is the anima christi")
    assert result is not None
    assert "Soul of Christ" in result[1]


def test_match_divine_mercy_chaplet():
    result = _match_prayer("how do you pray the divine mercy chaplet")
    assert result is not None
    assert "Body and Blood" in result[1]


def test_match_prayer_of_st_francis():
    result = _match_prayer("what is the prayer of st francis")
    assert result is not None
    assert "instrument of Your peace" in result[1]


def test_match_come_holy_spirit():
    result = _match_prayer("what is the come holy spirit prayer")
    assert result is not None
    assert "fill the hearts" in result[1]


def test_match_act_of_faith():
    result = _match_prayer("what is the act of faith")
    assert result is not None
    assert "I firmly believe" in result[1]


def test_match_act_of_hope():
    result = _match_prayer("what is the act of hope")
    assert result is not None
    assert "infinite goodness" in result[1]


def test_match_act_of_charity():
    result = _match_prayer("what is the act of charity")
    assert result is not None
    assert "I love Thee above all things" in result[1]


def test_match_magnificat():
    result = _match_prayer("what is the magnificat")
    assert result is not None
    assert "My soul magnifies the Lord" in result[1]


def test_match_benedictus():
    result = _match_prayer("what is the benedictus")
    assert result is not None
    assert "Blessed be the Lord" in result[1]


def test_match_nunc_dimittis():
    result = _match_prayer("what is the nunc dimittis")
    assert result is not None
    assert "let Your servant go in peace" in result[1]


def test_match_te_deum():
    result = _match_prayer("what is the te deum")
    assert result is not None
    assert "We praise Thee, O God" in result[1]


# ── Rosary ───────────────────────────────────────────────────


def test_match_rosary():
    result = _match_prayer("how do you pray the rosary")
    assert result is not None
    assert "How to Pray the Rosary" in result[0]


def test_rosary_has_structure():
    result = _match_prayer("what is the rosary")
    assert result is not None
    _, text, _ = result
    assert "Apostles' Creed" in text
    assert "Our Father" in text
    assert "Hail Mary" in text
    assert "Glory Be" in text


def test_rosary_has_all_mysteries():
    result = _match_prayer("how do you say the rosary")
    assert result is not None
    _, text, _ = result
    assert "Joyful Mysteries" in text
    assert "Sorrowful Mysteries" in text
    assert "Glorious Mysteries" in text
    assert "Luminous Mysteries" in text
    assert "The Annunciation" in text
    assert "The Crucifixion" in text
    assert "The Resurrection" in text
    assert "The Institution of the Eucharist" in text


def test_rosary_has_day_assignments():
    result = _match_prayer("what is the rosary")
    assert result is not None
    _, text, _ = result
    assert "Monday" in text
    assert "Thursday" in text
    assert "Friday" in text


def test_match_stations_of_the_cross():
    result = _match_prayer("what are the stations of the cross")
    assert result is not None
    _, text, _ = result
    assert "condemned to death" in text
    assert "nailed to the Cross" in text
    assert "laid in the tomb" in text


# ── No false positives ───────────────────────────────────────


def test_no_match_doctrinal_question_about_creed():
    """A doctrinal question that mentions the creed should NOT trigger prayer text."""
    result = _match_prayer("why do catholics say the nicene creed at mass")
    assert result is None


def test_no_match_general_question():
    result = _match_prayer("what does the church teach about prayer")
    assert result is None


def test_no_match_unrelated():
    result = _match_prayer("what is the eucharist")
    assert result is None


# ── Full synthesis ───────────────────────────────────────────


@pytest.mark.asyncio
async def test_synthesize_returns_apostles_creed_text():
    pastoral = PastoralSpecialistSLM()
    request = AskRequest(question="What is the Apostles' Creed?")
    drafts = (
        SpecialistDraft(
            specialist="catechism",
            content=(
                "Catechism specialist draft for: What is the Apostles' Creed?\n\n"
                "The strongest retrieved catechism grounding is: CCC 194.\n\n"
                "Retrieved Catechism:\n"
                "- CCC 194: The Apostles' Creed is a faithful summary of the Apostles' faith."
            ),
            citations=(
                Citation(
                    source_title="Catechism of the Catholic Church",
                    section_ref="CCC 194",
                    quote="The Apostles' Creed is a faithful summary...",
                ),
            ),
        ),
    )
    citations = tuple(c for d in drafts for c in d.citations)

    answer = (await pastoral.synthesize(request, drafts, citations)).full_answer

    assert "I believe in God" in answer
    assert "life everlasting" in answer
    assert "The Apostles' Creed" in answer
    # Should also include the context blurb
    assert "summary" in answer.lower() or "baptism" in answer.lower()


@pytest.mark.asyncio
async def test_synthesize_returns_prayer_even_without_passages():
    """A prayer request should work even if no specialist found relevant passages."""
    pastoral = PastoralSpecialistSLM()
    request = AskRequest(question="What is the Hail Mary?")
    # No completed drafts — specialists found nothing
    drafts: tuple[SpecialistDraft, ...] = ()
    citations: tuple[Citation, ...] = ()

    answer = (await pastoral.synthesize(request, drafts, citations)).full_answer

    assert "Hail Mary, full of grace" in answer
    assert "Mother of God" in answer


@pytest.mark.asyncio
async def test_gateway_end_to_end_prayer():
    """Full gateway pipeline for a prayer request."""
    gateway = LocalModelGateway()
    request = AskRequest(question="What is the Our Father?")
    passages = (
        SourcePassage(
            id=uuid4(),
            source_title="Catechism of the Catholic Church",
            section_ref="CCC 2761",
            content="The Lord's Prayer is the summary of the whole Gospel.",
            domain="catechism",
        ),
    )
    draft = await gateway.draft("catechism", request, passages)
    from app.assistant.types import RoutePlan

    answer, citations, confidence, status, explanation = await gateway.verify(
        request=request,
        route=RoutePlan(
            intent="doctrinal_question",
            risk_level="normal",
            domains=("catechism", "scripture", "pastoral"),
            specialists=("catechism", "scripture", "pastoral"),
        ),
        passages=passages,
        drafts=(draft,),
    )

    assert "Our Father, who art in heaven" in answer
    assert "hallowed be Thy name" in answer
