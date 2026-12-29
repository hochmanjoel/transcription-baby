"""Failures must reach the menu bar app: as events, and by clearing run status."""
import json

import pytest
from typer.testing import CliRunner

from brainstorm import cli, lock, paths, queue, unprocessed
from brainstorm import config as config_mod
from brainstorm.errors import LLMError
from brainstorm.progress import Mode, Progress


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """An isolated config and state dir, so tests never touch the real ones."""
    monkeypatch.setenv("BRAINSTORM_NO_NOTIFY", "1")
    monkeypatch.setattr(paths, "state_dir", lambda: tmp_path / "state")
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "[paths]\n"
        f'unprocessed = "{tmp_path}/unprocessed"\n'
        f'vault = "{tmp_path}/vault"\n'
        f'audio_archive = "{tmp_path}/archive"\n'
    )
    return tmp_path


def _fail_mid_run(error):
    def run_one(audio_path, config, progress):
        progress.file_start(audio_path.name)
        progress.stage("extract")
        raise error

    return run_one


def test_queue_emits_file_failed_when_pipeline_fails(workspace, monkeypatch, capsys):
    folder = workspace / "unprocessed"
    folder.mkdir()
    (folder / "memo.m4a").write_bytes(b"\x00" * 2048)
    monkeypatch.setattr(
        unprocessed, "validate", lambda *a, **k: unprocessed.ValidationResult(ok=True)
    )
    error = LLMError(code="extract_json_invalid", user_message="bad JSON", log_path="/dump.txt")
    monkeypatch.setattr(queue, "run_one", _fail_mid_run(error))

    result = queue.run(config_mod.load(workspace / "config.toml"), Progress(mode=Mode.JSON))

    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    failures = [e for e in events if e["type"] == "file_failed"]
    assert result.failed == 1
    assert len(failures) == 1
    assert failures[0]["file"] == "memo.m4a"
    assert failures[0]["error"] == "bad JSON"
    assert failures[0]["log_path"] == "/dump.txt"


@pytest.mark.parametrize(
    "error",
    [LLMError(code="x", user_message="failed"), RuntimeError("unexpected"), KeyboardInterrupt()],
    ids=["pipeline-error", "unexpected-error", "cancelled"],
)
def test_process_clears_status_however_the_run_ends(workspace, monkeypatch, error):
    audio = workspace / "memo.m4a"
    audio.write_bytes(b"\x00" * 2048)
    monkeypatch.setattr(cli, "run_one", _fail_mid_run(error))

    result = CliRunner().invoke(
        cli.app, ["--config", str(workspace / "config.toml"), "process", str(audio)]
    )

    assert result.exit_code != 0
    assert not (workspace / "state" / "current_run.json").exists()


def test_blocked_second_run_keeps_the_active_runs_status(workspace):
    audio = workspace / "memo.m4a"
    audio.write_bytes(b"\x00" * 2048)
    status = workspace / "state" / "current_run.json"
    status.parent.mkdir()
    status.write_text('{"pid": 1}')

    with lock.acquire(workspace / "state" / "run.lock"):
        result = CliRunner().invoke(
            cli.app, ["--config", str(workspace / "config.toml"), "process", str(audio)]
        )

    assert result.exit_code == 1
    assert status.read_text() == '{"pid": 1}'


def test_dry_run_keeps_the_active_runs_status(workspace):
    """Dry-run skips the lock, so it must not touch another run's status."""
    status = workspace / "state" / "current_run.json"
    status.parent.mkdir()
    status.write_text('{"pid": 1}')

    result = CliRunner().invoke(
        cli.app, ["--config", str(workspace / "config.toml"), "run", "--dry-run"]
    )

    assert result.exit_code == 0
    assert status.read_text() == '{"pid": 1}'


def test_transcribe_keeps_the_active_runs_status(workspace, monkeypatch):
    """`transcribe` also runs without the lock."""
    from brainstorm import transcribe as transcribe_mod

    audio = workspace / "memo.m4a"
    audio.write_bytes(b"\x00" * 2048)
    status = workspace / "state" / "current_run.json"
    status.parent.mkdir()
    status.write_text('{"pid": 1}')

    def fail(audio_path, config, progress):
        progress.stage("transcribe")
        raise LLMError(code="x", user_message="failed")

    monkeypatch.setattr(transcribe_mod, "transcribe", fail)
    result = CliRunner().invoke(
        cli.app, ["--config", str(workspace / "config.toml"), "transcribe", str(audio)]
    )

    assert result.exit_code == 1
    assert status.read_text() == '{"pid": 1}'
