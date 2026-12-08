"""One fresh, sequential three-provider review run."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import tempfile
import uuid
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, cast

from .artifacts import publish_text
from .backends.claude.runner import ClaudeBackend
from .backends.codex.runner import CodexBackend
from .backends.kimi.runner import KimiBackend
from .contracts import ReviewRequest, RoundRequest
from .evidence import EvidencePlan, evidence_prompt, prepare_review_evidence
from .exceptions import AgentFlowError, ValidationError, WorkflowViolationError
from .invocation import PreparedInvocation
from .markdown_parser import parse_round_request
from .output import render_review_output, validate_response
from .progress import PROGRESS_MODES, ProgressConfig, ProgressMode, ProgressReporter
from .prompting import build_review_prompt, schema_prompt

PROVIDERS = ("codex", "claude", "kimi")
REQUEST_PREPARATION = (
    "Request preparation: copy "
    "platforms/claude/skills/workflows/planning/REVIEW-REQUEST-TEMPLATE.md, fill its placeholders, "
    "add a repository-relative **Issue Folder:** field, and retain a nonempty Evidence fence. "
    "See tools/agent-flow/README.md#neutral-three-provider-review."
)


class RoundBackend(Protocol):
    def prepare_round_review(
        self,
        request: ReviewRequest,
        run_directory: Path,
        plan: EvidencePlan,
        prompt: str,
    ) -> PreparedInvocation: ...

    def invoke(
        self,
        prepared: PreparedInvocation,
        reporter: ProgressReporter,
        on_started: Callable[[], None] | None = None,
    ) -> dict[str, Any]: ...


def run_round_review(
    request_path: Path | RoundRequest,
    progress_config: ProgressConfig | None = None,
) -> Path:
    round_request = (
        parse_round_request(request_path) if isinstance(request_path, Path) else request_path
    )
    request = round_request.review
    config = progress_config or ProgressConfig(
        mode="plain", log_enabled=True, namespace="agent-flow"
    )
    run_id = str(uuid.uuid4())
    run_directory = round_request.issue_folder / "round-reviews" / f"run-{run_id}"
    before = _repository_inventory(request.repository, run_directory)
    run_directory.mkdir(parents=True, exist_ok=False)
    slot_directory = Path(tempfile.mkdtemp(prefix="agent-flow-slots-"))
    record = _new_record(round_request, run_id, run_directory)
    _write_record(run_directory, record)
    current_provider: str | None = None
    previous_sigterm = _install_sigterm_handler()
    try:
        shutil.copyfile(request.request_path, run_directory / "request.md")
        plan = prepare_review_evidence(request, run_directory)
        prompt = "\n\n".join(
            [
                build_review_prompt(request, "agent-flow"),
                schema_prompt("review"),
                "Do not read other provider outputs or other review runs; use only the request and staged evidence.",
                evidence_prompt(plan),
            ]
        )
        (run_directory / "prompt.md").write_text(prompt, encoding="utf-8")
        frozen = _frozen_inventory(run_directory)
        publish_text(run_directory / "freeze.json", _json(frozen))
        record["freeze_sha256"] = _file_digest(run_directory / "freeze.json")
        _write_record(run_directory, record)

        results: dict[str, dict[str, Any]] = {}
        for provider, backend in _provider_backends(run_directory):
            _verify_frozen(run_directory, frozen)
            current_provider = provider
            record["phase"] = "reviewing"
            record["current_provider"] = provider
            record["providers"][provider]["status"] = "running"
            _write_record(run_directory, record)
            reporter = ProgressReporter(
                "review",
                request.repository,
                replace(
                    config,
                    namespace=f"agent-flow-{provider}",
                    state_home=run_directory / "progress",
                ),
            )
            prepared = backend.prepare_round_review(request, run_directory, plan, prompt)
            raw = backend.invoke(prepared, reporter)
            slot = slot_directory / f"{provider}.json"
            publish_text(slot, _json(raw))
            record["providers"][provider]["sha256"] = _file_digest(slot)
            results[provider] = validate_response("review", raw)
            record["providers"][provider]["status"] = "completed"
            _write_record(run_directory, record)
            _reject_repository_writes(request.repository, before, run_directory)

        _verify_frozen(run_directory, frozen)
        _reject_repository_writes(request.repository, before, run_directory)
        _retain_slots(slot_directory, run_directory)
        record["phase"] = "publishing"
        record["current_provider"] = None
        _write_record(run_directory, record)
        verdict = _verdict(results)
        artifact = run_directory / "review.md"
        publish_text(artifact, _render_artifact(run_id, verdict, results))
        record["state"] = "complete"
        record["phase"] = "complete"
        record["verdict"] = verdict
        record["artifact"] = str(artifact)
        record["artifact_sha256"] = _file_digest(artifact)
        record["verification_gaps"] = sum(
            len(result["verification_gaps"]) for result in results.values()
        )
        record["next_action"] = "Run findings quorum; the runtime verdict is not approval."
        _write_record(run_directory, record)
        return artifact
    except BaseException as error:
        _retain_slots(slot_directory, run_directory)
        if (
            current_provider is not None
            and record["providers"][current_provider]["status"] == "running"
        ):
            record["providers"][current_provider]["status"] = "failed"
        record["state"] = "blocked"
        record["phase"] = "blocked"
        record["current_provider"] = None
        record["blocker"] = str(error)
        record["next_action"] = "Inspect the blocker, correct its cause, then create a fresh run."
        _write_record(run_directory, record)
        raise
    finally:
        signal.signal(signal.SIGTERM, previous_sigterm)
        shutil.rmtree(slot_directory, ignore_errors=True)


def _install_sigterm_handler() -> Any:
    def handle_sigterm(signum: int, frame: Any) -> None:
        raise WorkflowViolationError("agent-flow received SIGTERM; the run was blocked.")

    return signal.signal(signal.SIGTERM, handle_sigterm)


def _retain_slots(slot_directory: Path, run_directory: Path) -> None:
    for source in slot_directory.glob("*.json"):
        destination = run_directory / "slots" / source.name
        publish_text(destination, source.read_text(encoding="utf-8"))


def _provider_backends(run_directory: Path) -> Iterator[tuple[str, RoundBackend]]:
    yield "codex", CodexBackend()
    yield "claude", ClaudeBackend()
    yield "kimi", KimiBackend(state_home=run_directory / "progress")


def _new_record(request: RoundRequest, run_id: str, run_directory: Path) -> dict[str, Any]:
    return {
        "version": 1,
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(),
        "repository": str(request.review.repository),
        "issue_folder": str(request.issue_folder),
        "run_directory": str(run_directory),
        "state": "active",
        "phase": "preparing",
        "current_provider": None,
        "providers": {provider: {"status": "pending", "sha256": None} for provider in PROVIDERS},
        "freeze_sha256": None,
        "verdict": None,
        "artifact": None,
        "artifact_sha256": None,
        "verification_gaps": 0,
        "blocker": None,
        "next_action": "Complete the three provider slots.",
    }


def _write_record(run_directory: Path, record: dict[str, Any]) -> None:
    publish_text(run_directory / "run.json", _json(record))


def _json(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def _frozen_inventory(run_directory: Path) -> dict[str, dict[str, str]]:
    roots = [
        run_directory / "request.md",
        run_directory / "prompt.md",
        run_directory / "evidence-manifest.json",
        run_directory / "evidence",
    ]
    inventory: dict[str, dict[str, str]] = {}
    for root in roots:
        paths = [root, *root.rglob("*")] if root.is_dir() else [root]
        for path in paths:
            relative = path.relative_to(run_directory).as_posix()
            if path.is_symlink():
                inventory[relative] = {"type": "symlink", "target": os.readlink(path)}
            elif path.is_dir():
                inventory[relative] = {"type": "directory"}
            elif path.is_file():
                inventory[relative] = {"type": "file", "sha256": _file_digest(path)}
            else:
                raise WorkflowViolationError(f"Unsupported review evidence type: {path}")
    return inventory


def _verify_frozen(run_directory: Path, expected: dict[str, dict[str, str]]) -> None:
    if _frozen_inventory(run_directory) != expected:
        raise WorkflowViolationError(
            "Review evidence changed during the run; correct the mutation and create a fresh run."
        )


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _repository_inventory(repository: Path, run_directory: Path) -> dict[str, dict[str, str]]:
    repository = repository.resolve()
    run_root = run_directory.resolve()
    inventory: dict[str, dict[str, str]] = {}
    for root, directories, files in os.walk(repository, topdown=True, followlinks=False):
        root_path = Path(root)
        if root_path == repository and ".git" in directories:
            directories.remove(".git")
        directories[:] = [
            name
            for name in directories
            if (root_path / name).is_symlink()
            or (
                run_root != (root_path / name).resolve()
                and run_root not in (root_path / name).resolve().parents
            )
        ]
        for name in [*directories, *files]:
            path = root_path / name
            if not path.is_symlink() and path.resolve() == run_root.parent:
                continue
            relative = path.relative_to(repository).as_posix()
            if path.is_symlink():
                inventory[relative] = {"type": "symlink", "target": os.readlink(path)}
            elif path.is_dir():
                inventory[relative] = {"type": "directory"}
            elif path.is_file():
                inventory[relative] = {"type": "file", "sha256": _file_digest(path)}
            else:
                inventory[relative] = {"type": "special"}
    return inventory


def _reject_repository_writes(
    repository: Path,
    before: dict[str, dict[str, str]],
    run_directory: Path,
) -> None:
    after = _repository_inventory(repository, run_directory)
    changed = sorted(
        path for path in set(before) | set(after) if before.get(path) != after.get(path)
    )
    if changed:
        names = ", ".join(changed[:10])
        raise WorkflowViolationError(
            f"The live repository changed outside the active run directory: {names}"
        )


def _verdict(results: dict[str, dict[str, Any]]) -> str:
    severities = {
        finding["severity"].strip().casefold()
        for result in results.values()
        for finding in result["findings"]
    }
    if "critical" in severities:
        return "REJECTED"
    if severities - {"low"}:
        return "CHANGES REQUESTED"
    if any(result["final_status"] != "APPROVE" for result in results.values()):
        return "CHANGES REQUESTED"
    return "COMPLETE"


def _render_artifact(run_id: str, verdict: str, results: dict[str, dict[str, Any]]) -> str:
    lines = ["# Three-Provider Review", "", f"Run: {run_id}", "", f"**Verdict:** `{verdict}`"]
    for provider in PROVIDERS:
        section = render_review_output(results[provider]).splitlines()
        heading = f"## {provider.title()}"
        body = [f"#{line}" if line.startswith("## ") else line for line in section[1:]]
        lines.extend(["", heading, *body])
    lines.append("")
    return "\n".join(lines)


def review_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="agent-flow review")
    parser.add_argument("--progress", choices=PROGRESS_MODES, default="plain")
    parser.add_argument("--no-progress-log", action="store_true")
    parser.add_argument("request", type=Path)
    args = parser.parse_args(argv)
    config = ProgressConfig(
        mode=cast(ProgressMode, args.progress),
        log_enabled=not args.no_progress_log,
        namespace="agent-flow",
    )
    try:
        request = parse_round_request(args.request)
    except ValidationError as error:
        parser.exit(status=1, message=f"agent-flow: {error}\n{REQUEST_PREPARATION}\n")
    try:
        artifact = run_round_review(request, config)
    except AgentFlowError as error:
        parser.exit(status=1, message=f"agent-flow: {error}\n")
    print(artifact)
    return 0
