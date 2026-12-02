"""Repository snapshots, peer artifact leases, and diagnostic traces."""

from __future__ import annotations

import fcntl
import json
import re
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .exceptions import WorkflowViolationError
from .progress import repository_state_key, resolve_state_home

IGNORED_ARTIFACT_DIRS = {
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "htmlcov",
    ".venv",
    "venv",
    "node_modules",
    ".claude",
    ".codex-flow",
    ".kimi-flow",
    ".agent-flow",
}
IGNORED_ARTIFACT_SUFFIXES = {".pyc", ".pyo"}
IGNORED_ARTIFACT_NAMES = {".coverage"}


def snapshot_repository(repository: Path) -> dict[Path, tuple[int, int]]:
    snapshot: dict[Path, tuple[int, int]] = {}
    for path in repository.rglob("*"):
        try:
            if not path.is_file() or ".git" in path.parts:
                continue
            if is_ignored_artifact(path, repository):
                continue
            stat = path.stat()
        except FileNotFoundError:
            continue
        snapshot[path.resolve()] = (stat.st_size, stat.st_mtime_ns)
    return snapshot


def changed_paths(
    before: dict[Path, tuple[int, int]],
    after: dict[Path, tuple[int, int]],
) -> set[Path]:
    return {path for path in set(before) | set(after) if before.get(path) != after.get(path)}


def is_ignored_artifact(path: Path, repository: Path) -> bool:
    try:
        relative_path = path.resolve().relative_to(repository.resolve())
    except ValueError:
        return True
    if any(part in IGNORED_ARTIFACT_DIRS for part in relative_path.parts):
        return True
    if path.name in IGNORED_ARTIFACT_NAMES:
        return True
    return path.suffix in IGNORED_ARTIFACT_SUFFIXES


class ReviewLease:
    """Coordinate exact artifact paths for overlapping reviews."""

    def __init__(self, repository: Path, output_path: Path, state_home: Path | None = None) -> None:
        self.repository = repository.resolve()
        self.output_path = output_path.resolve()
        root = state_home or resolve_state_home(namespace="agent-flow")
        self.directory = root / "coordination" / repository_state_key(repository)
        self.run_id = uuid.uuid4().hex
        self.path = self.directory / f"{self.run_id}.json"
        self.start = time.time()
        self._handle: Any = None
        self._artifacts = {self.output_path}

    def __enter__(self) -> "ReviewLease":
        self.directory.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("a+", encoding="utf-8")
        fcntl.flock(self._handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            with self._mutex():
                for record in self._records():
                    if record["active"] and self.output_path in record["artifacts"]:
                        raise WorkflowViolationError(
                            f"Review output is already active in another run: {self.output_path}"
                        )
                self._write("active")
                self._cleanup_completed()
            return self
        except BaseException:
            fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)
            self._handle.close()
            self.path.unlink(missing_ok=True)
            raise

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        with self._mutex():
            self._write("completed")
        fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)
        self._handle.close()

    def register(self, path: Path) -> None:
        with self._mutex():
            self._artifacts.add(path.resolve())
            self._write("active")

    def allowed_paths(self) -> set[Path]:
        with self._mutex():
            allowed = set(self._artifacts)
            for record in self._records():
                if record["end"] is None or record["end"] >= self.start:
                    allowed.update(record["artifacts"])
            return allowed

    def _mutex(self) -> "_FileLock":
        return _FileLock(self.directory / ".mutex")

    def _write(self, status: str) -> None:
        payload = {
            "run_id": self.run_id,
            "status": status,
            "start": self.start,
            "end": None if status == "active" else time.time(),
            "artifacts": sorted(str(path) for path in self._artifacts),
        }
        self._handle.seek(0)
        self._handle.truncate()
        self._handle.write(json.dumps(payload))
        self._handle.flush()

    def _records(self) -> list[dict[str, Any]]:
        records = []
        for path in self.directory.glob("*.json"):
            if path == self.path:
                continue
            with path.open("a+", encoding="utf-8") as handle:
                try:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    active = False
                except BlockingIOError:
                    active = True
                handle.seek(0)
                try:
                    payload = json.load(handle)
                except (json.JSONDecodeError, OSError):
                    if not active:
                        path.unlink(missing_ok=True)
                    continue
                if not active and payload.get("status") == "active":
                    payload["status"] = "completed"
                    payload["end"] = time.time()
                    handle.seek(0)
                    handle.truncate()
                    handle.write(json.dumps(payload))
                    handle.flush()
                records.append(
                    {
                        "path": path,
                        "active": active,
                        "start": float(payload.get("start", 0)),
                        "end": payload.get("end"),
                        "artifacts": {
                            Path(item).resolve() for item in payload.get("artifacts", [])
                        },
                    }
                )
        return records

    def _cleanup_completed(self) -> None:
        records = self._records()
        active_starts = [record["start"] for record in records if record["active"]] + [self.start]
        for record in records:
            if not record["active"] and record["end"] is not None:
                if all(start > record["end"] for start in active_starts):
                    record["path"].unlink(missing_ok=True)


class _FileLock:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.handle: Any = None

    def __enter__(self) -> None:
        self.handle = self.path.open("a+")
        fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX)

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
        self.handle.close()


def write_review_change_trace(
    repository: Path,
    output_path: Path,
    changed_during_agent: set[Path],
    unexpected: list[Path],
    state_home: Path,
) -> Path:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    safe_stem = re.sub(r"[^A-Za-z0-9_.-]+", "-", output_path.stem).strip("-")
    trace_dir = state_home / "runs" / repository_state_key(repository) / "review-traces"
    trace_dir.mkdir(parents=True, exist_ok=True)
    trace_path = trace_dir / f"{safe_stem or 'review'}-{timestamp}.json"
    payload = {
        "event": "review_mode_repository_changed",
        "timestamp_utc": timestamp,
        "repository": str(repository.resolve()),
        "output_file": str(output_path.resolve()),
        "changed_during_agent": [
            display_repository_path(path, repository) for path in sorted(changed_during_agent)
        ],
        "changed_during_codex": [
            display_repository_path(path, repository) for path in sorted(changed_during_agent)
        ],
        "unexpected_changed_paths": [
            display_repository_path(path, repository) for path in sorted(unexpected)
        ],
    }
    trace_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return trace_path


def warn_review_changes(
    namespace: str, repository: Path, unexpected: list[Path], trace: Path
) -> None:
    displayed = [display_repository_path(path, repository) for path in unexpected]
    preview = ", ".join(displayed[:5])
    if len(displayed) > 5:
        preview += f", ... ({len(displayed)} total)"
    print(
        f"{namespace} warning: review mode observed repository changes outside Output File; "
        f"review output was preserved. Changed paths: {preview}. Trace: {trace}",
        file=sys.stderr,
    )


def display_repository_path(path: Path, repository: Path) -> str:
    try:
        return path.resolve().relative_to(repository.resolve()).as_posix()
    except ValueError:
        return str(path)
