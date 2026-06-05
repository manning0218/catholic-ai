from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import asyncpg
import httpx


START_RE = re.compile(r"^\*\*\* START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK", re.I)
END_RE = re.compile(r"^\*\*\* END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK", re.I)
HEADING_RE = re.compile(r"^[A-Z][A-Z0-9 .,'’:\-()]{3,100}$")
SPACE_RE = re.compile(r"\s+")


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
class Chunk:
    chunk_index: int
    section_ref: str
    title_path: list[str]
    content: str
    metadata: dict[str, Any]

    @property
    def token_count(self) -> int:
        return len(self.content.split())


def main() -> None:
    parser = argparse.ArgumentParser(description="Import public-domain early Church Fathers texts")
    parser.add_argument(
        "--manifest",
        default="data/church-fathers/sources.json",
        help="Manifest path, relative to backend/",
    )
    parser.add_argument(
        "--database-url",
        default=os.getenv(
            "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/catholic_ai"
        ),
        help="Postgres URL. SQLAlchemy '+asyncpg' URLs are accepted.",
    )
    parser.add_argument(
        "--download-missing",
        action="store_true",
        help="Download missing source files declared in the manifest.",
    )
    parser.add_argument(
        "--chunk-words",
        type=int,
        default=220,
        help="Approximate maximum words per imported chunk.",
    )
    args = parser.parse_args()

    manifest = resolve_backend_path(args.manifest)
    sources = load_manifest(manifest)
    if args.download_missing:
        download_missing_sources(sources)

    chunks_by_source = {source.title: chunk_text(source, args.chunk_words) for source in sources}
    asyncio.run(
        import_sources(
            normalize_database_url(args.database_url),
            sources,
            chunks_by_source,
        )
    )
    total = sum(len(chunks) for chunks in chunks_by_source.values())
    print(f"Imported {total} Church Fathers chunks from {len(sources)} source(s)")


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
                source_type=raw.get("source_type", "church_fathers"),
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


def download_missing_sources(sources: list[Source]) -> None:
    for source in sources:
        if source.local_path.exists():
            continue
        if not source.download_url:
            raise ValueError(f"No download_url configured for {source.title}")
        response = httpx.get(source.download_url, follow_redirects=True, timeout=30)
        response.raise_for_status()
        source.local_path.parent.mkdir(parents=True, exist_ok=True)
        source.local_path.write_text(response.text, encoding="utf-8")


def chunk_text(source: Source, chunk_words: int) -> list[Chunk]:
    if not source.local_path.exists():
        raise FileNotFoundError(
            f"{source.local_path} does not exist. Re-run with --download-missing "
            "or place the public-domain source file at that path."
        )

    body = strip_gutenberg_boilerplate(source.local_path.read_text(encoding="utf-8-sig"))
    paragraphs = parse_paragraphs(body)
    chunks: list[Chunk] = []
    current_heading = source.canonical_ref or source.title
    current_parts: list[str] = []
    current_words = 0

    def flush() -> None:
        nonlocal current_parts, current_words
        content = "\n\n".join(current_parts).strip()
        if not content:
            current_parts = []
            current_words = 0
            return
        chunks.append(
            Chunk(
                chunk_index=len(chunks) + 1,
                section_ref=current_heading,
                title_path=["Church Fathers", source.title, current_heading],
                content=content,
                metadata={
                    "source": source.metadata.get("source"),
                    "ebook": source.metadata.get("ebook"),
                    "period": source.metadata.get("period"),
                    "section": current_heading,
                },
            )
        )
        current_parts = []
        current_words = 0

    for paragraph in paragraphs:
        if is_heading(paragraph):
            flush()
            current_heading = paragraph.title()
            continue

        words = len(paragraph.split())
        if current_parts and current_words + words > chunk_words:
            flush()
        current_parts.append(paragraph)
        current_words += words

    flush()
    return chunks


def strip_gutenberg_boilerplate(text: str) -> str:
    lines = text.splitlines()
    start = 0
    end = len(lines)
    for index, line in enumerate(lines):
        if START_RE.match(line.strip()):
            start = index + 1
            break
    for index, line in enumerate(lines[start:], start=start):
        if END_RE.match(line.strip()):
            end = index
            break
    return "\n".join(lines[start:end])


def parse_paragraphs(text: str) -> list[str]:
    paragraphs: list[str] = []
    current: list[str] = []

    def flush() -> None:
        if current:
            paragraph = SPACE_RE.sub(" ", " ".join(current)).strip()
            if paragraph:
                paragraphs.append(paragraph)
            current.clear()

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            flush()
            continue
        if line.startswith("[") and line.endswith("]"):
            continue
        current.append(line)
    flush()
    return paragraphs


def is_heading(paragraph: str) -> bool:
    if len(paragraph.split()) > 12:
        return False
    if paragraph.endswith("."):
        return False
    return bool(HEADING_RE.match(paragraph))


def normalize_database_url(value: str) -> str:
    return value.replace("postgresql+asyncpg://", "postgresql://", 1)


async def import_sources(
    database_url: str,
    sources: list[Source],
    chunks_by_source: dict[str, list[Chunk]],
) -> None:
    conn = await asyncpg.connect(database_url)
    try:
        async with conn.transaction():
            collection_id = await conn.fetchval(
                """
                INSERT INTO source_collections (name, domain, description, authority_level)
                VALUES (
                    'Church Fathers',
                    'church_fathers',
                    'Patristic writings and early Christian sources',
                    75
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
                    json.dumps(source.metadata | {"chunking": "paragraph_group"}),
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
