import tempfile
import unittest
from pathlib import Path

from covers.model import Cover
from covers.state import Journal


def make_cover() -> Cover:
    return Cover("a.example", "book", "T", "A", "https://a.example/1", "https://a.example/1.jpg")


class JournalTest(unittest.TestCase):
    def test_dedup_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            journal = Journal(path)
            self.assertTrue(journal.add(make_cover()))
            self.assertFalse(journal.add(make_cover()))
            journal.mark_page("https://a.example/list?page=1")
            journal.close()

            journal = Journal(path)
            self.assertEqual(len(journal.rows()), 1)
            self.assertTrue(journal.is_done("https://a.example/list?page=1"))
            self.assertTrue(journal.has_cover("a.example", "https://a.example/1"))
            journal.close()

    def test_merge_fills_missing_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            journal = Journal(path)
            journal.add(make_cover())
            richer = Cover(
                "a.example",
                "book",
                "T",
                "A",
                "https://a.example/1",
                "https://a.example/1.jpg",
                genre="Фэнтези",
                narrator="Reader",
            )
            self.assertFalse(journal.add(richer))
            self.assertEqual(journal.rows()[0].genre, "Фэнтези")
            journal.close()

            journal = Journal(path)
            self.assertEqual(journal.rows()[0].narrator, "Reader")
            journal.close()

    def test_torn_line_after_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            journal = Journal(path)
            journal.add(make_cover())
            journal.close()
            with path.open("a", encoding="utf-8") as handle:
                handle.write('{"k": "cover", broken')

            journal = Journal(path)
            self.assertEqual(len(journal.rows()), 1)
            journal.close()


if __name__ == "__main__":
    unittest.main()
