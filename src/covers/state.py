import json
from pathlib import Path

from .model import Cover


class Journal:
    """Append-only JSONL journal: resume long crawls after interruption."""

    def __init__(self, path: Path):
        self.path = path
        self.covers: dict[tuple[str, str], Cover] = {}
        self.pages: set[str] = set()
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue  # torn last line after a crash
                if record.get("k") == "page":
                    self.pages.add(record["u"])
                elif record.get("k") == "cover":
                    cover = Cover(
                        record["source"],
                        record["kind"],
                        record["title"],
                        record["author"],
                        record["page_url"],
                        record["cover_url"],
                        record.get("description", ""),
                        record.get("released", ""),
                        record.get("narrator", ""),
                        record.get("genre", ""),
                    )
                    self.covers[(cover.source, cover.page_url)] = cover
        path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = path.open("a", encoding="utf-8")

    def is_done(self, page_url: str) -> bool:
        return page_url in self.pages

    def mark_page(self, page_url: str) -> None:
        self.pages.add(page_url)
        self._write({"k": "page", "u": page_url})

    def has_cover(self, source: str, page_url: str) -> bool:
        return (source, page_url) in self.covers

    def add(self, cover: Cover) -> bool:
        key = (cover.source, cover.page_url)
        old = self.covers.get(key)
        if old is not None:
            # a re-parse may know fields the first parse did not; fill the gaps
            merged = False
            for field in ("title", "author", "description", "released", "narrator", "genre"):
                if not getattr(old, field) and getattr(cover, field):
                    setattr(old, field, getattr(cover, field))
                    merged = True
            if merged:
                self._write_cover(old)
            return False
        self.covers[key] = cover
        self._write_cover(cover)
        return True

    def _write_cover(self, cover: Cover) -> None:
        self._write(
            {
                "k": "cover",
                "source": cover.source,
                "kind": cover.kind,
                "title": cover.title,
                "author": cover.author,
                "page_url": cover.page_url,
                "cover_url": cover.cover_url,
                "description": cover.description,
                "released": cover.released,
                "narrator": cover.narrator,
                "genre": cover.genre,
            }
        )

    def rows(self) -> list[Cover]:
        return list(self.covers.values())

    def close(self) -> None:
        self._handle.close()

    def _write(self, record: dict) -> None:
        self._handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._handle.flush()
