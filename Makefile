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
	gunzip -c data/covers.tsv.gz > docs/_data/covers.tsv

serve: site
	jekyll serve --source docs

clean:
	rm -rf docs/_site docs/.jekyll-cache docs/_data/covers.tsv data/covers.tsv.gz
