"""Command line interface: `cpd --help`."""

from __future__ import annotations

import logging
from pathlib import Path

import typer

from cpd_intel.config import get_settings
from cpd_intel.container import build_pipeline
from cpd_intel.domain import FindingSource
from cpd_intel.exceptions import CPDIntelError
from cpd_intel.logging_config import configure_logging
from cpd_intel.scoring import SOURCE_PRIORITY, country_scores

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Thematic intelligence over UNFPA Country Programme Documents.",
)
log = logging.getLogger("cpd_intel")

ThemeOpt = typer.Option("crvs", "--theme", "-t", help="Codebook theme id.")
SourceOpt = typer.Option(
    None,
    "--source",
    "-s",
    help="Evidence source to use: llm, rule or manual (default: best available).",
)


def _sources(source: str | None) -> tuple[FindingSource, ...]:
    return (FindingSource(source),) if source else SOURCE_PRIORITY


@app.callback()
def main(verbose: bool = typer.Option(False, "--verbose", "-v", help="Debug logging.")) -> None:
    configure_logging("DEBUG" if verbose else get_settings().log_level)


def _run(fn):
    try:
        return fn()
    except CPDIntelError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc


@app.command()
def registry() -> None:
    """Load countries and the CPD registry from the master sheet (+ config/registry_extra.csv)."""
    typer.echo(_run(lambda: build_pipeline().sync_registry()))


@app.command("import-manual")
def import_manual(theme: str = ThemeOpt) -> None:
    """Import the reviewed screening in the master sheet as MANUAL evidence."""
    typer.echo(_run(lambda: build_pipeline().import_manual(theme)))


@app.command()
def fetch(
    limit: int | None = typer.Option(None, help="Only the first N documents."),
    force: bool = typer.Option(False, help="Re-download even if present."),
) -> None:
    """Get CPD PDFs from CPD_SOURCE_DIR (central repository) or download them."""
    report = _run(lambda: build_pipeline().fetch(limit=limit, force=force))
    typer.echo(report)
    for err in report.errors[:20]:
        typer.secho(f"  {err}", fg=typer.colors.YELLOW)


@app.command()
def extract(force: bool = typer.Option(False, help="Re-extract already processed PDFs.")) -> None:
    """Extract and segment text from downloaded PDFs."""
    typer.echo(_run(lambda: build_pipeline().extract(force=force)))


@app.command()
def analyse(
    theme: list[str] = typer.Option(["crvs"], "--theme", "-t"),
    llm: bool | None = typer.Option(None, "--llm/--no-llm", help="Default: LLM if key is set."),
    force: bool = typer.Option(False, help="Re-analyse documents already analysed."),
    workers: int = typer.Option(4, min=1, max=16, help="Parallel LLM calls."),
) -> None:
    """Keyword search every paragraph, then classify each hit (rules or LLM)."""
    typer.echo(
        _run(lambda: build_pipeline().analyse(theme, use_llm=llm, force=force, workers=workers))
    )


@app.command()
def run(
    theme: list[str] = typer.Option(["crvs"], "--theme", "-t"),
    llm: bool | None = typer.Option(None, "--llm/--no-llm"),
) -> None:
    """Run the whole pipeline: registry, manual import, fetch, extract, analyse."""
    for report in _run(lambda: build_pipeline().run_all(theme, use_llm=llm)):
        typer.echo(report)


