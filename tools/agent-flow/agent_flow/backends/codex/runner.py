"""Workflow execution for codex-flow."""

from __future__ import annotations

import io
import json
import re
import os
import select
import subprocess
import sys
import time
import tempfile
import threading
from collections import deque
from pathlib import Path
from collections.abc import Callable
from typing import Any, cast

from ...contracts import ImplementationRequest, ReviewRequest
from ...evidence import EvidencePlan
from ...exceptions import WorkflowViolationError
from ...invocation import PreparedInvocation
from ...markdown_parser import parse_implementation_request, parse_review_request
from ...progress import ProgressConfig, ProgressReporter
from ...workflow import run_implementation as _run_implementation
from ...workflow import run_review as _run_review
from ...workflow import resolve_progress_dir as _resolve_progress_dir
from ...processes import terminate_process_group
from .prompting import (
    build_implementation_prompt,
    build_review_prompt,
    load_schema,
    write_schema_file,
)

DEFAULT_CODEX_MODEL = "gpt-5.6-terra"
DEFAULT_REASONING_EFFORT = "xhigh"
VALID_CODEX_SANDBOXES = {"read-only", "workspace-write", "danger-full-access"}
# Re-audit on every codex-cli upgrade: a de-registered name aborts `codex exec` with exit 1.
DISABLED_EXTERNAL_TOOL_FEATURES = (
    "apps",
    "plugins",
    "tool_suggest",
    "skill_mcp_dependency_install",
    "tool_call_mcp_elicitation",
)
UNKNOWN_CODEX_ACTIVITY_INTERVAL = 25
MAX_CODEX_DIAGNOSTIC_LINES = 20
MAX_CODEX_DIAGNOSTIC_CHARS = 500
# Retained text is longer than rendered text so that deduplication still discriminates between
# two errors sharing a long prefix, while staying bounded.
MAX_CODEX_DIAGNOSTIC_STORED_CHARS = MAX_CODEX_DIAGNOSTIC_CHARS * 8
CODEX_ERROR_EVENT_MARKERS = ("error", "failed")
CODEX_ERROR_PAYLOAD_KEYS = ("error",)
# Searched in two passes over the error subtree. One ordered tuple cannot express the preference:
# `_first_string_for_keys()` tries every key at a level before descending, so a coarse identifier
# one level up would outrank an explicit `message` below it.
CODEX_ERROR_MESSAGE_KEYS = ("message", "reason", "details")
CODEX_ERROR_FALLBACK_KEYS = ("text", "error_type", "code")
CODEX_LINE_BREAK = re.compile(r"\s*[\r\n]+\s*")


# Kimi and Claude both default to 3600s; Codex had no bound at all, so a provider that stopped
# emitting without exiting hung the round and the slot read as "running" with nothing to report.
# Measured on a real implementation run that this module's own first ceiling killed: 260 progress
# events over 3600s, median gap 0.01s, worst gap 202.5s. Codex emits on every tool call, so
# *silence* is the signal that a run has stopped making progress -- not elapsed time. An idle
# bound catches the hang this module exists to stop (a run that stops emitting and never exits)
# within minutes, where a total ceiling cannot distinguish it from an hour of honest work.
DEFAULT_IDLE_TIMEOUT = 900.0  # 4.4x the worst observed healthy gap

# Total is only the backstop for a run that keeps emitting forever -- a tool call stuck in a
# retry loop, which idle can never catch. Implementation is open-ended work and legitimately
# exceeds an hour; a 3600s total killed one at 3600.2s with 40 files already modified.
DEFAULT_TOTAL_TIMEOUT = 28800.0  # 8h, implement
DEFAULT_REVIEW_TOTAL_TIMEOUT = 14400.0  # 4h, review reads a frozen bundle
DEFAULT_SHUTDOWN_GRACE = 5.0


