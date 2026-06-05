from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

import asyncpg


CHAPTER_RE = re.compile(r"^([A-Za-z0-9 ,.'-]+) Chapter ([0-9]+)$")
VERSE_RE = re.compile(r"^([0-9]+):([0-9]+)\.\s*(.*)$")


@dataclass(frozen=True)
class Verse:
    book: str
    chapter: int
    verse: int
    text: str

    @property
    def section_ref(self) -> str:
        return f"{self.book} {self.chapter}:{self.verse}"

    @property
    def title_path(self) -> list[str]:
        testament = "New Testament" if self.book in NEW_TESTAMENT_BOOKS else "Old Testament"
        return [testament, self.book, f"Chapter {self.chapter}"]


NEW_TESTAMENT_BOOKS = {
    "Matthew",
    "Mark",
    "Luke",
    "John",
    "Acts",
    "Romans",
    "1 Corinthians",
    "2 Corinthians",
    "Galatians",
    "Ephesians",
    "Philippians",
    "Colossians",
    "1 Thessalonians",
    "2 Thessalonians",
    "1 Timothy",
    "2 Timothy",
    "Titus",
    "Philemon",
    "Hebrews",
    "James",
    "1 Peter",
    "2 Peter",
    "1 John",
    "2 John",
    "3 John",
    "Jude",
    "Apocalypse",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Project Gutenberg Douay-Rheims Bible")
    parser.add_argument(
        "--source",
        default="data/douay-rheims/pg8300_douay_rheims.txt",
        help="Path to the Project Gutenberg text file, relative to backend/",
    )
    parser.add_argument(
        "--database-url",
        default=os.getenv(
            "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/catholic_ai"
        ),
        help="Postgres URL. SQLAlchemy '+asyncpg' URLs are accepted.",
    )
    args = parser.parse_args()

    source = Path(args.source)
    if not source.is_absolute():
        source = Path.cwd() / source

    verses = parse_douay_rheims(source)
    asyncio.run(import_verses(normalize_database_url(args.database_url), verses))
    print(f"Imported {len(verses)} Douay-Rheims verses from {source}")


def parse_douay_rheims(path: Path) -> list[Verse]:
    verses: list[Verse] = []
    current_book: str | None = None
    current_chapter: int | None = None
    current_verse: int | None = None
    current_text: list[str] = []
    in_body = False

    def flush() -> None:
        nonlocal current_verse, current_text
        if current_book is None or current_chapter is None or current_verse is None:
            current_text = []
            return
        text = " ".join(part.strip() for part in current_text if part.strip())
        if text:
            verses.append(Verse(current_book, current_chapter, current_verse, text))
        current_verse = None
        current_text = []

    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if line.startswith("*** START OF"):
            in_body = True
            continue
        if line.startswith("*** END OF"):
            flush()
            break
        if not in_body:
            continue

        chapter_match = CHAPTER_RE.match(line)
        if chapter_match:
            flush()
            current_book = normalize_book_name(chapter_match.group(1))
            current_chapter = int(chapter_match.group(2))
            continue

        verse_match = VERSE_RE.match(line)
        if verse_match and current_book and current_chapter:
            flush()
            current_verse = int(verse_match.group(2))
            current_text = [verse_match.group(3)]
            continue

        if current_verse is not None:
            if line:
                current_text.append(line)
            else:
                flush()

    return verses


def normalize_book_name(value: str) -> str:
    return " ".join(value.replace("St.", "Saint").split())


def normalize_database_url(value: str) -> str:
    return value.replace("postgresql+asyncpg://", "postgresql://", 1)


async def import_verses(database_url: str, verses: list[Verse]) -> None:
    conn = await asyncpg.connect(database_url)
    try:
        async with conn.transaction():
            collection_id = await conn.fetchval(
                """
                INSERT INTO source_collections (name, domain, description, authority_level)
                VALUES (
                    'Scripture',
                    'scripture',
                    'Biblical texts used for Catholic theological grounding',
                    100
                )
                ON CONFLICT (name) DO UPDATE
                SET domain = EXCLUDED.domain,
                    description = EXCLUDED.description,
                    authority_level = EXCLUDED.authority_level
                RETURNING id
                """
            )

            await conn.execute(
                """
                DELETE FROM documents
                WHERE source_type = 'bible'
                AND title IN (
                    'Douay-Rheims Bible',
                    'Douay-Rheims Bible (Project Gutenberg #8300)'
                )
                """
            )

            document_id = await conn.fetchval(
                """
                INSERT INTO documents (
                    collection_id,
                    title,
                    author,
                    language,
                    source_type,
                    canonical_ref,
                    url,
                    rights_status,
                    rights_notes,
                    metadata
                )
                VALUES ($1, $2, $3, 'en', 'bible', $4, $5, 'public_domain', $6, $7::jsonb)
                RETURNING id
                """,
                collection_id,
                "Douay-Rheims Bible (Project Gutenberg #8300)",
                "Douay-Rheims / Challoner revision",
                "Douay-Rheims",
                "https://www.gutenberg.org/ebooks/8300",
                "Project Gutenberg public-domain text. Release #8300.",
                json.dumps(
                    {
                        "translation": "Douay-Rheims",
                        "source": "Project Gutenberg",
                        "ebook": 8300,
                        "chunking": "verse",
                    }
                ),
            )

            await conn.executemany(
                """
                INSERT INTO document_chunks (
                    document_id,
                    chunk_index,
                    section_ref,
                    title_path,
                    content,
                    token_count,
                    metadata
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb)
                """,
                [
                    (
                        document_id,
                        index,
                        verse.section_ref,
                        verse.title_path,
                        verse.text,
                        len(verse.text.split()),
                        json.dumps(
                            {
                                "book": verse.book,
                                "chapter": verse.chapter,
                                "verse": verse.verse,
                                "translation": "Douay-Rheims",
                            }
                        ),
                    )
                    for index, verse in enumerate(verses, start=1)
                ],
            )
    finally:
        await conn.close()


if __name__ == "__main__":
    main()
