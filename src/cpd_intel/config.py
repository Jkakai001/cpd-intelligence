"""Runtime settings, loaded from environment variables and the project ``.env`` file.

All paths are resolved relative to the project root so the CLI works from any cwd.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        env_prefix="CPD_",
        extra="ignore",
    )

    # Secrets
    anthropic_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("ANTHROPIC_API_KEY", "CPD_ANTHROPIC_API_KEY")
    )

    # LLM
    llm_model: str = "claude-sonnet-5-5"
    llm_max_tokens: int = Field(default=1024, ge=128, le=8192)
    llm_max_retries: int = Field(default=4, ge=0, le=10)

    # Paths
    data_dir: Path = Path("data")
    outputs_dir: Path = Path("outputs")
    db_path: Path = Path("data/processed/cpd_intel.sqlite")
    codebook_path: Path = Path("config/codebook.yaml")
    countries_path: Path = Path("config/countries.csv")
    registry_extra_path: Path = Path("config/registry_extra.csv")
    master_sheet: Path = Path("data/input/CPD_CRVS_Master_Mapping.xlsx")
    pdf_dir: Path = Path("data/raw/pdfs")
    source_dir: Path | None = None  # optional local repository of CPD PDFs

    # Networking / misc
    http_timeout: int = Field(default=60, ge=5, le=600)
    user_agent: str = "cpd-intel/0.1 (UNFPA DAB thematic mapping)"
    log_level: str = "INFO"
    # DELETE is the most portable journal mode (synced folders, network drives); WAL is
    # faster for concurrent readers on a local disk.
    sqlite_journal_mode: Literal["DELETE", "TRUNCATE", "WAL"] = "DELETE"

    @field_validator(
        "data_dir",
        "outputs_dir",
        "db_path",
        "codebook_path",
        "countries_path",
        "registry_extra_path",
        "master_sheet",
        "pdf_dir",
        "source_dir",
    )
    @classmethod
    def _resolve(cls, value: Path | None) -> Path | None:
        if value is None or str(value) == "":
            return None
        value = Path(value).expanduser()
        return value if value.is_absolute() else (PROJECT_ROOT / value).resolve()

    @property
    def llm_enabled(self) -> bool:
        return bool(self.anthropic_api_key and self.anthropic_api_key.get_secret_value().strip())

    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.outputs_dir, self.pdf_dir, self.db_path.parent):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
