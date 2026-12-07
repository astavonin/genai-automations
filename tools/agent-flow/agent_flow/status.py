"""Provider-neutral status projection for persisted review runs."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .exceptions import AgentFlowError, ValidationError

_PROVIDER_NAMES = {"codex", "claude", "kimi"}
_VERDICTS = {"REJECTED", "CHANGES REQUESTED", "COMPLETE"}
_Candidate = tuple[float, str, Path, dict[str, Any] | None, Exception | None]


def render_run_status(issue_folder: Path) -> str:
    root = issue_folder.expanduser().resolve()
    if not root.is_dir():
        raise ValidationError(f"Issue Folder is not a readable directory: {root}")
    run_root = root / "round-reviews"
    runs = [path for path in run_root.glob("run-*") if path.is_dir()] if run_root.is_dir() else []
    if not runs:
        return "NO ACTIVE WORKFLOW"

    candidates: list[_Candidate] = []
    for run in runs:
        try:
            record = json.loads((run / "run.json").read_text(encoding="utf-8"))
            created = _validate_record(record, run, root)
        except (OSError, UnicodeError, ValueError, ValidationError) as failure:
            candidates.append(
                (run.stat().st_mtime_ns / 1_000_000_000, run.name, run, None, failure)
            )
        else:
            candidates.append((created.timestamp(), run.name, run, record, None))
    _, _, newest, record, candidate_error = max(candidates, key=lambda candidate: candidate[:2])
    if candidate_error is not None:
        return _blocked_status(root, newest, candidate_error)
    try:
        assert record is not None
        return _render_record(record)
    except (OSError, UnicodeError, ValueError, ValidationError) as render_error:
        return _blocked_status(root, newest, render_error)


def _blocked_status(root: Path, run: Path, error: Exception) -> str:
    return "\n".join(
        [
            f"Issue: {root}",
            f"Run: {run.name.removeprefix('run-')}",
            "Phase: blocked",
            "Verdict: UNPUBLISHED",
            f"Blocker: status projection failed: {error}",
            "Next: inspect the newest run; do not substitute an older complete run.",
        ]
    )


def _validate_record(record: Any, run_directory: Path, issue_folder: Path) -> datetime:
    if not isinstance(record, dict):
        raise ValidationError("run record is not an object")
    required = {
        "version",
        "run_id",
        "created_at",
        "repository",
        "issue_folder",
        "run_directory",
        "state",
        "phase",
        "current_provider",
        "providers",
        "freeze_sha256",
        "verdict",
        "artifact",
        "artifact_sha256",
        "blocker",
        "next_action",
        "verification_gaps",
    }
    missing = sorted(required - set(record))
    if missing:
        raise ValidationError(f"run record missing fields: {', '.join(missing)}")
    for field in ("run_id", "created_at", "repository", "issue_folder", "run_directory"):
        if not isinstance(record[field], str):
            raise ValidationError(f"run record {field} is not a string")
    if record["run_id"] != run_directory.name.removeprefix("run-"):
        raise ValidationError("run record identity does not match its directory")
    if Path(record["issue_folder"]).resolve() != issue_folder:
        raise ValidationError("run record issue does not match its directory")
    if Path(record["run_directory"]).resolve() != run_directory.resolve():
        raise ValidationError("run record storage does not match its directory")

    try:
        created = datetime.fromisoformat(record["created_at"])
    except ValueError as error:
        raise ValidationError("run record created_at is not ISO-8601") from error
    if created.tzinfo is None:
        raise ValidationError("run record created_at must include a timezone")
    if record["version"] != 1 or isinstance(record["version"], bool):
        raise ValidationError("unsupported run record version")
    if not isinstance(record["state"], str) or record["state"] not in {
        "active",
        "blocked",
        "complete",
    }:
        raise ValidationError("invalid run state")
    if not isinstance(record["phase"], str) or record["phase"] not in {
        "preparing",
        "reviewing",
        "publishing",
        "blocked",
        "complete",
    }:
        raise ValidationError("invalid run phase")
    if record["current_provider"] is not None and (
        not isinstance(record["current_provider"], str)
        or record["current_provider"] not in _PROVIDER_NAMES
    ):
        raise ValidationError("invalid current provider")
    if record["verdict"] is not None and (
        not isinstance(record["verdict"], str) or record["verdict"] not in _VERDICTS
    ):
        raise ValidationError("invalid run verdict")
    if record["blocker"] is not None and not isinstance(record["blocker"], str):
        raise ValidationError("run blocker must be a string or null")
    if not isinstance(record["next_action"], str):
        raise ValidationError("run next_action must be a string")
    if (
        not isinstance(record["verification_gaps"], int)
        or isinstance(record["verification_gaps"], bool)
        or record["verification_gaps"] < 0
    ):
        raise ValidationError("verification_gaps must be a nonnegative integer")
    for field in ("freeze_sha256", "artifact", "artifact_sha256"):
        if record[field] is not None and not isinstance(record[field], str):
            raise ValidationError(f"run record {field} must be a string or null")

    providers = record["providers"]
    if not isinstance(providers, dict) or set(providers) != _PROVIDER_NAMES:
        raise ValidationError("run record must contain exactly three provider slots")
    for name, slot in providers.items():
        status = slot.get("status") if isinstance(slot, dict) else None
        if not isinstance(status, str) or status not in {
            "pending",
            "running",
            "completed",
            "failed",
        }:
            raise ValidationError(f"run record provider {name} has an invalid status")
        if slot.get("sha256") is not None and not isinstance(slot["sha256"], str):
            raise ValidationError(f"run record provider {name} digest is not a string")

    if record["state"] == "complete":
        if record["phase"] != "complete" or record["verdict"] not in _VERDICTS:
            raise ValidationError("complete run has inconsistent phase or verdict")
        if record["current_provider"] is not None:
            raise ValidationError("complete run has a current provider")
        if record["blocker"] is not None:
            raise ValidationError("complete run has a blocker")
        repository = Path(record["repository"]).resolve()
        try:
            issue_folder.relative_to(repository)
        except ValueError as error:
            raise ValidationError("complete run issue is outside its repository") from error
        expected_run = issue_folder / "round-reviews" / f"run-{record['run_id']}"
        if run_directory.resolve() != expected_run:
            raise ValidationError("complete run has an unexpected run directory")
        if any(slot["status"] != "completed" for slot in providers.values()):
            raise ValidationError("complete run has an incomplete provider")
        if not isinstance(record["artifact"], str) or not isinstance(
            record["artifact_sha256"], str
        ):
            raise ValidationError("complete run has no artifact identity")
    elif record["state"] == "blocked" and record["phase"] != "blocked":
        raise ValidationError("blocked run has a non-blocked phase")
    elif record["state"] == "active" and record["phase"] in {"blocked", "complete"}:
        raise ValidationError("active run has a terminal phase")
    return created


def _render_record(record: dict[str, Any]) -> str:
    integrity_errors = _integrity_errors(record) if record["state"] == "complete" else []
    artifact_valid = record["state"] == "complete" and not integrity_errors
    verdict = record["verdict"] if artifact_valid else "UNPUBLISHED"
    blocker = record["blocker"]
    if integrity_errors:
        blocker = "; ".join(integrity_errors)
    providers = " ".join(
        f"{name}={record['providers'][name]['status']}" for name in ("codex", "claude", "kimi")
    )
    lines = [
        f"Issue: {record['issue_folder']}",
        f"Run: {record['run_id']}",
        f"Phase: {record['phase']}",
        f"Providers: {providers}",
        f"Verdict: {verdict}",
        f"Verification gaps: {record['verification_gaps']}",
        f"Blocker: {blocker or 'none'}",
        f"Next: {record['next_action']}",
    ]
    lines.append(f"Artifact: {record['artifact']}" if artifact_valid else "Artifact: UNPUBLISHED")
    return "\n".join(lines)


def _integrity_errors(record: dict[str, Any]) -> list[str]:
    run_directory = Path(record["run_directory"]).resolve()
    errors = []
    artifact = Path(record["artifact"]).resolve()
    if (
        artifact != run_directory / "review.md"
        or not artifact.is_file()
        or _digest(artifact) != record["artifact_sha256"]
    ):
        errors.append("published artifact is missing or does not match its recorded digest")
    freeze = run_directory / "freeze.json"
    if not freeze.is_file() or _digest(freeze) != record["freeze_sha256"]:
        errors.append("freeze digest mismatch")
    for provider, slot in record["providers"].items():
        slot_path = run_directory / "slots" / f"{provider}.json"
        if not slot_path.is_file() or _digest(slot_path) != slot["sha256"]:
            errors.append(f"{provider} slot digest mismatch")
    return errors


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def status_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="agent-flow status")
    parser.add_argument("issue_folder", type=Path)
    args = parser.parse_args(argv)
    try:
        print(render_run_status(args.issue_folder))
    except AgentFlowError as error:
        parser.exit(status=1, message=f"agent-flow: {error}\n")
    return 0
