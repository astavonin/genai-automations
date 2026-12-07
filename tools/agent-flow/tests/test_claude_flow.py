"""End-to-end Claude workflows with only the external CLI replaced."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from agent_flow.backends.claude import cli as claude_cli
from agent_flow.backends.claude import runner as claude_runner
from agent_flow.backends.claude.runner import _decode_response, run_implementation, run_review
from agent_flow.exceptions import WorkflowViolationError
from agent_flow.progress import ProgressConfig

pytestmark = pytest.mark.integration


def _install_fake_claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "claude-home"
    home.mkdir()
    binary = tmp_path / "bin" / "claude"
    binary.parent.mkdir()
    binary.write_text(
        r"""#!/usr/bin/env python3
import json
import os
import sys
import time
from pathlib import Path

if os.environ.get("CLAUDE_FLOW_BLOCK_INPUT"):
    time.sleep(30)
prompt = sys.stdin.read()
Path(os.environ["CLAUDE_FLOW_TEST_HOME"], "fake-log.json").write_text(json.dumps({
    "argv": sys.argv[1:], "cwd": os.getcwd(), "prompt": prompt,
}), encoding="utf-8")
if "idle-test" in prompt:
    time.sleep(30)
if "total-test" in prompt:
    while True:
        print("heartbeat", flush=True)
        time.sleep(0.02)
