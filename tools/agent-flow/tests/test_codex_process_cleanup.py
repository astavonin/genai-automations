"""Codex's launch and cleanup contract — the two guarantees Kimi and Claude already hold.

`tests/test_process_cleanup.py` drives this file's fake `codex` through every response outcome;
this file holds the launch and deadline guarantees. The launch defect was that
`backends/codex/runner.py` omitted `start_new_session=True`, so its child is not a process-group
leader, and its failure path calls `process.kill()`, which reaps that child alone. A Codex run
spawns tool subprocesses; those sit in codex-flow's own process group and outlive the cleanup.

The in-file comment above that handler names exactly this risk — "leaves Codex running against the
repository after codex-flow has exited" — so the intent is on record and the mechanism did not
cover it.

Second guarantee: a deadline. Kimi and Claude default `total_timeout` to 3600 and enforce it.
Codex's `run_review` takes no timeout at all and `_stream_codex_progress` blocks on
`for line in stdout:`, so a Codex that stops emitting without exiting hangs forever and the slot
reads as "running" with nothing to report.
"""

from __future__ import annotations

import json
import os
import stat
import time
from pathlib import Path

import pytest

from agent_flow.processes import group_exists

pytestmark = pytest.mark.integration

FAKE_CODEX = r"""#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import time
from pathlib import Path

prompt = sys.stdin.read()
record_path = Path(os.environ["CODEX_FAKE_RECORD"])

# A SIGTERM-ignoring grandchild, the shape a real Codex tool call takes.
child_code = "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(20)"
child = subprocess.Popen(
    ["python3", "-c", child_code], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
)
record_path.write_text(
    json.dumps({"pid": child.pid, "pgid": os.getpgid(0), "own_pid": os.getpid()}),
    encoding="utf-8",
)
sys.stdout.write(json.dumps({"type": "item.completed", "item": {"item_type": "x"}}) + "\n")
sys.stdout.flush()

if "codex-chatty-test" in prompt:
    # Keeps emitting past any short total: the shape a real implementation run has, and the
    # one a total ceiling cannot tell apart from a stuck run.
    deadline = time.time() + 3.0
    while time.time() < deadline:
        sys.stdout.write(json.dumps({"type": "item.completed", "item": {"item_type": "x"}}) + "\n")
        sys.stdout.flush()
        time.sleep(0.05)
    out = sys.argv[sys.argv.index("--output-last-message") + 1]
    Path(out).write_text(
        json.dumps({"final_status": "APPROVE", "summary": "ok", "findings": [],
                    "requirement_coverage": [], "verification_gaps": [],
                    "recommendation": "Approve."}),
        encoding="utf-8",
    )
    sys.exit(0)

if "codex-hang-test" in prompt:
    # Stop emitting, never exit: the unbounded-stream case.
    time.sleep(20)

if "codex-escaped-pipe-test" in prompt:
    # A descendant that leaves the process group and keeps the inherited stdout write end.
    # Killing Codex's group cannot close this pipe, so EOF never arrives: only a deadline on
    # the read itself ends the run. The original fix relied on EOF and hung here.
    escaped = subprocess.Popen(
        ["python3", "-c", "import time; time.sleep(25)"],
        start_new_session=True,
    )
    record_path.write_text(
        json.dumps({"pid": escaped.pid, "pgid": os.getpgid(0), "own_pid": os.getpid()}),
        encoding="utf-8",
    )
    sys.exit(0)

if "descendant-nonzero" in prompt:
    sys.exit(2)

if "descendant-malformed" in prompt:
    out = sys.argv[sys.argv.index("--output-last-message") + 1]
    Path(out).write_text("not json", encoding="utf-8")
    sys.exit(0)

out = sys.argv[sys.argv.index("--output-last-message") + 1]
Path(out).write_text(
    json.dumps(
        {
            "final_status": "APPROVE",
            "summary": "ok",
            "findings": [],
            "requirement_coverage": [],
            "verification_gaps": [],
            "recommendation": "Approve.",
        }
    ),
    encoding="utf-8",
)
if "descendant-success" not in prompt:
    time.sleep(4)
"""


