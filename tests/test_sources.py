import json
import unittest

from covers.sources import (
    SourceConfig,
    source_1,
    source_2,
    source_3,
    source_4,
    source_5,
    source_6,
    source_7,
    source_8,
    source_9,
    source_10,
    source_11,
    source_12,
    source_13,
    source_14,
    source_15,
    source_16,
    source_17,
    source_18,
    source_19,
    source_20,
    source_21,
    source_22,
    source_23,
    source_24,
    source_25,
    source_26,
    source_27,
    source_28,
)


class FakeFetcher:
    def __init__(self, pages):
        self.pages = pages

    def get(self, url):
        for key, value in self.pages.items():
            if key in url:
                return value
        return None

    def many(self, urls):
        yield from ((url, self.get(url)) for url in urls)


class FakeState:
    def __init__(self, done=()):
        self.done = set(done)
        self.marked = []

    def is_done(self, url):
        return url in self.done

    def mark_page(self, url):
        self.done.add(url)
        self.marked.append(url)

    def has_cover(self, source, url):
        return False


class SourcesTest(unittest.TestCase):
    def test_card_list(self):
        cfg = SourceConfig("card_list", "https://cards.test")
        body = json.dumps(
            {
                "payload": {
                    "data": [
                        {
                            "title": "Title",
                            "url": "/book/a/t-1/",
                            "cover_url": "/pub/c/cover/1.jpg",
                            "art_type": 0,
                            "persons": [{"full_name": "Author"}],
                            "last_released_at": "2026-12-03T17:50:50",
                        },
                        {
                            "title": "Audio",
                            "url": "/audiobook/a/x-2/",
                            "cover_url": "/pub/c/cover/2.png",
                            "art_type": 1,
                            "persons": [{"full_name": "A One"}, {"full_name": "B Two"}],
                        },
                    ]
                }
            }
        )
        covers = list(source_1(FakeFetcher({"foundation/api/arts": body}), cfg, 1))
        self.assertEqual(len(covers), 2)
        self.assertEqual(covers[0].kind, "book")
        self.assertEqual(covers[1].kind, "audiobook")
        self.assertEqual(covers[1].author, "A One, B Two")
        self.assertEqual(covers[0].cover_url, "https://cdn.cards.test/pub/c/cover/1.jpg")
        self.assertEqual(covers[0].page_url, "https://cards.test/book/a/t-1/")
        self.assertEqual(covers[0].released, "2026-12-03")

    def test_works_list(self):
        cfg = SourceConfig("works_list", "https://works.test")
        html = (
            '<div class="book-row">'
            '<a href="/work/1" class="book-cover-content">'
            '<img src="https://images.test/a.jpg"></a>'
            '<div class="book-title"><a>Title</a></div>'
            '<div class="book-author"><a>Author</a></div>'
            '<div class="annotation rich-text-content"><p>About it</p></div>'
            '<div class="book-genres"><a>Роман</a> / <a>Уся</a> , <a>Боевое фэнтези</a></div></div>'
        )
        fetcher = FakeFetcher({"works.test/work/genre/all/ebook": html})
        covers = list(source_2(fetcher, cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].kind, "book")
        self.assertEqual(covers[0].cover_url, "https://images.test/a.jpg")
        self.assertEqual(covers[0].description, "About it")
        self.assertEqual(covers[0].genre, "Роман, Уся, Боевое фэнтези")

    def test_library_list(self):
        cfg = SourceConfig("library_list", "https://library.test")
        html = (
            '<div class="lib-book-card ">'
            '<a class="book-card__cover" href="https://library.test/ru/book/x-b1">'
            '<img src="https://images.test/books/covers/220/1.jpg" '
            'alt="Книга «Title» - Author читать онлайн."></a></div>'
        )
        covers = list(source_4(FakeFetcher({"library.test/ru/top/all": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].author, "Author")

    def test_fics_list(self):
        cfg = SourceConfig("fics_list", "https://fics.test")
        fetcher = FakeFetcher(
            {
                # absolute keys: a regression back to relative paths would return None
                "https://fics.test/new_books_2025": '<a href="/book1">',
                "https://fics.test/book1": "<title>Title / Author</title>"
                '<img src="/images/fics_covers/1.jpg">'
                '<div class="title">Жанр:</div><div class="content">ЛитРПГ, Фэнтези</div>',
            }
        )
        covers = list(source_3(fetcher, cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(covers[0].cover_url, "https://fics.test/images/fics_covers/1.jpg")
        self.assertEqual(covers[0].genre, "ЛитРПГ, Фэнтези")

    def test_page_budget_skips_done_pages(self):
        cfg = SourceConfig("card_list", "https://cards.test")
        body = json.dumps(
            {
                "payload": {
                    "data": [
                        {
                            "title": "T",
                            "url": "/book/a/t-1/",
                            "cover_url": "/c/1.jpg",
                            "art_type": 0,
                            "persons": [],
                        }
                    ]
                }
            }
        )
        requested = []

        class Recorder(FakeFetcher):
            def get(self, url):
                requested.append(url)
                return body

        state = FakeState({"https://api.cards.test/foundation/api/arts?limit=100&o=new&offset=100"})
        covers = list(source_1(Recorder({}), cfg, 2, state))
        self.assertEqual(len(covers), 2)
        self.assertEqual([url.rsplit("=", 1)[-1] for url in requested], ["0", "200"])
        self.assertIn(
            "https://api.cards.test/foundation/api/arts?limit=100&o=new&offset=0", state.marked
        )

    def test_knigavuhe_listing(self):
        cfg = SourceConfig("kv", "https://kv.test")
        html = (
            '<div class="bookitem">'
            '<a class="bookitem_cover" href="/book/one/">'
            '<img class="bookitem_cover_img" src="https://img.test/1.jpg"></a>'
            '<div class="bookitem_name"><a href="/book/one/" class="bookitem_name">Title</a>'
            '<span class="bookitem_author"><span class="bookitem_author_label">avtor</span>'
            '<a href="/author/x/">Author</a></span></div></div>'
        )
        covers = list(source_9(FakeFetcher({"kv.test/new/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(covers[0].page_url, "https://kv.test/book/one/")

    def test_audiokniga_life_listing(self):
        cfg = SourceConfig("al", "https://al.test")
        html = (
            '<div class="short-item bookitem">'
            '<a class="short-img img-fit" href="https://al.test/f/1-book.html">'
            '<img class="xfieldimage cover lazy-loaded" data-src="/uploads/1.webp"></a>'
            '<div class="bookitem_name"><a class="bookitem_name">Title</a></div>'
            '<div class="bookitem_genre"><a href="/f/">Fantasy</a></div>'
            '<div class="bookitem_meta_block icon_author"><div class="bookitem_meta_link">'
            '<a href="/a/1/">Author</a></div></div></div>'
        )
        covers = list(source_17(FakeFetcher({"al.test/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].genre, "Fantasy")
        self.assertEqual(covers[0].cover_url, "https://al.test/uploads/1.webp")

    def test_bibe_listing(self):
        cfg = SourceConfig("bb", "https://bb.test")
        html = (
            '<h2 class="nazvanieknigi"><a href="https://bb.test/post-1/" rel="bookmark" '
            'title="x">Author - Title</a></h2>'
            '<div class="entry-thumb"><a href="https://bb.test/post-1/">'
            '<img src="https://bb.test/1.jpg"></a></div>'
        )
        covers = list(source_15(FakeFetcher({"bb.test/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].author, "Author")

    def test_uknig_listing(self):
        cfg = SourceConfig("uk", "https://uk.test")
        html = (
            '<div class="book-item panel panel-default"><div class="panel-body">'
            '<a class="download" href="https://uk.test/books/1" title="x">'
            '<img class="cover" data-original="https://uk.test/covers/1.jpg" src="/p.jpg"></a>'
            '<div class="book-title-line"><a class="book-title" href="https://uk.test/books/1">'
            "Title</a></div>"
            '<a href="https://uk.test/authors/writer">Author</a>'
            "</div></div>"
        )
        covers = list(source_19(FakeFetcher({"uk.test/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].author, "Author")

    def test_knigiaudio_listing(self):
        cfg = SourceConfig("ka", "https://ka.test")
        html = (
            '<div class="album-item"><a class="album-in" href="https://ka.test/1-book">'
            '<div class="album-img"><img class="xfieldimage poster" data-src="/uploads/1.webp">'
            '</div><div class="album-subtitle">Title</div></a></div>'
        )
        covers = list(source_21(FakeFetcher({"ka.test/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].cover_url, "https://ka.test/uploads/1.webp")

    def test_aknigi24_listing(self):
        cfg = SourceConfig("a24", "https://a24.test")
        html = (
            '<div class="card h-100 d-flex flex-column">'
            '<a href="https://a24.test/book/1"><div class="book-cover">'
            '<img src="https://a24.test/c/1.jpg" alt="Title">'
            '<span class="cover-badge" title="Year"><i class="bi bi-calendar3"></i>'
            "2026</span></div></a>"
            '<div class="card-body"><h5 class="card-title mb-0">'
            '<a href="https://a24.test/book/1">Title</a></h5>'
            '<p class="mb-1"><strong>Автор:</strong> <a href="/author/x">Author</a></p>'
            '<p class="mb-1"><strong>Исполнитель:</strong> <a href="/reader/y">Reader</a></p>'
            '<p class="mb-1"><strong>Жанр:</strong> <a href="/genre/z">Fantasy</a></p>'
            "</div></div>"
        )
        covers = list(source_24(FakeFetcher({"a24.test/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].narrator, "Reader")
        self.assertEqual(covers[0].released, "2026")
        self.assertEqual(covers[0].genre, "Fantasy")

    def test_biblus_listing(self):
        cfg = SourceConfig("bl", "https://bl.test")
        html = (
            '<div class="_aab9b7 _5c0f1a" id="book1">'
            '<a class="_bce453" href="/one.html">'
            '<img class="_76d12c" src="https://img.test/1.jpg" alt="img" /></a>'
            '<div class="_3dc935"><a href="/one.html" class="_3dc935">Title</a></div>'
            '<div class="_eeab32"><span class="_a6370b">Автор:</span> '
            '<a href="/a/1.html">Author</a></div>'
            '<div class="_eeab32"><span class="_a6370b">Читает:</span> '
            '<a href="/r/1.html">Reader</a></div>'
            "</div>"
        )
        covers = list(source_26(FakeFetcher({"bl.test/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(covers[0].narrator, "Reader")

    def test_audioknigi_fun_listing(self):
        cfg = SourceConfig("af", "https://af.test")
        html = (
            '<article class="card d-flex">'
            '<a class="card__img img-fit-cover" href="https://af.test/1-book.html">'
            '<img data-src="/uploads/1.webp" src="/uploads/1.jpg" alt="cover"></a>'
            '<div class="card__desc"><div class="card__title"><a href="https://af.test/1-book.html">'
            "Title</a></div>"
            '<ul class="card__list"><li><span>Жанр:</span> <a>Фэнтези</a></li>'
            "<li><span>Автор:</span> <a>Author</a></li>"
            "<li><span>Исполнитель:</span> <a>Reader</a></li></ul>"
            '<p class="card__text line-clamp">Blurb</p></div></article>'
        )
        covers = list(source_27(FakeFetcher({"af.test/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].cover_url, "https://af.test/uploads/1.webp")
        self.assertEqual(covers[0].narrator, "Reader")
        self.assertEqual(covers[0].description, "Blurb")

    def test_baza_knig_listing(self):
        cfg = SourceConfig("bk", "https://bk.test")
        html = (
            '<article class="abook-item">'
            '<a class="image-abook" href="/audio-1-one" title="x">'
            '<img class="b-showshort__cover_image" src="https://img.test/1.jpg" alt="c"></a>'
            '<h2 class="abook-title"><a class="book-title" href="/audio-1-one" title="x">Title</a>'
            '<span>автор </span><a class="author-title" href="/avtor-1-x">Author</a></h2>'
            '<div class="abook-genre"><a href="/genre-3-x">Фэнтези</a></div>'
            '<div class="abook-content"> Blurb </div>'
            '<div class="a-info-item"><i class="fa fa-microphone"></i> Читает '
            '<a rel="performer" href="/ispolnitel-1-x">Reader</a></div></article>'
        )
        covers = list(source_28(FakeFetcher({"bk.test/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].narrator, "Reader")
        self.assertEqual(covers[0].genre, "Фэнтези")
        self.assertEqual(covers[0].description, "Blurb")

    def test_aldebaran_listing(self):
        cfg = SourceConfig("ad", "https://ad.test")
        html = (
            '<div class="BookCardItem_bookCard__w9cPK">'
            '<a class="BookCardItem_bookCard__imgLink__y" title="t" href="/author/a/audio_b/">'
            '<img loading="lazy" src="/covers/1.jpg" class="BookCardItem_bookCard__img__z"/></a>'
            '<a class="BookCardItem_bookCard__title__w" href="/author/a/audio_b/">Title</a>'
            '<time dateTime="2025-07-24T05:24:12">24.07.2025</time></div>'
        )
        covers = list(source_14(FakeFetcher({"ad.test/audioknigi/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].released, "2025-07-24")
        self.assertEqual(covers[0].cover_url, "https://ad.test/covers/1.jpg")

    def test_libraudio_detail(self):
        cfg = SourceConfig("lb", "https://lb.test")
        fetcher = FakeFetcher(
            {
                "/book/one": '<meta property="og:image" content="https://img.test/1.jpg">'
                '<meta property="og:title" content="Title — Author">',
                "lb.test/": '<li><a href="/book/one">Title</a>',
            }
        )
        covers = list(source_20(fetcher, cfg, 0))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(covers[0].cover_url, "https://img.test/1.jpg")

    def test_mybook_listing(self):
        cfg = SourceConfig("mb", "https://mb.test")
        payload = {
            "props": {
                "initialProps": {
                    "pageProps": {
                        "books": [
                            {
                                "absolute_url": "/author/a/b/",
                                "name": "Title",
                                "authors_names": "Author",
                                "main_actor": {"cover_name": "Reader"},
                                "genres_names": "Fantasy",
                                "annotation_short": "Blurb",
                            }
                        ]
                    }
                }
            }
        }
        listing = (
            '<script id="__NEXT_DATA__" type="application/json">'
            + json.dumps(payload, ensure_ascii=False)
            + "</script>"
        )
        fetcher = FakeFetcher(
            {
                "/author/a/b/": '<meta property="og:image" content="https://img.test/1.jpg">',
                "mb.test/": listing,
            }
        )
        covers = list(source_25(fetcher, cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].narrator, "Reader")
        self.assertEqual(covers[0].cover_url, "https://img.test/1.jpg")

    def test_yandex_books_listing(self):
        cfg = SourceConfig("yb", "https://yb.test")
        html = (
            '<div data-test-id="CONTENT_PREVIEW">'
            '<img style="background-image:url(&quot;https://img.test/c.jpg?x=1&quot;)">'
            '<a title="Author" data-test-id="CONTENT_AUTHOR_AUTHOR_NAME" href="/authors/a">'
            "Author</a>"
            '<a class="x" href="/audiobooks/slug-1">'
            '<span data-test-id="CONTENT_PREVIEW_TITLE">Title</span></a></div>'
        )
        covers = list(source_12(FakeFetcher({"yb.test/audiobooks": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(covers[0].cover_url, "https://img.test/c.jpg?x=1")

    def test_litmarket_listing(self):
        cfg = SourceConfig("lm", "https://lm.test")
        html = (
            '<div class="item" data-book-id="1"><div class="card-title">'
            '<a href="https://lm.test/books/t-1">Title</a></div>'
            '<a itemprop="author" href="/a1">Author</a>'
            '<img class="img bookCardSkeleton" src="https://img.test/1.jpg"></div>'
        )
        covers = list(source_10(FakeFetcher({"lm.test/books/audiobooks": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(covers[0].cover_url, "https://img.test/1.jpg")

    def test_izib_listing(self):
        cfg = SourceConfig("iz", "https://iz.test")
        html = (
            '<div class="_ccb9b7"><div class="_680f12"><a href="/genre1">Genre</a></div>'
            '<a class="_bce453" href="/art1"><img class="_76d12c" '
            'src="https://img.test/1.jpg"></a>'
            '<div class="_3dc935"><a href="/art1">Title</a></div>'
            '<a href="/author1">Author</a><a href="/reader1">Reader</a>'
            '<div class="_b1f6b9">Blurb</div></div>'
        )
        covers = list(source_11(FakeFetcher({"iz.test/?p=1": html, "iz.test/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(covers[0].narrator, "Reader")
        self.assertEqual(covers[0].genre, "Genre")

    def test_audioknigivse_listing(self):
        cfg = SourceConfig("akv", "https://akv.test")
        html = (
            '<div class="short-item"><div class="short-head">'
            '<h3><a class="short-link nowrap" href="https://akv.test/b/1.html">T / A</a>'
            '</h3></div><div class="short-img"><a href="x">'
            '<img src="/uploads/1.jpg" alt="Title / Author"></a>'
            '<div class="sres-date">Fantasy</div></div></div>'
        )
        covers = list(source_13(FakeFetcher({"akv.test/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(covers[0].cover_url, "https://akv.test/uploads/1.jpg")
        self.assertEqual(covers[0].genre, "Fantasy")

    def test_radiopotok_stations(self):
        cfg = SourceConfig("rp", "https://rp.test")
        html = (
            '<button class="radio-card" data-id="721" aria-label="Включить Радио Книга">'
            '<img src="https://rp.test/f/station/256/721.png" alt="Логотип Радио Книга">'
            "</button>"
        )
        covers = list(source_16(FakeFetcher({"rp.test/audiobooks": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Радио Книга")
        self.assertEqual(covers[0].page_url, "https://rp.test/audiobooks#721")

    def test_kniga_audio_listing(self):
        cfg = SourceConfig("ka", "https://ka.test")
        html = (
            '<div class="th-item"><a class="th-in fx-col" href="https://ka.test/b/1.html">'
            '<div class="th-title fx-last">Title - Author</div>'
            '<img src="/uploads/1.jpg" alt="Title - Author"></a></div>'
        )
        covers = list(source_18(FakeFetcher({"ka.test/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(covers[0].cover_url, "https://ka.test/uploads/1.jpg")

    def test_audio_biblioteka_listing(self):
        cfg = SourceConfig("ab", "https://ab.test")
        html = (
            '<div class="th-item"><a class="th-in fx-col" href="https://ab.test/b/1.html">'
            '<div class="th-title fx-last">Title - Author</div>'
            '<img src="/uploads/1.jpg" alt="Title - Author"></a></div>'
        )
        covers = list(source_22(FakeFetcher({"ab.test/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(covers[0].cover_url, "https://ab.test/uploads/1.jpg")

    def test_booksaudio_listing(self):
        cfg = SourceConfig("ba", "https://ba.test")
        html = (
            '<div class="thumb"><div class="th-in">'
            '<a class="th-img img-resp-vert" href="https://ba.test/b/1.html">'
            '<img src="/uploads/1.jpg" alt="Title - Author - seo tail">'
            "</a></div></div>"
        )
        covers = list(source_23(FakeFetcher({"ba.test/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].author, "Author")

    def test_akniga_listing(self):
        cfg = SourceConfig("ak", "https://ak.test")
        html = (
            '<div class="content__main__articles--item">'
            '<div class="article--cover">'
            '<a href="https://ak.test/slug">'
            '<img src="https://ak.test/uploads/media/topic/1_252x350crop.jpg" '
            'class=" topic js-topic" alt="Author – Title"></a></div>'
            '<a href="https://ak.test/slug" class="content__article-main-link tap-link">'
            "<h2>Author – Title</h2></a>"
            '<span class="description__article-main ">Short excerpt</span>'
            '<a href="https://ak.test/section/fantasy/" class="section__title">'
            "<span>Фантастика, фэнтези</span></a>"
            '<span class="link__action link__action--author">'
            '<svg class="icon icon--performer"></svg><span>'
            '<a href="https://ak.test/performer/Reader/">Reader</a></span></span></div>'
        )
        covers = list(source_5(FakeFetcher({"ak.test/index": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(
            covers[0].cover_url, "https://ak.test/uploads/media/topic/1_252x350crop.jpg"
        )

    def test_patephone_sitemap(self):
        cfg = SourceConfig("pt", "https://pt.test")
        sitemap = (
            "<urlset><url><loc>https://pt.test/audiobook/a1</loc></url>"
            "<url><loc>https://pt.test/audiobook/a2</loc></url></urlset>"
        )

        def page(title):
            return (
                f'<meta property="og:title" content="{title} — аудиокнига — Author">'
                '<meta property="og:image" content="https://img.test/c.jpg">'
                '<meta property="og:description" content="Blurb">'
                '<em>Читает:</em> <a href="/author/x">Reader</a>'
                '<em>Жанр:</em> <a href="/audiobooks/g1-proza">Русская проза</a>'
                '"uploadDate":"2024-01-02"'
            )

        fetcher = FakeFetcher(
            {
                "pt.test/sitemap-audiobooks.xml": sitemap,
                "/audiobook/a1": page("Title One"),
                "/audiobook/a2": page("Title Two"),
            }
        )
        covers = list(source_6(fetcher, cfg, 0))
        self.assertEqual(len(covers), 2)
        self.assertEqual(covers[0].title, "Title One")
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(covers[0].cover_url, "https://img.test/c.jpg")
        self.assertEqual(covers[0].description, "Blurb")
        self.assertEqual(covers[0].narrator, "Reader")
        self.assertEqual(covers[0].released, "2024-01-02")
        self.assertEqual(covers[0].genre, "Русская проза")

    def test_online_knigi_listing(self):
        cfg = SourceConfig("ok", "https://ok.test")
        html = (
            '<div class="b-showshort">'
            '<div class="b-showshort__cover">'
            '<a class="b-showshort__cover_link" href="https://audio.ok.test/1-slug">'
            '<img class="b-showshort__cover_image" title="Слушать" '
            'src="/images/audiobooks/1/a.jpg" style="width:190px;"></a></div>'
            '<div class="b-showshort__title">'
            '<a class="b-showshort__title_link" href="https://audio.ok.test/1-slug">Title</a></div>'
            '<div class="b-showshort__data"><i class="fas fa-user"></i> Автор: '
            '<a href="https://authors.ok.test/x">Author</a></div></div>'
        )
        covers = list(source_7(FakeFetcher({"ok.test/": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(covers[0].page_url, "https://audio.ok.test/1-slug")
        self.assertEqual(covers[0].cover_url, "https://ok.test/images/audiobooks/1/a.jpg")

    def test_knigavsluh_api(self):
        cfg = SourceConfig("kv", "https://kv.test")
        html = (
            '<div data-object-type="Audiobook" data-object-id="1">'
            '<a href="https://kv.test/audiobooks/1">'
            '<div class="object_pic" style="background-image: url('
            "'https://data.kv.test/covers/1/a.jpg?width=400&amp;height=400');\">"
            "</div></a>"
            '<div class="audiobook_title"><a href="https://kv.test/audiobooks/1">Title</a></div>'
            '<div class="audiobook_authors"><a href="https://kv.test/authors/9">Author</a></div>'
            '<div class="audiobook_genres hide_in_mobile">'
            '<a href="https://kv.test/genres/897">Боевое фэнтези</a></div>'
            "</div>"
        )
        covers = list(source_8(FakeFetcher({"elements/objects": html}), cfg, 1))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(
            covers[0].cover_url, "https://data.kv.test/covers/1/a.jpg?width=400&height=400"
        )


if __name__ == "__main__":
    unittest.main()
