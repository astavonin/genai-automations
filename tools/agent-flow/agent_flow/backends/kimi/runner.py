"""Kimi headless invocation and workflow wrappers."""

from __future__ import annotations

import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import time
from collections import deque
from collections.abc import Callable
from importlib import resources
from pathlib import Path
from typing import Any, NoReturn

from ...contracts import ReviewRequest
from ...evidence import EvidencePlan
from ...exceptions import WorkflowViolationError
from ...invocation import PreparedInvocation
from ...markdown_parser import parse_review_request
from ...output_paths import resolve_output_override
from ...progress import ProgressConfig, ProgressReporter
from ...processes import terminate_process_group
from ...prompting import build_review_prompt, schema_prompt
from ...workflow import run_review as _run_review
from ...workflow import resolve_progress_dir as _resolve_progress_dir
from .environment import (
    prepare_environment,
    resolve_kimi_binary,
    resolve_kimi_home,
    validate_kimi_setup,
)
from .evidence import evidence_prompt, prepare_review_evidence

MAX_DIAGNOSTIC_LINES = 20
MAX_DIAGNOSTIC_CHARS = 500
MAX_PENDING_RECORD_BYTES = 1024 * 1024

__all__ = [
    "KimiBackend",
    "default_review_output",
    "login",
    "resolve_output_override",
    "resolve_progress_dir",
    "run_review",
]


