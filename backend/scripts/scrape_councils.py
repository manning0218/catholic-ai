"""Scrape ecumenical council decrees from public-domain sources into a local JSON file.

Sources include Papal Encyclicals Online and the Vatican website.
Early council decrees (Nicaea through Constantinople IV) come from the
Nicene and Post-Nicene Fathers series (public domain).

The Council of Trent is scraped from per-session sub-pages on
papalencyclicals.net.  Vatican II documents are scraped directly from
the Vatican website.

Usage:
    uv run python scripts/scrape_councils.py
    uv run python scripts/scrape_councils.py --output data/councils/councils.json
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
from bs4 import BeautifulSoup, Tag

COUNCILS_BASE = "https://www.papalencyclicals.net/councils/"

# fmt: off
# Each entry is (council_name, url_or_urls, era).
# Most councils are a single page; Trent and Vatican II are multi-page.
COUNCIL_SOURCES: list[dict[str, object]] = [
    {"name": "First Council of Nicaea (325)",               "url": f"{COUNCILS_BASE}ecum01.htm",   "era": "early"},
    {"name": "First Council of Constantinople (381)",       "url": f"{COUNCILS_BASE}ecum02.htm",   "era": "early"},
    {"name": "Council of Ephesus (431)",                    "url": f"{COUNCILS_BASE}ecum03.htm",   "era": "early"},
    {"name": "Council of Chalcedon (451)",                  "url": f"{COUNCILS_BASE}ecum04.htm",   "era": "early"},
    {"name": "Second Council of Constantinople (553)",      "url": f"{COUNCILS_BASE}ecum05.htm",   "era": "early"},
    {"name": "Third Council of Constantinople (680-681)",   "url": f"{COUNCILS_BASE}ecum06.htm",   "era": "early"},
    {"name": "Second Council of Nicaea (787)",              "url": f"{COUNCILS_BASE}ecum07.htm",   "era": "early"},
    {"name": "Fourth Council of Constantinople (869-870)",  "url": f"{COUNCILS_BASE}ecum08.htm",   "era": "medieval"},
    {"name": "First Lateran Council (1123)",                "url": f"{COUNCILS_BASE}ecum09.htm",   "era": "medieval"},
    {"name": "Second Lateran Council (1139)",               "url": f"{COUNCILS_BASE}ecum10.htm",   "era": "medieval"},
    {"name": "Third Lateran Council (1179)",                "url": f"{COUNCILS_BASE}ecum11.htm",   "era": "medieval"},
    {"name": "Fourth Lateran Council (1215)",               "url": f"{COUNCILS_BASE}ecum12-2.htm", "era": "medieval"},
    {"name": "First Council of Lyons (1245)",               "url": f"{COUNCILS_BASE}ecum13.htm",   "era": "medieval"},
    {"name": "Second Council of Lyons (1274)",              "url": f"{COUNCILS_BASE}ecum14.htm",   "era": "medieval"},
    {"name": "Council of Vienne (1311-1312)",               "url": f"{COUNCILS_BASE}ecum15.htm",   "era": "medieval"},
    {"name": "Council of Constance (1414-1418)",            "url": f"{COUNCILS_BASE}ecum16.htm",   "era": "medieval"},
    {"name": "Council of Basel-Florence (1431-1449)",       "url": f"{COUNCILS_BASE}ecum17.htm",   "era": "medieval"},
    {"name": "Fifth Lateran Council (1512-1517)",           "url": f"{COUNCILS_BASE}ecum18.htm",   "era": "renaissance"},
    {
        "name": "Council of Trent (1545-1563)",
        "era": "counter_reformation",
        "url": [
            f"{COUNCILS_BASE}trent/firstsession.htm",
            f"{COUNCILS_BASE}trent/second-session.htm",
            f"{COUNCILS_BASE}trent/third-session.htm",
            f"{COUNCILS_BASE}trent/fourth-session.htm",
            f"{COUNCILS_BASE}trent/fifth-session.htm",
            f"{COUNCILS_BASE}trent/sixth-session.htm",
            f"{COUNCILS_BASE}trent/seventh-session.htm",
            f"{COUNCILS_BASE}trent/eighth-session.htm",
            f"{COUNCILS_BASE}trent/ninth-session.htm",
            f"{COUNCILS_BASE}trent/tenth-session.htm",
            f"{COUNCILS_BASE}trent/eleventh-session.htm",
            f"{COUNCILS_BASE}trent/twelfth-session.htm",
            f"{COUNCILS_BASE}trent/thirteenth-session.htm",
            f"{COUNCILS_BASE}trent/fourteenth-session.htm",
            f"{COUNCILS_BASE}trent/fifteenth-session.htm",
            f"{COUNCILS_BASE}trent/sixteenth-session.htm",
            f"{COUNCILS_BASE}trent/seventeenth-session.htm",
            f"{COUNCILS_BASE}trent/eighteenth-session.htm",
            f"{COUNCILS_BASE}trent/nineteenth-session.htm",
            f"{COUNCILS_BASE}trent/twentieth-session.htm",
            f"{COUNCILS_BASE}trent/twenty-first-session.htm",
            f"{COUNCILS_BASE}trent/twenty-second-session.htm",
            f"{COUNCILS_BASE}trent/twenty-third-session.htm",
            f"{COUNCILS_BASE}trent/twenty-fourth-session.htm",
            f"{COUNCILS_BASE}trent/twenty-fifth-session.htm",
        ],
    },
    {"name": "First Vatican Council (1869-1870)",           "url": f"{COUNCILS_BASE}ecum20.htm",   "era": "modern"},
    {
        "name": "Second Vatican Council (1962-1965)",
        "era": "modern",
        "url": [
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_const_19631204_sacrosanctum-concilium_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19631204_inter-mirifica_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_const_19641121_lumen-gentium_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19641121_unitatis-redintegratio_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19641121_orientalium-ecclesiarum_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decl_19651028_nostra-aetate_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decl_19651028_gravissimum-educationis_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19651028_perfectae-caritatis_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19651028_christus-dominus_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19651028_optatam-totius_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_const_19651118_dei-verbum_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19651118_apostolicam-actuositatem_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_cons_19651207_gaudium-et-spes_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decl_19651207_dignitatis-humanae_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19651207_ad-gentes_en.html",
            "https://www.vatican.va/archive/hist_councils/ii_vatican_council/documents/vat-ii_decree_19651207_presbyterorum-ordinis_en.html",
        ],
    },
]
# fmt: on

SPACE_RE = re.compile(r"\s+")
SECTION_RE = re.compile(
    r"^(CANON|DECREE|CHAPTER|SESSION|DEFINITION|PROFESSION|CONSTITUTION|DECLARATION)\b",
    re.I,
)


@dataclass
class CouncilSection:
    council: str
    era: str
    heading: str
    content: str
    page_url: str


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape ecumenical council decrees")
    parser.add_argument(
        "--output",
        default="data/councils/councils.json",
        help="Output JSON path, relative to backend/",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.5,
        help="Seconds between HTTP requests.",
    )
    args = parser.parse_args()

    output = Path(args.output)
    if not output.is_absolute():
        output = Path.cwd() / output

    client = httpx.Client(
        follow_redirects=True,
        timeout=30,
        headers={"User-Agent": "CatholicAI-Research/0.1 (educational use)"},
    )

    sections: list[CouncilSection] = []
    request_count = 0

    for council in COUNCIL_SOURCES:
        name = str(council["name"])
        era = str(council["era"])
        urls = council["url"]

        # Normalise to a list of URLs
        if isinstance(urls, str):
            url_list = [urls]
        else:
            url_list = list(urls)  # type: ignore[arg-type]

        print(f"  {name} ({len(url_list)} page(s))")

        for url in url_list:
            request_count += 1
            try:
                page_sections = scrape_council_page(client, url, name, era)
                sections.extend(page_sections)
                print(f"    {url} -> {len(page_sections)} sections")
            except httpx.HTTPStatusError as exc:
                print(f"    {url} -> HTTP {exc.response.status_code}, skipping")
            except Exception as exc:
                print(f"    {url} -> {exc}, skipping")

            time.sleep(args.delay)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            {
                "source": "Papal Encyclicals Online and Vatican website",
                "title": "Decrees of the Ecumenical Councils",
                "language": "en",
                "section_count": len(sections),
                "councils_scraped": len(COUNCIL_SOURCES),
                "pages_fetched": request_count,
                "sections": [asdict(s) for s in sections],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"Wrote {len(sections)} council sections to {output}")


def scrape_council_page(
    client: httpx.Client, url: str, council_name: str, era: str
) -> list[CouncilSection]:
    """Scrape a single council page into structured sections."""
    response = client.get(url)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    # Remove script/style/nav elements
    for tag in soup(["script", "style", "nav", "header", "footer"]):
        tag.decompose()

    body = soup.find("body")
    if not body or not isinstance(body, Tag):
        return []

    sections: list[CouncilSection] = []
    current_heading = council_name
    current_parts: list[str] = []

    def flush() -> None:
        nonlocal current_parts
        content = "\n\n".join(current_parts).strip()
        if content and len(content) > 50:
            sections.append(
                CouncilSection(
                    council=council_name,
                    era=era,
                    heading=current_heading,
                    content=content,
                    page_url=url,
                )
            )
        current_parts = []

    for element in body.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "div", "blockquote"]):
        if element.name and element.name.startswith("h"):
            text = _clean(element.get_text())
            if text and len(text) > 3:
                flush()
                current_heading = text
                continue

        text = _clean(element.get_text())
        if not text or len(text) < 20:
            continue

        # Check if this is a section-starting paragraph
        if SECTION_RE.match(text) and current_parts:
            flush()
            first_line = text.split(".")[0]
            if len(first_line) < 120:
                current_heading = first_line

        current_parts.append(text)

    flush()
    return sections


def _clean(text: str) -> str:
    return SPACE_RE.sub(" ", text.replace("\xa0", " ")).strip()


if __name__ == "__main__":
    main()
