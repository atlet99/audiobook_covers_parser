import csv
import gzip
import hashlib
import io
import os
import sys
import time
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
    # mtime=0 keeps identical data byte-identical, so publishing diffs real changes only
    with (
        tmp.open("wb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as compressed,
        io.TextIOWrapper(compressed, encoding="utf-8", newline="") as handle,
    ):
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


def source_alert(host: str, fresh: int, failed: int, error: str) -> str | None:
    if not failed and not error:
        return None
    detail = error or f"{failed} network failures"
    return f"{host}: {detail} (kept {fresh} new rows); crawl continues"


def flush(journal: Journal, books_path: Path, audiobooks_path: Path) -> None:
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


def main() -> int:
    load_env()
    sources = [item.strip() for item in os.environ.get("SOURCES", "").split(",") if item.strip()]
    if not sources:
        print("SOURCES is empty; see .env.example", file=sys.stderr)
        return 1
    max_pages = int(os.environ.get("MAX_PAGES", "0"))
    max_items = int(os.environ.get("MAX_ITEMS", "0"))
    # BATCHES=0 runs round after round until a round brings nothing new
    batches = int(os.environ.get("BATCHES", "1"))
    batch_sleep = float(os.environ.get("BATCH_SLEEP", "0"))
    delay = float(os.environ.get("REQUEST_DELAY", "1"))
    workers = int(os.environ.get("WORKERS", "2"))
    books_path = Path(os.environ.get("OUT_BOOKS", "data/books.tsv.gz"))
    audiobooks_path = Path(os.environ.get("OUT_AUDIOBOOKS", "data/audiobooks.tsv.gz"))
    journal = Journal(Path(os.environ.get("JOURNAL", "data/journal.jsonl")))
    fetcher = Fetcher(delay, workers)
    rounds = 0
    fresh_total = 0

    def save() -> None:
        # publish by actual change against origin/main, not by this run's rows:
        # a restart must ship the backlog the journal already holds
        if not journal.covers:
            return
        flush(journal, books_path, audiobooks_path)
        if os.environ.get("PUBLISH") == "1":
            from .publish import publish

            publish(books_path.parent)

    save()
    try:
        while batches == 0 or rounds < batches:
            rounds += 1
            fetcher.failures = 0
            fresh_total = 0
            for source_id in sources:
                adapter = ADAPTERS.get(source_id.lower())
                cfg = source_config(source_id.lower())
                if adapter is None or cfg is None:
                    print(f"skip source without adapter or URL: {source_id}", file=sys.stderr)
                    continue
                fresh = 0
                error = ""
                failures_before = fetcher.failures
                try:
                    for cover in adapter(fetcher, cfg, max_pages, journal):
                        if journal.add(cover):
                            fresh += 1
                            if max_items and fresh >= max_items:
                                break
                except Exception as exc:  # noqa: BLE001
                    # one broken source must never stop the others
                    error = f"{type(exc).__name__}: {exc}"
                    print(f"{cfg.host}: {error}", file=sys.stderr)
                fresh_total += fresh
                print(
                    f"{cfg.host}: +{fresh} (total {len(journal.covers)})",
                    file=sys.stderr,
                    flush=True,
                )
                save()
                alert = source_alert(cfg.host, fresh, fetcher.failures - failures_before, error)
                if alert:
                    try:
                        from .publish import send_alert

                        send_alert(alert)
                    except Exception as exc:  # noqa: BLE001
                        print(f"alert failed: {exc}", file=sys.stderr)
            if batches and rounds >= batches:
                break
            if fresh_total == 0:
                break
            if batch_sleep:
                time.sleep(batch_sleep)
    finally:
        journal.close()
    if batches == 0 and fresh_total == 0 and fetcher.failures:
        print("stopped with network failures; rerun to resume", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
