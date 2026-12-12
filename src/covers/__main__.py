import csv
import gzip
import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from urllib.parse import urlparse

from .fetch import Fetcher
from .model import HEADER, Cover
from .sources import ADAPTERS


def load_env(path: Path = Path(".env")) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def adapter_for(url: str) -> Callable[[Fetcher, int, int], Iterator[Cover]] | None:
    host = urlparse(url).netloc.removeprefix("www.")
    for suffix, adapter in ADAPTERS.items():
        if host == suffix or host.endswith("." + suffix):
            return adapter
    return None


def main() -> int:
    load_env()
    sources = [item.strip() for item in os.environ.get("SOURCES", "").split(",") if item.strip()]
    if not sources:
        print("SOURCES is empty; see .env.example", file=sys.stderr)
        return 1
    max_pages = int(os.environ.get("MAX_PAGES", "0"))
    max_items = int(os.environ.get("MAX_ITEMS", "0"))
    delay = float(os.environ.get("REQUEST_DELAY", "1"))
    output = Path(os.environ.get("OUT", "data/covers.tsv.gz"))
    fetcher = Fetcher(delay)
    seen: set[tuple[str, str]] = set()
    rows: list[Cover] = []
    for url in sources:
        adapter = adapter_for(url)
        if adapter is None:
            print(f"skip unknown source: {url}", file=sys.stderr)
            continue
        for cover in adapter(fetcher, max_pages, max_items):
            key = (cover.source, cover.page_url)
            if key in seen:
                continue
            seen.add(key)
            rows.append(cover)
    output.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(output, "wt", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(HEADER)
        for cover in rows:
            writer.writerow(cover.row())
    print(f"{len(rows)} covers -> {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
