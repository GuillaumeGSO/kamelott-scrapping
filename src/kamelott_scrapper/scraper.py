"""
Scraper + incremental update logic for the Kaamelott Wikiquote scraper.
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from .models import Quote
from .parser import parse_character_page, parse_main_page

MAIN_URL = "https://fr.wikiquote.org/wiki/Kaamelott"
CRAWL_DELAY = 0.5

OUTPUT_DIR = Path(__file__).parent.parent.parent / "output"
QUOTES_FILE = OUTPUT_DIR / "quotes.json"
STATE_FILE = OUTPUT_DIR / "state.json"

_HEADERS = {"User-Agent": "kamelott-scrapper/1.0 (educational scraping project)"}


# ---------------------------------------------------------------------------
# File I/O
# ---------------------------------------------------------------------------

def load_quotes() -> list[Quote]:
    if QUOTES_FILE.exists():
        return [Quote.model_validate(q) for q in json.loads(QUOTES_FILE.read_text(encoding="utf-8"))]
    return []


def save_quotes(quotes: list[Quote]) -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    QUOTES_FILE.write_text(
        json.dumps([q.model_dump() for q in quotes], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"pages": {}}


def save_state(state: dict) -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

def _fetch(client: httpx.Client, url: str) -> str:
    response = client.get(url)
    response.raise_for_status()
    return response.text


def _fetch_revisions(titles: list[str]) -> dict[str, int]:
    """Batch-query MediaWiki API for current revision IDs (up to 50 per request)."""
    revisions: dict[str, int] = {}
    api_url = "https://fr.wikiquote.org/w/api.php"
    for i in range(0, len(titles), 50):
        params = {
            "action": "query",
            "titles": "|".join(titles[i : i + 50]),
            "prop": "revisions",
            "rvprop": "ids",
            "format": "json",
        }
        with httpx.Client(headers=_HEADERS) as client:
            data = client.get(api_url, params=params).raise_for_status().json()
        for page in data.get("query", {}).get("pages", {}).values():
            revs = page.get("revisions", [])
            if revs:
                revisions[page["title"]] = revs[0]["revid"]
    return revisions


# ---------------------------------------------------------------------------
# Full scrape
# ---------------------------------------------------------------------------

def run(verbose: bool = True) -> tuple[list[Quote], dict[str, int]]:
    """Full scrape of all Kaamelott character pages. Returns (quotes, revisions)."""
    quotes: list[Quote] = []
    page_titles: list[str] = ["Kaamelott"]

    with httpx.Client(headers=_HEADERS, follow_redirects=True) as client:
        if verbose:
            print(f"Fetching main page: {MAIN_URL}")
        characters = parse_main_page(_fetch(client, MAIN_URL))
        if verbose:
            print(f"Found {len(characters)} characters")

        for char in characters:
            if char.sub_page_url:
                if verbose:
                    print(f"  Fetching sub-page for {char.name}: {char.sub_page_url}")
                time.sleep(CRAWL_DELAY)
                char_quotes = parse_character_page(_fetch(client, char.sub_page_url), char.name)
                page_titles.append(char.sub_page_url.split("/wiki/", 1)[-1])
                if verbose:
                    print(f"    -> {len(char_quotes)} quotes")
                quotes.extend(char_quotes)
            else:
                if verbose and char.inline_quotes:
                    print(f"  Inline: {char.name} ({len(char.inline_quotes)} quotes)")
                quotes.extend(char.inline_quotes)

    revisions = _fetch_revisions(page_titles)
    if verbose:
        print(f"\nTotal: {len(quotes)} quotes from {len(characters)} characters")
    return quotes, revisions


def run_and_save(verbose: bool = True) -> list[Quote]:
    """Full scrape, persist quotes + state, return quotes."""
    quotes, revisions = run(verbose=verbose)
    save_quotes(quotes)
    _persist_state(revisions, load_state())
    if verbose:
        print(f"Wrote {len(quotes)} quotes to {QUOTES_FILE}")
    return quotes


# ---------------------------------------------------------------------------
# Incremental update
# ---------------------------------------------------------------------------

def run_update(verbose: bool = True) -> tuple[int, int]:
    """
    Re-fetch only pages whose MediaWiki revision ID changed since last run.
    Returns (quotes_added, quotes_removed).
    """
    state = load_state()
    existing_quotes = load_quotes()

    if not existing_quotes or not state.get("pages"):
        if verbose:
            print("No existing state found. Running full scrape.")
        quotes, revisions = run(verbose=verbose)
        save_quotes(quotes)
        _persist_state(revisions, state)
        return len(quotes), 0

    known_pages = list(state["pages"].keys())
    current_revisions = _fetch_revisions(known_pages)

    changed = [t for t in known_pages if current_revisions.get(t, -1) != state["pages"][t]["revid"]]
    if not changed:
        if verbose:
            print("All pages up to date. Nothing to do.")
        return 0, 0

    if verbose:
        print(f"{len(changed)} page(s) changed: {changed}")

    new_quotes_by_page: dict[str, list[Quote]] = {}
    with httpx.Client(headers=_HEADERS, follow_redirects=True) as client:
        for title in changed:
            url = f"https://fr.wikiquote.org/wiki/{title}"
            if verbose:
                print(f"  Re-fetching {url}")
            time.sleep(CRAWL_DELAY)
            html = _fetch(client, url)
            if title == "Kaamelott":
                chars = parse_main_page(html)
                new_quotes_by_page[title] = [q for c in chars if not c.sub_page_url for q in c.inline_quotes]
            else:
                char_name = title.split("/")[-1].replace("_", " ")
                new_quotes_by_page[title] = parse_character_page(html, char_name)

    def _page_for(character: str) -> str:
        candidate = f"Kaamelott/{character.replace(' ', '_')}"
        return candidate if candidate in state["pages"] else "Kaamelott"

    old_count = len(existing_quotes)
    kept = [q for q in existing_quotes if _page_for(q.character) not in changed]
    added = [q for page_quotes in new_quotes_by_page.values() for q in page_quotes]
    final = kept + added

    for title in changed:
        state["pages"][title] = {
            "revid": current_revisions.get(title, state["pages"][title]["revid"]),
            "scraped_at": datetime.now(timezone.utc).isoformat(),
        }

    save_quotes(final)
    save_state(state)

    removed = old_count - len(kept)
    if verbose:
        print(f"Done: +{len(added)} added, -{removed} removed")
    return len(added), removed


# ---------------------------------------------------------------------------
# Internal
# ---------------------------------------------------------------------------

def _persist_state(revisions: dict[str, int], state: dict) -> None:
    now = datetime.now(timezone.utc).isoformat()
    for title, revid in revisions.items():
        state["pages"][title] = {"revid": revid, "scraped_at": now}
    save_state(state)
