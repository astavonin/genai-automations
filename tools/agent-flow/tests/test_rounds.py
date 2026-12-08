"""Acceptance cases for one fresh neutral three-provider review run."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from agent_flow import cli as generic_cli
from agent_flow import rounds
from agent_flow.exceptions import ValidationError, WorkflowViolationError
from agent_flow.invocation import PreparedInvocation
from agent_flow.markdown_parser import parse_round_request
from agent_flow.progress import ProgressConfig
from agent_flow.rounds import run_round_review
from agent_flow.status import render_run_status


def _request(tmp_path: Path) -> Path:
    repository = tmp_path / "repo"
    issue = repository / "planning" / "issue"
    issue.mkdir(parents=True)
    (issue / "design.md").write_text("# Design\n\nKeep the behavior exact.\n", encoding="utf-8")
    request = tmp_path / "review.md"
    request.write_text(
        f"""
# Review Request — Neutral

**Repository:** `{repository}`
**Issue Folder:** `planning/issue`
**Review Scope:** `design review`
**Output File:** `planning/legacy-output.md`

## Context

**Design doc:** `{issue / 'design.md'}`

## Requirements

- Review the design

## Constraints

- Review only

## Observed-Failure Ledger

No ledger exists for this work.

## Evidence

```bash
# design-only review
```

## Review Focus

