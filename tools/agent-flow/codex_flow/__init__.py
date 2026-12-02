"""Compatibility package for existing codex-flow installations."""

from __future__ import annotations

import sys
from pathlib import Path

_DISTRIBUTION_ROOT = str(Path(__file__).resolve().parent.parent)
if _DISTRIBUTION_ROOT not in sys.path:
    sys.path.insert(0, _DISTRIBUTION_ROOT)

__version__ = "0.1.0"
