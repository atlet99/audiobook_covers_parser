import unicodedata
from dataclasses import dataclass

HEADER = (
    "source",
    "kind",
    "title",
    "author",
    "page_url",
    "cover_url",
    "description",
    "released",
    "narrator",
)


def clean(value: str) -> str:
    return unicodedata.normalize("NFC", " ".join(value.split()))


@dataclass(slots=True)
class Cover:
    source: str
    kind: str
    title: str
    author: str
    page_url: str
    cover_url: str
    description: str = ""
    released: str = ""
    narrator: str = ""

    def row(self) -> tuple[str, ...]:
        values = (
            self.source,
            self.kind,
            self.title,
            self.author,
            self.page_url,
            self.cover_url,
            self.description,
            self.released,
            self.narrator,
        )
        return tuple(clean(value) for value in values)
