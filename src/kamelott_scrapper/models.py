from dataclasses import dataclass, field
from pydantic import BaseModel


class Quote(BaseModel):
    quoteId: str
    character: str
    text: str
    actorName: str
    film: str
    season: str | None = None
    episode: str | None = None


@dataclass
class CharacterEntry:
    name: str
    sub_page_url: str | None = None
    inline_quotes: list[Quote] = field(default_factory=list)
