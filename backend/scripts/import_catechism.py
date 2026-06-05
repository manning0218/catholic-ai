from __future__ import annotations

import argparse
import asyncio
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import asyncpg
import httpx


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
class CatechismParagraph:
    number: int
    section_ref: str
    title_path: list[str]
    content: str
    url: str | None

    @property
    def token_count(self) -> int:
        return len(self.content.split())


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import local Catechism of the Catholic Church data"
    )
    parser.add_argument(
        "--manifest",
        default="data/catechism/sources.json",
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
    args = parser.parse_args()

    manifest = resolve_backend_path(args.manifest)
    sources = load_manifest(manifest)
    if args.download_missing:
        download_missing_sources(sources)

    paragraphs_by_source = {source.title: parse_catechism(source) for source in sources}
    asyncio.run(
        import_sources(
            normalize_database_url(args.database_url),
            sources,
            paragraphs_by_source,
        )
    )
    total = sum(len(paragraphs) for paragraphs in paragraphs_by_source.values())
    print(f"Imported {total} Catechism paragraphs from {len(sources)} source(s)")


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
                source_type=raw.get("source_type", "catechism"),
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


def parse_catechism(source: Source) -> list[CatechismParagraph]:
    if not source.local_path.exists():
        raise FileNotFoundError(
            f"{source.local_path} does not exist. Re-run with --download-missing "
            "or place the Catechism JSON source file at that path."
        )

    data = json.loads(source.local_path.read_text(encoding="utf-8"))
    toc_nodes = data["toc_nodes"]
    parent_by_id = build_parent_map(data["toc_link_tree"])

    paragraphs: list[CatechismParagraph] = []
    seen_numbers: set[int] = set()
    for toc_id, page in data["page_nodes"].items():
        toc_node = toc_nodes.get(toc_id, {})
        title_path = title_path_for(toc_id, toc_nodes, parent_by_id)
        page_url = toc_node.get("link") or source.url
        for raw_paragraph in page.get("paragraphs", []):
            parsed = parse_numbered_paragraph(raw_paragraph)
            if not parsed:
                continue
            number, content = parsed
            if number in seen_numbers:
                continue
            seen_numbers.add(number)
            paragraphs.append(
                CatechismParagraph(
                    number=number,
                    section_ref=f"CCC {number}",
                    title_path=title_path,
                    content=content,
                    url=page_url,
                )
            )

    return sorted(paragraphs, key=lambda paragraph: paragraph.number)


def build_parent_map(link_tree: list[dict[str, Any]]) -> dict[str, str]:
    parent_by_id: dict[str, str] = {}

    def visit(node: dict[str, Any], parent_id: str | None = None) -> None:
        node_id = node["id"]
        if parent_id:
            parent_by_id[node_id] = parent_id
        for child in node.get("children", []):
            visit(child, node_id)

    for root in link_tree:
        visit(root)
    return parent_by_id


def title_path_for(
    toc_id: str,
    toc_nodes: dict[str, dict[str, Any]],
    parent_by_id: dict[str, str],
) -> list[str]:
    path: list[str] = []
    current_id: str | None = toc_id
    while current_id:
        node = toc_nodes.get(current_id)
        if node and node.get("text"):
            path.append(clean_text(node["text"]))
        current_id = parent_by_id.get(current_id)
    return ["Catechism", *reversed(path)]


def parse_numbered_paragraph(raw_paragraph: dict[str, Any]) -> tuple[int, str] | None:
    number: int | None = None
    parts: list[str] = []
    for element in raw_paragraph.get("elements", []):
        element_type = element.get("type")
        if element_type == "ref-ccc":
            number = int(element["ref_number"])
        elif element_type == "text":
            parts.append(element.get("text", ""))
        elif element_type == "spacer" and parts:
            parts.append(" ")

    content = clean_text("".join(parts))
    if number is None or not content:
        return None
    return number, content


def clean_text(value: str) -> str:
    return " ".join(value.replace("\xa0", " ").split())


def normalize_database_url(value: str) -> str:
    return value.replace("postgresql+asyncpg://", "postgresql://", 1)


async def import_sources(
    database_url: str,
    sources: list[Source],
    paragraphs_by_source: dict[str, list[CatechismParagraph]],
) -> None:
    conn = await asyncpg.connect(database_url)
    try:
        async with conn.transaction():
            collection_id = await conn.fetchval(
                """
                INSERT INTO source_collections (name, domain, description, authority_level)
                VALUES (
                    'Catechism',
                    'catechism',
                    'Catechism of the Catholic Church local source data',
                    95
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
                    json.dumps(source.metadata | {"chunking": "ccc_paragraph"}),
                )

                paragraphs = paragraphs_by_source[source.title]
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
                            paragraph.section_ref,
                            paragraph.title_path,
                            paragraph.content,
                            paragraph.token_count,
                            json.dumps(
                                {
                                    "paragraph": paragraph.number,
                                    "url": paragraph.url,
                                }
                            ),
                        )
                        for index, paragraph in enumerate(paragraphs, start=1)
                    ],
                )
    finally:
        await conn.close()


if __name__ == "__main__":
    main()
