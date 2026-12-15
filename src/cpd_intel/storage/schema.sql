-- cpd_intel schema. Idempotent: safe to run on every start.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS countries (
    iso3        TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    region      TEXT NOT NULL,
    small_state INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS documents (
    doc_id       TEXT PRIMARY KEY,
    url          TEXT NOT NULL UNIQUE,
    symbol       TEXT,
    period       TEXT,
    start_year   INTEGER,
    end_year     INTEGER,
    status       TEXT NOT NULL,
    language     TEXT NOT NULL DEFAULT 'en',
    local_path   TEXT,
    sha256       TEXT,
    n_pages      INTEGER,
    extracted_at TEXT,
    analysed_at  TEXT,
    analysed_codebook TEXT,
    error        TEXT
);

CREATE TABLE IF NOT EXISTS document_countries (
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    iso3   TEXT NOT NULL REFERENCES countries(iso3),
    PRIMARY KEY (doc_id, iso3)
);

CREATE TABLE IF NOT EXISTS paragraphs (
    doc_id       TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    idx          INTEGER NOT NULL,
    page         INTEGER NOT NULL,
    number       TEXT,
    section      TEXT NOT NULL,
    output_label TEXT,
    text         TEXT NOT NULL,
    PRIMARY KEY (doc_id, idx)
);

CREATE TABLE IF NOT EXISTS keyword_hits (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id           TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    theme_id         TEXT NOT NULL,
    outcome_id       TEXT NOT NULL,
    terms            TEXT NOT NULL,   -- JSON array
    support_types    TEXT NOT NULL,   -- JSON array
    paragraph_idx    INTEGER NOT NULL,
    page             INTEGER NOT NULL,
    paragraph_number TEXT,
    section          TEXT NOT NULL,
    output_label     TEXT,
    codebook_version TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_hits_doc_theme ON keyword_hits(doc_id, theme_id);

CREATE TABLE IF NOT EXISTS findings (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id           TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    theme_id         TEXT NOT NULL,
    outcome_id       TEXT,
    level            INTEGER NOT NULL CHECK (level BETWEEN 0 AND 3),
    source           TEXT NOT NULL CHECK (source IN ('manual', 'rule', 'llm')),
    support_types    TEXT NOT NULL,   -- JSON array
    quote            TEXT NOT NULL DEFAULT '',
    page             INTEGER,
    paragraph_idx    INTEGER,
    paragraph_number TEXT,
    section          TEXT NOT NULL DEFAULT 'unknown',
    output_label     TEXT,
    rationale        TEXT NOT NULL DEFAULT '',
    confidence       REAL NOT NULL DEFAULT 1.0,
    codebook_version TEXT NOT NULL DEFAULT '',
    model            TEXT,
    reviewed         INTEGER NOT NULL DEFAULT 0,
    created_at       TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS ix_findings_doc_theme_source ON findings(doc_id, theme_id, source);

CREATE TABLE IF NOT EXISTS llm_cache (
    key        TEXT PRIMARY KEY,
    model      TEXT NOT NULL,
    response   TEXT NOT NULL,   -- JSON
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- One row per (document, theme, source) analysis so "screened, nothing found" (level 0)
-- is distinguishable from "never screened".
CREATE TABLE IF NOT EXISTS analysis_runs (
    doc_id           TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    theme_id         TEXT NOT NULL,
    source           TEXT NOT NULL,
    codebook_version TEXT NOT NULL,
    run_at           TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (doc_id, theme_id, source)
);
