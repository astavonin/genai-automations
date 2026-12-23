"""Real process-group descendant cleanup across the provider backends."""

from __future__ import annotations

import io
import json
import os
import subprocess
import signal
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from agent_flow.backends.claude.runner import ClaudeBackend, run_review as run_claude_review
from agent_flow.backends.codex.runner import CodexBackend, run_review as run_codex_review
from agent_flow.backends.kimi.runner import KimiBackend, run_review as run_kimi_review
from agent_flow.exceptions import WorkflowViolationError
from agent_flow.invocation import PreparedInvocation
from agent_flow.markdown_parser import parse_review_request
from agent_flow.processes import group_exists
from agent_flow.progress import ProgressConfig, ProgressReporter
from test_claude_flow import _install_fake_claude, _review_request as claude_request
from test_codex_process_cleanup import _install_fake_codex, _write_request as codex_request
from test_kimi_flow import _install_fake_kimi, _review_request as kimi_request

pytestmark = pytest.mark.integration


def _assert_group_ends(process_group: int) -> None:
    deadline = time.monotonic() + 1
    while group_exists(process_group) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert not group_exists(process_group)


@pytest.fixture
def stubbed_reap_groups() -> Iterator[Callable[[Path], None]]:
    """SIGKILL the fake Codex group a stubbed reap left behind, so it does not outlive the test."""
    records: list[Path] = []
    yield records.append
    for record in records:
        pgid = json.loads(record.read_text(encoding="utf-8"))["pgid"]
        try:
            os.killpg(pgid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        _assert_group_ends(pgid)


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
    return backend, prepared, reporter, home / "descendant.json"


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
    return backend, prepared, reporter, home / "descendant.json"


def _codex_case(
    tmp_path: Path, outcome: str, monkeypatch: pytest.MonkeyPatch
) -> tuple[CodexBackend, PreparedInvocation, ProgressReporter, Path]:
    record = _install_fake_codex(tmp_path, monkeypatch)
    request = codex_request(tmp_path, f"descendant-{outcome}")
    backend = CodexBackend(shutdown_grace=0.05)
    prepared = backend.prepare_review(parse_review_request(request))
    reporter = ProgressReporter(
        "review", prepared.repository, ProgressConfig(namespace="codex-flow")
    )
    return backend, prepared, reporter, record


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


_RESPONSE_OUTCOME_CASES = {"kimi": _kimi_case, "claude": _claude_case, "codex": _codex_case}


@pytest.mark.parametrize("backend_name", ["kimi", "claude", "codex"])
@pytest.mark.parametrize("outcome", ["success", "nonzero", "malformed"])
def test_group_cleanup_covers_every_response_outcome(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend_name: str, outcome: str
) -> None:
    """The provider exits on its own and leaves a SIGTERM-ignoring child in its group."""
    case = _RESPONSE_OUTCOME_CASES[backend_name]
    backend, prepared, reporter, descendant = case(tmp_path, outcome, monkeypatch)
    with prepared:
        if outcome == "success":
            assert backend.invoke(prepared, reporter)["final_status"] == "APPROVE"
        else:
            with pytest.raises(WorkflowViolationError):
                backend.invoke(prepared, reporter)
    record = json.loads(descendant.read_text(encoding="utf-8"))
    _assert_group_ends(record["pgid"])


def _review_case(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    backend_name: str,
    failure: bool,
    track_codex_group: Callable[[Path], None],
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
    if backend_name == "codex":
        track_codex_group(_install_fake_codex(tmp_path, monkeypatch))
        request = codex_request(tmp_path, "descendant-nonzero" if failure else "descendant-success")
        monkeypatch.setattr(
            "agent_flow.backends.codex.runner.terminate_process_group",
            lambda *_args: (_ for _ in ()).throw(OSError("reap failed")),
        )
        return request, config, stream, run_codex_review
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


@pytest.mark.parametrize("backend_name", ["kimi", "claude", "codex"])
def test_cleanup_failure_fails_otherwise_successful_workflow(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stubbed_reap_groups: Callable[[Path], None],
    backend_name: str,
) -> None:
    request, config, stream, run = _review_case(
        tmp_path, monkeypatch, backend_name, False, stubbed_reap_groups
    )

    with pytest.raises(WorkflowViolationError, match="process cleanup failed: reap failed"):
        run(request, config)

    assert not (tmp_path / "repo" / "planning" / f"{backend_name}-review.md").exists()
    events = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert events[-1]["phase"] == "workflow_failed"
    assert all(event["phase"] != "workflow_complete" for event in events)


@pytest.mark.parametrize("backend_name", ["kimi", "claude", "codex"])
def test_cleanup_failure_does_not_mask_primary_workflow_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    stubbed_reap_groups: Callable[[Path], None],
    backend_name: str,
) -> None:
    request, config, stream, run = _review_case(
        tmp_path, monkeypatch, backend_name, True, stubbed_reap_groups
    )
    primary = "invalid JSON output" if backend_name == "kimi" else "exit code 2"

    with pytest.raises(WorkflowViolationError, match=primary):
        run(request, config)

    assert "process cleanup also failed: reap failed" in capsys.readouterr().err
    events = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert events[-1]["phase"] == "workflow_failed"
    assert all(event["phase"] != "workflow_complete" for event in events)


def test_codex_group_still_present_record_publishes_review_and_reports_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stubbed_reap_groups: Callable[[Path], None]
) -> None:
    """An incomplete reap is reported, not fatal: the review the run produced still stands."""
    stubbed_reap_groups(_install_fake_codex(tmp_path, monkeypatch))
    request = codex_request(tmp_path, "descendant-success")
    still_present = "cleanup sent SIGTERM+SIGKILL to group 4242; group still present"
    monkeypatch.setattr(
        "agent_flow.backends.codex.runner.terminate_process_group",
        lambda *_args: still_present,
    )
    stream = io.StringIO()

    output = run_codex_review(
        request, ProgressConfig(mode="json", stream=stream, namespace="codex-flow")
    )

    assert output.exists()
    events = [json.loads(line) for line in stream.getvalue().splitlines()]
    cleanup = [event for event in events if event.get("activity") == "cleanup"]
    assert [(event["phase"], event["message"]) for event in cleanup] == [
        ("codex_activity", still_present)
    ]
    assert events[-1]["phase"] == "workflow_complete"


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
    monkeypatch.setattr("agent_flow.processes.os.getpgid", lambda pid: pid)

    terminate_process_group(process, 0.25)

    assert process.timeouts == [0.25]


