"""Composition root: the one place that wires concrete implementations together."""

from __future__ import annotations

from cpd_intel.codebook import load_codebook
from cpd_intel.config import Settings, get_settings
from cpd_intel.ingestion import DocumentFetcher
from cpd_intel.llm.base import LLMClient
from cpd_intel.pipeline import Pipeline
from cpd_intel.registry import load_countries
from cpd_intel.storage import Repository


def build_llm_client(settings: Settings) -> LLMClient | None:
    if not settings.llm_enabled:
        return None
    from cpd_intel.llm.anthropic_client import AnthropicClient

    assert settings.anthropic_api_key is not None
    return AnthropicClient(
        api_key=settings.anthropic_api_key.get_secret_value(),
        model=settings.llm_model,
        max_tokens=settings.llm_max_tokens,
        max_retries=settings.llm_max_retries,
    )


def build_pipeline(settings: Settings | None = None) -> Pipeline:
    settings = settings or get_settings()
    settings.ensure_dirs()
    return Pipeline(
        settings=settings,
        repo=Repository(settings.db_path, settings.sqlite_journal_mode),
        codebook=load_codebook(settings.codebook_path),
        countries=load_countries(settings.countries_path),
        fetcher=DocumentFetcher(
            settings.pdf_dir, settings.source_dir, settings.http_timeout, settings.user_agent
        ),
        llm_client=build_llm_client(settings),
    )
