# Crawls are resumable: every run journals progress and the next one continues.
# Use `make batch` / `make crawl`; tune the per-batch caps below (or override: make crawl BATCH_ITEMS=100).
.DEFAULT_GOAL := help
.DELETE_ON_ERROR:

PYTHON ?= python3
VENV ?= .venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip
RUFF := $(VENV)/bin/ruff
CHECKMAKE ?= checkmake

# per batch: new catalogue rows per source, new listing pages per listing, pause between batches
BATCH_ITEMS ?= 150
BATCH_PAGES ?= 15
BATCH_SLEEP ?= 30

export PYTHONPATH := src

.PHONY: help all venv browser batch crawl parse test lint site serve clean

help: ## List targets
	@grep -hE '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

all: lint test ## Lint and test

venv: ## Create the venv and install requirements
	test -x $(PY) || $(PYTHON) -m venv $(VENV)
	$(PIP) install -U pip
	$(PIP) install -r requirements.txt

browser: ## Download the camoufox fallback browser (once)
	$(VENV)/bin/camoufox fetch

batch: ## Run one bounded batch of the crawl
	MAX_ITEMS=$(BATCH_ITEMS) MAX_PAGES=$(BATCH_PAGES) BATCHES=1 $(PY) -m covers

crawl: ## Run batches until every listing is exhausted (resumable)
	MAX_ITEMS=$(BATCH_ITEMS) MAX_PAGES=$(BATCH_PAGES) BATCHES=0 BATCH_SLEEP=$(BATCH_SLEEP) $(PY) -m covers

parse: ## Run one unlimited crawl in a single process
	$(PY) -m covers

test: ## Run unit tests
	$(PY) -m unittest discover -s tests

lint: ## Lint python and the Makefile
	$(RUFF) check .
	$(RUFF) format --check .
	$(CHECKMAKE) --config checkmake.ini Makefile

site: ## Unpack archives into jekyll data
	mkdir -p docs/_data
	gunzip -c data/books.tsv.gz > docs/_data/books.tsv
	gunzip -c data/audiobooks.tsv.gz > docs/_data/audiobooks.tsv

serve: site ## Serve the site locally
	jekyll serve --source docs

clean: ## Remove generated artifacts
	rm -rf docs/_site docs/.jekyll-cache docs/_data
	rm -f data/journal.jsonl data/books.tsv.gz data/audiobooks.tsv.gz data/SHA256SUMS