class KimiBackend:
    name = "kimi-flow"
    exec_phase = "kimi_exec"
    display_name = "Kimi"

    def __init__(
        self,
        model: str | None = None,
        total_timeout: float = 3600,
        idle_timeout: float | None = None,
        shutdown_grace: float = 5,
        state_home: Path | None = None,
    ) -> None:
        self.model = model
        self.total_timeout = total_timeout
        self.idle_timeout = idle_timeout
        self.shutdown_grace = shutdown_grace
        self.home = resolve_kimi_home()
        self.state_home = state_home

    def prepare_review(self, request: ReviewRequest) -> PreparedInvocation:
        validate_kimi_setup(self.home, self.model)
        run_directory = Path(tempfile.mkdtemp(prefix="kimi-flow-"))
        try:
            plan = prepare_review_evidence(request, run_directory)
            prompt = "\n\n".join(
                [
                    build_review_prompt(request, "kimi-flow"),
                    schema_prompt("review"),
                    evidence_prompt(plan),
                ]
            )
            return self._prepare(
                request.repository,
                "review",
                prompt,
                run_directory=run_directory,
                evidence=plan.entries,
                manifest_path=plan.manifest_path,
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
        validate_kimi_setup(self.home, self.model)
        return self._prepare(
            request.repository,
            "review",
            prompt,
            run_directory=run_directory,
            evidence=plan.entries,
            manifest_path=plan.manifest_path,
            cleanup_on_close=False,
        )

    def _prepare(
        self,
        repository: Path,
        mode: str,
        prompt: str,
        run_directory: Path | None = None,
        evidence: tuple = (),
        manifest_path: Path | None = None,
        cleanup_on_close: bool = True,
    ) -> PreparedInvocation:
        owned = run_directory is None
        run_directory = run_directory or Path(tempfile.mkdtemp(prefix="kimi-flow-"))
        try:
            prompt_path = run_directory / "authoritative-prompt.md"
            prompt_path.write_text(prompt, encoding="utf-8")
            if manifest_path is None:
                manifest_path = run_directory / "evidence-manifest.json"
                manifest_path.write_text(
                    json.dumps({"mode": mode, "repository": str(repository), "entries": []}) + "\n",
                    encoding="utf-8",
                )
            profile = run_directory / "agent.md"
            skills = run_directory / "skills"
            _copy_resources(mode, profile, skills)
            bootstrap = (
                f"Read the authoritative task at {prompt_path} and execute it exactly. "
                "Return only the final JSON object required by that task."
            )
            argv = [
                resolve_kimi_binary(),
                "--prompt",
                bootstrap,
                "--output-format",
                "stream-json",
                "--agent-file",
                str(profile),
                "--skills-dir",
                str(skills),
                "--add-dir",
                str(run_directory),
            ]
            if self.model:
                argv.extend(["--model", self.model])
            environment = prepare_environment(
                self.home,
                mode,
                argv,
                repository,
                repository,
                self.state_home,
                (run_directory,),
            )
            return PreparedInvocation(
                mode=mode,
                repository=repository,
                prompt=prompt,
                argv=tuple(argv),
                cwd=repository,
                run_directory=run_directory if cleanup_on_close else None,
                prompt_path=prompt_path,
                manifest_path=manifest_path,
                evidence=evidence,
                additional_directories=(run_directory,),
                environment=environment,
            )
        except BaseException:
            if owned:
                shutil.rmtree(run_directory, ignore_errors=True)
            raise

    def invoke(
        self,
        prepared: PreparedInvocation,
        reporter: ProgressReporter,
        on_started: Callable[[], None] | None = None,
    ) -> dict[str, Any]:
        try:
            process = subprocess.Popen(
                list(prepared.argv),
                cwd=prepared.cwd,
                env=prepared.environment,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                bufsize=0,
                start_new_session=True,
            )
        except OSError as error:
            raise WorkflowViolationError(f"kimi failed to start: {error}") from error
        try:
            if process.stdout is None:
                raise WorkflowViolationError("kimi did not expose an output stream.")
            if on_started is not None:
                on_started()
            candidate, diagnostics = _stream_process(
                process,
                reporter,
                self.total_timeout,
                self.idle_timeout,
                self.shutdown_grace,
            )
            if process.returncode != 0:
                detail = ": " + "\n".join(diagnostics) if diagnostics else ""
                raise WorkflowViolationError(
                    f"kimi failed with exit code {process.returncode}{detail}"
                )
            if candidate is None:
                raise WorkflowViolationError("kimi completed without producing a final response.")
            try:
                result = json.loads(candidate)
            except json.JSONDecodeError as error:
                raise WorkflowViolationError("kimi returned invalid JSON output.") from error
            if not isinstance(result, dict):
                raise WorkflowViolationError("kimi returned a non-object JSON response.")
            return result
        finally:
            _terminate(
                process,
                self.shutdown_grace,
                primary_failed=sys.exc_info()[0] is not None,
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
    config = progress_config or ProgressConfig(namespace="kimi-flow")
    backend = KimiBackend(model, total_timeout, idle_timeout, state_home=config.state_home)
    return _run_review(request, backend, destination, config)


def default_review_output(request: ReviewRequest) -> Path:
    requested = request.output_path
    name = requested.name
    if "codex" in name:
        name = name.replace("codex", "kimi")
    else:
        name = f"{requested.stem}.kimi{requested.suffix}"
    return requested.with_name(name)


def resolve_progress_dir(request_path: Path) -> Path:
    return _resolve_progress_dir(request_path, "kimi-flow")


def login() -> int:
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise WorkflowViolationError(
            "kimi login requires an interactive terminal; run `kimi-flow login` "
            "directly in your terminal rather than through a headless supervisor."
        )
    home = resolve_kimi_home()
    home.mkdir(parents=True, exist_ok=True)
    cwd = home.parent
    argv = [resolve_kimi_binary(), "login"]
    environment = prepare_environment(home, "login", argv, cwd, None)
    try:
        process = subprocess.Popen(argv, cwd=cwd, env=environment, start_new_session=True)
    except OSError as error:
        raise WorkflowViolationError(f"kimi login failed to start: {error}") from error
    try:
        returncode = process.wait(timeout=600)
    except subprocess.TimeoutExpired as error:
        raise WorkflowViolationError(
            "kimi login timed out after 600 seconds; rerun `kimi-flow login` "
            "in a terminal and complete browser authorization before the deadline."
        ) from error
    finally:
        _terminate(process, 5, primary_failed=sys.exc_info()[0] is not None)
    if returncode == 0:
        validate_kimi_setup(home)
    return returncode


def _copy_resources(mode: str, profile: Path, skills: Path) -> None:
    root = resources.files("agent_flow.backends.kimi.resources")
    profile_name = "reviewer.md"
    with resources.as_file(root.joinpath("agents", profile_name)) as source:
        shutil.copyfile(source, profile)
    with resources.as_file(root.joinpath("skills")) as source:
        shutil.copytree(source, skills)


def _stream_process(
    process: subprocess.Popen,
    reporter: ProgressReporter,
    total_timeout: float,
    idle_timeout: float | None,
    shutdown_grace: float,
) -> tuple[str | None, list[str]]:
    started = time.monotonic()
    last_activity = started
    buffer = b""
    candidate: str | None = None
    diagnostics: deque[str] = deque(maxlen=MAX_DIAGNOSTIC_LINES)
    stream = process.stdout
    if stream is None:
        raise WorkflowViolationError("kimi did not expose an output stream.")
    descriptor = stream.fileno()
    while True:
        now = time.monotonic()
        total_remaining = total_timeout - (now - started)
        # Idle enforcement is opt-in. Kimi streams, so activity is detectable in
        # principle, but `thinking` runs before the first stream event: with
        # effort = "high" a real review is silent well past any useful idle
        # value, and a 300s default killed a healthy review of a 19KB design
        # doc. total_timeout is the bound that holds.
        if idle_timeout is None:
            idle_remaining = total_remaining
        else:
            idle_remaining = idle_timeout - (now - last_activity)
        if total_remaining <= 0:
            _deadline_failure(process, reporter, "total", total_timeout, shutdown_grace)
        if idle_timeout is not None and idle_remaining <= 0:
            _deadline_failure(process, reporter, "idle", idle_timeout, shutdown_grace)
        ready, _, _ = select.select([descriptor], [], [], min(total_remaining, idle_remaining))
        if not ready:
            continue
        chunk = os.read(descriptor, 65536)
        if not chunk:
            break
        last_activity = time.monotonic()
        if len(buffer) + len(chunk) > MAX_PENDING_RECORD_BYTES:
            reporter.emit(
                "kimi_exec",
                "failed",
                "Kimi exceeded the pending-record byte limit",
                activity="protocol",
                limit=MAX_PENDING_RECORD_BYTES,
            )
            _terminate(process, shutdown_grace)
            raise WorkflowViolationError(
                f"kimi pending record exceeded {MAX_PENDING_RECORD_BYTES} bytes."
            )
        buffer += chunk
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            candidate = _process_line(line, reporter, diagnostics, candidate)
    if buffer.strip():
        candidate = _process_line(buffer, reporter, diagnostics, candidate)
    remaining = total_timeout - (time.monotonic() - started)
    if remaining <= 0:
        _deadline_failure(process, reporter, "total", total_timeout, shutdown_grace)
    try:
        return_code = process.wait(timeout=remaining)
    except subprocess.TimeoutExpired as error:
        _deadline_failure(process, reporter, "total", total_timeout, shutdown_grace)
        raise AssertionError("unreachable") from error
    if return_code != 0 and not diagnostics:
        diagnostics.append("kimi exited without diagnostics")
    return candidate, list(diagnostics)


def _process_line(
    raw: bytes,
    reporter: ProgressReporter,
    diagnostics: deque[str],
    candidate: str | None,
) -> str | None:
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        return candidate
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        diagnostics.append(text[:MAX_DIAGNOSTIC_CHARS])
        return candidate
    if not isinstance(payload, dict):
        diagnostics.append(text[:MAX_DIAGNOSTIC_CHARS])
        return candidate
    calls = payload.get("tool_calls")
    if (
        payload.get("role") == "assistant"
        and isinstance(payload.get("content"), str)
        and (calls is None or calls is False)
    ):
        candidate = payload["content"]
    tool = _tool_name(payload)
    if tool:
        reporter.emit(
            "kimi_activity",
            "running",
            f"Kimi ran tool: {tool}",
            activity="tool",
            tool=tool,
        )
    error = _error_message(payload)
    if error:
        diagnostics.append(error[:MAX_DIAGNOSTIC_CHARS])
        reporter.emit(
            "kimi_activity",
            "warning",
            f"Kimi reported: {error}",
            activity="error",
        )
    return candidate


def _tool_name(payload: dict[str, Any]) -> str | None:
    for key in ("tool_name", "tool", "cmd", "command"):
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value.split()[0]
    return None


def _error_message(payload: dict[str, Any]) -> str | None:
    error = payload.get("error")
    if isinstance(error, str):
        return error
    if isinstance(error, dict):
        for key in ("message", "reason", "details", "text", "code"):
            value = error.get(key)
            if isinstance(value, str):
                return value
    if "failed" in str(payload.get("type", "")).lower():
        return str(payload.get("message", "Kimi turn failed"))
    return None


def _deadline_failure(
    process: subprocess.Popen,
    reporter: ProgressReporter,
    kind: str,
    timeout: float,
    grace: float,
) -> NoReturn:
    message = f"kimi {kind} timeout after {timeout} seconds."
    reporter.emit("kimi_exec", "failed", message, activity="timeout", timeout=timeout)
    _terminate(process, grace, primary_failed=True)
    raise WorkflowViolationError(message)


def _terminate(process: subprocess.Popen, grace: float, primary_failed: bool = False) -> str:
    """Reap the group and return cleanup's own record, so a supervisor kill is visible.

    The record was previously discarded here, which left the operator seeing exit code -15 or
    -9 with nothing stating who sent it -- the exact gap the record exists to close.
    """
    try:
        record = terminate_process_group(process, grace)
        if record:
            print(f"kimi-flow: {record}", file=sys.stderr)
        return record
    except Exception as cleanup_error:
        if not primary_failed:
            raise WorkflowViolationError(
                f"kimi process cleanup failed: {cleanup_error}"
            ) from cleanup_error
        print(f"kimi-flow: process cleanup also failed: {cleanup_error}", file=sys.stderr)
        return f"cleanup failed: {cleanup_error}"
