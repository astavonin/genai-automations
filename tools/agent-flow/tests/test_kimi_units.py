"""Kimi wire decoding, output naming, and CLI tests."""

from __future__ import annotations

from collections import deque
from pathlib import Path

import argparse
import subprocess

import pytest

from agent_flow import cli as generic_cli
from agent_flow import evidence as shared_evidence
from agent_flow.backends.claude import cli as claude_cli
from agent_flow.backends.kimi import cli, environment, runner
from agent_flow.contracts import ReviewRequest
from agent_flow.exceptions import WorkflowViolationError
from agent_flow.progress import ProgressConfig


class _Reporter:
    def emit(self, *args, **kwargs):
        return {}


@pytest.mark.parametrize("calls", [None, False, pytest.param("absent", id="absent")])
def test_decoder_accepts_documented_no_tool_call_values(calls) -> None:
    event = {"role": "assistant", "content": "{}"}
    if calls != "absent":
        event["tool_calls"] = calls
    encoded = __import__("json").dumps(event).encode()
    assert runner._process_line(encoded, _Reporter(), deque(), None) == "{}"


@pytest.mark.parametrize("calls", [[], {}, 0, 0.0, "", "false", True, [1], {"id": 1}])
def test_decoder_rejects_every_other_tool_call_value(calls) -> None:
    event = {"role": "assistant", "content": "{}", "tool_calls": calls}
    encoded = __import__("json").dumps(event).encode()
    assert runner._process_line(encoded, _Reporter(), deque(), "previous") == "previous"


def test_decoder_uses_last_eligible_response_and_ignores_session_hint() -> None:
    diagnostics = deque()
    candidate = None
    for event in (
        {"role": "assistant", "content": "first"},
        {"role": "assistant", "content": "tool", "tool_calls": []},
        {"role": "assistant", "content": "second", "tool_calls": None},
        {"type": "session.resume_hint", "session_id": "id"},
    ):
        candidate = runner._process_line(
            __import__("json").dumps(event).encode(),
            _Reporter(),
            diagnostics,
            candidate,
        )
    assert candidate == "second"


def test_decoder_records_plain_diagnostics_and_tool_progress() -> None:
    diagnostics = deque()
    runner._process_line(b"plain failure", _Reporter(), diagnostics, None)
    runner._process_line(b'{"tool_name":"Read"}', _Reporter(), diagnostics, None)
    runner._process_line(b'{"error":{"message":"capacity"}}', _Reporter(), diagnostics, None)
    assert list(diagnostics) == ["plain failure", "capacity"]


def _request(path: Path) -> ReviewRequest:
    return ReviewRequest(
        request_path=path,
        repository=path.parent,
        branch=None,
        review_scope="working-tree",
        output_file="planning/codex-review.md",
        date=None,
        requirements=[],
        constraints=[],
        evidence="",
        review_focus=[],
        raw_markdown="",
    )


def test_kimi_review_output_names_never_share_codex_default(tmp_path: Path) -> None:
    request = _request(tmp_path / "request.md")
    assert runner.default_review_output(request).name == "kimi-review.md"
    request = ReviewRequest(**{**request.__dict__, "output_file": "planning/review.md"})
    assert runner.default_review_output(request).name == "review.kimi.md"


def test_output_override_enforces_repository_containment(tmp_path: Path) -> None:
    assert (
        runner.resolve_output_override(tmp_path, "planning/out.md")
        == (tmp_path / "planning" / "out.md").resolve()
    )
    with pytest.raises(Exception, match="under repository"):
        runner.resolve_output_override(tmp_path, "../outside.md")


