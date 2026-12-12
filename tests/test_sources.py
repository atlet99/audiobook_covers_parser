import unittest

from covers.sources import SourceConfig, source_1, source_2, source_3, source_4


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


class SourcesTest(unittest.TestCase):
    def test_card_list(self):
        cfg = SourceConfig("card_list", "https://cards.test")
        html = (
            '<a data-testid="art__cover" href="/book/a/t-1/">'
            '<img src="https://images.test/pub/c/cover_h400/1"/></a>'
            '<a data-testid="art__title">Title</a>'
            '<a data-testid="art__authorName--link">Author</a>'
        )
        covers = list(source_1(FakeFetcher({"cards.test/books": html}), cfg, 1, 0))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].source, "cards.test")
        self.assertEqual(covers[0].cover_url, "https://images.test/pub/c/cover_h400/1")
        self.assertEqual(covers[0].page_url, "https://cards.test/book/a/t-1/")

    def test_works_list(self):
        cfg = SourceConfig("works_list", "https://works.test")
        html = (
            '<div class="book-row">'
            '<a href="/work/1" class="book-cover-content">'
            '<img src="https://images.test/a.jpg"></a>'
            '<div class="book-title"><a>Title</a></div>'
            '<div class="book-author"><a>Author</a></div></div>'
        )
        fetcher = FakeFetcher({"works.test/work/genre/all/ebook": html})
        covers = list(source_2(fetcher, cfg, 1, 0))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].kind, "book")
        self.assertEqual(covers[0].cover_url, "https://images.test/a.jpg")

    def test_library_list(self):
        cfg = SourceConfig("library_list", "https://library.test")
        html = (
            '<div class="lib-book-card ">'
            '<a class="book-card__cover" href="https://library.test/ru/book/x-b1">'
            '<img src="https://images.test/books/covers/220/1.jpg" '
            'alt="Книга «Title» - Author читать онлайн."></a></div>'
        )
        covers = list(source_4(FakeFetcher({"library.test/ru/top/all": html}), cfg, 1, 0))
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
                '<img src="/images/fics_covers/1.jpg">',
            }
        )
        covers = list(source_3(fetcher, cfg, 1, 0))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(covers[0].cover_url, "https://fics.test/images/fics_covers/1.jpg")


if __name__ == "__main__":
    unittest.main()
