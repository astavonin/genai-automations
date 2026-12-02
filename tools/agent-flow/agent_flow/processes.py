"""Bounded process-group cleanup shared by backends."""

from __future__ import annotations

import os
import signal
import subprocess
import time

MAX_CAPTURE_BYTES = 16 * 1024 * 1024


def terminate_process_group(process: subprocess.Popen, grace: float) -> None:
    process_group = process.pid
    try:
        os.killpg(process_group, signal.SIGTERM)
    except ProcessLookupError:
        pass
    deadline = time.monotonic() + grace
    while process.poll() is None and time.monotonic() < deadline:
        time.sleep(0.05)
    while group_exists(process_group) and time.monotonic() < deadline:
        time.sleep(0.05)
    try:
        os.killpg(process_group, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=grace)


def group_exists(process_group: int) -> bool:
    try:
        os.killpg(process_group, 0)
    except ProcessLookupError:
        return False
    return True