class CodexBackend:
    name = "codex-flow"
    exec_phase = "codex_exec"
    display_name = "Codex"

    def __init__(
        self,
        total_timeout: float | None = None,
        shutdown_grace: float = DEFAULT_SHUTDOWN_GRACE,
        idle_timeout: float = DEFAULT_IDLE_TIMEOUT,
    ) -> None:
        # None means "pick by mode at invoke": implement gets the longer backstop.
        self.total_timeout = total_timeout
        self.idle_timeout = idle_timeout
        self.shutdown_grace = shutdown_grace

    def prepare_implementation(self, request: ImplementationRequest) -> PreparedInvocation:
        return PreparedInvocation.transient(
            "implement",
            request.repository,
            build_implementation_prompt(request),
        )

    def prepare_review(self, request: ReviewRequest) -> PreparedInvocation:
        return PreparedInvocation.transient(
            "review",
            request.repository,
            build_review_prompt(request),
        )

    def prepare_round_review(
        self,
        request: ReviewRequest,
        run_directory: Path,
        plan: EvidencePlan,
        prompt: str,
    ) -> PreparedInvocation:
        return PreparedInvocation.transient("review", request.repository, prompt)

    def invoke(
        self,
        prepared: PreparedInvocation,
        reporter: ProgressReporter,
        on_started: Callable[[], None] | None = None,
    ) -> dict:
        return _invoke_codex(
            prepared.mode,
            prepared.repository,
            prepared.prompt,
            sandbox="danger-full-access" if prepared.mode == "implement" else "read-only",
            reporter=reporter,
            on_started=on_started,
            total_timeout=(
                self.total_timeout
                if self.total_timeout is not None
                else (
                    DEFAULT_TOTAL_TIMEOUT
                    if prepared.mode == "implement"
                    else DEFAULT_REVIEW_TOTAL_TIMEOUT
                )
            ),
            idle_timeout=self.idle_timeout,
            shutdown_grace=self.shutdown_grace,
        )


def _backend(idle_timeout: float | None, total_timeout: float | None) -> "CodexBackend":
    """Build the backend, letting an unset timeout fall through to its own default."""
    kwargs: dict[str, float] = {}
    if idle_timeout is not None:
        kwargs["idle_timeout"] = idle_timeout
    if total_timeout is not None:
        kwargs["total_timeout"] = total_timeout
    return CodexBackend(**kwargs)


def run_implementation(
    request_path: Path | ImplementationRequest,
    progress_config: ProgressConfig | None = None,
    idle_timeout: float | None = None,
    total_timeout: float | None = None,
) -> Path:
    request = (
        parse_implementation_request(request_path)
        if isinstance(request_path, Path)
        else request_path
    )
    return _run_implementation(request, _backend(idle_timeout, total_timeout), progress_config)


def run_review(
    request_path: Path | ReviewRequest,
    progress_config: ProgressConfig | None = None,
    idle_timeout: float | None = None,
    total_timeout: float | None = None,
) -> Path:
    request = parse_review_request(request_path) if isinstance(request_path, Path) else request_path
    return _run_review(
        request,
        _backend(idle_timeout, total_timeout),
        request.output_path,
        progress_config,
    )


def resolve_progress_dir(request_path: Path) -> Path:
    return _resolve_progress_dir(request_path, "codex-flow")


