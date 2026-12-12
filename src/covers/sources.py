import html as html_lib
import re
from collections.abc import Iterator
from urllib.parse import urljoin

from .fetch import Fetcher
from .model import Cover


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


def litres(fetcher: Fetcher, max_pages: int, max_items: int) -> Iterator[Cover]:
    seen: set[str] = set()
    total = 0
    for section in ("books", "audiobooks"):
        duplicate_pages = 0
        urls = (f"https://www.litres.com/{section}/?page={page}" for page in _pages(max_pages))
        for _, html in fetcher.many(urls):
            if not html:
                break
            cards = 0
            for chunk in html.split('data-testid="art__cover"')[1:]:
                href = _search(chunk, r'href="([^"]+)"')
                image = _search(chunk, r'src="(https://cdn\.litres\.ru/pub/c/[^"]+)"')
                if not href or not image or href in seen:
                    continue
                seen.add(href)
                cards += 1
                total += 1
                title = _text(_search(chunk, r'data-testid="art__title"[^>]*>(.*?)</a>'))
                author = _text(_search(chunk, r'data-testid="art__authorName--link"[^>]*>(.*?)</a>'))
                kind = "audiobook" if href.startswith("/audiobook/") else "book"
                yield Cover(
                    "litres.com", kind, title, author,
                    urljoin("https://www.litres.com", href), image,
                )
                if max_items and total >= max_items:
                    return
            duplicate_pages = duplicate_pages + 1 if not cards else 0
            # ponytail: litres repeats pages near the catalog end; two repeats mean stop
            if duplicate_pages >= 2:
                break


def author_today(fetcher: Fetcher, max_pages: int, max_items: int) -> Iterator[Cover]:
    total = 0
    for section, default_kind in (("ebook", "book"), ("audiobook", "audiobook")):
        urls = (
            f"https://author.today/work/genre/all/{section}?page={page}"
            for page in _pages(max_pages)
        )
        for _, html in fetcher.many(urls):
            if not html:
                break
            cards = 0
            for chunk in html.split('<div class="book-row">')[1:]:
                href = _search(chunk, r'href="(/(?:work|audiobook)/\d+)" class="book-cover-content')
                image = _search(chunk, r'<img src="(https://cm\.author\.today/[^"]+)"')
                if not href or not image:
                    continue
                cards += 1
                total += 1
                title = _text(_search(chunk, r'<div class="book-title">\s*<a[^>]*>(.*?)</a>'))
                author = _text(_search(chunk, r'<div class="book-author">\s*<a[^>]*>(.*?)</a>'))
                kind = "audiobook" if href.startswith("/audiobook/") else default_kind
                yield Cover(
                    "author.today", kind, title, author,
                    urljoin("https://author.today", href), html_lib.unescape(image),
                )
                if max_items and total >= max_items:
                    return
            if not cards:
                break


def litnet(fetcher: Fetcher, max_pages: int, max_items: int) -> Iterator[Cover]:
    seen: set[str] = set()
    total = 0
    # ponytail: the audiobook top reuses book URLs, so one row per cover is kept
    urls = (
        f"https://litnet.com/ru/top/all{'' if page == 1 else f'?page={page}'}"
        for page in _pages(max_pages)
    )
    for _, html in fetcher.many(urls):
        if not html:
            break
        cards = 0
        for chunk in html.split('class="lib-book-card ')[1:]:
            href = _search(chunk, r'class="book-card__cover" href="([^"]+)"')
            image = _search(chunk, r'<img[^>]+src="(https://publiccdn\.litnet\.com/books/covers/[^"]+)"')
            if not href or not image or href in seen:
                continue
            seen.add(href)
            cards += 1
            total += 1
            alt = re.search(r'alt="Книга «(.*?)» - (.*?) читать онлайн\."', chunk, re.DOTALL)
            title, author = (alt.group(1), alt.group(2)) if alt else ("", "")
            yield Cover("litnet.com", "book", _text(title), _text(author), href, image)
            if max_items and total >= max_items:
                return
        if not cards:
            break


def litrpg(fetcher: Fetcher, max_pages: int, max_items: int) -> Iterator[Cover]:
    seen: set[str] = set()
    total = 0
    for year in range(2025, 2008, -1):
        for page in _pages(max_pages):
            suffix = f"?page={page}" if page > 1 else ""
            html = fetcher.get(f"https://litrpg.ru/new_books_{year}{suffix}")
            if not html:
                break
            paths = [
                path for path in dict.fromkeys(re.findall(r'href="(/book\d+)"', html))
                if path not in seen
            ]
            if not paths:
                break
            seen.update(paths)
            for path, book_html in fetcher.many(paths):
                if not book_html:
                    continue
                image = _search(book_html, r'<img src="(/images/fics_covers/[^"]+)"')
                if not image:
                    continue
                total += 1
                title_line = _text(_search(book_html, r"<title>(.*?)</title>"))
                title, _, author = title_line.partition(" / ")
                yield Cover(
                    "litrpg.ru", "book", title, author,
                    urljoin("https://litrpg.ru", path), urljoin("https://litrpg.ru", image),
                )
                if max_items and total >= max_items:
                    return


ADAPTERS = {
    "litres.com": litres,
    "author.today": author_today,
    "litrpg.ru": litrpg,
    "litnet.com": litnet,
}
