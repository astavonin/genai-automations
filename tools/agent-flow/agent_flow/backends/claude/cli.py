"""CLI for claude-flow."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import cast

from ...exceptions import AgentFlowError
from ...markdown_parser import parse_implementation_request, parse_review_request
from ...progress import PROGRESS_MODES, ProgressConfig, ProgressMode
from .runner import (
    resolve_output_override,
    resolve_progress_dir,
    run_implementation,
    run_review,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="claude-flow",
        description="Run Claude implementation and review workflows from Markdown requests.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("implement", "review"):
        child = subparsers.add_parser(command)
        child.add_argument("--progress", choices=PROGRESS_MODES, default="plain")
        child.add_argument("--no-progress-log", action="store_true")
        child.add_argument("--output")
        child.add_argument("--model")
        child.add_argument("--total-timeout", type=_positive, default=3600.0)
        child.add_argument("--idle-timeout", type=_positive, default=300.0)
        child.add_argument("request", type=Path)
    progress = subparsers.add_parser("progress-dir")
    progress.add_argument("request", type=Path)
    return parser


def _positive(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed) or parsed <= 0:
        raise argparse.ArgumentTypeError("timeout must be positive")
    return parsed


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "progress-dir":
        try:
            print(resolve_progress_dir(args.request))
        except AgentFlowError as error:
            parser.exit(status=1, message=f"claude-flow: {error}\n")
        return 0
    config = ProgressConfig(
        mode=cast(ProgressMode, args.progress),
        log_enabled=not args.no_progress_log,
        namespace="claude-flow",
    )
    try:
        if args.command == "implement":
            implementation_request = parse_implementation_request(args.request)
            output = (
                resolve_output_override(implementation_request.repository, args.output)
                if args.output
                else None
            )
            destination = run_implementation(
                implementation_request,
                config,
                output,
                args.model,
                args.total_timeout,
                args.idle_timeout,
            )
        else:
            review_request = parse_review_request(args.request)
            output = (
                resolve_output_override(review_request.repository, args.output)
                if args.output
                else None
            )
            destination = run_review(
                review_request,
                config,
                output,
                args.model,
                args.total_timeout,
                args.idle_timeout,
            )
    except AgentFlowError as error:
        parser.exit(status=1, message=f"claude-flow: {error}\n")
    print(destination)
    return 0
