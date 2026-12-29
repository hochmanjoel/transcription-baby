"""Unit tests for config loading and the --config explicit-path safety check."""
import pytest

from brainstorm import config
from brainstorm.errors import ConfigError


def test_load_explicit_missing_path_raises(tmp_path):
    """Review #5: --config <typo> must NOT silently create a default file."""
    bogus = tmp_path / "no-such.toml"
    with pytest.raises(ConfigError) as exc:
        config.load(bogus)
    assert exc.value.code == "config_not_found"
    # Must not have been created
    assert not bogus.exists()


def test_load_explicit_existing_path_works(tmp_path):
    real = tmp_path / "config.toml"
    config.write_default(real)
    cfg = config.load(real)
    assert cfg.config_file == real
    assert str(cfg.paths.vault).endswith("Transcription Baby")


def test_explicit_path_with_overrides(tmp_path):
    """Loading an explicit config file uses its values, not defaults."""
    custom = tmp_path / "config.toml"
    custom.write_text(
        '[paths]\n'
        f'unprocessed = "{tmp_path}/unprocessed"\n'
        f'vault = "{tmp_path}/vault"\n'
        f'audio_archive = "{tmp_path}/archive"\n'
        '\n[transcription]\nmodel = "tiny.en"\n'
        '[summarization]\nseed = 99\n'
    )
    cfg = config.load(custom)
    assert str(cfg.paths.unprocessed) == f"{tmp_path}/unprocessed"
    # Backward-compat alias property still works
    assert str(cfg.paths.drop_folder) == f"{tmp_path}/unprocessed"
    assert cfg.transcription.model == "tiny.en"
    assert cfg.summarization.seed == 99


def test_legacy_drop_folder_field_still_loads(tmp_path):
    """Old configs with `drop_folder = ...` should still work."""
    legacy = tmp_path / "config.toml"
    legacy.write_text(
        '[paths]\n'
        f'drop_folder = "{tmp_path}/legacy-drop"\n'
        f'vault = "{tmp_path}/vault"\n'
        f'audio_archive = "{tmp_path}/archive"\n'
    )
    cfg = config.load(legacy)
    assert str(cfg.paths.unprocessed) == f"{tmp_path}/legacy-drop"


def test_bad_toml_raises_config_error(tmp_path):
    bad = tmp_path / "bad.toml"
    bad.write_text("[paths\nbroken")
    with pytest.raises(ConfigError) as exc:
        config.load(bad)
    assert exc.value.code == "bad_config_toml"
