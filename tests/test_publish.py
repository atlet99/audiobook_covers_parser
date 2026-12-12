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

    def test_commit_data_builds_on_origin(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            origin = Repo.init(tmp / "origin.git", bare=True)
            seed = Repo.clone_from(origin.working_dir, tmp / "seed")
            with seed.config_writer() as config:
                config.set_value("user", "name", "t")
                config.set_value("user", "email", "t@t")
            (Path(seed.working_dir) / "base.txt").write_text("base")
            seed.index.add(["base.txt"])
            seed.index.commit("base")
            seed.remotes.origin.push("HEAD:main")

            work = Repo.clone_from(origin.working_dir, tmp / "work")
            with work.config_writer() as config:
                config.set_value("user", "name", "t")
                config.set_value("user", "email", "t@t")

            # origin moves ahead: the vm checkout is now behind
            (Path(seed.working_dir) / "advanced.txt").write_text("advanced")
            seed.index.add(["advanced.txt"])
            seed.index.commit("advance")
            seed.remotes.origin.push("HEAD:main")
            advanced = seed.head.commit.hexsha

            data = Path(work.working_dir) / "data"
            data.mkdir()
            for name in ("books.tsv.gz", "audiobooks.tsv.gz", "SHA256SUMS"):
                (data / name).write_bytes(b"x")
            tag = commit_data(work, data)
            self.assertIsNotNone(tag)
            commit = work.commit(tag)
            self.assertEqual(commit.parents[0].hexsha, advanced)
            self.assertEqual(work.git.show(f"{commit.hexsha}:advanced.txt"), "advanced")
            self.assertEqual(origin.commit("main").hexsha, commit.hexsha)
            self.assertIsNone(commit_data(work, data))


if __name__ == "__main__":
    unittest.main()