def _install_fake_codex(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    binary = tmp_path / "codex-bin" / "codex"
    binary.parent.mkdir(parents=True, exist_ok=True)
    binary.write_text(FAKE_CODEX, encoding="utf-8")
    binary.chmod(binary.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{binary.parent}{os.pathsep}{os.environ['PATH']}")
    record = tmp_path / "codex-descendant.json"
    monkeypatch.setenv("CODEX_FAKE_RECORD", str(record))
    return record


def _assert_group_ends(process_group: int, within: float = 2.0) -> None:
    deadline = time.monotonic() + within
    while group_exists(process_group) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert not group_exists(process_group), (
        f"process group {process_group} outlived codex-flow — a Codex tool subprocess is still "
        "running against the repository"
    )


def test_codex_child_is_a_process_group_leader(tmp_path: Path, monkeypatch) -> None:
    """The launch guarantee: without this, killpg-based cleanup has no group to signal.

    Asserted at the launch boundary because the defect *is* the launch kwargs — the consequence
    (descendants surviving) is covered by the group test below.
    """
    import subprocess as sp

    from agent_flow.backends.codex import runner as codex_runner

    captured: dict[str, object] = {}
    real_popen = sp.Popen

    class Recording(real_popen):  # type: ignore[misc,valid-type]
        def __init__(self, *args, **kwargs):
            captured.update(kwargs)
            kwargs.setdefault("start_new_session", True)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(codex_runner.subprocess, "Popen", Recording)
    _install_fake_codex(tmp_path, monkeypatch)

    # No skip guard and no bare `raises(Exception)`: a guard keyed on a private helper this test
    # never calls would retire the assertion the day that helper is renamed, and an unnamed
    # expected exception pins no cause — the launch either carries the kwarg or it does not.
    from agent_flow.markdown_parser import parse_review_request

    request = _write_request(tmp_path, "codex-launch-test")
    # The fake returns a schema-valid review, so the run succeeds and the kwarg assertion below
    # is reached on the success path -- not behind a swallowed exception that could be hiding a
    # launch that never happened.
    codex_runner.run_review(parse_review_request(request))

    assert captured.get("start_new_session") is True, (
        "backends/codex/runner.py launches Codex without start_new_session=True, so the child is "
        "not a process-group leader and killpg-based cleanup cannot reach its descendants"
    )


def _write_request(tmp_path: Path, marker: str) -> Path:
    import subprocess as sp

    repo = tmp_path / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    sp.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "planning").mkdir(exist_ok=True)
    design = repo / "planning" / "design.md"
    design.write_text("# Design\n\nbody\n", encoding="utf-8")
    request = tmp_path / "request.md"
    request.write_text(
        f"""# Review Request — {marker}

**Repository:** `{repo}`
**Branch:** `main`
**Review Scope:** `working-tree`
**Output File:** `planning/codex-review.md`
**Date:** 2026-12-04

---

## Context

{marker}

**Design doc:** `planning/design.md`

---

## Requirements

- {marker}

---

## Constraints

- **Class:** `PRODUCT-SHIPPED`

---

## Observed-Failure Ledger

~~~markdown
No ledger exists for this work.
~~~

---

## Evidence

```bash
# none
```

---

## Review Focus

- correctness
""",
        encoding="utf-8",
    )
    return request


def test_codex_cleanup_reaps_tool_subprocesses(tmp_path: Path, monkeypatch) -> None:
    """The consequence: a Codex tool subprocess must not outlive codex-flow."""
    from agent_flow.backends.codex import runner as codex_runner
    from agent_flow.markdown_parser import parse_review_request

    record = _install_fake_codex(tmp_path, monkeypatch)
    request = _write_request(tmp_path, "codex-hang-test")

    # A short deadline, injected where the production default is bound: the fake stops emitting
    # and never exits, so without a bound this blocks for the full 3600s default.
    real_backend = codex_runner.CodexBackend
    monkeypatch.setattr(
        codex_runner,
        "CodexBackend",
        lambda: real_backend(total_timeout=2.0, shutdown_grace=0.2),
    )

    with pytest.raises(Exception) as excinfo:
        codex_runner.run_review(parse_review_request(request))
    assert "total timeout" in str(
        excinfo.value
    ), f"a hung Codex produced {excinfo.value!r} rather than a timeout diagnostic"

    assert record.exists(), "fake codex never ran — the test proves nothing"
    pgid = json.loads(record.read_text(encoding="utf-8"))["pgid"]
    _assert_group_ends(pgid)


def test_silence_is_what_bounds_a_codex_run_not_elapsed_time() -> None:
    """Observed: a 3600s total ceiling killed a healthy run at 3600.2s with 40 files modified.

    Measured on that run's own progress log: 260 events, median gap 0.01s, worst gap 202.5s.
    Codex emits on every tool call, so silence is the signal that a run has stopped making
    progress. The idle bound must therefore be the short one and the total only a backstop --
    and the backstop must exceed an hour, because implementation legitimately does.
    """
    import inspect

    from agent_flow.backends.codex.runner import (
        DEFAULT_IDLE_TIMEOUT,
        DEFAULT_REVIEW_TOTAL_TIMEOUT,
        DEFAULT_TOTAL_TIMEOUT,
        CodexBackend,
    )

    params = inspect.signature(CodexBackend.__init__).parameters
    assert "idle_timeout" in params and "total_timeout" in params

    assert DEFAULT_IDLE_TIMEOUT > 3 * 202.5, (
        f"idle timeout {DEFAULT_IDLE_TIMEOUT}s leaves too little margin over the 202.5s worst "
        "gap observed in a healthy run — it would kill honest work"
    )
    assert DEFAULT_IDLE_TIMEOUT < DEFAULT_REVIEW_TOTAL_TIMEOUT < DEFAULT_TOTAL_TIMEOUT, (
        "idle must be the short bound and total the backstop, and implementation needs a "
        "longer backstop than review"
    )
    assert DEFAULT_TOTAL_TIMEOUT > 3600, (
        f"implement total {DEFAULT_TOTAL_TIMEOUT}s is not above the 3600s ceiling that killed a "
        "real run — Codex sometimes needs more than an hour"
    )


def test_a_run_that_keeps_emitting_is_not_killed_for_taking_time(tmp_path, monkeypatch) -> None:
    """The failure that happened: a healthy run killed at 3600.2s by a total ceiling.

    The fake emits for ~3s against a 1.5s idle bound that each event resets, and a total far
    above it. A run bounded by elapsed time dies here; one bounded by silence does not.
    """
    from agent_flow.backends.codex import runner as codex_runner
    from agent_flow.markdown_parser import parse_review_request

    _install_fake_codex(tmp_path, monkeypatch)
    request = _write_request(tmp_path, "codex-chatty-test")

    real_backend = codex_runner.CodexBackend
    monkeypatch.setattr(
        codex_runner,
        "CodexBackend",
        lambda: real_backend(total_timeout=60.0, idle_timeout=1.5, shutdown_grace=0.2),
    )
    # No raise: the run completes. Any timeout here is the defect.
    codex_runner.run_review(parse_review_request(request))


def test_a_run_that_goes_silent_trips_the_idle_bound_not_the_total(tmp_path, monkeypatch) -> None:
    """The defect idle exists to catch, and it must be named as idle rather than as total."""
    from agent_flow.backends.codex import runner as codex_runner
    from agent_flow.markdown_parser import parse_review_request

    _install_fake_codex(tmp_path, monkeypatch)
    request = _write_request(tmp_path, "codex-hang-test")

    real_backend = codex_runner.CodexBackend
    monkeypatch.setattr(
        codex_runner,
        "CodexBackend",
        # Total is 100x idle: if the message names `total`, the wrong bound fired.
        lambda: real_backend(total_timeout=150.0, idle_timeout=1.5, shutdown_grace=0.2),
    )

    started = time.monotonic()
    with pytest.raises(Exception) as excinfo:
        codex_runner.run_review(parse_review_request(request))
    elapsed = time.monotonic() - started

    assert "stopped producing output" in str(
        excinfo.value
    ), f"a silent run reported {excinfo.value!r} — the idle bound did not fire"
    assert "uncommitted in the working tree" in str(
        excinfo.value
    ), "the message does not tell the operator their work survived in the tree"
    assert elapsed < 20, f"took {elapsed:.1f}s — it waited for the total, not the idle bound"
