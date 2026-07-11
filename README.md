# Kaamelott Scraper

Scrapes all character quotes from the [French Wikiquote Kaamelott page](https://fr.wikiquote.org/wiki/Kaamelott) and outputs structured JSON.

## Quick Start

```bash
# Install dependencies
uv sync

# Run full scrape
uv run kamelott-scrapper

# Incremental update (re-fetches only pages changed since last run)
uv run kamelott-scrapper --update

# Quiet mode
uv run kamelott-scrapper --quiet
```

Output is written to `output/quotes.json`.

## Output Format

```json
[
  {
    "quoteId": "K2XGnTT5",
    "character": "Arthur",
    "text": "Si ça s'trouve ? Alors pour nous sortir de là...",
    "actorName": "Alexandre Astier",
    "film": "Kaamelott",
    "season": "Livre I",
    "episode": "Heat"
  }
]
```

`season` and `episode` are `null` for film references (e.g. *Kaamelott premier volet*). Episode number prefixes (e.g. `"16 : Les tuteurs"`) are stripped to keep only the name.

## Update Mechanism

On `--update`, the scraper queries the [MediaWiki API](https://fr.wikiquote.org/w/api.php) for current revision IDs of all previously scraped pages. Only pages whose revision ID changed since the last run are re-fetched and re-parsed. Revision state is stored in `output/state.json`.

## Tests

```bash
uv run pytest           # unit tests (no network, ~1s)
uv run pytest -m slow   # + live integration test (~20s)
```

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)

---

## YouTube Enrichment Pipeline

The `scripts/` directory extends the dataset with YouTube timestamps, linking each quote to the exact moment in its source episode. Output files are then consumed by [kamelott-lambda](https://github.com/GuillaumeGSO/kamelott-lambda) to load into DynamoDB.

### Additional setup

```bash
uv sync --group pipeline
```

### Step 1 — Map episodes to YouTube videos (one-time)
[@KaamelottOfficiel](https://www.youtube.com/@KaamelottOfficiel)

```bash
uv run python scripts/map_episodes.py --channel https://www.youtube.com/@KaamelottOfficiel
```

Uses `yt-dlp` to list all videos from the Kaamelott YouTube channel and parses the season/episode from each title. Produces `output/episodes.json`:

```json
[
  {
    "season": "Livre I",
    "episode": "La Romance de Lancelot",
    "youtube_video_id": "dQw4w9WgXcQ",
    "title": "Kaamelott - Livre I - La Romance de Lancelot"
  }
]
```

### Step 2 — Enrich quotes with YouTube timestamps (one-time)

```bash
uv run python scripts/enrich_quotes.py
```

For each TV quote in `output/quotes.json`, fetches the episode transcript from YouTube and fuzzy-matches the quote text to find its start timestamp. Produces `output/youtube_enrichment.json`. Film quotes (no season/episode) are skipped.

```json
[
  {
    "quoteId": "K2XGnTT5",
    "youtube_video_id": "dQw4w9WgXcQ",
    "youtube_start_seconds": 42
  }
]
```

### Full pipeline order

```
uv run kamelott-scrapper                                  # scrape quotes → output/quotes.json
uv run python scripts/map_episodes.py --channel <url>    # map episodes → output/episodes.json
uv run python scripts/enrich_quotes.py                   # match timestamps → output/youtube_enrichment.json
```

Then hand off `output/quotes.json` and `output/youtube_enrichment.json` to [kamelott-lambda](https://github.com/GuillaumeGSO/kamelott-lambda) to load into DynamoDB.
