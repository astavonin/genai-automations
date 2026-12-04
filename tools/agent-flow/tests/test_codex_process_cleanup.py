"""Codex's launch and cleanup contract — the two guarantees Kimi and Claude already hold.

`tests/test_process_cleanup.py` parametrizes real descendant-survival cases over
`["kimi", "claude"]` and never over Codex, and the asymmetry it hides is in the launch itself:
`backends/codex/runner.py` omits `start_new_session=True`, so its child is not a process-group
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

out = sys.argv[sys.argv.index("--output-last-message") + 1]
Path(out).write_text(
    json.dumps(
        {
            "final_status": "APPROVE",
            "summary": "ok",
            "findings": [],
            "verification_results": [],
            "open_issues": [],
        }
    ),
    encoding="utf-8",
)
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
    try:
        codex_runner.run_review(parse_review_request(request))
    except Exception:
        pass  # the run's outcome is not what this test grades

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


def test_codex_total_timeout_default_matches_kimi_and_claude() -> None:
    """A default pin only. The behavioural bound is earned by the reap test above, which hangs
    without it; this would pass with the whole deadline mechanism deleted, so it must not claim
    the bound in its name."""
    import inspect

    from agent_flow.backends.codex.runner import CodexBackend

    params = inspect.signature(CodexBackend.__init__).parameters
    assert (
        "total_timeout" in params
    ), "CodexBackend takes no total_timeout, so there is no deadline to pass to the reader"
    assert (
        params["total_timeout"].default == 3600
    ), "Codex's total_timeout default diverges from Kimi's and Claude's 3600"


def test_a_descendant_that_escapes_the_group_still_hits_the_deadline(tmp_path, monkeypatch) -> None:
    """The case the group-kill design could not cover, and the reason the deadline moved.

    Reported independently by all three provider slots: terminating Codex's process group does
    not guarantee EOF on its stdout. A tool call that `setsid`s out of the group — a dev server,
    a language server, a backgrounded daemon — inherits the write end and keeps the pipe open,
    so a reader waiting for EOF waits forever and the timeout diagnostic is never raised.
    """
    from agent_flow.backends.codex import runner as codex_runner
    from agent_flow.markdown_parser import parse_review_request

    _install_fake_codex(tmp_path, monkeypatch)
    request = _write_request(tmp_path, "codex-escaped-pipe-test")

    real_backend = codex_runner.CodexBackend
    monkeypatch.setattr(
        codex_runner,
        "CodexBackend",
        lambda: real_backend(total_timeout=2.0, shutdown_grace=0.2),
    )

    started = time.monotonic()
    with pytest.raises(Exception) as excinfo:
        codex_runner.run_review(parse_review_request(request))
    elapsed = time.monotonic() - started

    assert "total timeout" in str(excinfo.value), (
        f"the escaped-pipe run produced {excinfo.value!r} rather than a timeout — the deadline "
        "is still tied to EOF rather than to the read"
    )
    assert elapsed < 20, f"took {elapsed:.1f}s: the read was not actually bounded"