- correctness
""".strip(),
        encoding="utf-8",
    )
    return request


def _response(severity: str | None = None) -> dict:
    findings = []
    if severity is not None:
        findings.append(
            {
                "severity": severity,
                "title": f"{severity} finding",
                "evidence": "design.md → requirement",
                "recommendation": "Correct it",
            }
        )
    return {
        "final_status": "REQUEST CHANGES" if findings else "APPROVE",
        "summary": "Reviewed",
        "findings": findings,
        "requirement_coverage": [
            {"requirement": "Review the design", "status": "COVERED", "notes": "Checked"}
        ],
        "verification_gaps": [],
        "recommendation": "Use the finding",
    }


class _Backend:
    def __init__(self, name: str, behavior=None) -> None:
        self.name = name
        self.behavior = behavior
        self.prompts = []
        self.manifests = []
        self.invocations = 0

    def prepare_round_review(self, request, run_directory, plan, prompt):
        self.prompts.append(prompt)
        self.manifests.append(plan.manifest_path)
        self.run_directory = run_directory
        self.repository = request.repository
        return PreparedInvocation.transient("review", request.repository, prompt)

    def invoke(self, prepared, reporter, on_started=None):
        self.invocations += 1
        if self.behavior is not None:
            return self.behavior(self)
        return _response()


def _install_backends(monkeypatch: pytest.MonkeyPatch, behaviors=None) -> dict[str, _Backend]:
    behaviors = behaviors or {}
    backends = {name: _Backend(name, behaviors.get(name)) for name in rounds.PROVIDERS}
    monkeypatch.setattr(
        rounds,
        "_provider_backends",
        lambda run_directory: iter(backends.items()),
    )
    return backends


def _only_run(tmp_path: Path) -> Path:
    runs = list((tmp_path / "repo" / "planning" / "issue" / "round-reviews").glob("run-*"))
    assert len(runs) == 1
    return runs[0]


def test_fresh_run_reuses_one_frozen_prompt_and_publishes_all_slots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backends = _install_backends(monkeypatch)

    artifact = run_round_review(_request(tmp_path), ProgressConfig())

    run = artifact.parent
    assert artifact.name == "review.md"
    assert len({backend.prompts[0] for backend in backends.values()}) == 1
    assert len({backend.manifests[0] for backend in backends.values()}) == 1
    assert all((run / "slots" / f"{name}.json").is_file() for name in rounds.PROVIDERS)
    record = json.loads((run / "run.json").read_text(encoding="utf-8"))
    assert record["state"] == "complete"
    assert record["verdict"] == "COMPLETE"
    text = artifact.read_text(encoding="utf-8")
    assert all(f"## {name.title()}" in text for name in rounds.PROVIDERS)
    assert not (tmp_path / "repo" / "planning" / "legacy-output.md").exists()
    status = render_run_status(tmp_path / "repo" / "planning" / "issue")
    assert "Phase: complete" in status
    assert f"Artifact: {artifact}" in status


@pytest.mark.parametrize(
    ("severity", "expected"),
    [
        ("Critical", "REJECTED"),
        ("High", "CHANGES REQUESTED"),
        ("Medium", "CHANGES REQUESTED"),
        ("Low", "COMPLETE"),
        ("Unclassified", "CHANGES REQUESTED"),
    ],
)
def test_verdict_uses_findings_without_treating_them_as_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, severity: str, expected: str
) -> None:
    response = _response(severity)
    if severity == "Low":
        response["final_status"] = "APPROVE"
    _install_backends(monkeypatch, {"codex": lambda backend: response})

    artifact = run_round_review(_request(tmp_path), ProgressConfig())

    record = json.loads((artifact.parent / "run.json").read_text(encoding="utf-8"))
    assert record["verdict"] == expected
    assert record["next_action"] == "Run findings quorum; the runtime verdict is not approval."


def test_failed_provider_preserves_completed_slots_and_blocks_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(backend):
        raise WorkflowViolationError("provider transport failed")

    backends = _install_backends(monkeypatch, {"claude": fail})

    with pytest.raises(WorkflowViolationError, match="transport failed"):
        run_round_review(_request(tmp_path), ProgressConfig())

    run = _only_run(tmp_path)
    record = json.loads((run / "run.json").read_text(encoding="utf-8"))
    assert record["state"] == "blocked"
    assert record["providers"]["codex"]["status"] == "completed"
    assert record["providers"]["claude"]["status"] == "failed"
    assert record["providers"]["kimi"]["status"] == "pending"
    assert (run / "slots" / "codex.json").is_file()
    assert not (run / "review.md").exists()
    assert backends["kimi"].invocations == 0
    assert "Verdict: UNPUBLISHED" in render_run_status(run.parent.parent)


def test_interruption_preserves_completed_slots_and_blocks_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupt(backend):
        raise KeyboardInterrupt("operator interrupted")

    backends = _install_backends(monkeypatch, {"claude": interrupt})

    with pytest.raises(KeyboardInterrupt, match="operator interrupted"):
        run_round_review(_request(tmp_path), ProgressConfig())

    run = _only_run(tmp_path)
    record = json.loads((run / "run.json").read_text(encoding="utf-8"))
    assert record["state"] == "blocked"
    assert record["phase"] == "blocked"
    assert record["current_provider"] is None
    assert record["blocker"] == "operator interrupted"
    assert record["providers"]["codex"]["status"] == "completed"
    assert record["providers"]["claude"]["status"] == "failed"
    assert record["providers"]["kimi"]["status"] == "pending"
    assert (run / "slots" / "codex.json").is_file()
    assert not (run / "review.md").exists()
    assert backends["kimi"].invocations == 0


def test_neutral_review_uses_the_shared_exact_schema_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sentinel = "SHARED SCHEMA PROMPT SENTINEL"
    monkeypatch.setattr(rounds, "schema_prompt", lambda mode: sentinel, raising=False)
    backends = _install_backends(monkeypatch)

    run_round_review(_request(tmp_path), ProgressConfig())

    assert all(sentinel in backend.prompts[0] for backend in backends.values())
    from agent_flow.prompting import schema_prompt

    rendered = schema_prompt("review")
    schema = json.loads(rendered.removeprefix("Required response JSON schema:\n"))
    assert schema["properties"]["final_status"]["enum"] == [
        "APPROVE",
        "REQUEST CHANGES",
        "INFORMATIONAL",
    ]
    coverage = schema["properties"]["requirement_coverage"]["items"]
    assert coverage["required"] == ["requirement", "status", "notes"]
    assert "notes" in coverage["properties"]


@pytest.mark.parametrize(
    ("field", "value", "diagnostic"),
    [
        ("current_provider", "codex", "complete run has a current provider"),
        ("blocker", "stale blocker", "complete run has a blocker"),
        ("repository", "nested", "complete run issue is outside its repository"),
    ],
)
def test_complete_status_rejects_contradictory_run_records(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    value: str,
    diagnostic: str,
) -> None:
    _install_backends(monkeypatch)
    artifact = run_round_review(_request(tmp_path), ProgressConfig())
    issue = tmp_path / "repo" / "planning" / "issue"
    record_path = artifact.parent / "run.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record[field] = str(issue / "nested") if value == "nested" else value
    record_path.write_text(json.dumps(record), encoding="utf-8")

    status = render_run_status(issue)

    assert "Phase: blocked" in status
    assert "Verdict: UNPUBLISHED" in status
    assert diagnostic in status


def test_complete_status_rejects_a_run_outside_its_issue_run_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_backends(monkeypatch)
    artifact = run_round_review(_request(tmp_path), ProgressConfig())
    issue = tmp_path / "repo" / "planning" / "issue"
    misplaced = issue / "elsewhere" / artifact.parent.name
    record = json.loads((artifact.parent / "run.json").read_text(encoding="utf-8"))
    record["run_directory"] = str(misplaced)

    from agent_flow.status import _validate_record

    with pytest.raises(ValidationError, match="complete run has an unexpected run directory"):
        _validate_record(record, misplaced, issue)


def test_sigterm_during_second_provider_preserves_slots_and_blocks_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def terminate(backend):
        os.kill(os.getpid(), signal.SIGTERM)
        raise AssertionError("SIGTERM did not reach the review handler")

    previous_handler = signal.getsignal(signal.SIGTERM)
    backends = _install_backends(monkeypatch, {"claude": terminate})

    with pytest.raises(WorkflowViolationError, match="received SIGTERM"):
        run_round_review(_request(tmp_path), ProgressConfig())

    run = _only_run(tmp_path)
    record = json.loads((run / "run.json").read_text(encoding="utf-8"))
    assert record["state"] == "blocked"
    assert record["current_provider"] is None
    assert record["providers"]["codex"]["status"] == "completed"
    assert record["providers"]["claude"]["status"] == "failed"
    assert record["providers"]["kimi"]["status"] == "pending"
    assert (run / "slots" / "codex.json").is_file()
    assert not (run / "review.md").exists()
    assert backends["kimi"].invocations == 0
    assert signal.getsignal(signal.SIGTERM) is previous_handler


@pytest.mark.integration
def test_sigterm_reaps_the_real_second_provider_process_group(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import threading
    import time

    from agent_flow.backends.claude.runner import ClaudeBackend
    from agent_flow.processes import group_exists
    from test_claude_flow import _install_fake_claude

    backends = _install_backends(monkeypatch)
    home = _install_fake_claude(tmp_path, monkeypatch)
    backends["claude"] = ClaudeBackend(shutdown_grace=0.05)
    request = _request(tmp_path)
    request.write_text(
        request.read_text(encoding="utf-8").replace(
            "- Review the design", "- Review the design descendant-test"
        ),
        encoding="utf-8",
    )
    descendant_record = home / "descendant.json"
    watcher_errors: list[str] = []

    def terminate_when_provider_is_ready():
        deadline = time.monotonic() + 5
        while not descendant_record.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        if not descendant_record.exists():
            watcher_errors.append("provider descendant was not started")
            return
        os.kill(os.getpid(), signal.SIGTERM)

    watcher = threading.Thread(target=terminate_when_provider_is_ready)
    watcher.start()
    with pytest.raises(WorkflowViolationError, match="received SIGTERM"):
        run_round_review(request, ProgressConfig())
    watcher.join(timeout=1)

    assert not watcher.is_alive()
    assert watcher_errors == []
    run = _only_run(tmp_path)
    record = json.loads((run / "run.json").read_text(encoding="utf-8"))
    assert record["state"] == "blocked"
    assert (run / "slots" / "codex.json").is_file()
    assert backends["kimi"].invocations == 0
    descendant = json.loads(descendant_record.read_text(encoding="utf-8"))
    deadline = time.monotonic() + 1
    while group_exists(descendant["pgid"]) and time.monotonic() < deadline:
        time.sleep(0.01)
    assert not group_exists(descendant["pgid"])
    with pytest.raises(ProcessLookupError):
        os.kill(descendant["pid"], 0)


@pytest.mark.parametrize("field", ["run_directory", "artifact"])
def test_malformed_path_strings_produce_a_blocked_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    _install_backends(monkeypatch)
    artifact = run_round_review(_request(tmp_path), ProgressConfig())
    record_path = artifact.parent / "run.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record[field] = "malformed\0path"
    record_path.write_text(json.dumps(record), encoding="utf-8")

    status = render_run_status(tmp_path / "repo" / "planning" / "issue")

    assert "Phase: blocked" in status
    assert "Verdict: UNPUBLISHED" in status
    assert "embedded null byte" in status


def test_evidence_mutation_blocks_the_next_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def mutate_evidence(backend):
        (backend.run_directory / "evidence" / "design.md").write_text("mutated", encoding="utf-8")
        return _response()

    backends = _install_backends(monkeypatch, {"codex": mutate_evidence})

    with pytest.raises(WorkflowViolationError, match="evidence changed"):
        run_round_review(_request(tmp_path), ProgressConfig())

    assert backends["codex"].invocations == 1
    assert backends["claude"].invocations == 0
    assert backends["kimi"].invocations == 0
    assert not (_only_run(tmp_path) / "review.md").exists()


def test_live_repository_mutation_blocks_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def mutate_repository(backend):
        (backend.repository / "unexpected.txt").write_text("mutation", encoding="utf-8")
        return _response()

    backends = _install_backends(monkeypatch, {"codex": mutate_repository})

    with pytest.raises(WorkflowViolationError, match="live repository changed"):
        run_round_review(_request(tmp_path), ProgressConfig())

    assert backends["claude"].invocations == 0
    assert not (_only_run(tmp_path) / "review.md").exists()


def test_symlink_writes_to_run_paths_block_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def create_symlinks(backend):
        (backend.repository / "active-run-link").symlink_to(
            backend.run_directory, target_is_directory=True
        )
        (backend.repository / "run-root-link").symlink_to(
            backend.run_directory.parent, target_is_directory=True
        )
        return _response()

    _install_backends(monkeypatch, {"codex": create_symlinks})

    with pytest.raises(WorkflowViolationError, match="live repository changed"):
        run_round_review(_request(tmp_path), ProgressConfig())

    run = _only_run(tmp_path)
    assert (tmp_path / "repo" / "active-run-link").is_symlink()
    assert (tmp_path / "repo" / "run-root-link").is_symlink()
    assert not (run / "review.md").exists()


def test_ignored_file_and_empty_directory_writes_block_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def mutate_ignored_paths(backend):
        ignored = backend.repository / ".claude"
        ignored.mkdir()
        (ignored / "settings.local.json").write_text("{}", encoding="utf-8")
        (backend.repository / "empty-directory").mkdir()
        return _response()

    _install_backends(monkeypatch, {"codex": mutate_ignored_paths})

    with pytest.raises(WorkflowViolationError, match="live repository changed"):
        run_round_review(_request(tmp_path), ProgressConfig())

    assert not (_only_run(tmp_path) / "review.md").exists()


def test_same_size_write_with_restored_mtime_blocks_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = _request(tmp_path)
    source = tmp_path / "repo" / "source.txt"
    source.write_text("before", encoding="utf-8")
    original = source.stat()

    def restore_metadata(backend):
        source.write_text("AFTER!", encoding="utf-8")
        source.touch()
        import os

        os.utime(source, ns=(original.st_atime_ns, original.st_mtime_ns))
        return _response()

    _install_backends(monkeypatch, {"codex": restore_metadata})

    with pytest.raises(WorkflowViolationError, match="live repository changed"):
        run_round_review(request, ProgressConfig())

    assert not (_only_run(tmp_path) / "review.md").exists()


def test_later_provider_cannot_read_an_earlier_slot_during_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def assert_slot_is_not_visible(backend):
        assert not (backend.run_directory / "slots" / "codex.json").exists()
        assert "Do not read other provider outputs" in backend.prompts[0]
        return _response()

    _install_backends(monkeypatch, {"claude": assert_slot_is_not_visible})

    artifact = run_round_review(_request(tmp_path), ProgressConfig())

    assert (artifact.parent / "slots" / "codex.json").is_file()


def test_request_changes_without_findings_does_not_render_complete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    response = _response()
    response["final_status"] = "REQUEST CHANGES"
    _install_backends(monkeypatch, {"claude": lambda backend: response})

    artifact = run_round_review(_request(tmp_path), ProgressConfig())

    record = json.loads((artifact.parent / "run.json").read_text(encoding="utf-8"))
    assert record["verdict"] == "CHANGES REQUESTED"


def test_issue_folder_is_required_and_contained(tmp_path: Path) -> None:
    request = _request(tmp_path)
    original = request.read_text(encoding="utf-8")
    request.write_text(original.replace("**Issue Folder:** `planning/issue`\n", ""))
    with pytest.raises(ValidationError, match="Issue Folder is required"):
        parse_round_request(request)

    request.write_text(original.replace("planning/issue`", "../outside`"))
    with pytest.raises(ValidationError, match="under Repository"):
        parse_round_request(request)


def test_status_reports_missing_work_and_artifact_tampering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = _request(tmp_path)
    issue = tmp_path / "repo" / "planning" / "issue"
    assert render_run_status(issue) == "NO ACTIVE WORKFLOW"
    _install_backends(monkeypatch)
    artifact = run_round_review(request, ProgressConfig())

    artifact.write_text("tampered", encoding="utf-8")

    status = render_run_status(issue)
    assert "Verdict: UNPUBLISHED" in status
    assert "does not match its recorded digest" in status


def test_unreadable_newest_run_never_falls_back_to_an_older_complete_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_backends(monkeypatch)
    artifact = run_round_review(_request(tmp_path), ProgressConfig())
    newest = artifact.parent.parent / "run-newer"
    newest.mkdir()
    (newest / "run.json").write_text("{}", encoding="utf-8")

    status = render_run_status(tmp_path / "repo" / "planning" / "issue")

    assert "Run: newer" in status
    assert "Phase: blocked" in status
    assert "missing fields" in status
    assert "Phase: complete" not in status


def test_status_rejects_a_missing_issue_directory(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="not a readable directory"):
        render_run_status(tmp_path / "missing")


def test_malformed_complete_record_is_blocked_and_unpublished(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_backends(monkeypatch)
    artifact = run_round_review(_request(tmp_path), ProgressConfig())
    record_path = artifact.parent / "run.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record["phase"] = {"unexpected": "object"}
    record_path.write_text(json.dumps(record), encoding="utf-8")

    status = render_run_status(tmp_path / "repo" / "planning" / "issue")

    assert "Phase: blocked" in status
    assert "Verdict: UNPUBLISHED" in status


def test_undecodable_record_and_artifact_read_failure_are_controlled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_backends(monkeypatch)
    artifact = run_round_review(_request(tmp_path), ProgressConfig())
    issue = tmp_path / "repo" / "planning" / "issue"

    record_text = (artifact.parent / "run.json").read_text(encoding="utf-8")
    (artifact.parent / "run.json").write_bytes(b"\xff\xfe")
    assert "Phase: blocked" in render_run_status(issue)

    (artifact.parent / "run.json").write_text(record_text, encoding="utf-8")
    monkeypatch.setattr(
        "agent_flow.status._digest", lambda path: (_ for _ in ()).throw(OSError("denied"))
    )
    status = render_run_status(issue)
    assert "Phase: blocked" in status
    assert "denied" in status


def test_newest_run_uses_created_at_not_later_directory_mtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_backends(monkeypatch)
    request = _request(tmp_path)
    older = run_round_review(request, ProgressConfig())
    newer = run_round_review(request, ProgressConfig())
    from agent_flow.artifacts import publish_text

    older_record = older.parent / "run.json"
    publish_text(older_record, older_record.read_text(encoding="utf-8"))

    status = render_run_status(tmp_path / "repo" / "planning" / "issue")

    assert f"Run: {newer.parent.name.removeprefix('run-')}" in status
    assert f"Run: {older.parent.name.removeprefix('run-')}\n" not in status


def test_slot_tampering_invalidates_complete_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_backends(monkeypatch)
    artifact = run_round_review(_request(tmp_path), ProgressConfig())
    (artifact.parent / "slots" / "codex.json").write_text("tampered", encoding="utf-8")

    status = render_run_status(tmp_path / "repo" / "planning" / "issue")

    assert "Verdict: UNPUBLISHED" in status
    assert "slot digest" in status


def test_neutral_review_cli_returns_the_run_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    artifact = tmp_path / "run" / "review.md"
    parsed_request = object()
    seen = {}

    def fake_parse(request):
        seen["request"] = request
        return parsed_request

    def fake_run(request, config):
        seen["run_request"] = request
        seen["log"] = config.log_enabled
        return artifact

    monkeypatch.setattr(rounds, "parse_round_request", fake_parse)
    monkeypatch.setattr(rounds, "run_round_review", fake_run)

    assert generic_cli.main(["review", "--no-progress-log", "request.md"]) == 0
    assert seen == {
        "request": Path("request.md"),
        "run_request": parsed_request,
        "log": False,
    }
    assert capsys.readouterr().out == f"{artifact}\n"


def test_review_cli_publishes_an_artifact_from_a_real_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install_backends(monkeypatch)
    request = _request(tmp_path)

    assert generic_cli.main(["review", "--no-progress-log", str(request)]) == 0

    artifact = _only_run(tmp_path) / "review.md"
    assert capsys.readouterr().out == f"{artifact}\n"
    record = json.loads((artifact.parent / "run.json").read_text(encoding="utf-8"))
    assert record["state"] == "complete"
    assert record["artifact"] == str(artifact)


def test_review_cli_request_grammar_error_includes_preparation_help(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    request = tmp_path / "bad-request.md"
    request.write_text("# Not a review request\n", encoding="utf-8")

    with pytest.raises(SystemExit) as exit_info:
        generic_cli.main(["review", str(request)])

    captured = capsys.readouterr()
    assert exit_info.value.code == 1
    assert captured.out == ""
    assert captured.err.startswith(
        "agent-flow: Review request must start with a Review Request heading.\n"
    )
    assert rounds.REQUEST_PREPARATION in captured.err


@pytest.mark.parametrize("kind", ["directory", "non_utf8"])
def test_review_cli_rejects_unreadable_requests_without_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    if kind == "directory":
        request = tmp_path
    else:
        request = tmp_path / "non-utf8.md"
        request.write_bytes(b"\xff")

    with pytest.raises(SystemExit) as exit_info:
        generic_cli.main(["review", str(request)])

    captured = capsys.readouterr()
    assert exit_info.value.code == 1
    assert captured.out == ""
    assert captured.err.startswith("agent-flow: Request file is not a readable UTF-8 document:")
    assert rounds.REQUEST_PREPARATION in captured.err
    assert "Traceback" not in captured.err


def test_review_cli_translates_request_stat_permission_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    request = tmp_path / "restricted.md"
    original_exists = Path.exists

    def deny_request(path):
        if path == request:
            raise PermissionError(13, "Permission denied", str(path))
        return original_exists(path)

    monkeypatch.setattr(Path, "exists", deny_request)

    with pytest.raises(SystemExit) as exit_info:
        generic_cli.main(["review", str(request)])

    captured = capsys.readouterr()
    assert exit_info.value.code == 1
    assert captured.out == ""
    assert captured.err.startswith("agent-flow: Request file is not a readable UTF-8 document:")
    assert rounds.REQUEST_PREPARATION in captured.err
    assert "Traceback" not in captured.err


def test_review_cli_missing_file_includes_preparation_help(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        generic_cli.main(["review", str(tmp_path / "missing.md")])

    captured = capsys.readouterr()
    assert exit_info.value.code == 1
    assert captured.out == ""
    assert captured.err.startswith("agent-flow: Request file not found:")
    assert rounds.REQUEST_PREPARATION in captured.err


def test_review_cli_missing_issue_folder_includes_preparation_help(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    request = _request(tmp_path)
    request.write_text(
        "\n".join(
            line
            for line in request.read_text(encoding="utf-8").splitlines()
            if not line.startswith("**Issue Folder:**")
        ),
        encoding="utf-8",
    )

    with pytest.raises(SystemExit) as exit_info:
        generic_cli.main(["review", str(request)])

    captured = capsys.readouterr()
    assert exit_info.value.code == 1
    assert captured.out == ""
    assert captured.err.startswith("agent-flow: Issue Folder is required")
    assert rounds.REQUEST_PREPARATION in captured.err


@pytest.mark.parametrize(
    "failure",
    [
        ValidationError("git evidence command failed to start: git unavailable"),
        WorkflowViolationError("provider failed"),
    ],
)
def test_review_cli_post_parse_failures_exclude_preparation_help(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failure: Exception,
) -> None:
    monkeypatch.setattr(rounds, "parse_round_request", lambda path: object())

    def fail_run(request, config):
        raise failure

    monkeypatch.setattr(rounds, "run_round_review", fail_run)

    with pytest.raises(SystemExit) as exit_info:
        generic_cli.main(["review", "request.md"])

    captured = capsys.readouterr()
    assert exit_info.value.code == 1
    assert captured.out == ""
    assert captured.err == f"agent-flow: {failure}\n"
    assert "Request preparation:" not in captured.err


def test_request_preparation_targets_exist() -> None:
    repository = Path(__file__).resolve().parents[3]
    template = repository / rounds.REQUEST_PREPARATION.split("copy ", 1)[1].split(",", 1)[0]
    readme_anchor = "neutral-three-provider-review"

    assert template.is_file()
    assert "## Neutral three-provider review" in (
        repository / "tools/agent-flow/README.md"
    ).read_text(encoding="utf-8")
    assert readme_anchor in rounds.REQUEST_PREPARATION


def test_real_backend_factory_preserves_order_and_types(tmp_path: Path) -> None:
    from agent_flow.backends.claude.runner import ClaudeBackend
    from agent_flow.backends.codex.runner import CodexBackend
    from agent_flow.backends.kimi.runner import KimiBackend

    backends = list(rounds._provider_backends(tmp_path))

    assert [name for name, _ in backends] == ["codex", "claude", "kimi"]
    assert [type(backend) for _, backend in backends] == [
        CodexBackend,
        ClaudeBackend,
        KimiBackend,
    ]


def test_status_cli_prints_the_persisted_projection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install_backends(monkeypatch)
    artifact = run_round_review(_request(tmp_path), ProgressConfig())

    assert generic_cli.main(["status", str(artifact.parent.parent.parent)]) == 0

    output = capsys.readouterr().out
    assert "Phase: complete" in output
    assert f"Artifact: {artifact}" in output


@pytest.mark.integration
def test_status_import_does_not_load_any_provider_backend(tmp_path: Path) -> None:
    issue = tmp_path / "issue"
    issue.mkdir()
    script = (
        "import sys; "
        "from pathlib import Path; "
        "from agent_flow.status import render_run_status; "
        f"assert render_run_status(Path({str(issue)!r})) == 'NO ACTIVE WORKFLOW'; "
        "assert not any(name.startswith('agent_flow.backends.') for name in sys.modules)"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
