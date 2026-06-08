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
