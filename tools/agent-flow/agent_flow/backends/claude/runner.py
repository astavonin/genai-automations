"""Claude Code headless backend."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ...contracts import ImplementationRequest, ReviewRequest
from ...evidence import EvidencePlan, evidence_prompt, prepare_review_evidence
from ...exceptions import WorkflowViolationError
from ...invocation import PreparedInvocation
from ...markdown_parser import parse_implementation_request, parse_review_request
from ...output_paths import resolve_output_override
from ...processes import MAX_CAPTURE_BYTES, terminate_process_group
from ...progress import ProgressConfig, ProgressReporter
from ...prompting import build_implementation_prompt, build_review_prompt, load_schema
from ...workflow import run_implementation as _run_implementation
from ...workflow import run_review as _run_review
from ...workflow import resolve_progress_dir as _resolve_progress_dir


class ClaudeBackend:
    name = "claude-flow"
    exec_phase = "claude_exec"
    display_name = "Claude"

    def __init__(
        self,
        model: str | None = None,
        total_timeout: float = 3600,
        idle_timeout: float | None = None,
        shutdown_grace: float = 5,
    ) -> None:
        self.model = model
        self.total_timeout = total_timeout
        self.idle_timeout = idle_timeout
        self.shutdown_grace = shutdown_grace

    def prepare_implementation(self, request: ImplementationRequest) -> PreparedInvocation:
        return PreparedInvocation.transient(
            "implement",
            request.repository,
            build_implementation_prompt(request, "claude-flow"),
        )

    def prepare_review(self, request: ReviewRequest) -> PreparedInvocation:
        run_directory = Path(tempfile.mkdtemp(prefix="claude-flow-"))
        try:
            plan = prepare_review_evidence(request, run_directory)
            prompt = "\n\n".join(
                [build_review_prompt(request, "claude-flow"), evidence_prompt(plan)]
            )
            return PreparedInvocation(
                mode="review",
                repository=request.repository,
                prompt=prompt,
                cwd=request.repository,
                run_directory=run_directory,
                manifest_path=plan.manifest_path,
                evidence=plan.entries,
                additional_directories=(run_directory,),
            )
        except BaseException:
            shutil.rmtree(run_directory, ignore_errors=True)
            raise

    def prepare_round_review(
        self,
        request: ReviewRequest,
        run_directory: Path,
        plan: EvidencePlan,
        prompt: str,
    ) -> PreparedInvocation:
        return PreparedInvocation(
            mode="review",
            repository=request.repository,
            prompt=prompt,
            cwd=request.repository,
            manifest_path=plan.manifest_path,
            evidence=plan.entries,
            additional_directories=(run_directory,),
        )

    def invoke(
        self,
        prepared: PreparedInvocation,
        reporter: ProgressReporter,
        on_started: Callable[[], None] | None = None,
    ) -> dict[str, Any]:
        if not prepared.prompt.strip():
            raise WorkflowViolationError(
                "claude prompt is empty; no provider process was launched."
            )
        review = prepared.mode == "review"
        argv = [
            "claude",
            "-p",
            "--safe-mode",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence",
            "--output-format",
            "json",
            "--json-schema",
            json.dumps(load_schema(prepared.mode)),
            "--tools",
            "Read,Grep,Glob" if review else "Bash,Read,Grep,Glob,Edit,Write",
            "--permission-mode",
            "dontAsk" if review else "bypassPermissions",
        ]
        for directory in prepared.additional_directories:
            argv.extend(["--add-dir", str(directory)])
        if self.model:
            argv.extend(["--model", self.model])
        with tempfile.TemporaryDirectory(prefix="claude-flow-output-") as temporary:
            stdout_path = Path(temporary) / "stdout.json"
            stderr_path = Path(temporary) / "stderr.txt"
            try:
                with (
                    stdout_path.open("wb") as stdout_file,
                    stderr_path.open("wb") as stderr_file,
                ):
                    process = subprocess.Popen(
                        argv,
                        cwd=prepared.repository,
                        stdin=subprocess.PIPE,
                        stdout=stdout_file,
                        stderr=stderr_file,
                        start_new_session=True,
                    )
                    try:
                        if on_started is not None:
                            on_started()
                        self._drive_process(
                            process, prepared.prompt, stdout_path, stderr_path, reporter
                        )
                        stdout = _read_bounded(stdout_path, reporter)
                        stderr = _read_bounded(stderr_path, reporter)
                        if process.returncode != 0:
                            detail = (stderr or stdout).strip()[-8000:]
                            raise WorkflowViolationError(
                                f"claude failed with exit code {process.returncode}: {detail}"
                            )
                        response = _decode_response(stdout, stderr)
                    finally:
                        _terminate(
                            process,
                            self.shutdown_grace,
                            primary_failed=sys.exc_info()[0] is not None,
                        )
            except OSError as error:
                raise WorkflowViolationError(f"claude failed to start: {error}") from error
        return response

    def _drive_process(
        self,
        process: subprocess.Popen,
        prompt: str,
        stdout_path: Path,
        stderr_path: Path,
        reporter: ProgressReporter,
    ) -> None:
        started = time.monotonic()
        writer_errors: list[OSError] = []
        writer = threading.Thread(
            target=_write_prompt,
            args=(process.stdin, prompt, writer_errors),
            daemon=True,
        )
        writer.start()
        last_activity = started
        previous_size = -1
        while process.poll() is None or writer.is_alive():
            now = time.monotonic()
            if now - started >= self.total_timeout:
                _deadline_failure(reporter, "total", self.total_timeout)
            # Idle enforcement is opt-in for this backend, not merely tuned down.
            # Activity is detected from stdout/stderr file growth, but claude runs
            # with --output-format json and emits a single object at the end, so the
            # captured size stays at zero for the whole run. A default idle timeout
            # therefore kills every review longer than it, regardless of progress.
            # total_timeout is the real bound; raising this number does not help,
            # because there is no signal to measure.
            if self.idle_timeout is not None and now - last_activity >= self.idle_timeout:
                _deadline_failure(reporter, "idle", self.idle_timeout)
            current_size = stdout_path.stat().st_size + stderr_path.stat().st_size
            if current_size > MAX_CAPTURE_BYTES:
                message = f"claude captured output exceeded {MAX_CAPTURE_BYTES} bytes."
                reporter.emit("claude_exec", "failed", message, activity="protocol")
                raise WorkflowViolationError(message)
            if current_size != previous_size:
                previous_size = current_size
                last_activity = now
            time.sleep(0.05)
        if writer_errors:
            raise WorkflowViolationError(f"claude prompt delivery failed: {writer_errors[0]}")


def _write_prompt(stream: Any, prompt: str, errors: list[OSError]) -> None:
    if stream is None:
        errors.append(OSError("claude did not expose an input stream"))
        return
    try:
        stream.write(prompt.encode("utf-8"))
        stream.close()
    except OSError as error:
        errors.append(error)


def _terminate(process: subprocess.Popen, grace: float, primary_failed: bool = False) -> str:
    """Reap the group and return cleanup's own record, so a supervisor kill is visible.

    The record was previously discarded here, which left the operator seeing exit code -15 or
    -9 with nothing stating who sent it -- the exact gap the record exists to close.
    """
    try:
        record = terminate_process_group(process, grace)
        if record:
            print(f"claude-flow: {record}", file=sys.stderr)
        return record
    except Exception as cleanup_error:
        if not primary_failed:
            raise WorkflowViolationError(
                f"claude process cleanup failed: {cleanup_error}"
            ) from cleanup_error
        print(
            f"claude-flow: process cleanup also failed: {cleanup_error}",
            file=sys.stderr,
        )
        return f"cleanup failed: {cleanup_error}"


def _deadline_failure(reporter: ProgressReporter, kind: str, timeout: float) -> None:
    message = f"claude {kind} timeout after {timeout} seconds."
    reporter.emit("claude_exec", "failed", message, activity="timeout", timeout=timeout)
    raise WorkflowViolationError(message)


def _read_bounded(path: Path, reporter: ProgressReporter) -> str:
    with path.open("rb") as capture:
        payload = capture.read(MAX_CAPTURE_BYTES + 1)
    if len(payload) > MAX_CAPTURE_BYTES:
        message = f"claude captured output exceeded {MAX_CAPTURE_BYTES} bytes."
        reporter.emit("claude_exec", "failed", message, activity="protocol")
        raise WorkflowViolationError(message)
    return payload.decode("utf-8", errors="replace")


def _decode_response(stdout: str, stderr: str) -> dict[str, Any]:
    try:
        envelope = json.loads(stdout)
    except json.JSONDecodeError as error:
        raise WorkflowViolationError(
            f"claude returned invalid JSON envelope: {(stderr or stdout).strip()[-500:]}"
        ) from error
    if not isinstance(envelope, dict):
        raise WorkflowViolationError("claude returned a non-object JSON envelope.")
    if envelope.get("is_error") is True:
        raise WorkflowViolationError(
            f"claude reported an error: {envelope.get('result', envelope)}"
        )
    structured = envelope.get("structured_output")
    if structured is not None:
        if not isinstance(structured, dict):
            raise WorkflowViolationError("claude structured_output must be an object.")
        return structured
    result = envelope.get("result")
    if not isinstance(result, str):
        raise WorkflowViolationError("claude completed without producing a final response.")
    try:
        parsed = json.loads(result)
    except json.JSONDecodeError as error:
        raise WorkflowViolationError("claude returned invalid JSON output.") from error
    if not isinstance(parsed, dict):
        raise WorkflowViolationError("claude returned a non-object JSON response.")
    return parsed


def run_implementation(
    request_path: Path | ImplementationRequest,
    progress_config: ProgressConfig | None = None,
    output_path: Path | None = None,
    model: str | None = None,
    total_timeout: float = 3600,
    idle_timeout: float | None = None,
) -> Path:
    request = (
        parse_implementation_request(request_path)
        if isinstance(request_path, Path)
        else request_path
    )
    destination = output_path or request.request_path.with_name(
        f"{request.request_path.stem}.claude-implementation-output.md"
    )
    config = progress_config or ProgressConfig(namespace="claude-flow")
    return _run_implementation(
        request,
        ClaudeBackend(model, total_timeout, idle_timeout),
        config,
        destination,
    )


def run_review(
    request_path: Path | ReviewRequest,
    progress_config: ProgressConfig | None = None,
    output_path: Path | None = None,
    model: str | None = None,
    total_timeout: float = 3600,
    idle_timeout: float | None = None,
) -> Path:
    request = parse_review_request(request_path) if isinstance(request_path, Path) else request_path
    destination = output_path or default_review_output(request)
    config = progress_config or ProgressConfig(namespace="claude-flow")
    return _run_review(
        request,
        ClaudeBackend(model, total_timeout, idle_timeout),
        destination,
        config,
    )


def default_review_output(request: ReviewRequest) -> Path:
    requested = request.output_path
    name = requested.name
    if "codex" in name:
        name = name.replace("codex", "claude")
    elif "kimi" in name:
        name = name.replace("kimi", "claude")
    else:
        name = f"{requested.stem}.claude{requested.suffix}"
    return requested.with_name(name)


def resolve_progress_dir(request_path: Path) -> Path:
    return _resolve_progress_dir(request_path, "claude-flow")


__all__ = [
    "ClaudeBackend",
    "default_review_output",
    "resolve_output_override",
    "resolve_progress_dir",
    "run_implementation",
    "run_review",
]
