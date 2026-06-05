from __future__ import annotations

import json
from pathlib import Path

from scripts.import_councils import Source, parse_councils, _era_label


def test_parse_councils_extracts_chunks_from_json(tmp_path: Path):
    data_file = tmp_path / "councils.json"
    data_file.write_text(
        json.dumps(
            {
                "source": "Test",
                "title": "Decrees of the Ecumenical Councils",
                "section_count": 2,
                "sections": [
                    {
                        "council": "First Council of Nicaea (325)",
                        "era": "early",
                        "heading": "The Creed",
                        "content": (
                            "We believe in one God, the Father Almighty, maker of all things "
                            "visible and invisible. And in one Lord Jesus Christ, the Son of God."
                        ),
                        "page_url": "https://example.com/nicaea",
                    },
                    {
                        "council": "Council of Trent (1545-1563)",
                        "era": "counter_reformation",
                        "heading": "Decree on Justification",
                        "content": (
                            "If any one saith, that by faith alone the impious is justified; "
                            "in such wise as to mean, that nothing else is required to cooperate "
                            "in order to the obtaining the grace of Justification: let him be anathema."
                        ),
                        "page_url": "https://example.com/trent",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    source = Source(
        title="Decrees of the Ecumenical Councils",
        author="Catholic Church",
        language="en",
        source_type="councils",
        canonical_ref="Ecumenical Councils",
        url="https://www.papalencyclicals.net/councils/",
        download_url=None,
        local_path=data_file,
        rights_status="local_use",
        rights_notes=None,
        metadata={},
    )

    chunks = parse_councils(source)

    assert len(chunks) == 2

    nicaea = chunks[0]
    assert nicaea.section_ref == "First Council of Nicaea (325) — The Creed"
    assert "one God" in nicaea.content
    assert nicaea.title_path == [
        "Councils",
        "Early Councils (325–870)",
        "First Council of Nicaea (325)",
        "The Creed",
    ]

    trent = chunks[1]
    assert trent.section_ref == "Council of Trent (1545-1563) — Decree on Justification"
    assert "anathema" in trent.content
    assert trent.title_path == [
        "Councils",
        "Counter-Reformation (1545–1563)",
        "Council of Trent (1545-1563)",
        "Decree on Justification",
    ]


def test_era_label_mapping():
    assert _era_label("early") == "Early Councils (325–870)"
    assert _era_label("medieval") == "Medieval Councils (1123–1449)"
    assert _era_label("counter_reformation") == "Counter-Reformation (1545–1563)"
    assert _era_label("modern") == "Modern Councils (1869–1965)"
    assert _era_label("unknown") == "Ecumenical Councils"


def test_token_count():
    from scripts.import_councils import CouncilChunk

    chunk = CouncilChunk(
        chunk_index=1,
        section_ref="Test",
        title_path=["Councils"],
        content="We believe in one God the Father Almighty.",
        metadata={},
    )
    assert chunk.token_count == 8
