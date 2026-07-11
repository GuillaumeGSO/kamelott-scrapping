#!/usr/bin/env python3
"""
Fetch all Kaamelott YouTube videos via the YouTube Data API v3 and map them
to season/episode strings matching quotes.json.

Usage:
    uv run python scripts/map_episodes.py --api-key <YOUR_KEY>
"""

import argparse
import json
import re
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).parent.parent
OUTPUT_PATH = REPO_ROOT / "output" / "episodes.json"
UPLOADS_PLAYLIST_ID = "UUXzt21wguxoJGo7TFBXNRgw"
YT_API_URL = "https://www.googleapis.com/youtube/v3/playlistItems"

# Titles look like: "La Romance de Lancelot - Kaamelott - Livre I"
# or: "Lacrimosa - Kaamelott - Livre VI - Episode 8"
TITLE_RE = re.compile(
    r"^(?P<episode>.+?)\s*[-–]\s*Kaamelott\s*[-–]\s*(?P<season>Livre\s+[IVX]+)",
    re.IGNORECASE,
)


def normalize(text: str) -> str:
    import unicodedata
    nfkd = unicodedata.normalize("NFKD", text)
    return re.sub(r"\s+", " ", nfkd.encode("ascii", "ignore").decode("ascii").strip())


def parse_title(title: str) -> tuple[str, str] | None:
    m = TITLE_RE.match(title)
    if not m:
        return None
    # "Livre VI" — keep Roman numeral uppercase, don't use .title()
    raw_season = re.sub(r"\s+", " ", m.group("season").strip())
    parts = raw_season.split(" ", 1)
    season = parts[0].capitalize() + " " + parts[1].upper()
    episode = normalize(m.group("episode").strip())
    return season, episode


def fetch_all_videos(api_key: str) -> list[dict]:
    videos, page_token = [], None
    with httpx.Client() as client:
        while True:
            params = {"part": "snippet", "playlistId": UPLOADS_PLAYLIST_ID, "maxResults": 50, "key": api_key}
            if page_token:
                params["pageToken"] = page_token
            data = client.get(YT_API_URL, params=params).raise_for_status().json()
            for item in data["items"]:
                snippet = item["snippet"]
                videos.append({"title": snippet["title"], "youtube_video_id": snippet["resourceId"]["videoId"]})
            print(f"  Fetched {len(videos)} videos…")
            page_token = data.get("nextPageToken")
            if not page_token:
                break
    return videos


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-key", required=True)
    args = parser.parse_args()

    videos = fetch_all_videos(args.api_key)
    print(f"Total videos fetched: {len(videos)}")

    episodes, skipped = [], 0
    for v in videos:
        parsed = parse_title(v["title"])
        if not parsed:
            skipped += 1
            continue
        season, episode = parsed
        episodes.append({"season": season, "episode": episode, "youtubeVideoId": v["youtube_video_id"], "title": v["title"]})

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(episodes, ensure_ascii=False, indent=2))
    print(f"Mapped {len(episodes)} episodes ({skipped} skipped) → {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
