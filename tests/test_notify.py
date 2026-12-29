"""Unit tests for the notify module.

Most test runs should have BRAINSTORM_NO_NOTIFY=1 set so no real notifications
are fired during the suite. These tests exercise both modes:
- Disabled path: functions return silently, no subprocess spawned
- Enabled path: the right osascript command is built (we mock subprocess.run)
"""
import os
from pathlib import Path
from unittest.mock import patch

from brainstorm import notify


def test_disabled_by_env_returns_silently(monkeypatch):
    monkeypatch.setenv(notify.ENV_DISABLE, "1")
    # Should not crash, should not spawn anything
    with patch("brainstorm.notify.subprocess.run") as mock_run:
        notify.notify_start("test.m4a")
        notify.notify_done("slug", Path("/tmp/x.md"))
        notify.notify_fail("test.m4a", "something broke")
        notify.notify_queue_done(succeeded=2, failed=1)
    mock_run.assert_not_called()


def test_handled_by_app_env_suppresses_osascript(monkeypatch):
    """When the Swift menu bar app is firing UNUserNotifications itself, the
    Python CLI must not also fire osascript notifications — otherwise the user
    gets duplicates (or the osascript one fires from Script Editor with broken
    permissions, masking the real one from Transcription Baby)."""
    monkeypatch.delenv(notify.ENV_DISABLE, raising=False)
    monkeypatch.setenv(notify.ENV_HANDLED_BY_APP, "1")
    with patch("brainstorm.notify.shutil.which", return_value="/usr/bin/osascript"):
        with patch("brainstorm.notify.subprocess.run") as mock_run:
            notify.notify_start("test.m4a")
            notify.notify_done("slug", Path("/tmp/x.md"))
            notify.notify_fail("test.m4a", "broke")
            notify.notify_queue_done(succeeded=3, failed=0)
    mock_run.assert_not_called()


def test_enabled_fires_osascript(monkeypatch):
    monkeypatch.delenv(notify.ENV_DISABLE, raising=False)
    with patch("brainstorm.notify.shutil.which", return_value="/usr/bin/osascript"):
        with patch("brainstorm.notify.subprocess.run") as mock_run:
            notify.notify_start("test.m4a")
            assert mock_run.called
            args, _ = mock_run.call_args
            cmd = args[0]
            assert cmd[0] == "/usr/bin/osascript"
            assert cmd[1] == "-e"
            script = cmd[2]
            assert "display notification" in script
            assert "Transcription Baby" in script
            assert "test.m4a" in script


def test_no_osascript_returns_silently(monkeypatch):
    monkeypatch.delenv(notify.ENV_DISABLE, raising=False)
    with patch("brainstorm.notify.shutil.which", return_value=None):
        with patch("brainstorm.notify.subprocess.run") as mock_run:
            notify.notify_done("slug", "/tmp/summary.md")
    mock_run.assert_not_called()


def test_queue_done_suppresses_single_file(monkeypatch):
    """Single-file runs already notified via notify_done; queue-level suppress."""
    monkeypatch.delenv(notify.ENV_DISABLE, raising=False)
    with patch("brainstorm.notify.shutil.which", return_value="/usr/bin/osascript"):
        with patch("brainstorm.notify.subprocess.run") as mock_run:
            notify.notify_queue_done(succeeded=1, failed=0)
            notify.notify_queue_done(succeeded=0, failed=1)
            notify.notify_queue_done(succeeded=0, failed=0)
    mock_run.assert_not_called()


def test_queue_done_fires_for_multi_file(monkeypatch):
    monkeypatch.delenv(notify.ENV_DISABLE, raising=False)
    with patch("brainstorm.notify.shutil.which", return_value="/usr/bin/osascript"):
        with patch("brainstorm.notify.subprocess.run") as mock_run:
            notify.notify_queue_done(succeeded=3, failed=1)
            assert mock_run.called
            script = mock_run.call_args[0][0][2]
            assert "3 succeeded, 1 failed" in script


def test_escapes_quotes_in_message(monkeypatch):
    """An error message with quotes mustn't break the AppleScript."""
    monkeypatch.delenv(notify.ENV_DISABLE, raising=False)
    with patch("brainstorm.notify.shutil.which", return_value="/usr/bin/osascript"):
        with patch("brainstorm.notify.subprocess.run") as mock_run:
            notify.notify_fail("file.m4a", 'I could not parse "foo" as JSON')
            assert mock_run.called
            script = mock_run.call_args[0][0][2]
            # The double-quotes in the reason should be escaped
            assert '\\"foo\\"' in script


def test_fail_truncates_long_messages(monkeypatch):
    monkeypatch.delenv(notify.ENV_DISABLE, raising=False)
    with patch("brainstorm.notify.shutil.which", return_value="/usr/bin/osascript"):
        with patch("brainstorm.notify.subprocess.run") as mock_run:
            long_reason = "x" * 500
            notify.notify_fail("file.m4a", long_reason)
            script = mock_run.call_args[0][0][2]
            # Truncated with an ellipsis
            assert "…" in script
