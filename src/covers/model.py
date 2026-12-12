from dataclasses import dataclass

HEADER = ("source", "kind", "title", "author", "page_url", "cover_url")


def clean(value: str) -> str:
    return " ".join(value.split())


@dataclass(slots=True)
class Cover:
    source: str
    kind: str
    title: str
    author: str
    page_url: str
    cover_url: str

    def row(self) -> tuple[str, ...]:
        values = (self.source, self.kind, self.title, self.author, self.page_url, self.cover_url)
        return tuple(clean(value) for value in values)
