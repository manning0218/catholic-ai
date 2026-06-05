from __future__ import annotations

import json
from pathlib import Path

from scripts.import_canon_law import Source, parse_canons


def test_parse_canons_extracts_chunks_from_json(tmp_path: Path):
    data_file = tmp_path / "cic_1983.json"
    data_file.write_text(
        json.dumps(
            {
                "source": "Vatican Archives",
                "title": "Code of Canon Law (1983)",
                "canon_count": 3,
                "canons": [
                    {
                        "number": 1,
                        "text": "The canons of this Code regard only the Latin Church.",
                        "book": "Book I: General Norms",
                        "part": None,
                        "title": "Title I: Ecclesiastical Laws",
                        "chapter": None,
                        "page_url": "https://example.com/can1",
                    },
                    {
                        "number": 1055,
                        "text": (
                            "The matrimonial covenant, by which a man and a woman establish "
                            "between themselves a partnership of the whole of life and which "
                            "is ordered by its nature to the good of the spouses and the "
                            "procreation and education of offspring, has been raised by "
                            "Christ the Lord to the dignity of a sacrament."
                        ),
                        "book": "Book IV: The Sanctifying Function of the Church",
                        "part": "Part I: The Sacraments",
                        "title": "Title VII: Marriage",
                        "chapter": "Chapter I",
                        "page_url": "https://example.com/can1055",
                    },
                    {
                        "number": 1752,
                        "text": (
                            "In cases of transfer the prescripts of canon 1747 are to be "
                            "applied, always observing canonical equity and keeping in mind "
                            "the salvation of souls, which must always be the supreme law "
                            "in the Church."
                        ),
                        "book": "Book VII: Processes",
                        "part": None,
                        "title": None,
                        "chapter": None,
                        "page_url": "https://example.com/can1752",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    source = Source(
        title="Code of Canon Law (1983)",
        author="Catholic Church",
        language="en",
        source_type="canon_law",
        canonical_ref="CIC 1983",
        url="https://www.vatican.va/archive/cod-iuris-canonici/cic_index_en.html",
        download_url=None,
        local_path=data_file,
        rights_status="local_use",
        rights_notes=None,
        metadata={"source": "Vatican Archives"},
    )

    chunks = parse_canons(source)

    assert len(chunks) == 3
    assert chunks[0].section_ref == "Canon 1"
    assert chunks[0].canon_number == 1
    assert "Latin Church" in chunks[0].content
    assert chunks[0].title_path == [
        "Canon Law",
        "Book I: General Norms",
        "Title I: Ecclesiastical Laws",
    ]

    assert chunks[1].section_ref == "Canon 1055"
    assert chunks[1].canon_number == 1055
    assert "matrimonial covenant" in chunks[1].content
    assert chunks[1].title_path == [
        "Canon Law",
        "Book IV: The Sanctifying Function of the Church",
        "Part I: The Sacraments",
        "Title VII: Marriage",
        "Chapter I",
    ]

    assert chunks[2].section_ref == "Canon 1752"
    assert "salvation of souls" in chunks[2].content


def test_parse_canons_sorted_by_canon_number(tmp_path: Path):
    data_file = tmp_path / "cic.json"
    data_file.write_text(
        json.dumps(
            {
                "canons": [
                    {"number": 100, "text": "Second", "book": "B", "part": None, "title": None, "chapter": None, "page_url": ""},
                    {"number": 1, "text": "First", "book": "A", "part": None, "title": None, "chapter": None, "page_url": ""},
                    {"number": 500, "text": "Third", "book": "C", "part": None, "title": None, "chapter": None, "page_url": ""},
                ]
            }
        ),
        encoding="utf-8",
    )
    source = Source(
        title="CIC Test",
        author=None,
        language="en",
        source_type="canon_law",
        canonical_ref=None,
        url="https://example.com",
        download_url=None,
        local_path=data_file,
        rights_status="local_use",
        rights_notes=None,
        metadata={},
    )

    chunks = parse_canons(source)
    assert [c.canon_number for c in chunks] == [1, 100, 500]


def test_token_count():
    from scripts.import_canon_law import CanonChunk

    chunk = CanonChunk(
        chunk_index=1,
        canon_number=1,
        section_ref="Canon 1",
        title_path=["Canon Law"],
        content="The canons of this Code regard only the Latin Church.",
        metadata={},
    )
    assert chunk.token_count == 10
