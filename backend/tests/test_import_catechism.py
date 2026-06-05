from __future__ import annotations

import json
from pathlib import Path

from scripts.import_catechism import Source, parse_catechism, parse_numbered_paragraph


def test_parse_numbered_paragraph_extracts_ccc_number_and_text():
    paragraph = {
        "elements": [
            {"type": "ref-ccc", "ref_number": 1324},
            {"type": "text", "text": "The Eucharist is the source and summit "},
            {"type": "spacer"},
            {"type": "text", "text": "of the Christian life."},
            {"type": "ref", "number": 136},
        ]
    }

    assert parse_numbered_paragraph(paragraph) == (
        1324,
        "The Eucharist is the source and summit of the Christian life.",
    )


def test_parse_catechism_keeps_paragraph_refs_and_title_paths(tmp_path: Path):
    source_path = tmp_path / "ccc.json"
    source_path.write_text(
        json.dumps(
            {
                "toc_link_tree": [
                    {
                        "id": "toc-1",
                        "children": [
                            {"id": "toc-2", "children": []},
                        ],
                    }
                ],
                "toc_nodes": {
                    "toc-1": {
                        "id": "toc-1",
                        "indent_level": 1,
                        "text": "PART TWO",
                        "link": "https://example.test/part-two",
                    },
                    "toc-2": {
                        "id": "toc-2",
                        "indent_level": 2,
                        "text": "Article 3 The Sacrament Of The Eucharist",
                        "link": "https://example.test/eucharist",
                    },
                },
                "page_nodes": {
                    "toc-2": {
                        "id": "toc-2",
                        "paragraphs": [
                            {
                                "elements": [
                                    {
                                        "type": "text",
                                        "text": "Article heading",
                                        "attrs": {"b": True},
                                    }
                                ],
                                "attrs": {},
                            },
                            {
                                "elements": [
                                    {"type": "ref-ccc", "ref_number": 1324},
                                    {
                                        "type": "text",
                                        "text": "The Eucharist is the source and summit.",
                                    },
                                ],
                                "attrs": {},
                            },
                        ],
                    }
                },
                "ccc_refs": {},
                "meta": {"version": "test"},
            }
        ),
        encoding="utf-8",
    )
    source = Source(
        title="Catechism of the Catholic Church",
        author="Catholic Church",
        language="en",
        source_type="catechism",
        canonical_ref="CCC",
        url="https://www.vatican.va/archive/ENG0015/_INDEX.HTM",
        download_url=None,
        local_path=source_path,
        rights_status="local_use",
        rights_notes=None,
        metadata={},
    )

    paragraphs = parse_catechism(source)

    assert len(paragraphs) == 1
    assert paragraphs[0].section_ref == "CCC 1324"
    assert paragraphs[0].title_path == [
        "Catechism",
        "PART TWO",
        "Article 3 The Sacrament Of The Eucharist",
    ]
    assert paragraphs[0].url == "https://example.test/eucharist"