def _invoke_codex(
    mode: str,
    repository: Path,
    prompt: str,
    sandbox: str,
    reporter: ProgressReporter,
    on_started: Callable[[], None] | None = None,
    total_timeout: float = DEFAULT_TOTAL_TIMEOUT,
    shutdown_grace: float = DEFAULT_SHUTDOWN_GRACE,
    idle_timeout: float = DEFAULT_IDLE_TIMEOUT,
) -> dict:
    if sandbox not in VALID_CODEX_SANDBOXES:
        raise WorkflowViolationError(f"Unsupported Codex sandbox mode: {sandbox}")

    with tempfile.TemporaryDirectory(prefix="codex-flow-") as tempdir:
        temp_path = Path(tempdir)
        schema_path = write_schema_file(load_schema(mode), temp_path, mode)
        output_path = temp_path / f"{mode}-response.json"
        command = [
            "codex",
            "exec",
            "--json",
            "--model",
            DEFAULT_CODEX_MODEL,
            "--config",
            f"model_reasoning_effort={DEFAULT_REASONING_EFFORT}",
        ]
        for feature in DISABLED_EXTERNAL_TOOL_FEATURES:
            command.extend(["--disable", feature])
        if sandbox == "danger-full-access":
            command.append("--dangerously-bypass-approvals-and-sandbox")
        else:
            command.extend(
                [
                    "--ignore-user-config",
                    "--ignore-rules",
                    "--config",
                    "approval_policy=never",
                    "--sandbox",
                    sandbox,
                ]
            )
        command.extend(
            [
                "--skip-git-repo-check",
                "--cd",
                str(repository),
                "--output-schema",
                str(schema_path),
                "--output-last-message",
                str(output_path),
                "-",
            ]
        )
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                # Codex spawns a subprocess per tool call. Without its own session those sit in
                # codex-flow's process group, where `process.kill()` cannot reach them and
                # `killpg(process.pid, ...)` finds no such group -- cleanup becomes a silent
                # no-op and a Codex tool keeps running against the repository after exit.
                start_new_session=True,
            )
        except OSError as err:
            raise WorkflowViolationError(f"codex exec failed to start: {err}") from err

        # Everything from here to `wait()` runs with a live child process. Any escape that does
        # not reap it — an `on_started` that raises, a stream that never materialized, an
        # interrupt mid-stream — leaves Codex running against the repository after codex-flow
        # has exited. The stream check belongs inside the guard for that reason, and after
        # `on_started`, because by this point Codex has started and the documented contract is
        # that a previous run's output does not survive it.
        try:
            if on_started is not None:
                on_started()

            if process.stdin is None or process.stdout is None:
                raise WorkflowViolationError("codex exec did not expose expected process streams.")

            writer = threading.Thread(
                target=_write_codex_stdin,
                args=(process.stdin, prompt),
                daemon=True,
            )
            writer.start()
            deadline = time.monotonic() + total_timeout
            try:
                diagnostics = _stream_codex_progress(
                    process.stdout, reporter, deadline, idle_timeout
                )
                # Bounded too: an unbounded wait here re-opens the hang one step later, with
                # the stream already at EOF and nothing left to interrupt it.
                return_code = process.wait(timeout=max(deadline - time.monotonic(), 0))
            except (CodexTimeout, subprocess.TimeoutExpired) as error:
                # Terminate and build the record synchronously, on this thread. The record is
                # the deliverable of this path, so it must exist before the message is formed.
                record = _terminate(process, shutdown_grace, primary_failed=True)
                kind = getattr(error, "kind", "total")
                if kind == "idle":
                    bound = f"stopped producing output for {idle_timeout:g}s"
                else:
                    bound = f"ran past its total timeout of {total_timeout:g}s"
                # Name the surviving work. The artifact is never written on this path, so
                # without this the operator is told the run failed and not that whatever Codex
                # already changed is sitting uncommitted in the working tree.
                raise WorkflowViolationError(
                    f"codex exec {bound} and was terminated; {record}. Any changes Codex had "
                    f"already made are uncommitted in the working tree — inspect `git status` "
                    f"before re-running, which starts from the current tree"
                ) from error
            writer.join(timeout=1)
            # Evaluated inside the guard so a failed run reaches `finally` with its own error
            # live, and a reap failure is then reported beside that error rather than in its place.
            return _read_codex_response(return_code, diagnostics, output_path)
        finally:
            # Every outcome, not only the failures: Codex exiting on its own says nothing about
            # the tool subprocesses it left in its group. Kimi and Claude reap here too.
            record = _terminate(
                process,
                shutdown_grace,
                primary_failed=sys.exc_info()[0] is not None,
            )
            if record:
                reporter.emit("codex_activity", "running", record, activity="cleanup")


