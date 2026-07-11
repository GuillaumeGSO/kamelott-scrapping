#!/usr/bin/env python3
"""
Enrich quotes.json with youtubeVideoId from episodes.json.

Usage:
    uv run python scripts/enrich_quotes.py
"""

import json
import re
import unicodedata
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
QUOTES_FILE = REPO_ROOT / "output" / "quotes.json"
EPISODES_FILE = REPO_ROOT / "output" / "episodes.json"


def normalize(text: str) -> str:
    if not text:
        return ""
    nfkd = unicodedata.normalize("NFKD", text)
    return re.sub(r"\s+", " ", nfkd.encode("ascii", "ignore").decode("ascii").lower().strip())


def main():
    episodes = json.loads(EPISODES_FILE.read_text())
    episode_map = {(e["season"], normalize(e["episode"])): e["youtubeVideoId"] for e in episodes}

    quotes = json.loads(QUOTES_FILE.read_text())
    matched = 0
    for q in quotes:
        vid = episode_map.get((q["season"], normalize(q["episode"] or "")))
        if vid:
            q["youtubeVideoId"] = vid
            matched += 1

    QUOTES_FILE.write_text(json.dumps(quotes, ensure_ascii=False, indent=2))
    print(f"Enriched {matched}/{len(quotes)} quotes ({matched/len(quotes)*100:.1f}%)")


if __name__ == "__main__":
    main()
