# CPD Intelligence

Thematic intelligence over UNFPA Country Programme Documents (CPDs). The system collects
every CPD, extracts its text and structure, finds every reference to a thematic area
(starting with CRVS), grades how strongly each programme commits to it, and turns the
result into maps, charts, country profiles, Excel exports and a question answering
assistant with citations.

Built for the DAB thematic mapping team (CRVS first; census and population analysis next).

## How it works

```
master sheet / registry_extra.csv          central CPD repository (CPD_SOURCE_DIR) or web
            │                                            │
            ▼                                            ▼
  1 registry ── countries, CPD symbols, periods ──► 2 fetch ── validated PDFs (data/raw/pdfs)
                                                         │
                                                         ▼
                                               3 extract ── paragraphs tagged with
                                                             section and output
                                                         │
          config/codebook.yaml (themes, outcomes,        ▼
          support types, 4 languages, exclusions) ──► 4 analyse
                                                       a. keyword search on every paragraph (complete, auditable)
                                                       b. classify each hit: rules (offline) or LLM (graded, quote verified)
                                                         │
                                                         ▼
                                     SQLite: documents, paragraphs, hits, findings, runs, llm cache
                                                         │
                       ┌───────────────┬─────────────────┼──────────────────┬──────────────┐
                       ▼               ▼                 ▼                  ▼              ▼
                  dashboard       country profiles   Excel export      evaluation       ask (RAG)
               (map + charts)      (all cycles)      (scores +        vs reviewed     cited answers
                                                      evidence)          sheet
```

### Commitment levels

| Level | Meaning |
|---|---|
| 3 Output with indicator | The theme is measured in the results and resources framework |
| 2 Planned activity | The programme commits to an intervention under an output |
| 1 Background mention | Context, lessons learned, or a data source citation only |
| 0 Not mentioned | Document screened, nothing found |

A country's score for a theme is the highest level found in its CPD. Each finding also
records the outcome (birth, death, marriage registration, vital statistics reports, legal
identity, population register...) and the support type (strategic plan, assessment,
capacity development, digitalisation, advocacy, data production, legal framework).

### Evidence sources

| Source | Produced by | Use |
|---|---|---|
| `manual` | The reviewed master sheet (`cpd import-manual`) | Works today without any PDF; reference set for evaluation |
| `rule` | Keyword search plus section rules, offline and free | Baseline automation |
| `llm` | Claude classifies each keyword hit, filters false positives | Best quality; cached so reruns cost nothing |

When several sources exist for a document the most trusted wins (llm, then rule, then
manual). Use `--source` on any command to force one.

## Quick start

Requires Python 3.10 or newer.

```bash
cd cpd_intelligence
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dashboard,dev]"
cp .env.example .env        # then paste your key: ANTHROPIC_API_KEY=...
```

Donor dashboard from the reviewed sheet (no PDFs needed):

```bash
make dashboard              # registry + import-manual + viz + export-excel
open outputs/maps/crvs_dashboard.html
```

Full automated pipeline:

```bash
# Optional: point at the central repository so nothing needs downloading
echo "CPD_SOURCE_DIR=/path/to/central/cpd/folder" >> .env

cpd run                     # registry, import-manual, fetch, extract, analyse
cpd evaluate --candidate llm  # agreement with the reviewed sheet
cpd viz && cpd profiles && cpd export-excel
cpd ask "Which CPDs commit to digitising civil registration?"
make app                    # interactive Streamlit dashboard
```
### Publishing the dashboard on GitHub Pages

The HTML dashboard is a single offline file, so it can be hosted on GitHub Pages as is.
It is built locally, because it needs the data in `data/processed` (not committed):

```bash
make site                   # rebuild the dashboard and copy it to site/index.html
git add site && git commit -m "Update dashboard" && git push
```

`.github/workflows/pages.yml` deploys `site/` on every push to `main` that changes it.
One time setup: in the repository on GitHub, open Settings, then Pages, and set
Source to "GitHub Actions". Note that a Pages site is public, even when the repository
is private. The Streamlit app needs a Python server, so it cannot run on Pages.


## Commands

| Command | What it does |
|---|---|
| `cpd registry` | Load countries and CPD documents from the master sheet and `config/registry_extra.csv` |
| `cpd import-manual` | Import the reviewed screening as `manual` evidence |
| `cpd fetch` | Copy PDFs from `CPD_SOURCE_DIR` (matched by CPD symbol) or download them |
| `cpd extract` | Extract text and segment paragraphs with section and output |
| `cpd analyse -t crvs [--llm/--no-llm]` | Keyword search, then classify every hit |
| `cpd run` | All of the above |
| `cpd scores [--all-cycles]` | CSV of country scores |
| `cpd viz` | Self contained HTML dashboard (works offline) |
| `cpd profiles [-c KEN]` | One HTML profile per country, every CPD cycle with evidence |
| `cpd export-excel` | New workbook with `country_scores` and `evidence` sheets |
| `cpd evaluate --candidate rule\|llm` | Precision, recall and confusion matrix against the reviewed sheet |
| `cpd ask "question" [-c KEN]` | Retrieval over all paragraphs; cited answer with the LLM, passages without |
| `cpd status` | Progress per stage |