def _read_codex_response(
    return_code: int, diagnostics: "CodexDiagnostics", output_path: Path
) -> dict[Any, Any]:
    """Turn a finished `codex exec` into its parsed final response, or the error naming why not."""
    if return_code != 0:
        details = diagnostics.details()
        suffix = f": {details}" if details else ""
        raise WorkflowViolationError(f"codex exec failed with exit code {return_code}{suffix}")
    if not output_path.exists():
        raise WorkflowViolationError("codex exec completed without producing a final response.")
    try:
        parsed = json.loads(output_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise WorkflowViolationError("codex exec returned invalid JSON output.") from err
    if not isinstance(parsed, dict):
        raise WorkflowViolationError("codex exec returned a non-object JSON response.")
    return cast(dict[Any, Any], parsed)


def _write_codex_stdin(stdin: Any, prompt: str) -> None:
    try:
        stdin.write(prompt)
        stdin.close()
    except BrokenPipeError:
        return


class CodexDiagnostics:
    """Codex output retained for the failure message, fatal kept apart from everything else.

    Two properties matter and neither is incidental. **Fatal leads:** a non-fatal complaint
    arrives before the event that ends the run, and `cli.main()` renders only the first line as
    the reason — so a shared list would headline a benign warning and send an operator to the
    wrong recovery. **Newest wins:** the cause is always last on the stream, so a bound that
    drops the newest entries discards the one line the operator needs.
    """

    def __init__(self) -> None:
        self._fatal: deque[str] = deque(maxlen=MAX_CODEX_DIAGNOSTIC_LINES)
        self._other: deque[str] = deque(maxlen=MAX_CODEX_DIAGNOSTIC_LINES)

    def record(self, detail: str, *, fatal: bool) -> bool:
        """Retain one diagnostic line; False when it repeats something already held.

        Codex reports one failure twice — as its own `error` event and again inside
        `turn.failed` — and a retry loop repeats it further apart, so the comparison covers
        everything retained rather than only the previous entry, in either channel.
        """
        # One JSON message can decode to many physical lines, which would render past the line
        # budget however few entries are held — the cap counts entries, so entries must be lines.
        stripped = CODEX_LINE_BREAK.sub(" ", detail.strip())[:MAX_CODEX_DIAGNOSTIC_STORED_CHARS]
        if stripped in self._fatal:
            return False
        if stripped in self._other:
            if fatal:
                # The same text seen first as a warning and then as the failure itself belongs
                # with the fatal output, which leads the message. It was already reported once.
                self._other.remove(stripped)
                self._fatal.append(stripped)
            return False
        (self._fatal if fatal else self._other).append(stripped)
        return True

    def details(self) -> str:
        """Render the retained lines, fatal first, within one shared line budget.

        Fatal leads rather than replaces: a fatal event can carry no usable text at all, and
        when it does not, the real cause is whatever plain-text output preceded it.
        """
        retained = list(self._fatal) + list(self._other)
        return "\n".join(
            line[:MAX_CODEX_DIAGNOSTIC_CHARS] for line in retained[:MAX_CODEX_DIAGNOSTIC_LINES]
        )


class CodexTimeout(Exception):
    """The read passed a deadline. Raised by the reader, handled by `_invoke_codex`."""

    def __init__(self, kind: str = "total") -> None:
        super().__init__(kind)
        self.kind = kind


def _deadline_bounded_lines(stdout: Any, deadline: float | None, idle_timeout: float | None = None):
    """Yield complete lines until EOF, raising CodexTimeout on the total or idle deadline.

    Idle is measured from the last byte read, so an hour of honest work keeps resetting it while
    a run that stops emitting trips it in `idle_timeout`. `CodexTimeout.kind` says which fired,
    because the two mean different things to an operator: `idle` is a stuck run, `total` is a
    run that never stopped working.
    """
    if deadline is None and idle_timeout is None:
        yield from stdout
        return
    try:
        descriptor = stdout.fileno()
    except (AttributeError, io.UnsupportedOperation):
        # An in-memory stream cannot be selected on and is already finite -- the test fakes
        # use io.StringIO. A real `codex exec` pipe always has a descriptor, so this branch
        # never carries a production run and never silently drops the bound.
        yield from stdout
        return
    buffer = b""
    last_activity = time.monotonic()
    while True:
        now = time.monotonic()
        total_remaining = float("inf") if deadline is None else deadline - now
        idle_remaining = (
            float("inf") if idle_timeout is None else idle_timeout - (now - last_activity)
        )
        if idle_remaining <= 0:
            raise CodexTimeout("idle")
        if total_remaining <= 0:
            raise CodexTimeout("total")
        ready, _, _ = select.select([descriptor], [], [], min(total_remaining, idle_remaining))
        if not ready:
            continue
        chunk = os.read(descriptor, 65536)
        if not chunk:
            break
        last_activity = time.monotonic()
        buffer += chunk
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            yield line.decode("utf-8", "replace")
    if buffer.strip():
        yield buffer.decode("utf-8", "replace")


def _terminate(process: subprocess.Popen, grace: float, primary_failed: bool = False) -> str:
    """Reap the group on every outcome and return cleanup's own record of what it did.

    Runs even when the leader has already exited: its tool subprocesses can outlive it. A reap
    that raises fails a run that otherwise succeeded, and is only reported beside the error of
    a run that had already failed (`primary_failed`).
    """
    try:
        return terminate_process_group(process, grace)
    except Exception as cleanup_error:
        if not primary_failed:
            raise WorkflowViolationError(
                f"codex process cleanup failed: {cleanup_error}"
            ) from cleanup_error
        print(f"codex-flow: process cleanup also failed: {cleanup_error}", file=sys.stderr)
        return f"cleanup failed: {cleanup_error}"


def _stream_codex_progress(
    stdout: Any,
    reporter: ProgressReporter,
    deadline: float | None = None,
    idle_timeout: float | None = None,
) -> CodexDiagnostics:
    """Read Codex's event stream, bounded by `deadline` (a `time.monotonic()` value).

    The bound sits on the read, not on the lifetime of the write end. Terminating Codex's
    process group does not guarantee EOF here: a tool call that `setsid`s out of the group, or
    any member in uninterruptible sleep, keeps the inherited write end open, and an unbounded
    `for line in stdout` then never returns -- which is the hang this bound exists to stop.
    Same shape as `backends/kimi/runner.py`'s reader, which already solves it with `select`.
    """
    diagnostics = CodexDiagnostics()
    unknown_events = 0
    for line in _deadline_bounded_lines(stdout, deadline, idle_timeout):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError:
            # stderr is merged into stdout, so a crash trace arrives here as plain text.
            diagnostics.record(stripped, fatal=False)
            continue
        if not isinstance(payload, dict):
            diagnostics.record(stripped, fatal=False)
            continue
        error = _extract_codex_error(payload)
        if error is not None:
            status, message = error
            # Record first: one failure arrives as two events, and reporting it twice is the
            # noise this whole path exists to reduce.
            if diagnostics.record(message, fatal=status == "failed"):
                reporter.emit(
                    "codex_activity",
                    status,
                    f"Codex reported an error: {message}",
                    activity="error",
                )
            continue
        if _emit_codex_progress(payload, reporter):
            continue
        unknown_events += 1
        if unknown_events % UNKNOWN_CODEX_ACTIVITY_INTERVAL == 0:
            reporter.emit(
                "codex_activity",
                "running",
                "Codex is still running",
                activity="heartbeat",
            )
    return diagnostics


def _extract_codex_error(payload: dict[str, Any]) -> tuple[str, str] | None:
    """Return `(progress status, failure text)` for an error-shaped Codex event, else None.

    Keyed on the thread-events schema of `codex exec --json` as of codex-cli 0.147.0: a fatal
    failure is a top-level `error` or `turn.failed` event, and a non-fatal complaint is an
    `error` item nested inside `item.completed`. Both carry text worth keeping; only the first
    means the run is over.

    Recognition does not depend on the event name alone. The binary also retains a legacy schema
    whose terminal `task_complete` carries its failure under `error` while naming neither marker —
    that is the shape holding the provider error in Codex's own rollout transcripts — so any event
    carrying a populated `error` subtree counts as fatal whatever it is called. A successful
    `task_complete` sets `error` to null and is unaffected.
    """
    event_name = (_first_string_for_keys(payload, ("type", "event", "kind")) or "").lower()
    named_error = any(marker in event_name for marker in CODEX_ERROR_EVENT_MARKERS)
    if named_error or _has_error_subtree(payload):
        message = _codex_error_message(payload)
        # Saying which event arrived beats an empty suffix, and reads as the fallback it is.
        return "failed", message or f"{event_name or 'error'} event carried no message"
    nested = payload.get("item")
    if isinstance(nested, dict) and str(nested.get("type", "")).lower() == "error":
        nested_message = _codex_error_message(nested)
        if nested_message:
            return "warning", nested_message
    return None


def _has_error_subtree(payload: dict[str, Any]) -> bool:
    """True when the payload carries a populated `error` value, whatever the event is called."""
    for key in CODEX_ERROR_PAYLOAD_KEYS:
        candidate = payload.get(key)
        if isinstance(candidate, str) and candidate.strip():
            return True
        if isinstance(candidate, dict) and candidate:
            return True
    return False


def _codex_error_message(payload: dict[str, Any]) -> str | None:
    """Return the failure text, searching the error subtree before anything beside it.

    `_first_string_for_keys()` descends into values in insertion order, so an unanchored search
    lets an unrelated sibling — `usage.details`, say — outrank the real `error.message`.
    """
    subtrees = [payload.get(key) for key in CODEX_ERROR_PAYLOAD_KEYS]
    for subtree in subtrees:
        if isinstance(subtree, str) and subtree.strip():
            return subtree.strip()
    searchable = [subtree for subtree in subtrees if isinstance(subtree, dict)] or [payload]
    for keys in (CODEX_ERROR_MESSAGE_KEYS, CODEX_ERROR_FALLBACK_KEYS):
        for candidate in searchable:
            found = _first_string_for_keys(candidate, keys)
            if found:
                return found
    return None


def _emit_codex_progress(payload: dict[str, Any], reporter: ProgressReporter) -> bool:
    tool = _extract_tool_name(payload)
    if tool:
        reporter.emit(
            "codex_activity",
            "running",
            f"Codex ran tool: {tool}",
            activity="tool",
            tool=tool,
        )
        return True
    return False


def _extract_tool_name(payload: dict[str, Any]) -> str | None:
    direct_tool = _first_string_for_keys(payload, ("tool_name", "tool", "cmd", "command"))
    if direct_tool:
        return direct_tool.split()[0]

    event_name = _first_string_for_keys(payload, ("type", "event", "kind"))
    if event_name and "exec" in event_name.lower():
        return "shell"
    return None


def _first_string_for_keys(value: Any, keys: tuple[str, ...]) -> str | None:
    if isinstance(value, dict):
        for key in keys:
            item = value.get(key)
            if isinstance(item, str) and item.strip():
                return item.strip()
        for item in value.values():
            found = _first_string_for_keys(item, keys)
            if found:
                return found
    elif isinstance(value, list):
        for item in value:
            found = _first_string_for_keys(item, keys)
            if found:
                return found
    return None