if "descendant-test" in prompt:
    import subprocess
    child_code = "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(30)"
    child = subprocess.Popen(["python3", "-c", child_code], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    record = {"pid": child.pid, "pgid": os.getpid()}
    Path(os.environ["CLAUDE_FLOW_TEST_HOME"], "descendant.json").write_text(
        json.dumps(record), encoding="utf-8"
    )
    after = None
    if "descendant-nonzero" in prompt:
        after = "nonzero"
    elif "descendant-malformed" in prompt:
        after = "malformed"
    elif "descendant-success" in prompt:
        after = "success"
    if after is None:
        time.sleep(30)
    elif after == "nonzero":
        raise SystemExit(2)
    elif after == "malformed":
        print("not json")
        raise SystemExit(0)
if "large-output-test" in prompt:
    print("x" * 100)
    raise SystemExit(0)
if "failure-nonzero" in prompt:
    print("provider failed", file=sys.stderr)
    raise SystemExit(2)
failure_envelopes = {
    "failure-envelope-object": "[]",
    "failure-envelope": "not json",
    "failure-error": json.dumps({"is_error": True, "result": "provider error"}),
    "failure-structured": json.dumps({"structured_output": []}),
    "failure-missing": json.dumps({}),
    "failure-result-json": json.dumps({"result": "not json"}),
    "failure-result-object": json.dumps({"result": "[]"}),
    "failure-schema": json.dumps({"structured_output": {"summary": "missing"}}),
}
for marker, envelope in failure_envelopes.items():
    if marker in prompt:
        print(envelope)
        raise SystemExit(0)
if "implementation mode" in prompt:
    response = {
        "final_status": "SUCCESS", "summary": "Implemented", "files_changed": [],
        "verification_results": [], "reasoning": [], "open_issues": [],
    }
else:
    response = {
        "final_status": "APPROVE", "summary": "Reviewed", "findings": [],
        "requirement_coverage": [], "verification_gaps": [], "recommendation": "Approve",
    }
print(json.dumps({
    "type": "result", "subtype": "success", "is_error": False,
    "structured_output": response,
}))
""",
        encoding="utf-8",
    )
    binary.chmod(binary.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("CLAUDE_FLOW_TEST_HOME", str(home))
    monkeypatch.setenv("PATH", f"{binary.parent}{os.pathsep}{os.environ['PATH']}")
    return home


def _implementation_request(tmp_path: Path) -> Path:
    repository = tmp_path / "repo"
    repository.mkdir(exist_ok=True)
    request = tmp_path / "design.md"
    request.write_text(
        f"""
# Design — Claude

## 3. Implementation Context

**Repository:** `{repository}`

**Functional Requirements:**
- Implement behavior

**Non-Functional Requirements:**
- Keep scope small

**Constraints:**
- None

**Verification:**
```bash
pytest
```

**Context Files:**
- src
""".strip(),
        encoding="utf-8",
    )
    return request


def _review_request(tmp_path: Path) -> Path:
    repository = tmp_path / "repo"
    repository.mkdir(exist_ok=True)
    design = tmp_path / "subject.md"
    design.write_text("# Design\n", encoding="utf-8")
    request = tmp_path / "review.md"
    request.write_text(
        f"""
# Review Request — Claude

**Repository:** `{repository}`
**Review Scope:** `design review`
**Output File:** `planning/codex-review.md`

## Context

**Design doc:** `{design}`

## Requirements

- Review design

## Constraints

- Review only

## Observed-Failure Ledger

No ledger exists for this work.

## Evidence

```bash
# design-only review
```

## Review Focus

- architecture
""".strip(),
        encoding="utf-8",
    )
    return request


def test_claude_review_uses_safe_read_only_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = _install_fake_claude(tmp_path, monkeypatch)

    output = run_review(_review_request(tmp_path), ProgressConfig(namespace="claude-flow"))

    assert output.name == "claude-review.md"
    log = json.loads((home / "fake-log.json").read_text(encoding="utf-8"))
    argv = log["argv"]
    assert "--safe-mode" in argv
    assert "--strict-mcp-config" in argv
    assert "--json-schema" in argv
    assert argv[argv.index("--tools") + 1] == "Read,Grep,Glob"
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert "Review design" in log["prompt"]


def test_claude_implementation_uses_full_local_coding_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = _install_fake_claude(tmp_path, monkeypatch)

    output = run_implementation(
        _implementation_request(tmp_path), ProgressConfig(namespace="claude-flow")
    )

    assert output.name == "design.claude-implementation-output.md"
    log = json.loads((home / "fake-log.json").read_text(encoding="utf-8"))
    argv = log["argv"]
    assert argv[argv.index("--tools") + 1] == "Bash,Read,Grep,Glob,Edit,Write"
    assert argv[argv.index("--permission-mode") + 1] == "bypassPermissions"
    assert "Implement behavior" in log["prompt"]


def test_claude_empty_prompt_fails_before_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = _install_fake_claude(tmp_path, monkeypatch)
    monkeypatch.setattr(claude_runner, "build_implementation_prompt", lambda *args: "")

    with pytest.raises(WorkflowViolationError, match="prompt is empty"):
        run_implementation(
            _implementation_request(tmp_path), ProgressConfig(namespace="claude-flow")
        )

    assert not (home / "fake-log.json").exists()


@pytest.mark.parametrize(
    ("marker", "message"),
    [
        ("failure-nonzero", "exit code 2"),
        ("failure-envelope", "invalid JSON envelope"),
        ("failure-envelope-object", "non-object JSON envelope"),
        ("failure-error", "provider error"),
        ("failure-structured", "structured_output must be an object"),
        ("failure-missing", "without producing a final response"),
        ("failure-result-json", "invalid JSON output"),
        ("failure-result-object", "non-object JSON response"),
        ("failure-schema", "missing required field"),
    ],
)
def test_claude_failures_leave_no_replacement_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, marker: str, message: str
) -> None:
    _install_fake_claude(tmp_path, monkeypatch)
    request = _review_request(tmp_path)
    request.write_text(
        request.read_text(encoding="utf-8").replace("Review design", marker),
        encoding="utf-8",
    )

    with pytest.raises(WorkflowViolationError, match=message):
        run_review(request, ProgressConfig(namespace="claude-flow"))

    assert not (tmp_path / "repo" / "planning" / "claude-review.md").exists()


def test_claude_start_failure_preserves_stale_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_claude(tmp_path, monkeypatch)
    monkeypatch.setenv("PATH", str(tmp_path / "missing-bin"))
    request = _review_request(tmp_path)
    stale = tmp_path / "repo" / "planning" / "claude-review.md"
    stale.parent.mkdir(parents=True)
    stale.write_text("previous", encoding="utf-8")

    with pytest.raises(WorkflowViolationError, match="failed to start"):
        run_review(request, ProgressConfig(namespace="claude-flow"))

    assert stale.read_text(encoding="utf-8") == "previous"


def test_claude_idle_deadline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_claude(tmp_path, monkeypatch)
    request = _review_request(tmp_path)
    request.write_text(request.read_text().replace("Review design", "idle-test"))

    with pytest.raises(WorkflowViolationError, match="idle timeout"):
        run_review(
            request,
            ProgressConfig(namespace="claude-flow"),
            total_timeout=5,
            idle_timeout=0.1,
        )


def test_claude_total_deadline_survives_continuous_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_claude(tmp_path, monkeypatch)
    request = _review_request(tmp_path)
    request.write_text(request.read_text().replace("Review design", "total-test"))

    with pytest.raises(WorkflowViolationError, match="total timeout"):
        run_review(
            request,
            ProgressConfig(namespace="claude-flow"),
            total_timeout=0.2,
            idle_timeout=10,
        )


def test_claude_cli_forwards_total_and_idle_deadlines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = _review_request(tmp_path)
    output = tmp_path / "output.md"
    seen = {}

    def fake_run(request, config, output_path, model, total_timeout, idle_timeout):
        seen.update(total=total_timeout, idle=idle_timeout)
        return output

    monkeypatch.setattr(claude_cli, "run_review", fake_run)
    assert (
        claude_cli.main(
            [
                "review",
                "--total-timeout",
                "10",
                "--idle-timeout",
                "1",
                str(request),
            ]
        )
        == 0
    )
    assert seen == {"total": 10.0, "idle": 1.0}


def test_claude_fast_exit_cannot_bypass_capture_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_claude(tmp_path, monkeypatch)
    monkeypatch.setattr("agent_flow.backends.claude.runner.MAX_CAPTURE_BYTES", 64)
    request = _review_request(tmp_path)
    request.write_text(request.read_text().replace("Review design", "large-output-test"))

    with pytest.raises(WorkflowViolationError, match="captured output exceeded"):
        run_review(request, ProgressConfig(namespace="claude-flow"))

    assert not (tmp_path / "repo" / "planning" / "claude-review.md").exists()


def test_claude_deadline_covers_non_reading_prompt_consumer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_claude(tmp_path, monkeypatch)
    monkeypatch.setenv("CLAUDE_FLOW_BLOCK_INPUT", "1")
    request = _review_request(tmp_path)
    request.write_text(request.read_text() + "\n" + ("large prompt payload\n" * 100000))

    with pytest.raises(WorkflowViolationError, match="total timeout"):
        run_review(
            request,
            ProgressConfig(namespace="claude-flow"),
            total_timeout=0.2,
            idle_timeout=10,
        )


def test_real_claude_envelope_fixture_decodes_structured_output_and_result() -> None:
    fixture = json.loads(
        (Path(__file__).parent / "fixtures" / "claude-2.1.220-success-envelope.json").read_text(
            encoding="utf-8"
        )
    )
    assert fixture["capture"]["claude_version"] == "2.1.220"
    assert fixture["capture"]["sanitized"] is True
    assert _decode_response(json.dumps(fixture), "") == {"status": "ok"}
    fallback = {key: value for key, value in fixture.items() if key != "structured_output"}
    assert _decode_response(json.dumps(fallback), "") == {"status": "ok"}


def test_idle_timeout_is_off_by_default_because_json_output_has_no_activity_signal() -> None:
    """A claude review emits one JSON object at the end.

    Activity is measured from captured stdout/stderr growth, which stays at zero
    until the process exits, so an enforced idle timeout kills every review that
    runs longer than it. Regression: a 300s default killed a healthy review of
    planning/genai-automations/wfctl/design.md at exactly 300s.
    """
    assert claude_runner.ClaudeBackend().idle_timeout is None
    assert claude_runner.ClaudeBackend(idle_timeout=120).idle_timeout == 120


def test_claude_cli_leaves_idle_timeout_unset_unless_requested(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen = {}

    def fake_run(path, config, output_path, model, total, idle):
        seen.update(total=total, idle=idle)
        return tmp_path / "out.md"

    monkeypatch.setattr(claude_cli, "run_review", fake_run)
    monkeypatch.setattr(
        claude_cli,
        "parse_review_request",
        lambda path: type("Request", (), {"repository": tmp_path})(),
    )
    assert claude_cli.main(["review", str(tmp_path / "request.md")]) == 0
    assert seen["idle"] is None
    assert seen["total"] == 3600.0

    assert claude_cli.main(["review", "--idle-timeout", "45", str(tmp_path / "request.md")]) == 0
    assert seen["idle"] == 45.0
