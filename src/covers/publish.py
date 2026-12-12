import asyncio
import os
import subprocess
import sys
import tarfile
import time
from pathlib import Path

from git import Repo

DATA_FILES = ("books.tsv.gz", "audiobooks.tsv.gz", "SHA256SUMS")


def repo_from_remote(remote: str) -> str:
    _, _, path = remote.partition("github.com")
    return path.lstrip(":/").removesuffix(".git")


def archive(data: Path) -> Path:
    path = Path("/tmp") / f"covers-{time.strftime('%Y%m%d-%H%M%S')}.tar.gz"
    with tarfile.open(path, "w:gz") as tar:
        for name in DATA_FILES:
            file = data / name
            if file.exists():
                tar.add(file, arcname=name)
    return path


def commit_data(repo: Repo, data: Path) -> str | None:
    # build the commit on top of origin/main in a scratch index: the container
    # worktree is read-only and the vm checkout may be far behind
    repo.remotes.origin.fetch()
    base = repo.commit("origin/main")
    index = Path("/tmp/publish.index")
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}

    def run(*args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", "-C", repo.working_dir, *args],
            env=env,
            check=check,
            capture_output=True,
            text=True,
        )

    try:
        run("read-tree", base.hexsha)
        root = Path(repo.working_dir).resolve()
        files = [
            str((data / name).resolve().relative_to(root))
            for name in DATA_FILES
            if (data / name).exists()
        ]
        run("add", "--", *files)
        if run("diff", "--cached", "--quiet", base.hexsha, check=False).returncode == 0:
            return None
        tree = run("write-tree").stdout.strip()
        sign = (
            ["-S"] if run("config", "--get", "user.signingkey", check=False).returncode == 0 else []
        )
        message = "[UPD] - update cover index data;"
        commit = run("commit-tree", *sign, tree, "-p", base.hexsha, "-m", message).stdout.strip()
    finally:
        index.unlink(missing_ok=True)
    tag = time.strftime("data-%Y%m%d-%H%M%S")
    if tag in repo.tags:
        tag = f"{tag}-{commit[:7]}"
    repo.git.update_ref(f"refs/tags/{tag}", commit)
    origin = repo.remotes.origin
    origin.push(f"{commit}:main")
    origin.push(tag)
    return tag


def publish_git() -> str | None:
    return commit_data(Repo("/app"), Path(os.environ.get("DATA_DIR", "data")))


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


async def _deliver(call) -> None:
    from telegram.error import RetryAfter, TelegramError

    for _ in range(3):
        try:
            await call()
            return
        except RetryAfter as error:
            # flood control: the api names the pause, honour it
            pause = error.retry_after
            seconds = pause.total_seconds() if hasattr(pause, "total_seconds") else float(pause)
            await asyncio.sleep(seconds + 1)
        except TelegramError as error:
            print(f"telegram: {error}", file=sys.stderr)
            return


def send_telegram(path: Path, tag: str) -> None:
    from telegram import Bot

    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat = os.environ["TELEGRAM_CHAT_ID"]

    async def send() -> None:
        async with Bot(token) as bot:

            async def call() -> None:
                with path.open("rb") as document:
                    await bot.send_document(
                        chat_id=chat, document=document, caption=f"cover index {tag}"
                    )

            await _deliver(call)

    asyncio.run(send())


def send_alert(text: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return
    from telegram import Bot

    async def send() -> None:
        async with Bot(token) as bot:
            await _deliver(lambda: bot.send_message(chat_id=chat, text=text))

    asyncio.run(send())


def publish(data: Path) -> str | None:
    tag = publish_git()
    if tag is None:
        print("no data changes; nothing to publish", file=sys.stderr)
        return None
    archive_path = archive(data)
    create_release(tag, archive_path)
    if os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"):
        send_telegram(archive_path, tag)
    else:
        print("telegram credentials not set; skipping upload", file=sys.stderr)
    return tag


def main() -> int:
    publish(Path(os.environ.get("DATA_DIR", "data")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
