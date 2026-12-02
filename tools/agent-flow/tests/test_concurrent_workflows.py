"""Barrier-controlled concurrent review lifecycle tests."""

from __future__ import annotations

import io
import json
import threading
import time
import traceback
from pathlib import Path

import pytest

from agent_flow.invocation import PreparedInvocation
from agent_flow.progress import ProgressConfig
from agent_flow.workflow import run_review


def _request(tmp_path: Path) -> Path:
    repository = tmp_path / "repo"
    repository.mkdir()
    request = tmp_path / "review.md"
    request.write_text(
        f"""
# Review Request — Concurrent

**Repository:** `{repository}`
**Review Scope:** `working-tree`
**Output File:** `planning/codex-review.md`

## Requirements
- Review code

## Constraints
- Review only

## Observed-Failure Ledger
No ledger exists for this work.

## Evidence
```bash
true
```

## Review Focus
- correctness
""".strip(),
        encoding="utf-8",
    )
    return request


class _Backend:
    def __init__(self, name: str, barrier: threading.Barrier, mutate: bool) -> None:
        self.name = name
        self.display_name = name
        self.exec_phase = f"{name}-exec"
        self.barrier = barrier
        self.mutate = mutate

    def prepare_review(self, request) -> PreparedInvocation:
        return PreparedInvocation.transient("review", request.repository, "Review")

    def invoke(self, prepared, reporter, on_started=None):
        if on_started:
            on_started()
        self.barrier.wait(timeout=5)
        if self.mutate:
            (prepared.repository / "source.txt").write_text("mutation", encoding="utf-8")
            time.sleep(0.1)
        return {
            "final_status": "APPROVE",
            "summary": "Reviewed",
            "findings": [],
            "requirement_coverage": [],
            "verification_gaps": [],
            "recommendation": "Approve",
        }


def _run_pair(tmp_path: Path, mutate: bool):
    request = _request(tmp_path)
    repository = tmp_path / "repo"
    barrier = threading.Barrier(2)
    streams = {"codex-flow": io.StringIO(), "kimi-flow": io.StringIO()}
    errors = []

    def run(name: str, filename: str) -> None:
        try:
            run_review(
                request,
                _Backend(name, barrier, mutate),
                repository / "planning" / filename,
                ProgressConfig(mode="json", stream=streams[name], namespace=name),
            )
        except Exception as error:
            errors.append((error, traceback.format_exc()))

    threads = [
        threading.Thread(target=run, args=("codex-flow", "codex.md")),
        threading.Thread(target=run, args=("kimi-flow", "kimi.md")),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert not errors
    return repository, streams


def test_concurrent_peer_artifacts_do_not_create_false_warnings(tmp_path: Path) -> None:
    repository, streams = _run_pair(tmp_path, mutate=False)

    assert (repository / "planning" / "codex.md").exists()
    assert (repository / "planning" / "kimi.md").exists()
    for stream in streams.values():
        events = [json.loads(line) for line in stream.getvalue().splitlines()]
        checks = [event for event in events if event["phase"] == "repository_check"]
        assert checks[-1]["status"] == "succeeded"


def test_concurrent_peer_artifacts_do_not_hide_source_mutation(tmp_path: Path) -> None:
    _, streams = _run_pair(tmp_path, mutate=True)

    for stream in streams.values():
        events = [json.loads(line) for line in stream.getvalue().splitlines()]
        checks = [event for event in events if event["phase"] == "repository_check"]
        assert checks[-1]["status"] == "warning"
        assert checks[-1]["changed_paths"] >= 1
        assert Path(checks[-1]["trace"]).exists()


@pytest.mark.parametrize("backend_name", ["codex-flow", "kimi-flow", "claude-flow"])
def test_publication_failure_has_no_replacement_or_completion_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend_name: str
) -> None:
    request = _request(tmp_path)
    repository = tmp_path / "repo"
    output = repository / "planning" / "review.md"
    stream = io.StringIO()
    barrier = threading.Barrier(2)
    backend = _Backend(backend_name, barrier, False)
    backend.barrier = threading.Barrier(1)

    def fail_replace(*args, **kwargs) -> None:
        raise OSError("publication")

    monkeypatch.setattr("agent_flow.artifacts.os.replace", fail_replace)
    with pytest.raises(OSError, match="publication"):
        run_review(
            request,
            backend,
            output,
            ProgressConfig(mode="json", stream=stream, namespace=backend_name),
        )

    assert not output.exists()
    events = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert events[-1]["phase"] == "workflow_failed"
    assert all(event["phase"] != "workflow_complete" for event in events)
    assert not list((repository / "planning").glob("*.tmp"))
