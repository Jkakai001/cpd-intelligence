"""SQLite persistence. The only module that writes SQL.

SQLite keeps the system single file and dependency free; the schema is plain SQL so it
can move to PostgreSQL (with PostGIS) unchanged apart from the AUTOINCREMENT keyword.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from importlib import resources
from pathlib import Path

import pandas as pd

from cpd_intel.domain import (
    Country,
    CPDDocument,
    DocumentStatus,
    Finding,
    FindingSource,
    KeywordHit,
    Paragraph,
    Section,
)
from cpd_intel.exceptions import ConfigError


def _schema_sql() -> str:
    return resources.files("cpd_intel.storage").joinpath("schema.sql").read_text(encoding="utf-8")


class Repository:
    def __init__(self, db_path: Path, journal_mode: str = "DELETE") -> None:
        self.db_path = Path(db_path)
        self.journal_mode = journal_mode
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self.connect() as conn:
                conn.execute(f"PRAGMA journal_mode = {journal_mode}")
                conn.executescript(_schema_sql())
        except sqlite3.OperationalError as exc:
            raise ConfigError(
                f"Cannot open the database at {self.db_path} ({exc}). SQLite needs file locking, "
                "which some synced, network or mounted folders do not support. Set CPD_DB_PATH "
                "in .env to a local path, e.g. CPD_DB_PATH=~/.cpd_intel/cpd_intel.sqlite"
            ) from exc

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # Countries and documents
    def upsert_countries(self, countries: Iterable[Country]) -> None:
        with self.connect() as conn:
            conn.executemany(
                """INSERT INTO countries (iso3, name, region, small_state) VALUES (?, ?, ?, ?)
                   ON CONFLICT(iso3) DO UPDATE SET name=excluded.name, region=excluded.region,
                   small_state=excluded.small_state""",
                [(c.iso3, c.name, c.region, int(c.small_state)) for c in countries],
            )

    def upsert_documents(self, docs: Iterable[CPDDocument]) -> int:
        docs = list(docs)
        with self.connect() as conn:
            for d in docs:
                conn.execute(
                    """INSERT INTO documents (doc_id, url, symbol, period, start_year, end_year, status, language)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(doc_id) DO UPDATE SET symbol=excluded.symbol, period=excluded.period,
                       start_year=excluded.start_year, end_year=excluded.end_year,
                       status=excluded.status, language=excluded.language""",
                    (
                        d.doc_id,
                        d.url,
                        d.symbol,
                        d.period,
                        d.start_year,
                        d.end_year,
                        d.status.value,
                        d.language,
                    ),
                )
                conn.execute("DELETE FROM document_countries WHERE doc_id = ?", (d.doc_id,))
                conn.executemany(
                    "INSERT INTO document_countries (doc_id, iso3) VALUES (?, ?)",
                    [(d.doc_id, iso3) for iso3 in d.countries],
                )
        return len(docs)

    def list_documents(self, only_downloaded: bool = False) -> list[CPDDocument]:
        sql = "SELECT * FROM documents" + (
            " WHERE local_path IS NOT NULL" if only_downloaded else ""
        )
        with self.connect() as conn:
            rows = conn.execute(sql + " ORDER BY doc_id").fetchall()
            links: dict[str, list[str]] = {}
            for r in conn.execute("SELECT doc_id, iso3 FROM document_countries ORDER BY iso3"):
                links.setdefault(r["doc_id"], []).append(r["iso3"])
        return [
            CPDDocument(
                doc_id=r["doc_id"],
                url=r["url"],
                symbol=r["symbol"],
                period=r["period"],
                start_year=r["start_year"],
                end_year=r["end_year"],
                status=DocumentStatus(r["status"]),
                language=r["language"],
                countries=tuple(links.get(r["doc_id"], ())),
            )
            for r in rows
        ]

    def document_state(self, doc_id: str) -> dict:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
        return dict(row) if row else {}

    def mark_downloaded(self, doc_id: str, local_path: Path, sha256: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE documents SET local_path=?, sha256=?, error=NULL WHERE doc_id=?",
                (str(local_path), sha256, doc_id),
            )

    def mark_error(self, doc_id: str, message: str) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE documents SET error=? WHERE doc_id=?", (message[:500], doc_id))

    # Paragraphs
    def replace_paragraphs(self, doc_id: str, paragraphs: list[Paragraph], n_pages: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM paragraphs WHERE doc_id = ?", (doc_id,))
            conn.executemany(
                """INSERT INTO paragraphs (doc_id, idx, page, number, section, output_label, text)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (p.doc_id, p.index, p.page, p.number, p.section.value, p.output_label, p.text)
                    for p in paragraphs
                ],
            )
            conn.execute(
                "UPDATE documents SET n_pages=?, extracted_at=datetime('now'), analysed_at=NULL WHERE doc_id=?",
                (n_pages, doc_id),
            )

    def get_paragraphs(self, doc_id: str | None = None) -> list[Paragraph]:
        sql = "SELECT * FROM paragraphs"
        args: tuple[str, ...] = ()
        if doc_id:
            sql, args = sql + " WHERE doc_id = ?", (doc_id,)
        with self.connect() as conn:
            rows = conn.execute(sql + " ORDER BY doc_id, idx", args).fetchall()
        return [
            Paragraph(
                doc_id=r["doc_id"],
                index=r["idx"],
                page=r["page"],
                number=r["number"],
                section=Section(r["section"]),
                output_label=r["output_label"],
                text=r["text"],
            )
            for r in rows
        ]

    # Hits and findings
    def replace_hits(
        self, doc_id: str, theme_ids: Iterable[str], hits: list[KeywordHit], codebook_version: str
    ) -> None:
        theme_ids = list(theme_ids)
        with self.connect() as conn:
            conn.executemany(
                "DELETE FROM keyword_hits WHERE doc_id=? AND theme_id=?",
                [(doc_id, t) for t in theme_ids],
            )
            conn.executemany(
                """INSERT INTO keyword_hits (doc_id, theme_id, outcome_id, terms, support_types, paragraph_idx,
                   page, paragraph_number, section, output_label, codebook_version)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        h.doc_id,
                        h.theme_id,
                        h.outcome_id,
                        json.dumps(list(h.terms)),
                        json.dumps(list(h.support_types)),
                        h.paragraph_index,
                        h.page,
                        h.paragraph_number,
                        h.section.value,
                        h.output_label,
                        codebook_version,
                    )
                    for h in hits
                ],
            )

    def replace_findings(
        self, doc_id: str, theme_ids: Iterable[str], source: FindingSource, findings: list[Finding]
    ) -> None:
        theme_ids = list(theme_ids)
        with self.connect() as conn:
            conn.executemany(
                "DELETE FROM findings WHERE doc_id=? AND theme_id=? AND source=?",
                [(doc_id, t, source.value) for t in theme_ids],
            )
            conn.executemany(
                """INSERT INTO findings (doc_id, theme_id, outcome_id, level, source, support_types, quote, page,
                   paragraph_idx, paragraph_number, section, output_label, rationale, confidence,
                   codebook_version, model) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        f.doc_id,
                        f.theme_id,
                        f.outcome_id,
                        int(f.level),
                        f.source.value,
                        json.dumps(list(f.support_types)),
                        f.quote,
                        f.page,
                        f.paragraph_index,
                        f.paragraph_number,
                        f.section.value,
                        f.output_label,
                        f.rationale,
                        f.confidence,
                        f.codebook_version,
                        f.model,
                    )
                    for f in findings
                ],
            )

    def record_runs(
        self, doc_id: str, theme_ids: Iterable[str], source: FindingSource, codebook_version: str
    ) -> None:
        with self.connect() as conn:
            conn.executemany(
                """INSERT INTO analysis_runs (doc_id, theme_id, source, codebook_version) VALUES (?, ?, ?, ?)
                   ON CONFLICT(doc_id, theme_id, source) DO UPDATE SET
                   codebook_version=excluded.codebook_version, run_at=datetime('now')""",
                [(doc_id, t, source.value, codebook_version) for t in theme_ids],
            )

    def runs_frame(self, theme_id: str) -> pd.DataFrame:
        return self.frame("SELECT * FROM analysis_runs WHERE theme_id = ?", (theme_id,))

    def mark_analysed(self, doc_id: str, codebook_version: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE documents SET analysed_at=datetime('now'), analysed_codebook=? WHERE doc_id=?",
                (codebook_version, doc_id),
            )

    def findings_frame(self, theme_id: str | None = None) -> pd.DataFrame:
        sql = """SELECT f.*, d.symbol, d.period, d.start_year, d.end_year, d.url, d.status AS doc_status
                 FROM findings f JOIN documents d USING (doc_id)"""
        args: tuple = ()
        if theme_id:
            sql, args = sql + " WHERE f.theme_id = ?", (theme_id,)
        with self.connect() as conn:
            df = pd.read_sql_query(sql, conn, params=args)
        df["support_types"] = df["support_types"].map(json.loads)
        df["level"] = df["level"].astype(int)
        return df

    def frame(self, sql: str, params: tuple = ()) -> pd.DataFrame:
        with self.connect() as conn:
            return pd.read_sql_query(sql, conn, params=params)

    # LLM cache
    def cache_get(self, key: str) -> dict | None:
        with self.connect() as conn:
            row = conn.execute("SELECT response FROM llm_cache WHERE key = ?", (key,)).fetchone()
        return json.loads(row["response"]) if row else None

    def cache_put(self, key: str, model: str, response: dict) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO llm_cache (key, model, response) VALUES (?, ?, ?)",
                (key, model, json.dumps(response)),
            )