# --- D3 and D4: the cleanup record's own forms -------------------------------------------
#
# Three providers independently reported that D3 (TimeoutExpired caught rather than raised) and
# D4 (the record itself) shipped with no assertion anywhere: the `reaped_groups` fixture stubs
# `group_exists` to a constant False so "still present" is unreachable, and no fake's `wait()`
# raises, so `cleanup incomplete:` is unreachable too. None of these needs a D-state child.


class _RecordProcess:
    """A reapable fake whose wait() outcome and group lifetime are both scripted."""

    pid = 515151

    def __init__(self, wait_raises: bool = False) -> None:
        self._wait_raises = wait_raises

    def poll(self) -> int | None:
        return 0

    def wait(self, timeout: float | None = None) -> int:
        if self._wait_raises:
            raise subprocess.TimeoutExpired(cmd="fake", timeout=timeout or 0)
        return 0


def _cleanup_record(
    monkeypatch: pytest.MonkeyPatch,
    *,
    group_alive: bool,
    wait_raises: bool = False,
    killpg_raises: bool = False,
) -> str:
    from agent_flow.processes import terminate_process_group

    def killpg(_group: int, _signal: int) -> None:
        if killpg_raises:
            raise ProcessLookupError

    monkeypatch.setattr("agent_flow.processes.os.killpg", killpg)
    monkeypatch.setattr("agent_flow.processes.group_exists", lambda _group: group_alive)
    return terminate_process_group(_RecordProcess(wait_raises), 0.05)


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        ({"group_alive": False}, "cleanup sent SIGTERM to group 515151; group ended"),
        ({"group_alive": True}, "group still present"),
        ({"group_alive": True, "wait_raises": True}, "cleanup incomplete:"),
        ({"group_alive": False, "killpg_raises": True}, "cleanup signalled nothing:"),
    ],
    ids=["ended", "still-present", "incomplete", "nothing-signalled"],
)
def test_cleanup_record_distinguishes_every_outcome(
    monkeypatch: pytest.MonkeyPatch, kwargs: dict, expected: str
) -> None:
    """D4: a supervisor kill must be distinguishable in the record from a self-exit."""
    assert expected in _cleanup_record(monkeypatch, **kwargs)


def test_timeout_expired_after_sigkill_is_reported_not_raised(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D3: the raw exception escaping here would discard the caller's own timeout diagnostic."""
    record = _cleanup_record(monkeypatch, group_alive=True, wait_raises=True)
    assert record.startswith("cleanup incomplete:")
    assert "SIGTERM+SIGKILL" in record, "the record must name what was actually sent"
    assert "0.05" in record, "the record must name the grace it gave up after"


def test_escalation_is_not_sent_to_a_group_that_already_ended(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reaping the leader frees its pid while this function still uses it as the group id."""
    sent: list[int] = []
    from agent_flow.processes import terminate_process_group

    monkeypatch.setattr(
        "agent_flow.processes.os.killpg", lambda _g, signal_number: sent.append(signal_number)
    )
    monkeypatch.setattr("agent_flow.processes.group_exists", lambda _group: False)
    terminate_process_group(_RecordProcess(), 0.05)
    assert sent == [signal.SIGTERM], (
        "SIGKILL was sent to an already-empty group — that pid is eligible for reuse, so the "
        "signal could land on whatever unrelated group inherited it"
    )
