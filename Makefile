.PHONY: install dev test lint format pipeline dashboard site app clean

PY ?= python3

install:            ## Install the package and the dashboard extra
	$(PY) -m pip install -e ".[dashboard]"

dev:                ## Install with development tools
	$(PY) -m pip install -e ".[dashboard,dev]"

test:               ## Run the test suite
	$(PY) -m pytest

lint:               ## Static checks
	ruff check src tests app && mypy src

format:
	ruff format src tests app && ruff check --fix src tests app

pipeline:           ## Full pipeline (LLM used automatically when ANTHROPIC_API_KEY is set)
	cpd run

dashboard:          ## Static donor dashboard from the reviewed master sheet (no PDFs needed)
	cpd registry && cpd import-manual && cpd viz && cpd export-excel

site:               ## Copy the built dashboard into site/ for GitHub Pages (commit and push to publish)
	cpd viz && mkdir -p site && cp outputs/maps/crvs_dashboard.html site/index.html && touch site/.nojekyll

app:                ## Interactive dashboard
	streamlit run app/streamlit_app.py

clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache build dist src/*.egg-info