@app.command()
def scores(
    theme: str = ThemeOpt,
    source: str | None = SourceOpt,
    all_cycles: bool = typer.Option(False, "--all-cycles", help="One row per CPD cycle."),
    out: Path | None = typer.Option(None, help="CSV path (default outputs/exports/)."),
) -> None:
    """Export country commitment scores to CSV."""

    def go() -> Path:
        p = build_pipeline()
        df = country_scores(p.repo, theme, _sources(source), current_only=not all_cycles)
        path = (
            out
            or p.settings.outputs_dir
            / "exports"
            / f"{theme}_scores{'_cycles' if all_cycles else ''}.csv"
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(path, index=False)
        typer.echo(df["level_label"].value_counts().to_string())
        return path

    typer.echo(f"Wrote {_run(go)}")


@app.command()
def viz(
    theme: str = ThemeOpt,
    source: str | None = SourceOpt,
    out: Path | None = typer.Option(None, help="HTML path (default outputs/maps/)."),
) -> None:
    """Build the self contained HTML dashboard (map, charts, highlights, table)."""
    from cpd_intel.viz import build_dashboard

    def go() -> Path:
        p = build_pipeline()
        current = country_scores(p.repo, theme, _sources(source))
        cycles = country_scores(p.repo, theme, _sources(source), current_only=False)
        path = out or p.settings.outputs_dir / "maps" / f"{theme}_dashboard.html"
        return build_dashboard(current, p.codebook, theme, path, all_cycles=cycles)

    typer.echo(f"Wrote {_run(go)}")


@app.command()
def profiles(
    theme: str = ThemeOpt,
    source: str | None = SourceOpt,
    country: list[str] = typer.Option([], "--country", "-c", help="ISO3 codes; default all."),
) -> None:
    """Render one HTML profile per country."""
    from cpd_intel.reports import render_profiles

    def go() -> int:
        p = build_pipeline()
        out = p.settings.outputs_dir / "profiles"
        return len(
            render_profiles(p.repo, p.codebook, theme, out, _sources(source), country or None)
        )

    typer.echo(f"Wrote {_run(go)} profiles")


@app.command("export-excel")
def export_excel(
    theme: str = ThemeOpt,
    source: str | None = SourceOpt,
    out: Path | None = typer.Option(None),
) -> None:
    """Export scores and evidence to a new Excel workbook."""
    from cpd_intel.reports.excel_export import export_workbook

    def go() -> Path:
        p = build_pipeline()
        current = country_scores(p.repo, theme, _sources(source))
        path = out or p.settings.outputs_dir / "exports" / f"{theme}_mapping.xlsx"
        return export_workbook(current, p.repo.findings_frame(theme), p.codebook, theme, path)

    typer.echo(f"Wrote {_run(go)}")


@app.command()
def evaluate(
    theme: str = ThemeOpt, candidate: str = typer.Option("rule", help="rule or llm")
) -> None:
    """Compare automated findings with the manually reviewed sheet."""
    from cpd_intel.evaluation import evaluate_against_manual

    def go() -> None:
        p = build_pipeline()
        res = evaluate_against_manual(p.repo, theme, FindingSource(candidate))
        typer.echo(res.summary())
        typer.echo(res.confusion.to_string())
        path = p.settings.outputs_dir / "exports" / f"{theme}_{candidate}_disagreements.csv"
        res.disagreements.to_csv(path, index=False)
        typer.echo(f"Disagreements: {path}")

    try:
        _run(go)
    except ValueError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from exc


@app.command()
def ask(
    question: str,
    country: list[str] = typer.Option([], "--country", "-c"),
    k: int = typer.Option(25, min=1, max=60, help="Paragraphs to read."),
) -> None:
    """Ask a question across all extracted CPDs (answers cite document and paragraph)."""
    from cpd_intel.rag import BM25Retriever, answer_question, build_chunks

    def go() -> None:
        p = build_pipeline()
        meta = {}
        for d in p.repo.list_documents():
            names = ", ".join(c.name for c in p.countries.values() if c.iso3 in d.countries)
            meta[d.doc_id] = {
                "symbol": d.symbol,
                "period": d.period,
                "iso3": d.countries,
                "countries": names,
            }
        retriever = BM25Retriever(build_chunks(p.repo.get_paragraphs(), meta))
        ans = answer_question(question, retriever, p.llm_client, k=k, iso3=country or None)
        typer.echo(ans.text)

    try:
        _run(go)
    except ValueError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from exc


@app.command()
def status() -> None:
    """Show pipeline progress per stage."""

    def go() -> None:
        p = build_pipeline()
        row = p.repo.frame(
            """SELECT COUNT(*) AS documents, SUM(local_path IS NOT NULL) AS downloaded,
               SUM(extracted_at IS NOT NULL) AS extracted, SUM(error IS NOT NULL) AS errors
               FROM documents"""
        ).iloc[0]
        runs = p.repo.frame(
            "SELECT theme_id, source, COUNT(*) AS documents FROM analysis_runs GROUP BY 1, 2"
        )
        typer.echo(row.to_string())
        typer.echo(runs.to_string(index=False) if not runs.empty else "no analysis runs yet")
        typer.echo(f"LLM configured: {p.settings.llm_enabled} (model {p.settings.llm_model})")

    _run(go)


if __name__ == "__main__":  # pragma: no cover
    app()
