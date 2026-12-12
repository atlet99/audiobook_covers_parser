import html as html_lib
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

from .fetch import Fetcher
from .model import Cover
from .state import Journal


@dataclass(slots=True)
class SourceConfig:
    id: str
    base: str

    @property
    def host(self) -> str:
        return urlparse(self.base).netloc.removeprefix("www.")

    def url(self, path: str) -> str:
        return urljoin(self.base, path)


def _search(value: str, pattern: str) -> str | None:
    match = re.search(pattern, value, re.DOTALL)
    return match.group(1) if match else None


def _text(value: str | None) -> str:
    return html_lib.unescape(re.sub(r"<[^>]+>", " ", value or "")).strip()


def _pages(max_pages: int) -> Iterator[int]:
    page = 1
    while max_pages == 0 or page <= max_pages:
        yield page
        page += 1


def _todo(urls: Iterable[str], state: Journal | None) -> Iterator[str]:
    for url in urls:
        if state is None or not state.is_done(url):
            yield url


def source_1(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    max_items: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    total = 0
    for section in ("books", "audiobooks"):
        duplicate_pages = 0
        urls = (cfg.url(f"/{section}/?page={page}") for page in _pages(max_pages))
        for url, html in fetcher.many(_todo(urls, state)):
            if not html:
                break
            cards = 0
            for chunk in html.split('data-testid="art__cover"')[1:]:
                href = _search(chunk, r'href="([^"]+)"')
                image = _search(chunk, r'src="(https?://[^"]+/pub/c/[^"]+)"')
                if not href or not image or href in seen:
                    continue
                seen.add(href)
                cards += 1
                total += 1
                title = _text(_search(chunk, r'data-testid="art__title"[^>]*>(.*?)</a>'))
                author = _text(
                    _search(chunk, r'data-testid="art__authorName--link"[^>]*>(.*?)</a>')
                )
                kind = "audiobook" if "/audiobook/" in href else "book"
                yield Cover(cfg.host, kind, title, author, cfg.url(href), image)
                if max_items and total >= max_items:
                    return
            duplicate_pages = duplicate_pages + 1 if not cards else 0
            if state:
                state.mark_page(url)
            # ponytail: listings repeat pages near the catalog end; two repeats mean stop
            if duplicate_pages >= 2:
                break


def source_2(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    max_items: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    total = 0
    for section, default_kind in (("ebook", "book"), ("audiobook", "audiobook")):
        urls = (cfg.url(f"/work/genre/all/{section}?page={page}") for page in _pages(max_pages))
        for url, html in fetcher.many(_todo(urls, state)):
            if not html:
                break
            cards = 0
            for chunk in html.split('<div class="book-row">')[1:]:
                href = _search(chunk, r'href="(/(?:work|audiobook)/\d+)" class="book-cover-content')
                image = _search(chunk, r'<img src="(https?://[^"]+\.(?:jpe?g|png|webp)[^"]*)"')
                if not href or not image:
                    continue
                cards += 1
                total += 1
                title = _text(_search(chunk, r'<div class="book-title">\s*<a[^>]*>(.*?)</a>'))
                author = _text(_search(chunk, r'<div class="book-author">\s*<a[^>]*>(.*?)</a>'))
                kind = "audiobook" if "/audiobook/" in href else default_kind
                yield Cover(
                    cfg.host,
                    kind,
                    title,
                    author,
                    cfg.url(href),
                    html_lib.unescape(image),
                )
                if max_items and total >= max_items:
                    return
            if state:
                state.mark_page(url)
            if not cards:
                break


def source_4(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    max_items: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    total = 0
    # ponytail: the audiobook top reuses book URLs, so one row per cover is kept
    urls = (
        cfg.url(f"/ru/top/all{'' if page == 1 else f'?page={page}'}") for page in _pages(max_pages)
    )
    for url, html in fetcher.many(_todo(urls, state)):
        if not html:
            break
        cards = 0
        for chunk in html.split('class="lib-book-card ')[1:]:
            href = _search(chunk, r'class="book-card__cover" href="([^"]+)"')
            image = _search(chunk, r'<img[^>]+src="(https?://[^"]+/books/covers/[^"]+)"')
            if not href or not image or href in seen:
                continue
            seen.add(href)
            cards += 1
            total += 1
            alt = re.search(r'alt="Книга «(.*?)» - (.*?) читать онлайн\."', chunk, re.DOTALL)
            title, author = (alt.group(1), alt.group(2)) if alt else ("", "")
            yield Cover(cfg.host, "book", _text(title), _text(author), href, image)
            if max_items and total >= max_items:
                return
        if state:
            state.mark_page(url)
        if not cards:
            break


def source_3(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    max_items: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    total = 0
    for year in range(2025, 2008, -1):
        for page in _pages(max_pages):
            suffix = f"?page={page}" if page > 1 else ""
            page_url = cfg.url(f"/new_books_{year}{suffix}")
            if state and state.is_done(page_url):
                continue
            html = fetcher.get(page_url)
            if not html:
                break
            paths = [
                path
                for path in dict.fromkeys(re.findall(r'href="(/book\d+)"', html))
                if path not in seen
            ]
            if not paths:
                break
            seen.update(paths)
            book_urls = [cfg.url(path) for path in paths]
            if state:
                book_urls = [url for url in book_urls if not state.has_cover(cfg.host, url)]
            for book_url, book_html in fetcher.many(book_urls):
                if not book_html:
                    continue
                image = _search(book_html, r'<img src="(/images/fics_covers/[^"]+)"')
                if not image:
                    continue
                total += 1
                title_line = _text(_search(book_html, r"<title>(.*?)</title>"))
                title, _, author = title_line.partition(" / ")
                yield Cover(cfg.host, "book", title, author, book_url, cfg.url(image))
                if max_items and total >= max_items:
                    return
            if state:
                state.mark_page(page_url)


ADAPTERS = {
    "source_1": source_1,
    "source_2": source_2,
    "source_3": source_3,
    "source_4": source_4,
}
