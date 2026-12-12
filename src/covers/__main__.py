import csv
import gzip
import hashlib
import os
import sys
from collections.abc import Iterable
from pathlib import Path

from .fetch import Fetcher
from .model import HEADER, Cover
from .sources import ADAPTERS, SourceConfig
from .state import Journal


def load_env(path: Path = Path(".env")) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def source_config(source_id: str) -> SourceConfig | None:
    base = os.environ.get(f"{source_id.upper()}_URL", "").strip()
    return SourceConfig(source_id, base) if base else None


def write_tsv(path: Path, covers: Iterable[Cover]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(HEADER)
        for cover in covers:
            writer.writerow(cover.row())
    os.replace(tmp, path)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    load_env()
    sources = [item.strip() for item in os.environ.get("SOURCES", "").split(",") if item.strip()]
    if not sources:
        print("SOURCES is empty; see .env.example", file=sys.stderr)
        return 1
    max_pages = int(os.environ.get("MAX_PAGES", "0"))
    max_items = int(os.environ.get("MAX_ITEMS", "0"))
    delay = float(os.environ.get("REQUEST_DELAY", "1"))
    workers = int(os.environ.get("WORKERS", "2"))
    books_path = Path(os.environ.get("OUT_BOOKS", "data/books.tsv.gz"))
    audiobooks_path = Path(os.environ.get("OUT_AUDIOBOOKS", "data/audiobooks.tsv.gz"))
    journal = Journal(Path(os.environ.get("JOURNAL", "data/journal.jsonl")))
    fetcher = Fetcher(delay, workers)
    try:
        for source_id in sources:
            adapter = ADAPTERS.get(source_id.lower())
            cfg = source_config(source_id.lower())
            if adapter is None or cfg is None:
                print(f"skip source without adapter or SOURCE_*_URL: {source_id}", file=sys.stderr)
                continue
            before = len(journal.covers)
            for cover in adapter(fetcher, cfg, max_pages, max_items, journal):
                if journal.add(cover) and len(journal.covers) % 200 == 0:
                    print(f"{len(journal.covers)} rows", flush=True)
            fresh = len(journal.covers) - before
            print(
                f"{cfg.host}: +{fresh} (total {len(journal.covers)})",
                file=sys.stderr,
                flush=True,
            )
    finally:
        journal.close()
    covers = journal.rows()
    books = [cover for cover in covers if cover.kind == "book"]
    audiobooks = [cover for cover in covers if cover.kind == "audiobook"]
    write_tsv(books_path, books)
    write_tsv(audiobooks_path, audiobooks)
    checksums = books_path.parent / "SHA256SUMS"
    checksums.write_text(
        "".join(f"{sha256(path)}  {path.name}\n" for path in (books_path, audiobooks_path)),
        encoding="utf-8",
    )
    print(f"{len(books)} books -> {books_path}")
    print(f"{len(audiobooks)} audiobooks -> {audiobooks_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
