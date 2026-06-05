"""Import the 1983 Code of Canon Law into the catholic_ai database.

Reads a structured JSON file (produced by scrape_canon_law.py) and inserts
canons as document chunks following the project's manifest-driven pattern.

Usage:
    uv run python scripts/import_canon_law.py
    uv run python scripts/import_canon_law.py --database-url postgresql://...
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import asyncpg


@dataclass(frozen=True)
class Source:
    title: str
    author: str | None
    language: str
    source_type: str
    canonical_ref: str | None
    url: str
    download_url: str | None
    local_path: Path
    rights_status: str
    rights_notes: str | None
    metadata: dict[str, Any]


@dataclass(frozen=True)
class CanonChunk:
    chunk_index: int
    canon_number: int
    section_ref: str
    title_path: list[str]
    content: str
    metadata: dict[str, Any]

    @property
    def token_count(self) -> int:
        return len(self.content.split())


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import the 1983 Code of Canon Law into the database"
    )
    parser.add_argument(
        "--manifest",
        default="data/canon-law/sources.json",
        help="Manifest path, relative to backend/",
    )
    parser.add_argument(
        "--database-url",
        default=os.getenv(
            "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/catholic_ai"
        ),
        help="Postgres URL. SQLAlchemy '+asyncpg' URLs are accepted.",
    )
    args = parser.parse_args()

    manifest = resolve_backend_path(args.manifest)
    sources = load_manifest(manifest)

    chunks_by_source = {source.title: parse_canons(source) for source in sources}
    asyncio.run(
        import_sources(
            normalize_database_url(args.database_url),
            sources,
            chunks_by_source,
        )
    )
    total = sum(len(chunks) for chunks in chunks_by_source.values())
    print(f"Imported {total} Canon Law chunks from {len(sources)} source(s)")


def load_manifest(path: Path) -> list[Source]:
    base = path.parent.parent.parent
    raw_sources = json.loads(path.read_text(encoding="utf-8"))
    sources: list[Source] = []
    for raw in raw_sources:
        local_path = Path(raw["local_path"])
        if not local_path.is_absolute():
            local_path = base / local_path
        sources.append(
            Source(
                title=raw["title"],
                author=raw.get("author"),
                language=raw.get("language", "en"),
                source_type=raw.get("source_type", "canon_law"),
                canonical_ref=raw.get("canonical_ref"),
                url=raw["url"],
                download_url=raw.get("download_url"),
                local_path=local_path,
                rights_status=raw.get("rights_status", "unknown"),
                rights_notes=raw.get("rights_notes"),
                metadata=raw.get("metadata", {}),
            )
        )
    return sources


def resolve_backend_path(value: str) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return Path.cwd() / path


def parse_canons(source: Source) -> list[CanonChunk]:
    """Parse the structured JSON file into CanonChunk objects."""
    if not source.local_path.exists():
        raise FileNotFoundError(
            f"{source.local_path} does not exist. Run scrape_canon_law.py first "
            "to generate the Canon Law JSON file."
        )

    data = json.loads(source.local_path.read_text(encoding="utf-8"))
    raw_canons = data.get("canons", [])

    chunks: list[CanonChunk] = []
    for index, raw in enumerate(raw_canons, start=1):
        canon_number = raw["number"]
        book = raw.get("book", "")
        part = raw.get("part")
        title = raw.get("title")
        chapter = raw.get("chapter")

        title_path = _build_title_path(book, part, title, chapter)

        chunks.append(
            CanonChunk(
                chunk_index=index,
                canon_number=canon_number,
                section_ref=f"Canon {canon_number}",
                title_path=title_path,
                content=raw["text"],
                metadata={
                    "canon": canon_number,
                    "book": book,
                    "part": part,
                    "title": title,
                    "chapter": chapter,
                    "page_url": raw.get("page_url"),
                },
            )
        )

    return sorted(chunks, key=lambda c: c.canon_number)


def _build_title_path(
    book: str, part: str | None, title: str | None, chapter: str | None
) -> list[str]:
    """Build a hierarchical title path for a canon."""
    path = ["Canon Law", book] if book else ["Canon Law"]
    if part:
        path.append(part)
    if title:
        path.append(title)
    if chapter:
        path.append(chapter)
    return path


def normalize_database_url(value: str) -> str:
    return value.replace("postgresql+asyncpg://", "postgresql://", 1)


async def import_sources(
    database_url: str,
    sources: list[Source],
    chunks_by_source: dict[str, list[CanonChunk]],
) -> None:
    conn = await asyncpg.connect(database_url)
    try:
        async with conn.transaction():
            collection_id = await conn.fetchval(
                """
                INSERT INTO source_collections (name, domain, description, authority_level)
                VALUES (
                    'Canon Law',
                    'canon_law',
                    'Code of Canon Law (1983) — the principal body of ecclesiastical law',
                    85
                )
                ON CONFLICT (name) DO UPDATE
                SET domain = EXCLUDED.domain,
                    description = EXCLUDED.description,
                    authority_level = EXCLUDED.authority_level
                RETURNING id
                """
            )

            for source in sources:
                await conn.execute(
                    """
                    DELETE FROM documents
                    WHERE source_type = $1
                    AND title = $2
                    """,
                    source.source_type,
                    source.title,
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
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::jsonb)
                    RETURNING id
                    """,
                    collection_id,
                    source.title,
                    source.author,
                    source.language,
                    source.source_type,
                    source.canonical_ref,
                    source.url,
                    source.rights_status,
                    source.rights_notes,
                    json.dumps(source.metadata | {"chunking": "per_canon"}),
                )

                chunks = chunks_by_source[source.title]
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
                            chunk.chunk_index,
                            chunk.section_ref,
                            chunk.title_path,
                            chunk.content,
                            chunk.token_count,
                            json.dumps(chunk.metadata),
                        )
                        for chunk in chunks
                    ],
                )
    finally:
        await conn.close()


if __name__ == "__main__":
    main()
