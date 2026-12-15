"""Load and validate the thematic codebook (config/codebook.yaml)."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from cpd_intel.exceptions import ConfigError

LANGUAGES = ("en", "fr", "es", "pt")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TermSet(_Strict):
    en: tuple[str, ...] = ()
    fr: tuple[str, ...] = ()
    es: tuple[str, ...] = ()
    pt: tuple[str, ...] = ()

    def all_terms(self) -> tuple[str, ...]:
        seen: dict[str, None] = {}
        for lang in LANGUAGES:
            for term in getattr(self, lang):
                seen.setdefault(term, None)
        return tuple(seen)


class Outcome(_Strict):
    id: str
    label: str
    terms: TermSet


class SupportType(_Strict):
    id: str
    label: str
    terms: TermSet


class Theme(_Strict):
    id: str
    label: str
    description: str = ""
    outcomes: tuple[Outcome, ...]

    def outcome(self, outcome_id: str) -> Outcome:
        for outcome in self.outcomes:
            if outcome.id == outcome_id:
                return outcome
        raise KeyError(outcome_id)


class Codebook(_Strict):
    version: str
    support_types: tuple[SupportType, ...]
    exclusions: tuple[str, ...] = ()
    themes: tuple[Theme, ...]
    sections: dict[str, tuple[str, ...]] = Field(default_factory=dict)

    @field_validator("themes")
    @classmethod
    def _unique_themes(cls, themes: tuple[Theme, ...]) -> tuple[Theme, ...]:
        ids = [t.id for t in themes]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate theme ids in codebook")
        return themes

    def theme(self, theme_id: str) -> Theme:
        for theme in self.themes:
            if theme.id == theme_id:
                return theme
        raise ConfigError(f"Unknown theme {theme_id!r}. Known: {[t.id for t in self.themes]}")

    def support_label(self, support_id: str) -> str:
        return next((s.label for s in self.support_types if s.id == support_id), support_id)

    def outcome_label(self, theme_id: str, outcome_id: str) -> str:
        try:
            return self.theme(theme_id).outcome(outcome_id).label
        except (KeyError, ConfigError):
            return outcome_id


def _with_ids(mapping: dict | None) -> list[dict]:
    return [{"id": key, **value} for key, value in (mapping or {}).items()]


def parse_codebook(raw: dict) -> Codebook:
    try:
        themes = []
        for theme_id, theme in (raw.get("themes") or {}).items():
            themes.append(
                {
                    "id": theme_id,
                    "label": theme["label"],
                    "description": theme.get("description", "").strip(),
                    "outcomes": _with_ids(theme.get("outcomes")),
                }
            )
        return Codebook.model_validate(
            {
                "version": str(raw["version"]),
                "support_types": _with_ids(raw.get("support_types")),
                "exclusions": tuple(raw.get("exclusions") or ()),
                "themes": themes,
                "sections": {k: tuple(v) for k, v in (raw.get("sections") or {}).items()},
            }
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"Invalid codebook: {exc}") from exc


def load_codebook(path: Path) -> Codebook:
    if not path.exists():
        raise ConfigError(f"Codebook not found: {path}")
    with path.open(encoding="utf-8") as fh:
        return parse_codebook(yaml.safe_load(fh))
