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

## TODO

- **Normalize unicode in scraper output** (`src/kamelott_scrapper/scraper.py`): bake the unicode cleanup into `save_quotes()` so future scrapes don't produce ambiguous characters (no-break spaces, smart apostrophes, curly quotes, ellipsis). Currently this normalization must be applied manually to `output/quotes.json` after each run.

---

## YouTube Enrichment Pipeline

The `scripts/` directory extends the dataset with YouTube video IDs and timestamps, linking each quote to the exact moment in its source episode. The enriched `output/quotes.json` is consumed by [kamelott-lambda](https://github.com/GuillaumeGSO/kamelott-lambda) to load into DynamoDB.

### Prerequisites

**Install pipeline dependencies:**

```bash
uv sync --group pipeline
```

**YouTube Data API key** - required for Step 1. Create one in [Google Cloud Console](https://console.cloud.google.com/) under *APIs & Services -> Credentials*.

**VPN (French server)** - required for Step 3. Some Kaamelott episodes on YouTube are geo-restricted to France. Connect to a French VPN server before running `add_timestamps.py`, otherwise those videos will be skipped with a `Geo-blocked` warning.

### Step 1 - Map episodes to YouTube videos (one-time)

```bash
uv run python scripts/map_episodes.py --api-key <YOUR_YOUTUBE_API_KEY>
```

Calls the YouTube Data API v3 to list all videos from the [@KaamelottOfficiel](https://www.youtube.com/@KaamelottOfficiel) uploads playlist and parses the season/episode from each title. Produces `output/episodes.json`:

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

### Step 2 - Add video IDs to quotes (one-time)

```bash
uv run python scripts/add_video_ids.py
```

Joins `output/quotes.json` with `output/episodes.json` by season + episode name and writes `youtubeVideoId` directly into each matching quote in `output/quotes.json`. Film quotes (no season/episode) are skipped.

### Step 3 - Add timestamps to quotes

> **Requires a French VPN** - connect before running this step.

```bash
uv run python scripts/add_timestamps.py
```

For each quote that has a `youtubeVideoId`, fetches the French transcript via `youtube-transcript-api` (using Safari cookies for authentication) and fuzzy-matches the quote text to find its start time. Writes `youtubeStartSeconds` back into `output/quotes.json`. Transcripts are cached in `output/transcripts/` to avoid re-fetching.

Videos that are geo-blocked outside France are logged as `Geo-blocked <video_id>` and skipped - connect to a French VPN and re-run to pick them up.

### Full pipeline order

```
uv run kamelott-scrapper                              # scrape quotes     -> output/quotes.json
uv run python scripts/map_episodes.py --api-key KEY  # map episodes       -> output/episodes.json
uv run python scripts/add_video_ids.py               # add video IDs      -> output/quotes.json (enriched)
uv run python scripts/add_timestamps.py              # add timestamps     -> output/quotes.json (enriched)
```

Then hand off `output/quotes.json` to [kamelott-lambda](https://github.com/GuillaumeGSO/kamelott-lambda) to load into DynamoDB.
