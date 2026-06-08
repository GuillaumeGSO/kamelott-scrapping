import re
from bs4 import BeautifulSoup, Tag

import shortuuid

from .models import CharacterEntry, Quote

BASE_URL = "https://fr.wikiquote.org"
START_SECTION_ID = "Citations_des_personnages"
STOP_SECTION_ID = "Extraits_de_dialogues"


def _text(tag: Tag) -> str:
    return tag.get_text(separator=" ", strip=True)


def parse_reference(text: str) -> dict:
    """
    Parse a rendered {{Réf Série}} or {{Réf Film}} reference string.
    Returns a dict with actorName, film, season, episode keys.
    """
    # Normalize whitespace and fix span-separated parentheses: "( 2021 )" → "(2021)"
    text = re.sub(r"\s+", " ", text).strip().rstrip(".")
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"\s+\)", ")", text)

    # Split off the writer ("écrit par …")
    if ", écrit par " in text:
        main, _ = text.split(", écrit par ", 1)
    else:
        main = text

    parts = [p.strip() for p in main.split(", ")]

    def clean_episode(ep: str) -> str:
        # Strip leading episode number in all observed formats:
        # "16 : Les tuteurs", "68; Spiritueux", "30 La Garde Royale", "99/100 : Le Désordre"
        cleaned = re.sub(r"^[\d/]+\s*[;:]?\s*(?=\D)", "", ep).strip()
        return cleaned if cleaned else ep

    if len(parts) >= 4:
        return dict(actorName=parts[0], film=parts[1], season=parts[2], episode=clean_episode(", ".join(parts[3:])))
    elif len(parts) == 3:
        return dict(actorName=parts[0], film=parts[1], season=parts[2])
    elif len(parts) == 2:
        return dict(actorName=parts[0], film=parts[1])
    else:
        return dict(actorName=main, film="")


def _is_heading_div(tag: Tag, level: int) -> bool:
    classes = tag.get("class", [])
    return tag.name == "div" and f"mw-heading{level}" in classes


def _heading_id(tag: Tag) -> str | None:
    for hname in ("h2", "h3", "h4"):
        h = tag.find(hname)
        if h:
            return h.get("id")
    return None


def _heading_text(tag: Tag) -> str:
    for hname in ("h2", "h3", "h4"):
        h = tag.find(hname)
        if h:
            for edit_span in h.find_all(class_="mw-editsection"):
                edit_span.decompose()
            return h.get_text(strip=True)
    return tag.get_text(strip=True)


def _make_quote(character: str, text: str, ref: dict) -> Quote:
    return Quote(quoteId=shortuuid.uuid()[:8], character=character, text=text, **ref)


def _extract_quotes(container_tags: list[Tag], character: str) -> list[Quote]:
    """
    Extract quotes from a list of sibling tags.

    Handles:
    - <div class="citation"> followed by <ul><li><div class="ref">
    - <p> quote followed by <ul><li> references (sub-page fallback)
    - <dl><dd> pairs (legacy inline format)
    """
    quotes: list[Quote] = []
    i = 0
    while i < len(container_tags):
        tag = container_tags[i]

        # Pattern 1: <div class="citation"> followed by <ul>
        if tag.name == "div" and "citation" in tag.get("class", []):
            text = _text(tag).strip()
            ref: dict = {}
            if i + 1 < len(container_tags) and container_tags[i + 1].name == "ul":
                li = container_tags[i + 1].find("li")
                if li:
                    ref = parse_reference(_text(li))
                i += 2
            else:
                i += 1
            if text:
                quotes.append(_make_quote(character, text, ref))
            continue

        # Pattern 2: <p> followed by <ul>
        if tag.name == "p" and i + 1 < len(container_tags) and container_tags[i + 1].name == "ul":
            text = _text(tag).strip()
            li = container_tags[i + 1].find("li")
            ref = parse_reference(_text(li)) if li else {}
            i += 2
            if text and not text.startswith("Voir") and len(text) > 5:
                quotes.append(_make_quote(character, text, ref))
            continue

        # Pattern 3: <dl><dd> pairs
        if tag.name == "dl":
            dds = tag.find_all("dd")
            if dds:
                text = _text(dds[0]).strip()
                ref = parse_reference(_text(dds[1])) if len(dds) >= 2 else {}
                if text and not text.startswith("Voir") and len(text) > 5:
                    quotes.append(_make_quote(character, text, ref))

        i += 1

    return quotes


def parse_character_page(html: str, character_name: str) -> list[Quote]:
    """Parse a dedicated character sub-page (e.g. /wiki/Kaamelott/Arthur)."""
    soup = BeautifulSoup(html, "lxml")
    parser_output = soup.find(class_="mw-parser-output")
    if not parser_output:
        content = soup.find(id="mw-content-text")
        parser_output = (content.find(class_="mw-parser-output") or content) if content else None
    if not parser_output:
        return []
    return _extract_quotes([t for t in parser_output.children if isinstance(t, Tag)], character_name)


def parse_main_page(html: str) -> list[CharacterEntry]:
    """
    Parse the main Kaamelott page and return a list of CharacterEntry.
    Each entry either has a sub_page_url to follow, or inline_quotes already parsed.
    """
    soup = BeautifulSoup(html, "lxml")
    parser_output = soup.find(class_="mw-parser-output")
    if not parser_output:
        return []

    children = [t for t in parser_output.children if isinstance(t, Tag)]

    start_idx, stop_idx = None, len(children)
    for idx, tag in enumerate(children):
        if _is_heading_div(tag, 2):
            hid = _heading_id(tag)
        elif tag.name == "h2":
            span = tag.find("span", class_="mw-headline")
            hid = (span.get("id") if span else None) or tag.get("id")
        else:
            continue
        if hid == START_SECTION_ID:
            start_idx = idx
        elif hid == STOP_SECTION_ID and start_idx is not None:
            stop_idx = idx
            break

    if start_idx is None:
        return []

    characters: list[CharacterEntry] = []
    current_name: str | None = None
    current_tags: list[Tag] = []

    def flush(name: str, tags: list[Tag]) -> None:
        for t in tags:
            if t.name in ("dl", "p"):
                a = t.find("a", href=re.compile(r"^/wiki/Kaamelott/"))
                if a:
                    characters.append(CharacterEntry(name=name, sub_page_url=BASE_URL + a["href"]))
                    return
        characters.append(CharacterEntry(name=name, inline_quotes=_extract_quotes(tags, name)))

    for tag in children[start_idx + 1 : stop_idx]:
        is_h3 = _is_heading_div(tag, 3) or tag.name == "h3"
        if is_h3:
            if current_name:
                flush(current_name, current_tags)
            current_name = _heading_text(tag) if _is_heading_div(tag, 3) else tag.get_text(strip=True)
            current_tags = []
        else:
            current_tags.append(tag)

    if current_name:
        flush(current_name, current_tags)

    return characters
