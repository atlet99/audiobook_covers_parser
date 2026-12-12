import csv
import gzip
import tempfile
import unittest
from pathlib import Path

from covers.__main__ import flush, source_alert
from covers.model import Cover
from covers.state import Journal


class AlertTest(unittest.TestCase):
    def test_quiet_when_source_is_healthy(self):
        self.assertIsNone(source_alert("a.test", 3, 0, ""))

    def test_network_failures(self):
        text = source_alert("a.test", 3, 2, "")
        self.assertIn("a.test", text)
        self.assertIn("2 network failures", text)
        self.assertIn("continues", text)

    def test_exception_wins_over_failures(self):
        text = source_alert("a.test", 0, 1, "ValueError: boom")
        self.assertIn("ValueError: boom", text)


class FlushTest(unittest.TestCase):
    def test_splits_kinds_and_writes_checksums(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            journal = Journal(tmp / "journal.jsonl")
            journal.add(Cover("s", "book", "B", "A", "https://s.test/b1", "https://s.test/c1"))
            journal.add(Cover("s", "audiobook", "N", "A", "https://s.test/a1", "https://s.test/c2"))
            books = tmp / "books.tsv.gz"
            audiobooks = tmp / "audiobooks.tsv.gz"
            flush(journal, books, audiobooks)
            with gzip.open(books, "rt") as handle:
                rows = list(csv.reader(handle, delimiter="\t"))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1][2], "B")
            with gzip.open(audiobooks, "rt") as handle:
                self.assertEqual(len(list(csv.reader(handle, delimiter="\t"))), 2)
            first = books.read_bytes()
            flush(journal, books, audiobooks)
            self.assertEqual(books.read_bytes(), first)
            sums = (tmp / "SHA256SUMS").read_text().splitlines()
            self.assertEqual(
                [line.split()[1] for line in sums], ["books.tsv.gz", "audiobooks.tsv.gz"]
            )
            journal.close()


if __name__ == "__main__":
    unittest.main()
