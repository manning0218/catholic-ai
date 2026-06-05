"""Scrape the 1983 Code of Canon Law from the Vatican website into a local JSON file.

The Vatican website hosts the English translation at:
  https://www.vatican.va/archive/cod-iuris-canonici/eng/documents/cic_libN-partN-...

This script fetches the table-of-contents page, discovers all canon pages,
scrapes the canon text, and writes a structured JSON file that the importer
can read without network access.

Usage:
    uv run python scripts/scrape_canon_law.py
    uv run python scripts/scrape_canon_law.py --output data/canon-law/cic_1983.json
"""

from __future__ import annotations

import argparse
import json
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

SITE_ROOT = "https://www.vatican.va"
INDEX_URL = f"{SITE_ROOT}/archive/cod-iuris-canonici/cic_index_en.html"

CANON_RE = re.compile(r"Can\.\s*(\d+)", re.I)
SECTION_RE = re.compile(r"(BOOK|PART|SECTION|TITLE|CHAPTER|ARTICLE)\s+", re.I)


@dataclass
class Canon:
    number: int
    text: str
    book: str
    part: str | None
    title: str | None
    chapter: str | None
    page_url: str


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape the 1983 Code of Canon Law")
    parser.add_argument(
        "--output",
        default="data/canon-law/cic_1983.json",
        help="Output JSON path, relative to backend/",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="Seconds between HTTP requests (be respectful to the Vatican server).",
    )
    args = parser.parse_args()

    output = Path(args.output)
    if not output.is_absolute():
        output = Path.cwd() / output

    print(f"Fetching index from {INDEX_URL}")
    client = httpx.Client(
        follow_redirects=True,
        timeout=30,
        headers={"User-Agent": "CatholicAI-Research/0.1 (educational use)"},
    )

    page_urls = discover_pages(client, INDEX_URL)
    print(f"Found {len(page_urls)} canon law pages to scrape")

    canons: list[Canon] = []
    for i, url in enumerate(page_urls, 1):
        print(f"  [{i}/{len(page_urls)}] {url}")
        page_canons = scrape_page(client, url)
        canons.extend(page_canons)
        if i < len(page_urls):
            time.sleep(args.delay)

    canons.sort(key=lambda c: c.number)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            {
                "source": "Vatican Archives",
                "title": "Code of Canon Law (1983)",
                "language": "en",
                "scraped_from": INDEX_URL,
                "canon_count": len(canons),
                "canons": [asdict(c) for c in canons],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"Wrote {len(canons)} canons to {output}")


def discover_pages(client: httpx.Client, index_url: str) -> list[str]:
    """Parse the CIC index page and return all linked canon page URLs.

    The Vatican index uses relative hrefs that can be either root-relative
    (``/archive/...``) or page-relative (``cic_lib1-cann1-6_en.html``).
    ``urljoin`` handles both correctly against the index URL.
    """
    response = client.get(index_url)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    urls: list[str] = []
    seen: set[str] = set()
    for link in soup.find_all("a", href=True):
        href = link["href"]
        if not href.endswith(".html"):
            continue
        full_url = urljoin(index_url, href)
        if full_url not in seen and full_url != index_url and "cann" in full_url:
            seen.add(full_url)
            urls.append(full_url)
    return urls


def scrape_page(client: httpx.Client, url: str) -> list[Canon]:
    """Scrape all canons from a single CIC page."""
    response = client.get(url)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    # Detect structural context from headings
    book, part, title, chapter = _detect_structure(soup)

    canons: list[Canon] = []
    # Look for paragraphs that start with "Can. NNN"
    for element in soup.find_all(["p", "div", "td"]):
        text = element.get_text(separator=" ", strip=True)
        match = CANON_RE.match(text)
        if not match:
            continue

        canon_number = int(match.group(1))
        # The canon text follows the "Can. NNN" prefix
        canon_text = CANON_RE.sub("", text, count=1).strip()
        # Remove leading punctuation artifacts
        canon_text = re.sub(r"^[\s\-—.§]+", "", canon_text).strip()

        if canon_text:
            canons.append(
                Canon(
                    number=canon_number,
                    text=canon_text,
                    book=book,
                    part=part,
                    title=title,
                    chapter=chapter,
                    page_url=url,
                )
            )

    return canons


def _detect_structure(soup: BeautifulSoup) -> tuple[str, str | None, str | None, str | None]:
    """Extract book/part/title/chapter from page headings."""
    book = "Unknown"
    part = None
    title = None
    chapter = None

    for heading in soup.find_all(["h1", "h2", "h3", "h4", "b", "strong"]):
        text = heading.get_text(strip=True).upper()
        if "BOOK" in text:
            book = heading.get_text(strip=True)
        elif "PART" in text and not part:
            part = heading.get_text(strip=True)
        elif "TITLE" in text and not title:
            title = heading.get_text(strip=True)
        elif "CHAPTER" in text and not chapter:
            chapter = heading.get_text(strip=True)

    return book, part, title, chapter


if __name__ == "__main__":
    main()
