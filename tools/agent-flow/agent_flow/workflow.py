"""Shared implementation and review lifecycle."""

from __future__ import annotations

import json

from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from .artifacts import publish_text
from .contracts import ImplementationRequest, ReviewRequest
from .exceptions import ValidationError, WorkflowViolationError
from .invocation import PreparedInvocation
from .markdown_parser import (
    parse_implementation_request,
    parse_review_request,
    request_title,
)
from .output import (
    render_implementation_output,
    render_review_output,
    validate_response,
)
from .progress import ProgressConfig, ProgressReporter, repository_state_dir
from .repository import (
    ReviewLease,
    changed_paths,
    snapshot_repository,
    warn_review_changes,
    write_review_change_trace,
)


class Backend(Protocol):
    name: str
    display_name: str
    exec_phase: str

    def prepare_implementation(
        self, request: ImplementationRequest
    ) -> PreparedInvocation: ...

    def prepare_review(self, request: ReviewRequest) -> PreparedInvocation: ...

    def invoke(
        self,
        prepared: PreparedInvocation,
        reporter: ProgressReporter,
        on_started: Callable[[], None] | None = None,
    ) -> dict: ...


MAX_RESPONSE_ATTEMPTS = 2


def _invoke_validated(
    backend: Backend,
    prepared: PreparedInvocation,
    reporter: ProgressReporter,
    on_started: Callable[[], None],
    mode: str,
) -> dict:
    """Invoke the backend and validate its response, retrying once on schema failure.

    Only the Claude backend gets schema enforcement from its own CLI
    (``--json-schema``). ``kimi`` has no equivalent flag, so there the schema is
    advisory and one dropped field fails the whole run: a smoke test lost a
    review to ``requirement_coverage[0] is missing required field 'notes'``. One
    retry costs one invocation and turns an intermittent omission into a
    recoverable one.

    The rejected payload is retained either way. Without it a schema failure
    reports only the first missing field name, which cannot distinguish model
    drift from a schema that is too strict.
    """
    for attempt in range(1, MAX_RESPONSE_ATTEMPTS + 1):
        raw = backend.invoke(prepared, reporter, on_started=on_started)
        try:
            return validate_response(mode, raw)
        except WorkflowViolationError as error:
            record = _retain_rejected_payload(reporter, mode, attempt, raw, error)
            final = attempt == MAX_RESPONSE_ATTEMPTS
            reporter.emit(
                backend.exec_phase,
                "failed" if final else "running",
                f"{backend.display_name} response failed schema validation "
                f"(attempt {attempt}/{MAX_RESPONSE_ATTEMPTS}): {error}",
                rejected_payload=str(record),
            )
            if final:
                raise WorkflowViolationError(
                    f"{backend.display_name} response failed schema validation after "
                    f"{MAX_RESPONSE_ATTEMPTS} attempts: {error} "
                    f"Rejected payload retained at {record}."
                ) from error
    raise AssertionError("unreachable")


def _retain_rejected_payload(
    reporter: ProgressReporter,
    mode: str,
    attempt: int,
    raw: object,
    error: Exception,
) -> Path:
    directory = repository_state_dir(
        reporter.repository, reporter.state_home, reporter.namespace
    )
    record = directory / f"{reporter.run_id}-rejected-{mode}-{attempt}.json"
    try:
        payload = json.dumps(raw, indent=2, default=str)
    except (TypeError, ValueError):
        payload = repr(raw)
    publish_text(record, f"// schema rejection: {error}\n{payload}\n")
    return record