def test_kimi_cli_passes_runtime_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    request = tmp_path / "request.md"
    output = tmp_path / "output.md"
    seen = {}

    def fake_run(path, config, output_path, model, total, idle):
        seen.update(
            path=path,
            config=config,
            output=output_path,
            model=model,
            total=total,
            idle=idle,
        )
        return output

    monkeypatch.setattr(cli, "run_review", fake_run)
    monkeypatch.setattr(
        cli,
        "parse_review_request",
        lambda path: type("Request", (), {"repository": tmp_path})(),
    )
    result = cli.main(
        [
            "review",
            "--progress",
            "json",
            "--no-progress-log",
            "--output",
            "review.md",
            "--model",
            "alias",
            "--total-timeout",
            "10",
            "--idle-timeout",
            "2",
            str(request),
        ]
    )
    assert result == 0
    assert seen["output"] == (tmp_path / "review.md").resolve()
    assert seen["model"] == "alias"
    assert seen["total"] == 10
    assert seen["idle"] == 2
    assert isinstance(seen["config"], ProgressConfig)
    assert capsys.readouterr().out == f"{output}\n"


def test_kimi_cli_login_and_progress_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "login", lambda: 0)
    assert cli.main(["login"]) == 0
    monkeypatch.setattr(cli, "resolve_progress_dir", lambda path: tmp_path)
    assert cli.main(["progress-dir", "request.md"]) == 0
    assert capsys.readouterr().out == f"{tmp_path}\n"


def test_generic_cli_forwards_backend_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        generic_cli.main(["kimi", "--help"])
    assert exit_info.value.code == 0
    assert "kimi-flow" in capsys.readouterr().out


@pytest.mark.parametrize("parser", [cli._positive, claude_cli._positive])
@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
def test_timeout_parsers_reject_non_finite_values(parser, value: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        parser(value)


def test_missing_git_has_controlled_evidence_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "missing"))
    with pytest.raises(Exception, match="git evidence command failed to start"):
        shared_evidence._run_git(tmp_path, ["status"])


