"""Codex compatibility wrappers around shared prompt assembly."""

from __future__ import annotations

from ...contracts import ImplementationRequest, ReviewRequest
from ...prompting import (
    IMPLEMENTATION_SCHEMA,
    REVIEW_SCHEMA,
    build_implementation_prompt as _build_implementation_prompt,
    build_review_prompt as _build_review_prompt,
    load_schema,
    write_schema_file,
)


def build_implementation_prompt(request: ImplementationRequest) -> str:
    return _build_implementation_prompt(request, "codex-flow")


def build_review_prompt(request: ReviewRequest) -> str:
    return _build_review_prompt(request, "codex-flow")


__all__ = [
    "IMPLEMENTATION_SCHEMA",
    "REVIEW_SCHEMA",
    "build_implementation_prompt",
    "build_review_prompt",
    "load_schema",
    "write_schema_file",
]
