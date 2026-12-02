"""Per-backend invocation resources with explicit ownership."""

from __future__ import annotations

import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class EvidenceEntry:
    kind: str
    original: str
    staged_path: Path
    line_count: int | None = None


@dataclass
class PreparedInvocation:
    mode: str
    repository: Path
    prompt: str
    argv: tuple[str, ...] = ()
    cwd: Path | None = None
    run_directory: Path | None = None
    prompt_path: Path | None = None
    manifest_path: Path | None = None
    evidence: tuple[EvidenceEntry, ...] = ()
    additional_directories: tuple[Path, ...] = ()
    environment: dict[str, str] | None = None
    _closed: bool = field(default=False, init=False, repr=False)

    @classmethod
    def transient(cls, mode: str, repository: Path, prompt: str) -> "PreparedInvocation":
        return cls(mode=mode, repository=repository, prompt=prompt, cwd=repository)

    def __enter__(self) -> "PreparedInvocation":
        if self._closed:
            raise RuntimeError("PreparedInvocation cannot be reused after closure")
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        if exc_type is None:
            self.close()
            return
        try:
            self.close()
        except Exception as cleanup_error:
            print(f"agent-flow: invocation cleanup also failed: {cleanup_error}", file=sys.stderr)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self.run_directory is not None:
            shutil.rmtree(self.run_directory)
