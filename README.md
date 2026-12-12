# Audiobook Covers Parser

An index of book and audiobook covers. It crawls publicly available catalogue
pages of the sources configured through environment variables, keeps a
resumable journal of everything it has seen, and writes the index as two
tab-separated archives split by kind.

Made for educational purposes only: it is a study of polite, resumable web
crawling, not a product.

## Disclaimer

> [!WARNING]
> This software is provided for educational purposes only, "as is", without
> warranty of any kind. The author accepts no responsibility or liability for
> any use of the code or the data, nor for any consequences, damages or legal
> claims arising from it. Use it at your own risk.

- The author of this project has nothing to do with the data.
- Every record is parsed from publicly available pages on the Internet.
- Cover images, titles and author names belong to their respective rights
  holders. This project claims no ownership over any of the collected content.
- No one is affiliated with this project: it is not connected to, endorsed by
  or sponsored by any bookstore, publisher, platform or author that it may
  index. Any resemblance of a source name in the index is a factual reference
  only.
- Operators are responsible for respecting the terms of use of every site
  they configure.

## How it works

- One fetcher with a global rate limiter (minimum interval between request
  starts, jitter, retries with backoff, `Retry-After` support) is shared by all
  sources, so no site is hammered.
- Each source has a small adapter that turns its listing pages into
  `Cover` records. Adapter ids are neutral (`source_1` ... `source_N`) and are
  mapped to base urls in `.env`; no source domain lives in the code.
- Progress is stored in an append-only JSONL journal. Every finished listing
  page and every cover is recorded, so an interrupted crawl resumes exactly
  where it stopped and never re-parses what it already has.
- The index is written to `data/books.tsv.gz` and `data/audiobooks.tsv.gz`
  together with `data/SHA256SUMS`, and optionally published (git commit, tag,
  Telegram archive, GitHub release).

## Configuration

Copy `.env.example` to `.env` and fill in the values.

| Variable | Meaning |
| --- | --- |
| `SOURCES` | Comma separated adapter ids to run, e.g. `source_1,source_2` |
| `SOURCE_<N>_URL` | Base url of the site served by adapter `source_<N>` |
| `MAX_PAGES` | New listing pages per listing per run, `0` = unlimited |
| `MAX_ITEMS` | New rows per source per run, `0` = unlimited |
| `REQUEST_DELAY` | Minimum seconds between request starts (global) |
| `WORKERS` | Parallel downloads; the global rate still holds |
| `JOURNAL` | Path of the resume journal |
| `OUT_BOOKS`, `OUT_AUDIOBOOKS` | Output archives |
| `PUBLISH` | `1` publishes after each source that changed the index |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Optional archive delivery |
| `GH_TOKEN` | Optional GitHub API token for releases |

`.env` is git-ignored and must never be committed. To list the keys of a local
`.env` without reading their values:

```sh
grep -E '^[A-Za-z_][A-Za-z0-9_]*=' .env | cut -d= -f1
```

## Usage

```sh
make venv      # create the virtualenv and install requirements
make test      # unit tests
make batch     # one bounded batch of the crawl
make crawl     # batches until every listing is exhausted (resumable)
make parse     # one unlimited crawl in a single process
make site      # unpack the archives into the Jekyll data files
make serve     # serve the cover gallery locally
```

## Output

Both archives are gzip-compressed TSV with the same header:

```
source  kind  title  author  page_url  cover_url
```

`kind` is `book` or `audiobook`; `source` is the configured adapter's host.

## Deployment

`Dockerfile` and `docker-compose.yml` run the crawler as a hardened,
non-root, read-only container with a data volume. `make deploy` ships the
working tree to a remote host over SSH and restarts the container there.
