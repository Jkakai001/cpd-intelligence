from pathlib import Path

from cpd_intel.config import PROJECT_ROOT, Settings


def test_relative_paths_resolve_to_project_root():
    s = Settings(_env_file=None, db_path=Path("data/x.sqlite"))
    assert s.db_path == PROJECT_ROOT / "data" / "x.sqlite"
    assert s.codebook_path.exists() and s.countries_path.exists()


def test_llm_enabled_only_with_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert not Settings(_env_file=None).llm_enabled
    assert Settings(_env_file=None, anthropic_api_key="sk-test").llm_enabled
    assert not Settings(_env_file=None, anthropic_api_key="   ").llm_enabled


def test_unusable_database_path_gives_actionable_error(tmp_path):
    import pytest

    from cpd_intel.exceptions import ConfigError
    from cpd_intel.storage import Repository

    (tmp_path / "db_is_a_dir").mkdir()
    with pytest.raises(ConfigError, match="CPD_DB_PATH"):
        Repository(tmp_path / "db_is_a_dir")
