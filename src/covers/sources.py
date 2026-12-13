import html as html_lib
import json
import os
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from itertools import count, islice
from urllib.parse import quote, urljoin, urlparse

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


def _genres(*values: str | None) -> str:
    parts: list[str] = []
    for value in values:
        for part in re.split(r"[/,]", _text(value)):
            part = part.strip()
            if part and part not in parts:
                parts.append(part)
    return ", ".join(parts)


def _pages() -> Iterator[int]:
    return count(1)


def _refresh() -> bool:
    # re-parse finished pages to backfill fields added after the first crawl
    return os.environ.get("REFRESH") == "1"


def _todo(urls: Iterable[str], state: Journal | None, max_pages: int) -> Iterator[str]:
    # the budget counts pages that still need fetching, so every run advances
    if _refresh():
        # backfill mode: revisit only what was already parsed, never the tail
        done = urls if state is None else (url for url in urls if state.is_done(url))
        yield from islice(done, max_pages or None)
        return
    fresh = (url for url in urls if state is None or not state.is_done(url))
    yield from islice(fresh, max_pages or None)


def source_1(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    # ponytail: the site ignores ?page= and serves one repeated shelf; the public
    # API windows ~20k arts by offset, which is the whole reachable catalogue
    api = f"https://api.{cfg.host}/foundation/api/arts?limit=100&o=new&offset="
    cdn = f"https://cdn.{cfg.host}"
    offset = 0
    fetched = 0
    while offset <= 20000:
        url = f"{api}{offset}"
        # offset 0 is refetched every run: new arts arrive at the head and shift the rest
        if offset and state and state.is_done(url):
            offset += 100
            continue
        if max_pages and fetched >= max_pages:
            return
        body = fetcher.get(url)
        if not body:
            break
        fetched += 1
        try:
            page = json.loads(body)
        except ValueError:
            break
        arts = (page.get("payload") or {}).get("data") or []
        if not arts:
            break
        for art in arts:
            href = art.get("url")
            image = art.get("cover_url")
            if not href or not image:
                continue
            persons = art.get("persons") or []
            author = ", ".join(p["full_name"] for p in persons if p.get("full_name"))
            kind = "audiobook" if art.get("art_type") == 1 else "book"
            released = (art.get("last_released_at") or art.get("date_written_at") or "")[:10]
            yield Cover(
                cfg.host,
                kind,
                art.get("title") or "",
                author,
                cfg.url(href),
                f"{cdn}{image}",
                released=released,
            )
        if state:
            state.mark_page(url)
        offset += 100


def source_2(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    for section, default_kind in (("ebook", "book"), ("audiobook", "audiobook")):
        urls = (cfg.url(f"/work/genre/all/{section}?page={page}") for page in _pages())
        for url, html in fetcher.many(_todo(urls, state, max_pages)):
            if not html:
                break
            cards = 0
            for chunk in html.split('<div class="book-row">')[1:]:
                href = _search(chunk, r'href="(/(?:work|audiobook)/\d+)" class="book-cover-content')
                image = _search(chunk, r'<img src="(https?://[^"]+\.(?:jpe?g|png|webp)[^"]*)"')
                if not href or not image or href in seen:
                    continue
                seen.add(href)
                cards += 1
                title = _text(_search(chunk, r'<div class="book-title">\s*<a[^>]*>(.*?)</a>'))
                author = _text(_search(chunk, r'<div class="book-author">\s*<a[^>]*>(.*?)</a>'))
                description = _text(
                    _search(chunk, r'class="annotation rich-text-content">(.*?)</div>')
                )
                genre = _genres(_search(chunk, r'class="book-genres">(.*?)</div>'))
                kind = "audiobook" if "/audiobook/" in href else default_kind
                yield Cover(
                    cfg.host,
                    kind,
                    title,
                    author,
                    cfg.url(href),
                    html_lib.unescape(image),
                    description=description,
                    genre=genre,
                )
            if state and cards:
                state.mark_page(url)
            if not cards:
                break


def source_4(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    # ponytail: the audiobook top reuses book URLs, so one row per cover is kept
    urls = (cfg.url(f"/ru/top/all{'' if page == 1 else f'?page={page}'}") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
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
            alt = re.search(r'alt="Книга «(.*?)» - (.*?) читать онлайн\."', chunk, re.DOTALL)
            title, author = (alt.group(1), alt.group(2)) if alt else ("", "")
            yield Cover(cfg.host, "book", _text(title), _text(author), href, image)
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_3(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    fetched = 0
    for year in range(date.today().year, 2008, -1):
        page = 1
        while True:
            suffix = f"?page={page}" if page > 1 else ""
            page_url = cfg.url(f"/new_books_{year}{suffix}")
            if not (state and state.is_done(page_url)):
                if max_pages and fetched >= max_pages:
                    return
                html = fetcher.get(page_url)
                if not html:
                    break
                fetched += 1
                paths = [
                    path
                    for path in dict.fromkeys(re.findall(r'href="(/book\d+)"', html))
                    if path not in seen
                ]
                if not paths:
                    break
                seen.update(paths)
                book_urls = [cfg.url(path) for path in paths]
                if state and not _refresh():
                    book_urls = [url for url in book_urls if not state.has_cover(cfg.host, url)]
                failed = 0
                for book_url, book_html in fetcher.many(book_urls):
                    image = _search(book_html or "", r'<img src="(/images/fics_covers/[^"]+)"')
                    if not image:
                        failed += 1
                        continue
                    title_line = _text(_search(book_html, r"<title>(.*?)</title>"))
                    title, _, author = title_line.partition(" / ")
                    description = _text(
                        _search(book_html, r'<meta name="description" content="([^"]*)"')
                    )
                    genre = _genres(
                        _search(book_html, r"Жанр:</div>\s*<div class=\"content\">(.*?)</div>")
                    )
                    yield Cover(
                        cfg.host,
                        "book",
                        title,
                        author,
                        book_url,
                        cfg.url(image),
                        description=description,
                        genre=genre,
                    )
                # a page with failed details stays open so the next run retries them
                if state and not failed:
                    state.mark_page(page_url)
            page += 1


def source_5(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (cfg.url("/index/" if page == 1 else f"/index/page{page}/") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split("content__main__articles--item")[1:]:
            href = _search(chunk, r'href="(https?://[^"]+)" class="content__article-main-link')
            image = _search(chunk, r'<img src="(https?://[^"]+/uploads/media/topic/[^"]+)"')
            alt = _search(chunk, r'class=" topic js-topic" alt="([^"]*)"')
            if not href or not image or not alt or href in seen:
                continue
            seen.add(href)
            cards += 1
            text = _text(alt)
            author, _, title = text.partition(" – ")
            if not title:
                title, author = text, ""
            description = _text(
                _search(chunk, r'class="description__article-main[^"]*">(.*?)</span>')
            )
            narrator = _text(_search(chunk, r"icon--performer.*?<a[^>]*>(.*?)</a>"))
            genre = _genres(_search(chunk, r'class="section__title".*?<span>(.*?)</span>'))
            yield Cover(
                cfg.host,
                "audiobook",
                title,
                author,
                href,
                image,
                description=description,
                narrator=narrator,
                genre=genre,
            )
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_6(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    # ponytail: the listing has no pagination, the sitemap is the catalogue;
    # it is re-read every run (one request) and details are skipped via has_cover
    sitemap_url = cfg.url("/sitemap-audiobooks.xml")
    xml = fetcher.get(sitemap_url)
    if not xml:
        return
    urls = re.findall(r"<loc>(https?://[^<]+/audiobook/[^<]+)</loc>", xml)
    if state and not _refresh():
        urls = [url for url in urls if not state.has_cover(cfg.host, url)]
    for url, html in fetcher.many(dict.fromkeys(urls)):
        if not html:
            continue
        image = _search(html, r'<meta property="og:image" content="([^"]+)"')
        line = _text(_search(html, r'<meta property="og:title" content="([^"]+)"'))
        parts = [part.strip() for part in line.split(" — ") if part.strip()]
        if not image or not parts:
            continue
        author = parts[-1] if len(parts) >= 3 else ""
        description = _text(_search(html, r'<meta property="og:description" content="([^"]*)"'))
        narrator = _text(_search(html, r"Читает:</em>\s*<a[^>]*>(.*?)</a>"))
        released = _search(html, r'"uploadDate":"([^"]+)"') or ""
        genre = _genres(*re.findall(r"Жанр:</em>\s*<a[^>]*>(.*?)</a>", html))
        yield Cover(
            cfg.host,
            "audiobook",
            parts[0],
            author,
            url,
            image,
            description=description,
            released=released,
            narrator=narrator,
            genre=genre,
        )


def source_7(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (cfg.url("/" if page == 1 else f"/?page={page}") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('class="b-showshort"')[1:]:
            href = _search(chunk, r'class="b-showshort__title_link" href="([^"]+)"')
            image = _search(chunk, r'class="b-showshort__cover_image"[^>]*src="([^"]+)"')
            title = _text(_search(chunk, r'class="b-showshort__title_link"[^>]*>(.*?)</a>'))
            author = _text(_search(chunk, r"Автор:\s*<a[^>]*>(.*?)</a>"))
            if not href or not image or not title or href in seen:
                continue
            seen.add(href)
            cards += 1
            yield Cover(cfg.host, "audiobook", title, author, href, cfg.url(image))
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_8(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    offset = 0
    fetched = 0
    while True:
        request = quote(f"v6/audiobooks/new?limit=100&offset={offset}", safe="")
        url = cfg.url(f"/elements/objects?request={request}")
        if state and state.is_done(url):
            offset += 100
            continue
        if max_pages and fetched >= max_pages:
            return
        html = fetcher.get(url)
        if not html:
            break
        fetched += 1
        cards = 0
        for chunk in html.split('data-object-type="Audiobook"')[1:]:
            href = _search(chunk, r'<a href="([^"]+)"')
            image = _search(chunk, r"background-image: url\('([^']+)'\)")
            title = _text(_search(chunk, r'class="audiobook_title">\s*<a[^>]*>(.*?)</a>'))
            author = _text(_search(chunk, r'class="audiobook_authors">\s*<a[^>]*>(.*?)</a>'))
            genre = _genres(_search(chunk, r'class="audiobook_genres[^"]*">(.*?)</div>'))
            if not href or not image or href in seen:
                continue
            seen.add(href)
            cards += 1
            yield Cover(
                cfg.host,
                "audiobook",
                title,
                author,
                href,
                html_lib.unescape(image),
                genre=genre,
            )
        if state and cards:
            state.mark_page(url)
        if not cards:
            break
        offset += 100


def source_9(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (cfg.url("/new/" if page == 1 else f"/new/?page={page}") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('<div class="bookitem">')[1:]:
            href = _search(chunk, r'class="bookitem_cover" href="([^"]+)"')
            image = _search(chunk, r'class="bookitem_cover_img" src="([^"]+)"')
            if not href or not image or href in seen:
                continue
            seen.add(href)
            cards += 1
            title = _text(_search(chunk, r'class="bookitem_name">\s*(.*?)</a>'))
            author = _text(_search(chunk, r'class="bookitem_author"[^>]*>.*?<a[^>]*>(.*?)</a>'))
            yield Cover(cfg.host, "audiobook", title, author, cfg.url(href), image)
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_17(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (cfg.url("/" if page == 1 else f"/page/{page}/") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('class="short-item bookitem"')[1:]:
            href = _search(chunk, r'class="short-img img-fit" href="([^"]+)"')
            image = _search(chunk, r'class="xfieldimage cover[^"]*"[^>]*data-src="([^"]+)"')
            if not href or not image or href in seen:
                continue
            seen.add(href)
            cards += 1
            title = _text(_search(chunk, r'class="bookitem_name">\s*(.*?)</a>'))
            author = _text(_search(chunk, r"icon_author.*?<a[^>]*>(.*?)</a>"))
            genre = _genres(_search(chunk, r'class="bookitem_genre">(.*?)</div>'))
            yield Cover(
                cfg.host,
                "audiobook",
                title,
                author,
                href,
                cfg.url(image),
                genre=genre,
            )
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_15(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (cfg.url("/" if page == 1 else f"/page/{page}/") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('class="nazvanieknigi"')[1:]:
            href = _search(chunk, r'<a href="([^"]+)" rel="bookmark"')
            image = _search(chunk, r'class="entry-thumb">.*?<img src="([^"]+)"')
            line = _text(_search(chunk, r'<a [^>]*rel="bookmark"[^>]*>(.*?)</a>'))
            if not href or not image or not line or href in seen:
                continue
            seen.add(href)
            cards += 1
            author, _, title = line.partition(" - ")
            if not title:
                title, author = line, ""
            yield Cover(cfg.host, "audiobook", title, author, href, image)
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_19(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (cfg.url("/" if page == 1 else f"/page/{page}/") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('class="book-item panel panel-default"')[1:]:
            href = _search(chunk, r'class="download"[^>]*href="([^"]+)"')
            image = _search(chunk, r'class="cover"[^>]*data-original="([^"]+)"')
            title = _text(_search(chunk, r'class="book-title"[^>]*>(.*?)</a>'))
            if not href or not image or href in seen:
                continue
            seen.add(href)
            cards += 1
            author = _text(_search(chunk, r'href="[^"]*/authors/[^"]*"[^>]*>(.*?)</a>'))
            yield Cover(cfg.host, "audiobook", title, author, href, image)
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_21(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (cfg.url("/" if page == 1 else f"/page/{page}/") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('class="album-item"')[1:]:
            href = _search(chunk, r'class="album-in" href="([^"]+)"')
            image = _search(chunk, r'class="xfieldimage poster"[^>]*data-src="([^"]+)"')
            title = _text(_search(chunk, r'class="album-subtitle">(.*?)</div>'))
            if not href or not image or not title or href in seen:
                continue
            seen.add(href)
            cards += 1
            yield Cover(cfg.host, "audiobook", title, "", href, cfg.url(image))
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_24(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (cfg.url("/" if page == 1 else f"/page/{page}/") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('<div class="card h-100')[1:]:
            href = _search(chunk, r'<a href="([^"]+)"><div class="book-cover">')
            image = _search(chunk, r'<div class="book-cover">\s*<img src="([^"]+)"')
            title = _text(_search(chunk, r'class="card-title[^"]*">\s*<a[^>]*>(.*?)</a>'))
            if not href or not image or href in seen:
                continue
            seen.add(href)
            cards += 1
            author = _text(_search(chunk, r"<strong>Автор:</strong>\s*<a[^>]*>(.*?)</a>"))
            narrator = _text(_search(chunk, r"<strong>Исполнитель:</strong>\s*<a[^>]*>(.*?)</a>"))
            genre = _genres(_search(chunk, r"<strong>Жанр:</strong>\s*<a[^>]*>(.*?)</a>"))
            released = _search(chunk, r'bi-calendar3"></i>(\d{4})') or ""
            yield Cover(
                cfg.host,
                "audiobook",
                title,
                author,
                href,
                image,
                released=released,
                narrator=narrator,
                genre=genre,
            )
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_26(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (cfg.url("/" if page == 1 else f"/?p={page}") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('<div class="_aab9b7')[1:]:
            href = _search(chunk, r'class="_bce453" href="([^"]+)"')
            image = _search(chunk, r'class="_76d12c" src="([^"]+)"')
            title = _text(_search(chunk, r'class="_3dc935">(.*?)</a>'))
            if not href or not image or not title or href in seen:
                continue
            seen.add(href)
            cards += 1
            author = _text(_search(chunk, r"Автор:</span>\s*<a[^>]*>(.*?)</a>"))
            narrator = _text(_search(chunk, r"Читает:</span>\s*<a[^>]*>(.*?)</a>"))
            yield Cover(
                cfg.host,
                "audiobook",
                title,
                author,
                cfg.url(href),
                image,
                narrator=narrator,
            )
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_27(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (cfg.url("/" if page == 1 else f"/page/{page}/") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('<article class="card d-flex">')[1:]:
            href = _search(chunk, r'class="card__img[^"]*" href="([^"]+)"')
            image = _search(chunk, r'<img data-src="([^"]+)"')
            title = _text(_search(chunk, r'class="card__title"><a[^>]*>(.*?)</a>'))
            if not href or not image or href in seen:
                continue
            seen.add(href)
            cards += 1
            author = _text(_search(chunk, r"<span>Автор:</span>\s*<a[^>]*>(.*?)</a>"))
            narrator = _text(_search(chunk, r"<span>Исполнитель:</span>\s*<a[^>]*>(.*?)</a>"))
            genre = _genres(_search(chunk, r"<span>Жанр:</span>(.*?)</li>"))
            description = _text(_search(chunk, r'class="card__text[^"]*">(.*?)</p>'))
            yield Cover(
                cfg.host,
                "audiobook",
                title,
                author,
                href,
                cfg.url(image),
                description=description,
                narrator=narrator,
                genre=genre,
            )
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_28(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (cfg.url("/" if page == 1 else f"/?page={page}") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('<article class="abook-item">')[1:]:
            href = _search(chunk, r'class="image-abook" href="([^"]+)"')
            image = _search(chunk, r'class="b-showshort__cover_image"[^>]*src="([^"]+)"')
            title = _text(_search(chunk, r'class="book-title"[^>]*>(.*?)</a>'))
            if not href or not image or href in seen:
                continue
            seen.add(href)
            cards += 1
            author = _text(_search(chunk, r'class="author-title"[^>]*>(.*?)</a>'))
            narrator = _text(_search(chunk, r'rel="performer"[^>]*>(.*?)</a>'))
            genre = _genres(_search(chunk, r'class="abook-genre">(.*?)</div>'))
            description = _text(_search(chunk, r'class="abook-content">(.*?)</div>'))
            yield Cover(
                cfg.host,
                "audiobook",
                title,
                author,
                cfg.url(href),
                image,
                description=description,
                narrator=narrator,
                genre=genre,
            )
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_14(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (
        cfg.url("/audioknigi/" if page == 1 else f"/audioknigi/pagenum-{page}/")
        for page in _pages()
    )
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split("BookCardItem_bookCard__w9cPK")[1:]:
            href = _search(
                chunk, r'BookCardItem_bookCard__imgLink[^"]*" title="[^"]*" href="([^"]+)"'
            )
            image = _search(chunk, r'<img[^>]*src="([^"]+)"')
            title = _text(
                _search(chunk, r'BookCardItem_bookCard__title[^"]*" href="[^"]*">(.*?)</a>')
            )
            if not href or not image or not title or href in seen:
                continue
            seen.add(href)
            cards += 1
            released = _search(chunk, r'dateTime="([0-9-]{10})') or ""
            yield Cover(
                cfg.host,
                "audiobook",
                title,
                "",
                cfg.url(href),
                cfg.url(image),
                released=released,
            )
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_20(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    # ponytail: the list has no covers, each detail page carries og:image
    listing = fetcher.get(cfg.url("/"))
    if not listing:
        return
    links = dict.fromkeys(re.findall(r'<li><a href="(/book/[^"]+)">', listing))
    urls = [cfg.url(href) for href in links]
    if state and not _refresh():
        urls = [url for url in urls if not state.has_cover(cfg.host, url)]
    for url, html in fetcher.many(urls):
        if not html:
            continue
        image = _search(html, r'<meta property="og:image" content="([^"]+)"')
        line = _text(_search(html, r'<meta property="og:title" content="([^"]+)"'))
        if not image or not line:
            continue
        title, _, author = line.partition(" — ")
        if not title:
            title, author = line, ""
        yield Cover(cfg.host, "audiobook", title, author, url, image)


def source_25(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (
        cfg.url("/catalog/books/audio/" if page == 1 else f"/catalog/books/audio/?page={page}")
        for page in _pages()
    )
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        raw = _search(html, r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>')
        try:
            books = json.loads(raw or "")["props"]["initialProps"]["pageProps"]["books"]
        except (ValueError, KeyError, TypeError):
            break
        if not books:
            break
        links = [cfg.url(book["absolute_url"]) for book in books if book.get("absolute_url")]
        cards = 0
        for book, book_url in zip(books, links, strict=False):
            if book_url in seen:
                continue
            page_html = fetcher.get(book_url)
            image = _search(page_html or "", r'og:image" content="([^"]+)"')
            if not image:
                continue
            seen.add(book_url)
            cards += 1
            actor = book.get("main_actor") or {}
            narrator = _text(actor.get("cover_name") or "") if isinstance(actor, dict) else ""
            yield Cover(
                cfg.host,
                "audiobook",
                _text(book.get("name") or ""),
                _text(book.get("authors_names") or ""),
                book_url,
                image,
                description=_text(book.get("annotation_short") or ""),
                narrator=narrator,
                genre=_genres(book.get("genres_names") or ""),
            )
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_12(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (
        cfg.url("/audiobooks" if page == 1 else f"/audiobooks?page={page}") for page in _pages()
    )
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('data-test-id="CONTENT_PREVIEW"')[1:]:
            href = _search(chunk, r'href="(/audiobooks/[^"]+)"')
            image = _search(chunk, r'(https://[^"&]+\.(?:jpe?g|png|webp)[^"&]*)')
            title = _text(_search(chunk, r'CONTENT_PREVIEW_TITLE">(.*?)</span>'))
            if not href or not image or not title or href in seen:
                continue
            seen.add(href)
            cards += 1
            author = _text(_search(chunk, r'CONTENT_AUTHOR_AUTHOR_NAME"[^>]*>(.*?)</a>'))
            yield Cover(cfg.host, "audiobook", title, author, cfg.url(href), image)
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_10(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (
        cfg.url("/books/audiobooks" if page == 1 else f"/books/audiobooks?page={page}")
        for page in _pages()
    )
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('<div class="item"')[1:]:
            href = _search(chunk, r'class="card-title"><a\s+href="([^"]+)"')
            image = _search(chunk, r'bookCardSkeleton"[^>]*src="([^"]+)"')
            title = _text(_search(chunk, r'class="card-title"><a[^>]*>(.*?)</a>'))
            if not href or not image or not title or href in seen:
                continue
            seen.add(href)
            cards += 1
            author = _text(_search(chunk, r'itemprop="author"[^>]*href="[^"]*"[^>]*>(.*?)</a>'))
            yield Cover(cfg.host, "audiobook", title, author, href, image)
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_11(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    # same template family as biblus (source_26), author/reader are plain links
    seen: set[str] = set()
    urls = (cfg.url("/" if page == 1 else f"/?p={page}") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('<div class="_ccb9b7">')[1:]:
            href = _search(chunk, r'class="_bce453" href="([^"]+)"')
            image = _search(chunk, r'class="_76d12c" src="([^"]+)"')
            title = _text(_search(chunk, r'class="_3dc935">(.*?)</a>'))
            if not href or not image or not title or href in seen:
                continue
            seen.add(href)
            cards += 1
            author = _text(_search(chunk, r'href="/author[^"]*"[^>]*>(.*?)</a>'))
            narrator = _text(_search(chunk, r'href="/reader[^"]*"[^>]*>(.*?)</a>'))
            genre = _genres(_search(chunk, r'class="_680f12">\s*<a[^>]*>(.*?)</a>'))
            description = _text(_search(chunk, r'class="_b1f6b9">(.*?)</div>'))
            yield Cover(
                cfg.host,
                "audiobook",
                title,
                author,
                cfg.url(href),
                image,
                description=description,
                narrator=narrator,
                genre=genre,
            )
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_13(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (cfg.url("/" if page == 1 else f"/page/{page}/") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('class="short-item">')[1:]:
            href = _search(chunk, r'class="short-link nowrap" href="([^"]+)"')
            image = _search(chunk, r'<div class="short-img">.*?<img src="([^"]+)"')
            line = _text(_search(chunk, r'<img src="[^"]+" alt="([^"]*)"'))
            if not href or not image or not line or href in seen:
                continue
            seen.add(href)
            cards += 1
            title, _, author = line.partition(" / ")
            if not author:
                title, author = line, ""
            genre = _genres(_search(chunk, r'class="sres-date">(.*?)</div>'))
            yield Cover(
                cfg.host,
                "audiobook",
                title,
                author,
                href,
                cfg.url(image),
                genre=genre,
            )
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_16(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    # ponytail: radiopotok has no book catalogue, its "audiobooks" are radio
    # stations streaming books; index the stations themselves (logo as cover)
    html = fetcher.get(cfg.url("/audiobooks"))
    if not html:
        return
    for match in re.finditer(
        r'data-id="(\d+)"[^>]*aria-label="Включить ([^"]+)".*?'
        r'src="(https://[^"]*f/station/[^"]+\.png)"',
        html,
        re.DOTALL,
    ):
        station, label, image = match.groups()
        yield Cover(
            cfg.host,
            "audiobook",
            _text(label),
            "",
            cfg.url(f"/audiobooks#{station}"),
            image,
        )


def source_18(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    # same DLE template as source_22; Cloudflare clears via the browser fallback,
    # whose cookies the fetcher then reuses over plain HTTP
    seen: set[str] = set()
    urls = (cfg.url("/" if page == 1 else f"/page/{page}/") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('class="th-item">')[1:]:
            href = _search(chunk, r'class="th-in[^"]*" href="([^"]+)"')
            image = _search(chunk, r'<img src="([^"]+)"')
            line = _text(_search(chunk, r'class="th-title[^"]*">(.*?)</div>'))
            if not href or not image or not line or href in seen:
                continue
            seen.add(href)
            cards += 1
            title, _, author = line.partition(" - ")
            if not author:
                title, author = line, ""
            yield Cover(cfg.host, "audiobook", title, author, href, cfg.url(image))
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_22(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (cfg.url("/" if page == 1 else f"/page/{page}/") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('class="th-item">')[1:]:
            href = _search(chunk, r'class="th-in[^"]*" href="([^"]+)"')
            image = _search(chunk, r'<img src="([^"]+)"')
            line = _text(_search(chunk, r'class="th-title[^"]*">(.*?)</div>'))
            if not href or not image or not line or href in seen:
                continue
            seen.add(href)
            cards += 1
            title, _, author = line.partition(" - ")
            if not author:
                title, author = line, ""
            yield Cover(cfg.host, "audiobook", title, author, href, cfg.url(image))
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


def source_23(
    fetcher: Fetcher,
    cfg: SourceConfig,
    max_pages: int,
    state: Journal | None = None,
) -> Iterator[Cover]:
    seen: set[str] = set()
    urls = (cfg.url("/" if page == 1 else f"/page/{page}/") for page in _pages())
    for url, html in fetcher.many(_todo(urls, state, max_pages)):
        if not html:
            break
        cards = 0
        for chunk in html.split('<div class="thumb">')[1:]:
            href = _search(chunk, r'class="th-img[^"]*" href="([^"]+)"')
            image = _search(chunk, r'<img src="([^"]+)"')
            alt = _text(_search(chunk, r'<img src="[^"]+" alt="([^"]*)"'))
            if not href or not image or href in seen:
                continue
            # alt is "Title - Author - <seo tail>"; keep the first two segments
            parts = [part.strip() for part in alt.split(" - ") if part.strip()]
            if not parts:
                continue
            seen.add(href)
            cards += 1
            title = parts[0]
            author = parts[1] if len(parts) > 1 else ""
            yield Cover(cfg.host, "audiobook", title, author, href, cfg.url(image))
        if state and cards:
            state.mark_page(url)
        if not cards:
            break


ADAPTERS = {
    "source_1": source_1,
    "source_2": source_2,
    "source_3": source_3,
    "source_4": source_4,
    "source_5": source_5,
    "source_6": source_6,
    "source_7": source_7,
    "source_8": source_8,
    "source_9": source_9,
    "source_17": source_17,
    "source_15": source_15,
    "source_19": source_19,
    "source_21": source_21,
    "source_24": source_24,
    "source_26": source_26,
    "source_27": source_27,
    "source_28": source_28,
    "source_14": source_14,
    "source_20": source_20,
    "source_25": source_25,
    "source_12": source_12,
    "source_10": source_10,
    "source_11": source_11,
    "source_13": source_13,
    "source_16": source_16,
    "source_22": source_22,
    "source_18": source_18,
    "source_23": source_23,
}
