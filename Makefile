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
JEKYLL ?= jekyll
HTML_DIR ?= /tmp/covers-site

# per batch: new catalogue rows per source, new listing pages per listing, pause between batches
BATCH_ITEMS ?= 150
BATCH_PAGES ?= 15
BATCH_SLEEP ?= 30

# deploy reuses the local zsh alias `sshm`: host, port, user and keychain entry stay in the shell
VM_DIR ?= audiobook_covers_parser
ifneq ($(filter deploy,$(MAKECMDGOALS)),)
SSHM != zsh -ic 'alias sshm' 2>/dev/null | grep '^sshm=' | sed -e "s/^sshm='//" -e "s/'$$//" -e 's/[$][(]/$&/g'
KEYCHAIN != zsh -ic 'alias sshm' 2>/dev/null | grep '^sshm=' | sed -n 's/.*sshpass -p "\$$(\(.*\))" ssh.*/\1/p'
endif
DEPLOY_FILES := Dockerfile .dockerignore docker-compose.yml requirements.txt src Makefile .env

export PYTHONPATH := src

.PHONY: help all venv browser batch crawl parse test lint site serve clean deploy check-html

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

check-html: site ## Validate the rendered page markup (needs jekyll and java)
	$(JEKYLL) build --source docs --destination $(HTML_DIR) --quiet
	$(VENV)/bin/html5validator --root $(HTML_DIR) --show-warnings --ignore-re 'CSS:' 'Unicode Normalization'

serve: site ## Serve the site locally
	jekyll serve --source docs

deploy: ## Ship the code to the vm and restart the container there
	@test -n '$(SSHM)' || { echo 'sshm alias not found; define it in zshrc or pass SSHM=... KEYCHAIN=...'; exit 1; }
	COPYFILE_DISABLE=1 tar czf - $(DEPLOY_FILES) | $(SSHM) 'tar xzf - -C $(VM_DIR) 2>/dev/null; find $(VM_DIR) -name "._*" -delete 2>/dev/null; sed -i "s|^DEPLOY_KEY_PATH=.*|DEPLOY_KEY_PATH=$$HOME/.ssh/acp_deploy|" $(VM_DIR)/.env'
	printf '%s\n' "$$($(KEYCHAIN))" | $(SSHM) 'sudo -S -p "" bash -o pipefail -c "cd $(VM_DIR) && docker compose build 2>&1 | tail -5 && docker compose up -d --force-recreate 2>&1 | tail -1"'

clean: ## Remove generated artifacts
	rm -rf docs/_site docs/.jekyll-cache docs/_data
	rm -f data/journal.jsonl data/books.tsv.gz data/audiobooks.tsv.gz data/SHA256SUMS
