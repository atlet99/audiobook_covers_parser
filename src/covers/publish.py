import asyncio
import os
import sys
import tarfile
import time
from pathlib import Path

from git import Repo


def repo_from_remote(remote: str) -> str:
    _, _, path = remote.partition("github.com")
    return path.lstrip(":/").removesuffix(".git")


def archive(data: Path) -> Path:
    path = Path("/tmp") / f"covers-{time.strftime('%Y%m%d-%H%M%S')}.tar.gz"
    with tarfile.open(path, "w:gz") as tar:
        for name in ("books.tsv.gz", "audiobooks.tsv.gz", "SHA256SUMS"):
            file = data / name
            if file.exists():
                tar.add(file, arcname=name)
    return path


def commit_data(repo: Repo) -> str | None:
    repo.git.add("data/books.tsv.gz", "data/audiobooks.tsv.gz", "data/SHA256SUMS")
    if not repo.is_dirty(index=True, working_tree=False):
        return None
    tag = time.strftime("data-%Y%m%d-%H%M%S")
    repo.index.commit("[UPD] - update cover index data;")
    repo.create_tag(tag)
    return tag


def publish_git() -> str | None:
    repo = Repo("/app")
    tag = commit_data(repo)
    if tag:
        origin = repo.remotes.origin
        origin.push("HEAD:main")
        origin.push(tag)
    return tag


def create_release(tag: str, path: Path) -> None:
    # a deploy key cannot call the REST API, so releases need a separate token
    token = os.environ.get("GH_TOKEN")
    if not token:
        print("GH_TOKEN not set; skipping release", file=sys.stderr)
        return
    try:
        from github import Github

        slug = repo_from_remote(Repo("/app").remotes.origin.url)
        release = Github(token).get_repo(slug).create_git_release(tag, tag, f"cover index {tag}")
        release.upload_asset(str(path))
    except Exception as error:  # noqa: BLE001
        print(f"release failed: {error}", file=sys.stderr)


def send_telegram(path: Path, tag: str) -> None:
    from telegram import Bot

    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat = os.environ["TELEGRAM_CHAT_ID"]

    async def send() -> None:
        async with Bot(token) as bot:
            with path.open("rb") as document:
                await bot.send_document(
                    chat_id=chat, document=document, caption=f"cover index {tag}"
                )

    asyncio.run(send())


def main() -> int:
    data = Path(os.environ.get("DATA_DIR", "data"))
    tag = publish_git()
    if tag is None:
        print("no data changes; nothing to publish", file=sys.stderr)
        return 0
    archive_path = archive(data)
    create_release(tag, archive_path)
    if os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"):
        send_telegram(archive_path, tag)
    else:
        print("telegram credentials not set; skipping upload", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
