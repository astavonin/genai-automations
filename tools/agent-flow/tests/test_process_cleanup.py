"""Real process-group descendant cleanup for Kimi and Claude."""

from __future__ import annotations

import io
import json
import os
import time
from pathlib import Path

import pytest

from agent_flow.backends.claude.runner import ClaudeBackend, run_review as run_claude_review
from agent_flow.backends.kimi.runner import KimiBackend, run_review as run_kimi_review
from agent_flow.exceptions import WorkflowViolationError
from agent_flow.invocation import PreparedInvocation
from agent_flow.markdown_parser import parse_review_request
from agent_flow.processes import group_exists
from agent_flow.progress import ProgressConfig, ProgressReporter
from test_claude_flow import _install_fake_claude, _review_request as claude_request
from test_kimi_flow import _install_fake_kimi, _review_request as kimi_request

pytestmark = pytest.mark.integration


def _assert_group_ends(process_group: int) -> None:
    deadline = time.monotonic() + 1
    while group_exists(process_group) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert not group_exists(process_group)


def _kimi_case(
    tmp_path: Path, outcome: str, monkeypatch: pytest.MonkeyPatch
) -> tuple[KimiBackend, PreparedInvocation, ProgressReporter, Path]:
    home = _install_fake_kimi(tmp_path, monkeypatch)
    request = kimi_request(
        tmp_path,
        requirement=f"descendant-test descendant-{outcome}",
    )
    backend = KimiBackend(shutdown_grace=0.05)
    prepared = backend.prepare_review(parse_review_request(request))
    reporter = ProgressReporter(
        "review", prepared.repository, ProgressConfig(namespace="kimi-flow")
    )
    return backend, prepared, reporter, home


def _claude_case(
    tmp_path: Path, outcome: str, monkeypatch: pytest.MonkeyPatch
) -> tuple[ClaudeBackend, PreparedInvocation, ProgressReporter, Path]:
    home = _install_fake_claude(tmp_path, monkeypatch)
    request = claude_request(tmp_path)
    request.write_text(
        request.read_text().replace("Review design", f"descendant-test descendant-{outcome}")
    )
    backend = ClaudeBackend(shutdown_grace=0.05)
    prepared = backend.prepare_review(parse_review_request(request))
    reporter = ProgressReporter(
        "review", prepared.repository, ProgressConfig(namespace="claude-flow")
    )
    return backend, prepared, reporter, home


@pytest.mark.parametrize("backend_name", ["kimi", "claude"])
def test_timeout_kills_sigterm_resistant_descendant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend_name: str
) -> None:
    monkeypatch.setenv("PATH", os.environ["PATH"])
    if backend_name == "kimi":
        home = _install_fake_kimi(tmp_path, monkeypatch)
        backend = KimiBackend(total_timeout=5, idle_timeout=0.1, shutdown_grace=0.05)
        request = kimi_request(tmp_path, requirement="descendant-test")
    else:
        home = _install_fake_claude(tmp_path, monkeypatch)
        backend = ClaudeBackend(total_timeout=5, idle_timeout=0.1, shutdown_grace=0.05)
        request = claude_request(tmp_path)
        request.write_text(request.read_text().replace("Review design", "descendant-test"))
    prepared = backend.prepare_review(parse_review_request(request))
    reporter = ProgressReporter(
        "review", prepared.repository, ProgressConfig(namespace=f"{backend_name}-flow")
    )
    with prepared:
        with pytest.raises(WorkflowViolationError, match="idle timeout"):
            backend.invoke(prepared, reporter)
    record = json.loads((home / "descendant.json").read_text(encoding="utf-8"))
    _assert_group_ends(record["pgid"])


@pytest.mark.parametrize("backend_name", ["kimi", "claude"])
@pytest.mark.parametrize("outcome", ["success", "nonzero", "malformed"])
def test_group_cleanup_covers_every_response_outcome(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend_name: str, outcome: str
) -> None:
    if backend_name == "kimi":
        backend, prepared, reporter, home = _kimi_case(tmp_path, outcome, monkeypatch)
    else:
        backend, prepared, reporter, home = _claude_case(tmp_path, outcome, monkeypatch)
    with prepared:
        if outcome == "success":
            assert backend.invoke(prepared, reporter)["final_status"] == "APPROVE"
        else:
            with pytest.raises(WorkflowViolationError):
                backend.invoke(prepared, reporter)
    record = json.loads((home / "descendant.json").read_text(encoding="utf-8"))
    _assert_group_ends(record["pgid"])


def _review_case(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    backend_name: str,
    failure: bool,
):
    stream = io.StringIO()
    config = ProgressConfig(mode="json", stream=stream, namespace=f"{backend_name}-flow")
    if backend_name == "kimi":
        _install_fake_kimi(tmp_path, monkeypatch)
        request = kimi_request(
            tmp_path,
            requirement="invalid-json-test" if failure else "Review code",
        )
        monkeypatch.setattr(
            "agent_flow.backends.kimi.runner.terminate_process_group",
            lambda *_args: (_ for _ in ()).throw(OSError("reap failed")),
        )
        return request, config, stream, run_kimi_review
    _install_fake_claude(tmp_path, monkeypatch)
    request = claude_request(tmp_path)
    if failure:
        request.write_text(
            request.read_text(encoding="utf-8").replace("Review design", "failure-nonzero"),
            encoding="utf-8",
        )
    monkeypatch.setattr(
        "agent_flow.backends.claude.runner.terminate_process_group",
        lambda *_args: (_ for _ in ()).throw(OSError("reap failed")),
    )
    return request, config, stream, run_claude_review


@pytest.mark.parametrize("backend_name", ["kimi", "claude"])
def test_cleanup_failure_fails_otherwise_successful_workflow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend_name: str
) -> None:
    request, config, stream, run = _review_case(tmp_path, monkeypatch, backend_name, False)

    with pytest.raises(WorkflowViolationError, match="process cleanup failed: reap failed"):
        run(request, config)

    assert not (tmp_path / "repo" / "planning" / f"{backend_name}-review.md").exists()
    events = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert events[-1]["phase"] == "workflow_failed"
    assert all(event["phase"] != "workflow_complete" for event in events)


@pytest.mark.parametrize("backend_name", ["kimi", "claude"])
def test_cleanup_failure_does_not_mask_primary_workflow_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    backend_name: str,
) -> None:
    request, config, stream, run = _review_case(tmp_path, monkeypatch, backend_name, True)
    primary = "invalid JSON output" if backend_name == "kimi" else "exit code 2"

    with pytest.raises(WorkflowViolationError, match=primary):
        run(request, config)

    assert "process cleanup also failed: reap failed" in capsys.readouterr().err
    events = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert events[-1]["phase"] == "workflow_failed"
    assert all(event["phase"] != "workflow_complete" for event in events)


def test_final_process_reap_wait_has_a_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    from agent_flow.processes import terminate_process_group

    class Process:
        pid = 12345
        timeouts: list[float] = []

        def poll(self) -> int:
            return 0

        def wait(self, timeout: float) -> int:
            self.timeouts.append(timeout)
            return 0

    process = Process()
    monkeypatch.setattr("agent_flow.processes.os.killpg", lambda *_args: None)
    monkeypatch.setattr("agent_flow.processes.group_exists", lambda _group: False)

    terminate_process_group(process, 0.25)

    assert process.timeouts == [0.25]
