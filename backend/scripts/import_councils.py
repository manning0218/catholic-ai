"""Import ecumenical council decrees into the catholic_ai database.

Reads a structured JSON file (produced by scrape_councils.py) and inserts
council sections as document chunks following the project's manifest-driven pattern.

Usage:
    uv run python scripts/import_councils.py
    uv run python scripts/import_councils.py --database-url postgresql://...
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
class CouncilChunk:
    chunk_index: int
    section_ref: str
    title_path: list[str]
    content: str
    metadata: dict[str, Any]

    @property
    def token_count(self) -> int:
        return len(self.content.split())


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import ecumenical council decrees into the database"
    )
    parser.add_argument(
        "--manifest",
        default="data/councils/sources.json",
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

    chunks_by_source = {source.title: parse_councils(source) for source in sources}
    asyncio.run(
        import_sources(
            normalize_database_url(args.database_url),
            sources,
            chunks_by_source,
        )
    )
    total = sum(len(chunks) for chunks in chunks_by_source.values())
    print(f"Imported {total} council sections from {len(sources)} source(s)")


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
                source_type=raw.get("source_type", "councils"),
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


def parse_councils(source: Source) -> list[CouncilChunk]:
    """Parse the structured JSON file into CouncilChunk objects."""
    if not source.local_path.exists():
        raise FileNotFoundError(
            f"{source.local_path} does not exist. Run scrape_councils.py first "
            "to generate the councils JSON file."
        )

    data = json.loads(source.local_path.read_text(encoding="utf-8"))
    raw_sections = data.get("sections", [])

    chunks: list[CouncilChunk] = []
    for index, raw in enumerate(raw_sections, start=1):
        council = raw["council"]
        era = raw.get("era", "")
        heading = raw.get("heading", council)

        title_path = ["Councils", _era_label(era), council, heading]

        chunks.append(
            CouncilChunk(
                chunk_index=index,
                section_ref=f"{council} — {heading}",
                title_path=title_path,
                content=raw["content"],
                metadata={
                    "council": council,
                    "era": era,
                    "heading": heading,
                    "page_url": raw.get("page_url"),
                },
            )
        )

    return chunks


def _era_label(era: str) -> str:
    return {
        "early": "Early Councils (325–870)",
        "medieval": "Medieval Councils (1123–1449)",
        "renaissance": "Renaissance Councils (1512–1517)",
        "counter_reformation": "Counter-Reformation (1545–1563)",
        "modern": "Modern Councils (1869–1965)",
    }.get(era, "Ecumenical Councils")


def normalize_database_url(value: str) -> str:
    return value.replace("postgresql+asyncpg://", "postgresql://", 1)


async def import_sources(
    database_url: str,
    sources: list[Source],
    chunks_by_source: dict[str, list[CouncilChunk]],
) -> None:
    conn = await asyncpg.connect(database_url)
    try:
        async with conn.transaction():
            collection_id = await conn.fetchval(
                """
                INSERT INTO source_collections (name, domain, description, authority_level)
                VALUES (
                    'Councils',
                    'councils',
                    'Decrees and canons of the ecumenical councils of the Catholic Church',
                    90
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
                    json.dumps(source.metadata | {"chunking": "council_section"}),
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
