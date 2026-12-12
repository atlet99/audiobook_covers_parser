import tempfile
import unittest
from pathlib import Path

from git import Repo

from covers.publish import commit_data, repo_from_remote


class PublishTest(unittest.TestCase):
    def test_ssh_remote(self):
        self.assertEqual(repo_from_remote("git@github.com:owner/repo.git"), "owner/repo")

    def test_https_remote(self):
        self.assertEqual(repo_from_remote("https://github.com/owner/repo.git"), "owner/repo")

    def test_commit_data_tags_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repo.init(tmp)
            with repo.config_writer() as config:
                config.set_value("user", "name", "t")
                config.set_value("user", "email", "t@t")
            data = Path(tmp) / "data"
            data.mkdir()
            for name in ("books.tsv.gz", "audiobooks.tsv.gz", "SHA256SUMS"):
                (data / name).write_bytes(b"x")
            tag = commit_data(repo)
            self.assertIsNotNone(tag)
            self.assertIn(tag, [item.name for item in repo.tags])
            self.assertIsNone(commit_data(repo))


if __name__ == "__main__":
    unittest.main()
