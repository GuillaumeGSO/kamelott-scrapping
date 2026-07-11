#!/usr/bin/env python3
"""
For each quote with a youtubeVideoId, fetch the French transcript and find
the timestamp where the quote text appears. Writes youtubeStartSeconds back
into quotes.json. Transcripts are cached in output/transcripts/.

Usage:
    uv run python scripts/add_timestamps.py
"""

import http.cookiejar
import json
import re
import subprocess
import tempfile
import time
import unicodedata
from pathlib import Path

import requests
from rapidfuzz import fuzz
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import NoTranscriptFound, TranscriptsDisabled, VideoUnplayable

REPO_ROOT = Path(__file__).parent.parent
QUOTES_FILE = REPO_ROOT / "output" / "quotes.json"
TRANSCRIPTS_DIR = REPO_ROOT / "output" / "transcripts"

MIN_SCORE = 60
WINDOW_SIZE = 5
SLEEP_BETWEEN_FETCHES = 1.0  # seconds, avoids YouTube IP rate-limiting


def make_session(browser: str) -> requests.Session:
    cookies_file = Path(tempfile.gettempdir()) / "yt_cookies.txt"
    subprocess.run(
        ["uv", "run", "yt-dlp", "--cookies-from-browser", browser,
         "--cookies", str(cookies_file), "-s", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"],
        capture_output=True,
    )
    jar = http.cookiejar.MozillaCookieJar(str(cookies_file))
    jar.load(ignore_discard=True, ignore_expires=True)
    session = requests.Session()
    session.cookies = jar
    return session


def normalize(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return re.sub(r"\s+", " ", nfkd.encode("ascii", "ignore").decode("ascii").lower().strip())


def fetch_transcript(api: YouTubeTranscriptApi, video_id: str) -> list | None:
    try:
        result = api.fetch(video_id, languages=["fr"])
        return [{"text": s.text, "start": s.start} for s in result]
    except VideoUnplayable:
        print(f"  Geo-blocked {video_id}")
        return None
    except (NoTranscriptFound, TranscriptsDisabled):
        print(f"  No transcript {video_id}")
        return None
    except Exception as exc:
        print(f"  Error {video_id}: {exc}")
        return None


def find_timestamp(quote_text: str, transcript: list) -> int | None:
    norm_quote = normalize(quote_text)
    best_score, best_start = 0, None

    for i in range(len(transcript) - WINDOW_SIZE + 1):
        window = transcript[i: i + WINDOW_SIZE]
        window_text = " ".join(seg["text"] for seg in window)
        score = fuzz.partial_ratio(norm_quote, normalize(window_text))
        if score > best_score:
            best_score = score
            best_start = int(window[0]["start"])

    return best_start if best_score >= MIN_SCORE else None


def main():
    print("Loading Safari cookies…")
    api = YouTubeTranscriptApi(http_client=make_session("safari"))

    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    quotes = json.loads(QUOTES_FILE.read_text())
    candidates = [q for q in quotes if q.get("youtubeVideoId")]
    print(f"{len(candidates)} quotes with a video ID to process")

    transcript_cache: dict = {}
    matched = no_transcript = no_match = 0

    for i, quote in enumerate(candidates, 1):
        video_id = quote["youtubeVideoId"]

        if video_id not in transcript_cache:
            cache_file = TRANSCRIPTS_DIR / f"{video_id}.json"
            if cache_file.exists():
                transcript_cache[video_id] = json.loads(cache_file.read_text())
            else:
                print(f"  [{i}/{len(candidates)}] Fetching transcript {video_id} …")
                transcript = fetch_transcript(api, video_id)
                if transcript:
                    cache_file.write_text(json.dumps(transcript, ensure_ascii=False))
                transcript_cache[video_id] = transcript
                time.sleep(SLEEP_BETWEEN_FETCHES)

        transcript = transcript_cache[video_id]
        if not transcript:
            no_transcript += 1
            continue

        ts = find_timestamp(quote["text"], transcript)
        if ts is None:
            no_match += 1
            continue

        quote["youtubeStartSeconds"] = ts
        matched += 1

    QUOTES_FILE.write_text(json.dumps(quotes, ensure_ascii=False, indent=2))
    print(f"\nDone. {matched} timestamps added ({matched/len(candidates)*100:.1f}%)")
    print(f"  No transcript: {no_transcript}")
    print(f"  No match:      {no_match}")


if __name__ == "__main__":
    main()