def run_implementation(
    request_path: Path | ImplementationRequest,
    backend: Backend,
    progress_config: ProgressConfig | None = None,
    output_path: Path | None = None,
) -> Path:
    request = (
        parse_implementation_request(request_path)
        if isinstance(request_path, Path)
        else request_path
    )
    config = progress_config or ProgressConfig(namespace=backend.name)
    reporter = ProgressReporter("implement", request.repository, config)
    try:
        reporter.emit("request_parse", "succeeded", "Parsed implementation request")
        ensure_repository(request.repository)
        prepared = backend.prepare_implementation(request)
        with prepared:
            reporter.emit(
                backend.exec_phase,
                "started",
                f"Starting {backend.display_name} implementation",
            )
            result = backend.invoke(prepared, reporter)
            result = validate_response("implement", result)
            reporter.emit(
                backend.exec_phase,
                "succeeded",
                f"{backend.display_name} implementation completed",
            )
        destination = output_path or request.output_path
        reporter.emit("output_write", "running", "Writing implementation output")
        publish_text(destination, render_implementation_output(result))
        reporter.emit(
            "output_write",
            "succeeded",
            "Wrote implementation output",
            output_file=str(destination.resolve()),
        )
        reporter.emit(
            "workflow_complete", "succeeded", "Implementation workflow completed"
        )
        return destination
    except Exception:
        reporter.emit("workflow_failed", "failed", "Implementation workflow failed")
        raise


def run_review(
    request_path: Path | ReviewRequest,
    backend: Backend,
    output_path: Path,
    progress_config: ProgressConfig | None = None,
) -> Path:
    request = (
        parse_review_request(request_path)
        if isinstance(request_path, Path)
        else request_path
    )
    config = progress_config or ProgressConfig(namespace=backend.name)
    reporter = ProgressReporter("review", request.repository, config)
    try:
        reporter.emit("request_parse", "succeeded", "Parsed review request")
        ensure_repository(request.repository)
        with ReviewLease(request.repository, output_path, config.state_home) as lease:
            reporter.emit("repository_snapshot", "running", "Snapshotting repository")
            before = snapshot_repository(request.repository)
            reporter.emit(
                "repository_snapshot", "succeeded", "Repository snapshot captured"
            )
            prepared = backend.prepare_review(request)
            with prepared:
                output_path.parent.mkdir(parents=True, exist_ok=True)
                reporter.emit(
                    backend.exec_phase,
                    "started",
                    f"Starting {backend.display_name} review",
                )
                result = _invoke_validated(
                    backend,
                    prepared,
                    reporter,
                    lambda: output_path.unlink(missing_ok=True),
                    "review",
                )
                reporter.emit(
                    backend.exec_phase,
                    "succeeded",
                    f"{backend.display_name} review completed",
                )
            after_agent = snapshot_repository(request.repository)
            reporter.emit("output_write", "running", "Writing review output")
            publish_text(
                output_path,
                render_review_output(result),
                register_path=lease.register,
            )
            reporter.emit(
                "output_write",
                "succeeded",
                "Wrote review output",
                output_file=str(output_path.resolve()),
            )
            reporter.emit("repository_check", "running", "Checking repository changes")
            final = snapshot_repository(request.repository)
            allowed = lease.allowed_paths()
            changed_during_agent = changed_paths(before, after_agent) - allowed
            changed = changed_paths(before, final)
            unexpected = sorted(path for path in changed if path not in allowed)
            if unexpected:
                trace = write_review_change_trace(
                    request.repository,
                    output_path,
                    changed_during_agent,
                    unexpected,
                    reporter.state_home,
                )
                reporter.emit(
                    "repository_check",
                    "warning",
                    "Repository changed outside Output File",
                    changed_paths=len(unexpected),
                    trace=str(trace),
                )
                warn_review_changes(backend.name, request.repository, unexpected, trace)
            else:
                reporter.emit(
                    "repository_check",
                    "succeeded",
                    "Repository unchanged outside Output File",
                )
            reporter.emit("workflow_complete", "succeeded", "Review workflow completed")
            return output_path
    except Exception:
        reporter.emit("workflow_failed", "failed", "Review workflow failed")
        raise


def ensure_repository(path: Path) -> None:
    if not path.exists():
        raise ValidationError(f"Repository does not exist: {path}")
    if not path.is_dir():
        raise ValidationError(f"Repository path is not a directory: {path}")


def resolve_progress_dir(request_path: Path, namespace: str) -> Path:
    title = request_title(request_path)
    if title.startswith("Design"):
        repository = parse_implementation_request(request_path).repository
    elif title.startswith("Review Request"):
        repository = parse_review_request(request_path).repository
    else:
        raise ValidationError(
            "Request must start with a Design or Review Request heading to resolve a progress "
            f"directory; found: {title!r}"
        )
    return repository_state_dir(repository, namespace=namespace)
