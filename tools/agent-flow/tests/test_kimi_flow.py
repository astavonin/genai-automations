"""End-to-end Kimi workflows with only the external CLI replaced."""

from __future__ import annotations

import io
import json
import os
import stat
from pathlib import Path

import pytest

from agent_flow.backends.kimi.runner import run_implementation, run_review
from agent_flow.exceptions import ValidationError, WorkflowViolationError
from agent_flow.progress import ProgressConfig

pytestmark = pytest.mark.integration


def _install_fake_kimi(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "headless-home"
    home.mkdir()
    (home / "config.toml").write_text("", encoding="utf-8")
    binary = tmp_path / "bin" / "kimi"
    binary.parent.mkdir()
    binary.write_text(
        r"""#!/usr/bin/env python3
import json
import os
import sys
import time
from pathlib import Path

home = Path(os.environ["KIMI_CODE_HOME"])
prompt_path = Path(sys.argv[sys.argv.index("--prompt") + 1].split(" at ", 1)[1].split(" and execute", 1)[0])
prompt = prompt_path.read_text(encoding="utf-8")
log = {
    "argv": sys.argv[1:],
    "cwd": os.getcwd(),
    "environment_keys": sorted(os.environ),
    "prompt": prompt,
    "add_dir": sys.argv[sys.argv.index("--add-dir") + 1],
    "agent_profile": Path(sys.argv[sys.argv.index("--agent-file") + 1]).read_text(encoding="utf-8"),
}
(home / "fake-log.json").write_text(json.dumps(log), encoding="utf-8")
if "unbounded-test" in prompt:
    while True:
        os.write(1, b"x" * 65536)
if "descendant-test" in prompt:
    import subprocess
    child_code = "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(30)"
    child = subprocess.Popen(["python3", "-c", child_code], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    record = {"pid": child.pid, "pgid": os.getpid()}
    (home / "descendant.json").write_text(json.dumps(record), encoding="utf-8")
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
if "idle-test" in prompt:
    time.sleep(30)
if "total-test" in prompt:
    while True:
        print(json.dumps({"type": "heartbeat"}), flush=True)
        time.sleep(0.02)
if "invalid-json-test" in prompt:
    print(json.dumps({"role": "assistant", "content": "```json\n{}\n```"}), flush=True)
    raise SystemExit(0)
if "implementation mode" in prompt:
    response = {
        "final_status": "SUCCESS",
        "summary": "Implemented.",
        "files_changed": ["src/current.py"],
        "verification_results": [{"command": "pytest", "status": "passed", "details": "1 passed"}],
        "reasoning": ["Scoped."],
        "open_issues": [],
    }
else:
    response = {
        "final_status": "APPROVE",
        "summary": "Reviewed.",
        "findings": [],
        "requirement_coverage": [],
        "verification_gaps": [],
        "recommendation": "Approve.",
    }
print(json.dumps({"role": "assistant", "content": "intermediate"}), flush=True)
print(json.dumps({"role": "assistant", "content": "not selected", "tool_calls": []}), flush=True)
print(json.dumps({"role": "assistant", "content": json.dumps(response)}), flush=True)
print(json.dumps({"type": "session.resume_hint", "session_id": "fake"}), flush=True)
""",
        encoding="utf-8",
    )
    binary.chmod(binary.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("AGENT_FLOW_KIMI_HOME", str(home))
    monkeypatch.setenv("PATH", f"{binary.parent}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("KIMI_CODE_HOME", str(tmp_path / "hostile-interactive-home"))
    monkeypatch.setenv("KIMI_CODE_TRUST_WORKSPACE", "1")
    monkeypatch.setenv("KIMI_MODEL_NAME", "hostile-model")
    return home


def _implementation_request(tmp_path: Path) -> Path:
    repository = tmp_path / "repo"
    repository.mkdir(exist_ok=True)
    (repository / "src").mkdir(exist_ok=True)
    (repository / "tests").mkdir(exist_ok=True)
    marker = "context payload must remain in the repository"
    (repository / "src/current.py").write_text(f"# {marker}\n", encoding="utf-8")
    request = tmp_path / "design.md"
    request.write_text(
        f"""
# Design — Kimi implementation

## 3. Implementation Context

**Repository:** `{repository}`

**Functional Requirements:**
- Preserve behavior

**Non-Functional Requirements:**
- Keep scope small

**Constraints:**
- None

**Verification:**
```bash
pytest
```

**Context Files:**
- src/current.py
- tests
""".strip(),
        encoding="utf-8",
    )
    return request


def _review_request(
    tmp_path: Path, scope: str = "code bundle", requirement: str = "Review code"
) -> Path:
    repository = tmp_path / "repo"
    repository.mkdir(exist_ok=True)
    bundle = tmp_path / "external-scratch" / "bundle.txt"
    bundle.parent.mkdir(exist_ok=True)
    bundle.write_text("===== review-pack: src/current.py =====\nprint('ok')\n", encoding="utf-8")
    request = tmp_path / "review.md"
    request.write_text(
        f"""
# Review Request — Kimi review

**Repository:** `{repository}`
**Review Scope:** `{scope}`
**Output File:** `planning/codex-review.md`

## Context

**Review bundle:** `{bundle}` · **lines: 2**
**Design doc:** none.

## Requirements

- {requirement}

## Constraints

- Review only

## Observed-Failure Ledger

No ledger exists for this work.

## Evidence

```bash
pytest
```

## Review Focus

- correctness
""".strip(),
        encoding="utf-8",
    )
    return request


def test_implementation_runs_real_cli_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = _install_fake_kimi(tmp_path, monkeypatch)
    request = _implementation_request(tmp_path)

    output = run_implementation(request, ProgressConfig(mode="quiet", namespace="kimi-flow"))

    assert output.name == "design.kimi-implementation-output.md"
    assert "**Final Status:** `SUCCESS`" in output.read_text(encoding="utf-8")
    log = json.loads((home / "fake-log.json").read_text(encoding="utf-8"))
    assert log["cwd"] == str((tmp_path / "repo").resolve())
    assert "--add-dir" in log["argv"]
    assert "context payload must remain in the repository" not in log["prompt"]
    assert "src/current.py" in log["prompt"]
    assert "KIMI_MODEL_NAME" not in log["environment_keys"]
    assert "KIMI_CODE_TRUST_WORKSPACE" not in log["environment_keys"]
    for tool in ("Read", "Grep", "Glob", "Bash", "Write", "Edit"):
        assert f"  - {tool}\n" in log["agent_profile"]
    assert "subagents: []" in log["agent_profile"]


def test_review_stages_external_bundle_and_uses_distinct_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = _install_fake_kimi(tmp_path, monkeypatch)
    request = _review_request(tmp_path)

    output = run_review(request, ProgressConfig(mode="quiet", namespace="kimi-flow"))

    assert output.name == "kimi-review.md"
    assert output.exists()
    log = json.loads((home / "fake-log.json").read_text(encoding="utf-8"))
    assert "review-bundle.txt" in log["prompt"]
    assert "2 lines" in log["prompt"]
    staged = Path(log["add_dir"]) / "evidence" / "review-bundle.txt"
    assert not staged.exists(), "per-run staging is cleaned after the child exits"
    for tool in ("Read", "Grep", "Glob"):
        assert f"  - {tool}\n" in log["agent_profile"]
    for forbidden in ("Bash", "Write", "Edit", "Skill", "WebSearch", "FetchURL"):
        assert f"  - {forbidden}\n" not in log["agent_profile"]
    assert "subagents: []" in log["agent_profile"]


def test_malicious_scope_fails_before_launch_and_preserves_stale_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = _install_fake_kimi(tmp_path, monkeypatch)
    request = _review_request(tmp_path, scope="--output=planning/escaped.md")
    stale = tmp_path / "repo" / "planning" / "kimi-review.md"
    stale.parent.mkdir(parents=True)
    stale.write_text("previous", encoding="utf-8")

    with pytest.raises(ValidationError):
        run_review(request, ProgressConfig(mode="quiet", namespace="kimi-flow"))

    assert stale.read_text(encoding="utf-8") == "previous"
    assert not (home / "fake-log.json").exists()
    assert not (tmp_path / "repo" / "planning" / "escaped.md").exists()


def test_idle_timeout_removes_stale_output_and_reaps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_kimi(tmp_path, monkeypatch)
    request = _review_request(tmp_path, requirement="idle-test")
    output = tmp_path / "repo" / "planning" / "kimi-review.md"
    output.parent.mkdir(parents=True)
    output.write_text("stale", encoding="utf-8")

    stream = io.StringIO()
    with pytest.raises(WorkflowViolationError, match="idle timeout"):
        run_review(
            request,
            ProgressConfig(mode="json", log_enabled=False, stream=stream, namespace="kimi-flow"),
            idle_timeout=0.1,
        )

    assert not output.exists()
    events = [json.loads(line) for line in stream.getvalue().splitlines()]
    failed = [event for event in events if event["phase"] == "kimi_exec"]
    assert failed[-1]["status"] == "failed"
    assert failed[-1]["activity"] == "timeout"
    assert events[-1]["phase"] == "workflow_failed"


def test_total_timeout_does_not_reset_on_activity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_kimi(tmp_path, monkeypatch)
    request = _review_request(tmp_path, requirement="total-test")

    with pytest.raises(WorkflowViolationError, match="total timeout"):
        run_review(
            request,
            ProgressConfig(mode="quiet", namespace="kimi-flow"),
            total_timeout=1.0,
            idle_timeout=0.5,
        )


def test_invalid_selected_response_has_no_replacement_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_kimi(tmp_path, monkeypatch)
    request = _review_request(tmp_path, requirement="invalid-json-test")

    with pytest.raises(WorkflowViolationError, match="invalid JSON"):
        run_review(request, ProgressConfig(mode="quiet", namespace="kimi-flow"))

    assert not (tmp_path / "repo" / "planning" / "kimi-review.md").exists()


def test_unbounded_record_is_terminated_without_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_kimi(tmp_path, monkeypatch)
    request = _review_request(tmp_path, requirement="unbounded-test")

    with pytest.raises(WorkflowViolationError, match="pending record exceeded"):
        run_review(request, ProgressConfig(mode="quiet", namespace="kimi-flow"))

    assert not (tmp_path / "repo" / "planning" / "kimi-review.md").exists()
