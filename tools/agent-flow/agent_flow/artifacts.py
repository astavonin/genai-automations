"""Failure-atomic artifact publication."""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Callable

RegisterPath = Callable[[Path], None]


def publish_text(
    destination: Path,
    content: str,
    register_path: RegisterPath | None = None,
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.parent / f".{destination.name}.{uuid.uuid4().hex}.tmp"
    if register_path is not None:
        register_path(temporary)
    try:
        descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(temporary, destination)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
