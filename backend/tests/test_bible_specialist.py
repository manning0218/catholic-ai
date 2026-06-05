from __future__ import annotations

from uuid import uuid4

import pytest

from app.adapters.models.bible import BibleSpecialistSLM
from app.assistant.types import AskRequest, SourcePassage


@pytest.mark.asyncio
async def test_bible_specialist_uses_scripture_passages_for_eucharist_question():
    specialist = BibleSpecialistSLM()
    passages = (
        SourcePassage(
            id=uuid4(),
            source_title="Douay-Rheims Bible",
            section_ref="John 6:53-56",
            content=(
                "Except you eat the flesh of the Son of man, and drink his blood, "
                "you shall not have life in you."
            ),
            domain="scripture",
        ),
        SourcePassage(
            id=uuid4(),
            source_title="Douay-Rheims Bible",
            section_ref="Matthew 16:18-19",
            content="Thou art Peter; and upon this rock I will build my church.",
            domain="scripture",
        ),
    )

    draft = await specialist.draft(
        AskRequest(question="What does the Bible say about the Eucharist?"),
        passages,
    )

    assert draft.specialist == "scripture"
    assert draft.status == "completed"
    assert "eucharistic" in draft.content
    assert draft.citations[0].section_ref == "John 6:53-56"


@pytest.mark.asyncio
async def test_bible_specialist_returns_no_context_without_scripture():
    specialist = BibleSpecialistSLM()

    draft = await specialist.draft(
        AskRequest(question="What does the Bible say about the Eucharist?"),
        (),
    )

    assert draft.status == "no_context"
    assert draft.citations == ()
