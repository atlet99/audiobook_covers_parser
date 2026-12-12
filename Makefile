PYTHON ?= python3
VENV := .venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

export PYTHONPATH := src

.PHONY: venv browser parse test lint site serve clean

venv:
	test -x $(VENV)/bin/python || $(PYTHON) -m venv $(VENV)
	$(PIP) install -U pip
	$(PIP) install -r requirements.txt

browser:
	$(VENV)/bin/camoufox fetch

parse:
	$(PY) -m covers

test:
	$(PY) -m unittest discover -s tests

lint:
	$(VENV)/bin/ruff check .

site:
	mkdir -p docs/_data
	gunzip -c data/books.tsv.gz > docs/_data/books.tsv
	gunzip -c data/audiobooks.tsv.gz > docs/_data/audiobooks.tsv

serve: site
	jekyll serve --source docs

clean:
	rm -rf docs/_site docs/.jekyll-cache docs/_data \
		data/journal.jsonl data/books.tsv.gz data/audiobooks.tsv.gz data/SHA256SUMS
