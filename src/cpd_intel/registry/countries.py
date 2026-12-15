"""Country reference data (name, ISO3, UNFPA region, small state flag)."""

from __future__ import annotations

import csv
from pathlib import Path

from cpd_intel.domain import Country
from cpd_intel.exceptions import ConfigError


def load_countries(path: Path) -> dict[str, Country]:
    """Return countries keyed by the exact name used in the master sheet."""
    if not path.exists():
        raise ConfigError(f"Country reference file not found: {path}")
    with path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    countries = {
        r["country"].strip(): Country(
            name=r["country"].strip(),
            iso3=r["iso3"].strip().upper(),
            region=r["region"].strip(),
            small_state=r.get("small_state", "0").strip() == "1",
        )
        for r in rows
    }
    if len({c.iso3 for c in countries.values()}) != len(countries):
        raise ConfigError(f"Duplicate ISO3 codes in {path}")
    return countries
