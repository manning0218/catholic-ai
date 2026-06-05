from __future__ import annotations

from pathlib import Path

from scripts.import_church_fathers import Source, chunk_text, strip_gutenberg_boilerplate


def test_strip_gutenberg_boilerplate_keeps_only_ebook_body():
    text = "\n".join(
        (
            "header",
            "*** START OF THE PROJECT GUTENBERG EBOOK TEST ***",
            "Body paragraph.",
            "*** END OF THE PROJECT GUTENBERG EBOOK TEST ***",
            "footer",
        )
    )

    assert strip_gutenberg_boilerplate(text) == "Body paragraph."


def test_chunk_text_groups_paragraphs_under_detected_headings(tmp_path: Path):
    source_path = tmp_path / "fathers.txt"
    source_path.write_text(
        "\n".join(
            (
                "*** START OF THE PROJECT GUTENBERG EBOOK TEST ***",
                "THE EPISTLE OF IGNATIUS TO THE SMYRNAEANS",
                "",
                "Ignatius, who is also called Theophorus, writes to the church.",
                "",
                "Wherever the bishop shall appear, there let the multitude also be.",
                "",
                "THE MARTYRDOM OF POLYCARP",
                "",
                "The church of God which sojourns at Smyrna writes concerning Polycarp.",
                "*** END OF THE PROJECT GUTENBERG EBOOK TEST ***",
            )
        ),
        encoding="utf-8",
    )
    source = Source(
        title="The Writings of the Apostolic Fathers",
        author="Test Editor",
        language="en",
        source_type="church_fathers",
        canonical_ref="Ante-Nicene Christian Library, vol. 1",
        url="https://www.gutenberg.org/ebooks/77576",
        download_url=None,
        local_path=source_path,
        rights_status="public_domain",
        rights_notes=None,
        metadata={"source": "Project Gutenberg", "ebook": 77576},
    )

    chunks = chunk_text(source, chunk_words=20)

    assert [chunk.section_ref for chunk in chunks] == [
        "The Epistle Of Ignatius To The Smyrnaeans",
        "The Epistle Of Ignatius To The Smyrnaeans",
        "The Martyrdom Of Polycarp",
    ]
    assert chunks[0].title_path == [
        "Church Fathers",
        "The Writings of the Apostolic Fathers",
        "The Epistle Of Ignatius To The Smyrnaeans",
    ]
    assert chunks[0].metadata["ebook"] == 77576