Every stage is idempotent: rerunning skips work already done unless `--force` is given.
Changing the codebook version triggers re analysis automatically.

## Adding historical cycles and language versions

The ten year review needs previous CPDs. Add one row per document to
`config/registry_extra.csv`:

```csv
country,url,period,language
Kenya,https://www.unfpa.org/sites/default/files/.../DP.FPA_.CPD_.KEN_.9 ... .pdf,2018–2022,en
```

Country names must match `config/countries.csv`. Multi country programmes (Pacific,
Caribbean) are stored once and linked to every country they cover.

## Adding or refining a theme

Edit `config/codebook.yaml` (no code changes):

1. Add terms in English, French, Spanish and Portuguese under the theme's outcomes.
2. Add out of scope phrases to `exclusions`.
3. Bump `version`; the next `cpd analyse` reprocesses documents with the new codebook.
4. Run `cpd evaluate` to check precision and recall did not regress.

Term syntax: plain phrases match case and accent insensitively with optional plurals;
`word*` is a prefix wildcard; `regex:` gives a raw pattern.

## Project layout

```
cpd_intelligence/
├── config/                 codebook.yaml, countries.csv, registry_extra.csv
├── data/
│   ├── input/              master mapping workbook
│   ├── raw/pdfs/           fetched CPDs (git ignored)
│   ├── processed/          SQLite database (git ignored)
│   └── cache/
├── outputs/                maps/, charts/, profiles/, exports/ (git ignored)
├── src/cpd_intel/
│   ├── config.py           settings from .env (pydantic-settings)
│   ├── container.py        composition root (dependency wiring)
│   ├── pipeline.py         stage orchestration
│   ├── cli.py              Typer CLI (`cpd`)
│   ├── domain/             pure data model and enums
│   ├── codebook/           codebook loading and validation
│   ├── registry/           master sheet reader, CPD symbol/period parsing
│   ├── ingestion/          repository/web fetcher, manual import
│   ├── extraction/         PDF text and paragraph segmentation
│   ├── search/             normalisation and multilingual keyword matcher
│   ├── llm/                provider neutral client, Anthropic client, prompts, classifiers
│   ├── storage/            SQLite schema and repository (only module with SQL)
│   ├── scoring/            document and country scores
│   ├── rag/                BM25 retrieval and cited answers
│   ├── viz/                map, charts, dashboard, offline map boundaries
│   ├── reports/            HTML templates, country profiles, Excel export
│   └── evaluation/         agreement with the reviewed sheet
├── app/streamlit_app.py    interactive dashboard
└── tests/                  unit and end to end tests (pytest)
```

## Design notes

* **Recall first, judgement second.** The keyword pass reads every paragraph of every
  document, so nothing depends on what a retriever happens to surface. The LLM only judges
  hits, which keeps cost low and every decision traceable to a paragraph.
* **Guarded LLM output.** Forced tool use with a JSON schema, Pydantic validation, ids
  restricted to the codebook, quotes verified verbatim against the source paragraph,
  document text fenced and treated as untrusted, automatic fallback to rules on failure.
* **Reproducible and cheap.** Responses are cached on (model, prompt version, codebook
  version, paragraph), so reruns return identical results at no cost. Every finding
  stores the codebook version and model.
* **Swappable parts.** `LLMClient`, `Classifier` and `Retriever` are protocols; SQLite can
  move to PostgreSQL with PostGIS; the dashboard reads only the scores table, so Power BI
  can consume the same exports.
* **Measurable.** `cpd evaluate` compares automation with the team's reviewed sheet before
  anyone relies on it for a new theme.

## Development

```bash
make test     # pytest (unit + end to end with generated PDFs)
make lint     # ruff + mypy
make format
```

Secrets live only in `.env` (git ignored). Never commit API keys or downloaded documents.

### Database location

The SQLite database defaults to `data/processed/cpd_intel.sqlite`. SQLite needs file
locking, which some synced (iCloud, OneDrive), network or mounted folders do not provide.
If a command reports `disk I/O error`, keep the code where it is and move only the
database to a local path in `.env`:

```bash
CPD_DB_PATH=~/.cpd_intel/cpd_intel.sqlite
```

## Limitations

* Scanned PDFs (mostly pre 2012 CPDs) need OCR first; the extractor logs a warning.
* Results framework tables are read as text lines; indicators are detected by section, not
  by table cell.
* A CPD records commitments, not delivery. Progress tracking needs UNFPA results data and
  national outcome data joined on country and indicator (planned next step).
