import unittest

from covers.sources import author_today, litnet, litres, litrpg


class FakeFetcher:
    def __init__(self, pages):
        self.pages = pages

    def get(self, url):
        for key, value in self.pages.items():
            if key in url:
                return value
        return None


class SourcesTest(unittest.TestCase):
    def test_litres(self):
        html = (
            '<a data-testid="art__cover" href="/book/a/t-1/">'
            '<img src="https://cdn.litres.ru/pub/c/cover_h400/1"/></a>'
            '<a data-testid="art__title">Title</a>'
            '<a data-testid="art__authorName--link">Author</a>'
        )
        covers = list(litres(FakeFetcher({"litres.com/books": html}), 1, 0))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].cover_url, "https://cdn.litres.ru/pub/c/cover_h400/1")
        self.assertEqual(covers[0].page_url, "https://www.litres.com/book/a/t-1/")

    def test_author_today(self):
        html = (
            '<div class="book-row">'
            '<a href="/work/1" class="book-cover-content">'
            '<img src="https://cm.author.today/a.jpg"></a>'
            '<div class="book-title"><a>Title</a></div>'
            '<div class="book-author"><a>Author</a></div></div>'
        )
        covers = list(author_today(FakeFetcher({"work/genre/all/ebook": html}), 1, 0))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].kind, "book")
        self.assertEqual(covers[0].cover_url, "https://cm.author.today/a.jpg")

    def test_litnet(self):
        html = (
            '<div class="lib-book-card ">'
            '<a class="book-card__cover" href="https://litnet.com/ru/book/x-b1">'
            '<img src="https://publiccdn.litnet.com/books/covers/220/1.jpg" '
            'alt="Книга «Title» - Author читать онлайн."></a></div>'
        )
        covers = list(litnet(FakeFetcher({"litnet.com/ru/top/all": html}), 1, 0))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].title, "Title")
        self.assertEqual(covers[0].author, "Author")

    def test_litrpg(self):
        fetcher = FakeFetcher({
            "new_books_2025": '<a href="/book1">',
            "/book1": '<title>Title / Author</title><img src="/images/fics_covers/1.jpg">',
        })
        covers = list(litrpg(fetcher, 1, 0))
        self.assertEqual(len(covers), 1)
        self.assertEqual(covers[0].author, "Author")
        self.assertEqual(covers[0].cover_url, "https://litrpg.ru/images/fics_covers/1.jpg")


if __name__ == "__main__":
    unittest.main()
