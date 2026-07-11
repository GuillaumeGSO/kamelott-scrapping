# Kaamelott Scraper - CLAUDE.md

## Purpose

Scrapes all character quotes from the French Wikiquote Kaamelott pages and writes them to `output/quotes.json`. Supports incremental updates using MediaWiki revision IDs.

## How to Run

```bash
uv run kamelott-scrapper           # full scrape
uv run kamelott-scrapper --update  # incremental update (changed pages only)
uv run kamelott-scrapper --quiet   # suppress progress output
```

## Run Tests

```bash
uv run pytest           # unit tests (offline, ~1s)
uv run pytest -m slow   # + live integration test (~20s)
```

## File Map

| File | Purpose |
|------|---------|
| `src/kamelott_scrapper/models.py` | Pydantic `Quote` model; `CharacterEntry` dataclass |
| `src/kamelott_scrapper/parser.py` | BeautifulSoup HTML parsing: main page, sub-pages, reference text |
| `src/kamelott_scrapper/scraper.py` | HTTP fetching, full scrape, incremental update, file I/O |
| `src/kamelott_scrapper/main.py` | CLI entry point (`--update`, `--quiet` flags) |
| `tests/test_scraper.py` | Unit tests (offline HTML fixtures) + integration test (`@pytest.mark.slow`) |
| `output/quotes.json` | Generated output (not committed) |
| `output/state.json` | MediaWiki revision state for incremental updates (not committed) |

## Output Model

```python
class Quote(BaseModel):
    quoteId: str          # short random ID (8 chars)
    character: str        # character name
    text: str             # quote text
    actorName: str        # actor who played the character
    film: str             # show or film title
    season: str | None    # "Livre I" ... "Livre VI", None for films
    episode: str | None   # episode name only (number prefix stripped), None for films
```

## Enrichment Pipeline

Three scripts in `scripts/` extend `output/quotes.json` with YouTube data. Run them after the scraper, in order.

**Setup:** `uv sync --group pipeline`

**Prerequisites:**
- YouTube Data API key (Google Cloud Console) for `map_episodes.py`
- French VPN active before running `add_timestamps.py` (some videos are geo-restricted)
- Safari browser (cookies used by `add_timestamps.py` for YouTube auth)

### Script Map

| Script | Input | Output | Notes |
|--------|-------|--------|-------|
| `scripts/map_episodes.py --api-key KEY` | YouTube Data API | `output/episodes.json` | One-time; lists all @KaamelottOfficiel videos and maps title -> season/episode |
| `scripts/add_video_ids.py` | `quotes.json` + `episodes.json` | `quotes.json` enriched | Joins on season+episode, writes `youtubeVideoId` into each matching quote |
| `scripts/add_timestamps.py` | `quotes.json` | `quotes.json` enriched | Fetches French transcripts, fuzzy-matches quote text, writes `youtubeStartSeconds`. Caches transcripts in `output/transcripts/` |

### Enriched Output Model

Fields added to each quote by the pipeline:

```python
youtubeVideoId: str | None       # YouTube video ID for the episode
youtubeStartSeconds: int | None  # timestamp where the quote appears
```

Film quotes (`season is None`) are skipped by both enrichment scripts.

### Intermediate File

`output/episodes.json` — produced by `map_episodes.py`, consumed by `add_video_ids.py`:

```json
[
  {
    "season": "Livre I",
    "episode": "La Romance de Lancelot",
    "youtubeVideoId": "dQw4w9WgXcQ",
    "title": "La Romance de Lancelot - Kaamelott - Livre I"
  }
]
```

## Source Pages

- Main page: `https://fr.wikiquote.org/wiki/Kaamelott#Citations_des_personnages`
- Parsing stops at the `Extraits_de_dialogues` section
- Characters with many quotes have dedicated sub-pages (e.g. `/wiki/Kaamelott/Arthur`)

## Parsing Notes

- Section headers use `<div class="mw-heading mw-headingN"><hN>` (modern MediaWiki format)
- Quote text is in `<div class="citation">` elements
- References are in `<ul><li><div class="ref">` following each citation
- Sub-page links appear as `<dl><dd><a href="/wiki/Kaamelott/...">`
- Episode number prefixes (`"16 : Les tuteurs"`, `"68; Spiritueux"`, `"30 La Garde Royale"`) are stripped by `parse_reference()`
