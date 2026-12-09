"""End-to-end Kimi workflows with only the external CLI replaced."""

from __future__ import annotations

import io
import json
import os
import stat
from pathlib import Path

import pytest

from agent_flow.backends.kimi import cli as kimi_cli
from agent_flow.backends.kimi.runner import run_review
from agent_flow.exceptions import ValidationError, WorkflowViolationError
from agent_flow.progress import ProgressConfig

pytestmark = pytest.mark.integration


def _install_fake_kimi(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "headless-home"
    home.mkdir()
    (home / "config.toml").write_text(
        """default_model = "kimi-code/test"

[providers."managed:kimi-code"]
type = "kimi"

[models."kimi-code/test"]
provider = "managed:kimi-code"
model = "test"
""",
        encoding="utf-8",
    )
    credentials = home / "credentials"
    credentials.mkdir()
    (credentials / "test.json").write_text("not-a-real-credential", encoding="utf-8")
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
if sys.argv[1:] == ["doctor", "config"]:
    print("OK config.toml")
    raise SystemExit(0)
prompt_path = Path(sys.argv[sys.argv.index("--prompt") + 1].split(" at ", 1)[1].split(" and execute", 1)[0])
prompt = prompt_path.read_text(encoding="utf-8")
skills_directory = Path(sys.argv[sys.argv.index("--skills-dir") + 1])
log = {
    "argv": sys.argv[1:],
    "cwd": os.getcwd(),
    "environment_keys": sorted(os.environ),
    "prompt": prompt,
    "add_dir": sys.argv[sys.argv.index("--add-dir") + 1],
    "agent_profile": Path(sys.argv[sys.argv.index("--agent-file") + 1]).read_text(encoding="utf-8"),
    "skills": {
        str(path.relative_to(skills_directory)): path.read_text(encoding="utf-8")
        for path in skills_directory.rglob("*.md")
    },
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
    # Pinned explicitly as well as on PATH: conftest blocks the real binary by
    # setting AGENT_FLOW_KIMI_BIN, and that override wins over PATH.
    monkeypatch.setenv("AGENT_FLOW_KIMI_BIN", str(binary))
    monkeypatch.setenv("KIMI_CODE_HOME", str(tmp_path / "hostile-interactive-home"))
    monkeypatch.setenv("KIMI_CODE_TRUST_WORKSPACE", "1")
    monkeypatch.setenv("KIMI_MODEL_NAME", "hostile-model")
    return home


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
    for tool in ("Read", "Grep", "Glob", "Skill"):
        assert f"  - {tool}\n" in log["agent_profile"]
    for forbidden in ("Bash", "Write", "Edit", "WebSearch", "FetchURL"):
        assert f"  - {forbidden}\n" not in log["agent_profile"]
    assert "subagents: []" in log["agent_profile"]


def test_review_loads_the_full_review_skill_without_changing_the_request_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = _install_fake_kimi(tmp_path, monkeypatch)

    run_review(_review_request(tmp_path), ProgressConfig(namespace="kimi-flow"))

    log = json.loads((home / "fake-log.json").read_text(encoding="utf-8"))
    assert "Invoke the `agent-flow-review` skill" in log["agent_profile"]
    skill = log["skills"]["agent-flow-review/SKILL.md"]
    design = log["skills"]["agent-flow-review/references/design-checklist.md"]
    code = log["skills"]["agent-flow-review/references/code-checklist.md"]
    assert skill.startswith("---\nname: agent-flow-review\n")
    for review_type in ("design-only", "code-only", "mixed design/code"):
        assert review_type in skill
    for marker in ("Test Quality", "Cross-Site Consistency", "Dead Symbol"):
        assert marker in skill
    for attribute in (
        "Supportability",
        "Extendability",
        "Maintainability",
        "Testability",
        "Performance",
        "Safety",
        "Security",
        "Observability",
    ):
        assert attribute in design
    for marker in ("Behavioral extension tracing", "Dead Symbol Pass", "## 17. Tests"):
        assert marker in code
    assert "Classify the review before evaluating it" not in log["prompt"]
    assert "# Review Checklist" not in log["prompt"]


def test_review_prompt_embeds_the_exact_response_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = _install_fake_kimi(tmp_path, monkeypatch)

    run_review(_review_request(tmp_path), ProgressConfig(namespace="kimi-flow"))

    prompt = json.loads((home / "fake-log.json").read_text(encoding="utf-8"))["prompt"]
    marker = "Required response JSON schema:\n"
    assert marker in prompt
    schema_text = prompt.split(marker, 1)[1].split("\n\nStaged review evidence", 1)[0]
    schema = json.loads(schema_text)
    assert schema["properties"]["final_status"]["enum"] == [
        "APPROVE",
        "REQUEST CHANGES",
        "INFORMATIONAL",
    ]
    coverage = schema["properties"]["requirement_coverage"]["items"]
    assert coverage["required"] == ["requirement", "status", "notes"]
    assert "evidence" not in coverage["properties"]


def test_review_prompt_uses_the_shared_schema_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = _install_fake_kimi(tmp_path, monkeypatch)
    sentinel = "SHARED KIMI SCHEMA PROMPT SENTINEL"
    monkeypatch.setattr(
        "agent_flow.backends.kimi.runner.schema_prompt",
        lambda mode: sentinel,
        raising=False,
    )

    run_review(_review_request(tmp_path), ProgressConfig(namespace="kimi-flow"))

    prompt = json.loads((home / "fake-log.json").read_text(encoding="utf-8"))["prompt"]
    assert sentinel in prompt


def test_missing_model_configuration_fails_before_review_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = _install_fake_kimi(tmp_path, monkeypatch)
    (home / "config.toml").unlink()

    with pytest.raises(WorkflowViolationError, match="model is not configured"):
        run_review(_review_request(tmp_path), ProgressConfig(namespace="kimi-flow"))

    assert not (home / "fake-log.json").exists()


def test_missing_managed_authentication_fails_before_review_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = _install_fake_kimi(tmp_path, monkeypatch)
    for credential in (home / "credentials").glob("*.json"):
        credential.unlink()

    with pytest.raises(WorkflowViolationError, match="authentication is not ready"):
        run_review(_review_request(tmp_path), ProgressConfig(namespace="kimi-flow"))

    assert not (home / "fake-log.json").exists()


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


def test_kimi_cli_has_no_implement_subcommand(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Implementation goes to Codex.

    An implement path here would run with Bash/Write/Edit against the user's own
    Kimi home, which is the one place the reviewer profile's read-only tool set
    does not protect.
    """
    with pytest.raises(SystemExit) as exit_info:
        kimi_cli.main(["implement", "design.md"])
    assert exit_info.value.code == 2
    assert "invalid choice: 'implement'" in capsys.readouterr().err
