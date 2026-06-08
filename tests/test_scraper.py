"""
Unit and integration tests for the Kaamelott scraper.

Unit tests (fast, offline): run with `uv run pytest`
Integration tests (live HTTP): run with `uv run pytest -m slow`
"""

import pytest

from kamelott_scrapper.parser import parse_reference, parse_main_page, parse_character_page
from kamelott_scrapper.models import Quote


# ---------------------------------------------------------------------------
# Fixtures: minimal HTML snippets that mimic Wikiquote rendered output
# ---------------------------------------------------------------------------

MAIN_PAGE_INLINE_HTML = """
<html><body>
<div class="mw-parser-output">
  <div class="mw-heading mw-heading2"><h2 id="Citations_des_personnages">Citations des personnages</h2></div>

  <div class="mw-heading mw-heading3"><h3 id="Alzagar">Alzagar</h3></div>
  <div class="citation">Alors, je vais être honnête avec vous.</div>
  <ul><li><div class="ref">Guillaume Gallienne, Kaamelott premier volet (2021), écrit par Alexandre Astier.</div></li></ul>

  <div class="mw-heading mw-heading2"><h2 id="Extraits_de_dialogues">Extraits de dialogues</h2></div>
</div>
</body></html>
"""

MAIN_PAGE_SUBPAGE_HTML = """
<html><body>
<div class="mw-parser-output">
  <div class="mw-heading mw-heading2"><h2 id="Citations_des_personnages">Citations des personnages</h2></div>

  <div class="mw-heading mw-heading3"><h3 id="Arthur">Arthur</h3></div>
  <dl><dd><i>Voir le recueil de citations : </i><a href="/wiki/Kaamelott/Arthur" title="Kaamelott/Arthur">Arthur</a></dd></dl>

  <div class="mw-heading mw-heading2"><h2 id="Extraits_de_dialogues">Extraits de dialogues</h2></div>
</div>
</body></html>
"""

CHARACTER_PAGE_HTML = """
<html><body>
<div id="mw-content-text">
<div class="mw-parser-output">
  <p>Si ça s'trouve ? Alors pour nous sortir de là il va nous falloir un peu plus solide que du "si ça s'trouve" !</p>
  <ul><li>Alexandre Astier, <i>Kaamelott</i>, Livre I, <i>Heat</i>, écrit par Alexandre Astier.</li></ul>

  <p>Y'a pas à dire, dès qu'il y a du dessert, le repas est tout de suite plus chaleureux !</p>
  <ul><li>Alexandre Astier, <i>Kaamelott</i>, Livre I, <i>La tarte aux myrtilles</i>, écrit par Alexandre Astier.</li></ul>
</div>
</div>
</body></html>
"""

CHARACTER_PAGE_CITATION_CLASS_HTML = """
<html><body>
<div id="mw-content-text">
<div class="mw-parser-output">
  <div class="citation">En fait, je m'en suis pris deux, mais j'ai cherché la merde.</div>
  <ul><li>Emmanuel Meirieu, Kaamelott, Livre VI, 6 : Nuptiae, écrit par Alexandre Astier.</li></ul>
</div>
</div>
</body></html>
"""


# ---------------------------------------------------------------------------
# Unit tests: parse_reference
# ---------------------------------------------------------------------------

def test_parse_reference_serie():
    ref = parse_reference("Alexandre Astier, Kaamelott, Livre I, Heat, écrit par Alexandre Astier.")
    assert ref["actorName"] == "Alexandre Astier"
    assert ref["film"] == "Kaamelott"
    assert ref["season"] == "Livre I"
    assert ref["episode"] == "Heat"


def test_parse_reference_episode_number_stripped():
    ref = parse_reference("Emmanuel Meirieu, Kaamelott, Livre VI, 6 : Nuptiae, écrit par Alexandre Astier.")
    assert ref["film"] == "Kaamelott"
    assert ref["season"] == "Livre VI"
    assert ref["episode"] == "Nuptiae"


def test_parse_reference_episode_number_stripped_variant():
    ref = parse_reference("Some Actor, Kaamelott, Livre IV, 16 : Les tuteurs, écrit par Alexandre Astier.")
    assert ref["episode"] == "Les tuteurs"


def test_parse_reference_film():
    ref = parse_reference("Guillaume Gallienne, Kaamelott premier volet (2021), écrit par Alexandre Astier.")
    assert ref["actorName"] == "Guillaume Gallienne"
    assert ref["film"] == "Kaamelott premier volet (2021)"
    assert ref.get("season") is None
    assert ref.get("episode") is None


def test_parse_reference_no_ecrit_par():
    ref = parse_reference("Some Actor, Some Show, Season 1, Episode 5.")
    assert ref["actorName"] == "Some Actor"
    assert ref["film"] == "Some Show"
    assert ref["season"] == "Season 1"
    assert ref["episode"] == "Episode 5"