def test_login_dependency_failure_uses_cli_error_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("AGENT_FLOW_KIMI_HOME", str(home))
    monkeypatch.setenv("PATH", str(tmp_path / "missing"))
    # Emptying PATH alone no longer hides the binary: resolve_kimi_binary falls
    # back to ~/.kimi-code/bin/kimi, which exists on a machine with Kimi
    # installed, so this test spawned the real CLI and hung on interactive auth.
    # Point the explicit override at a path that cannot exist instead.
    monkeypatch.setenv("AGENT_FLOW_KIMI_BIN", str(tmp_path / "missing" / "kimi"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(runner.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(runner.sys.stderr, "isatty", lambda: True)
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["login"])
    assert exit_info.value.code == 1
    error = capsys.readouterr().err
    assert "kimi-flow: kimi login failed to start" in error
    assert "Traceback" not in error


def test_resolve_kimi_binary_prefers_explicit_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    override = tmp_path / "custom" / "kimi"
    override.parent.mkdir()
    override.touch()
    monkeypatch.setenv("AGENT_FLOW_KIMI_BIN", str(override))
    monkeypatch.setenv("PATH", str(tmp_path / "missing"))

    assert environment.resolve_kimi_binary() == str(override.resolve())


def test_resolve_kimi_binary_falls_back_to_installer_location(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The installer writes ~/.kimi-code/bin/kimi without extending PATH."""
    fake_home = tmp_path / "fake-home"
    installed = fake_home / ".kimi-code" / "bin" / "kimi"
    installed.parent.mkdir(parents=True)
    installed.touch()
    installed.chmod(0o755)
    monkeypatch.delenv("AGENT_FLOW_KIMI_BIN", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / "missing"))
    monkeypatch.setattr(Path, "home", staticmethod(lambda: fake_home))

    assert environment.resolve_kimi_binary() == str(installed)


def test_resolve_kimi_binary_prefers_path_over_installer_location(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_home = tmp_path / "fake-home"
    installed = fake_home / ".kimi-code" / "bin" / "kimi"
    installed.parent.mkdir(parents=True)
    installed.touch()
    installed.chmod(0o755)
    on_path = tmp_path / "bin" / "kimi"
    on_path.parent.mkdir()
    on_path.touch()
    on_path.chmod(0o755)
    monkeypatch.delenv("AGENT_FLOW_KIMI_BIN", raising=False)
    monkeypatch.setenv("PATH", str(on_path.parent))
    monkeypatch.setattr(Path, "home", staticmethod(lambda: fake_home))

    assert environment.resolve_kimi_binary() == str(on_path)


def test_resolve_kimi_binary_reports_every_location_it_tried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_home = tmp_path / "fake-home"
    fake_home.mkdir()
    monkeypatch.delenv("AGENT_FLOW_KIMI_BIN", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / "missing"))
    monkeypatch.setattr(Path, "home", staticmethod(lambda: fake_home))

    with pytest.raises(WorkflowViolationError) as error:
        environment.resolve_kimi_binary()
    message = str(error.value)
    assert "not on PATH" in message
    assert "AGENT_FLOW_KIMI_BIN" in message
    assert str(fake_home / ".kimi-code" / "bin" / "kimi") in message


def test_resolve_kimi_binary_rejects_non_executable_installer_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_home = tmp_path / "fake-home"
    installed = fake_home / ".kimi-code" / "bin" / "kimi"
    installed.parent.mkdir(parents=True)
    installed.touch()
    installed.chmod(0o644)
    monkeypatch.delenv("AGENT_FLOW_KIMI_BIN", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / "missing"))
    monkeypatch.setattr(Path, "home", staticmethod(lambda: fake_home))

    with pytest.raises(WorkflowViolationError):
        environment.resolve_kimi_binary()


class _Terminal:
    def __init__(self, interactive: bool) -> None:
        self.interactive = interactive

    def isatty(self) -> bool:
        return self.interactive


def _stub_login_launch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("AGENT_FLOW_KIMI_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(runner, "resolve_kimi_binary", lambda: "/fake/kimi")
    monkeypatch.setattr(runner, "prepare_environment", lambda *args: {})
    monkeypatch.setattr(runner.sys, "stdin", _Terminal(True))
    monkeypatch.setattr(runner.sys, "stderr", _Terminal(True))
    monkeypatch.setattr(runner, "validate_kimi_setup", lambda *args: None, raising=False)


def test_login_requires_an_interactive_terminal_before_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_login_launch(monkeypatch, tmp_path)
    monkeypatch.setattr(runner.sys, "stdin", _Terminal(False))

    def fail_if_launched(*args, **kwargs):
        raise AssertionError("login must not launch without an interactive terminal")

    monkeypatch.setattr(runner.subprocess, "Popen", fail_if_launched)

    with pytest.raises(WorkflowViolationError, match="interactive terminal"):
        runner.login()


class _LoginProcess:
    def __init__(self, returncode: int = 0, timeout: bool = False) -> None:
        self.returncode = returncode
        self.timeout = timeout
        self.waits = []

    def wait(self, timeout: float) -> int:
        self.waits.append(timeout)
        if self.timeout:
            raise subprocess.TimeoutExpired("kimi login", timeout)
        return self.returncode


def test_login_has_a_bounded_device_authorization_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_login_launch(monkeypatch, tmp_path)
    seen = {}

    def complete_login(argv, **kwargs):
        seen.update(kwargs)
        seen["process"] = _LoginProcess()
        return seen["process"]

    monkeypatch.setattr(runner.subprocess, "Popen", complete_login)
    monkeypatch.setattr(runner, "_terminate", lambda *args, **kwargs: "cleaned")
    validated = []
    monkeypatch.setattr(runner, "validate_kimi_setup", validated.append)

    assert runner.login() == 0
    assert seen["start_new_session"] is True
    assert seen["process"].waits == [600]
    assert validated == [tmp_path / "home"]


def test_login_timeout_is_an_actionable_controlled_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_login_launch(monkeypatch, tmp_path)
    monkeypatch.setattr(
        runner.subprocess, "Popen", lambda *args, **kwargs: _LoginProcess(timeout=True)
    )
    cleaned = []
    monkeypatch.setattr(runner, "_terminate", lambda *args, **kwargs: cleaned.append(args))

    with pytest.raises(WorkflowViolationError, match="600 seconds"):
        runner.login()

    assert len(cleaned) == 1