# ---------------------------------------------------------------------------
# Unit tests: parse_main_page
# ---------------------------------------------------------------------------

def test_parse_main_page_finds_section():
    chars = parse_main_page(MAIN_PAGE_INLINE_HTML)
    assert len(chars) == 1
    assert chars[0].name == "Alzagar"


def test_parse_main_page_inline_quotes():
    chars = parse_main_page(MAIN_PAGE_INLINE_HTML)
    alzagar = chars[0]
    assert alzagar.sub_page_url is None
    assert len(alzagar.inline_quotes) == 1
    assert "honnête" in alzagar.inline_quotes[0].text


def test_parse_main_page_subpage_link():
    chars = parse_main_page(MAIN_PAGE_SUBPAGE_HTML)
    arthur = chars[0]
    assert arthur.name == "Arthur"
    assert arthur.sub_page_url == "https://fr.wikiquote.org/wiki/Kaamelott/Arthur"
    assert arthur.inline_quotes == []


def test_parse_main_page_stops_at_next_section():
    chars = parse_main_page(MAIN_PAGE_INLINE_HTML)
    assert "Extraits de dialogues" not in [c.name for c in chars]


# ---------------------------------------------------------------------------
# Unit tests: parse_character_page
# ---------------------------------------------------------------------------

def test_parse_character_page_basic():
    quotes = parse_character_page(CHARACTER_PAGE_HTML, "Arthur")
    assert len(quotes) == 2
    assert quotes[0].character == "Arthur"
    assert "si ça s'trouve" in quotes[0].text.lower()


def test_parse_character_page_references():
    quotes = parse_character_page(CHARACTER_PAGE_HTML, "Arthur")
    assert quotes[0].actorName == "Alexandre Astier"
    assert quotes[0].film == "Kaamelott"
    assert quotes[0].season == "Livre I"
    assert quotes[0].episode == "Heat"


def test_parse_character_page_citation_class():
    quotes = parse_character_page(CHARACTER_PAGE_CITATION_CLASS_HTML, "Appius Manilius")
    assert len(quotes) == 1
    assert "cherché la merde" in quotes[0].text
    assert quotes[0].episode == "Nuptiae"


# ---------------------------------------------------------------------------
# Unit tests: quoteId uniqueness
# ---------------------------------------------------------------------------

def test_quote_ids_unique():
    all_quotes = []
    for _ in range(50):
        all_quotes.extend(parse_character_page(CHARACTER_PAGE_HTML, "Arthur"))
    ids = [q.quoteId for q in all_quotes]
    assert len(set(ids)) == len(ids), "Duplicate quoteIds detected across parse calls"


# ---------------------------------------------------------------------------
# Unit tests: updater revision detection
# ---------------------------------------------------------------------------

def test_update_detects_changed_revid():
    stored = {"Kaamelott": {"revid": 100, "scraped_at": "2026-01-01T00:00:00Z"}}
    current = {"Kaamelott": 101}
    changed = [t for t in stored if current.get(t, -1) != stored[t]["revid"]]
    assert "Kaamelott" in changed


def test_update_no_change():
    stored = {"Kaamelott": {"revid": 100, "scraped_at": "2026-01-01T00:00:00Z"}}
    current = {"Kaamelott": 100}
    changed = [t for t in stored if current.get(t, -1) != stored[t]["revid"]]
    assert changed == []


# ---------------------------------------------------------------------------
# Integration test: live Wikiquote scrape
# ---------------------------------------------------------------------------

@pytest.mark.slow
def test_live_scrape(tmp_path, monkeypatch):
    """Full live scrape against real Wikiquote pages."""
    import kamelott_scrapper.scraper as scraper_module

    output_dir = tmp_path / "output"
    monkeypatch.setattr(scraper_module, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(scraper_module, "QUOTES_FILE", output_dir / "quotes.json")
    monkeypatch.setattr(scraper_module, "STATE_FILE", output_dir / "state.json")

    from kamelott_scrapper.scraper import run
    quotes, revisions = run(verbose=True)

    assert len(quotes) > 0, "No quotes scraped"

    arthur_quotes = [q for q in quotes if q.character == "Arthur"]
    assert len(arthur_quotes) > 0, "No Arthur quotes found"
    assert any(q.season == "Livre I" for q in arthur_quotes), "No Arthur Livre I quotes"

    alzagar_quotes = [q for q in quotes if q.character == "Alzagar"]
    assert len(alzagar_quotes) > 0, "No Alzagar quotes found"

    ids = [q.quoteId for q in quotes]
    assert len(set(ids)) == len(ids), "Duplicate quoteIds found"

    assert all(q.text.strip() for q in quotes), "Some quotes have empty text"

    assert len(revisions) > 0, "No revision IDs fetched"

    numbered = [q for q in quotes if q.episode and q.episode[0].isdigit()]
    assert numbered == [], f"Episodes still starting with digit: {[q.episode for q in numbered]}"
