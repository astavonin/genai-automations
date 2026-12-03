"""CLI for kimi-flow."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import cast

from ...exceptions import AgentFlowError
from ...markdown_parser import parse_review_request
from ...progress import PROGRESS_MODES, ProgressConfig, ProgressMode
from .runner import (
    login,
    resolve_output_override,
    resolve_progress_dir,
    run_review,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kimi-flow",
        description="Run Kimi review workflows from Markdown requests.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    # Review only. Implementation goes to Codex; Kimi is an independent review
    # voice, and an implement subcommand here would run with Bash/Write/Edit
    # against the user's own Kimi home.
    for command, help_text in (
        ("review", "Run a review workflow from a review request."),
    ):
        child = subparsers.add_parser(command, help=help_text)
        _add_runtime_arguments(child)
        child.add_argument("request", type=Path)
    progress = subparsers.add_parser("progress-dir")
    progress.add_argument("request", type=Path)
    subparsers.add_parser("login", help="Authenticate the isolated headless Kimi home.")
    return parser


def _add_runtime_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--progress", choices=PROGRESS_MODES, default="plain")
    parser.add_argument("--no-progress-log", action="store_true")
    parser.add_argument("--output", help="Repository-relative output override.")
    parser.add_argument("--model")
    parser.add_argument("--total-timeout", type=_positive, default=3600.0)
    parser.add_argument("--idle-timeout", type=_positive, default=None)


def _positive(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed) or parsed <= 0:
        raise argparse.ArgumentTypeError("timeout must be positive")
    return parsed


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "login":
        try:
            return login()
        except AgentFlowError as error:
            parser.exit(status=1, message=f"kimi-flow: {error}\n")
    if args.command == "progress-dir":
        try:
            print(resolve_progress_dir(args.request))
        except AgentFlowError as error:
            parser.exit(status=1, message=f"kimi-flow: {error}\n")
        return 0
    config = ProgressConfig(
        mode=cast(ProgressMode, args.progress),
        log_enabled=not args.no_progress_log,
        namespace="kimi-flow",
    )
    try:
        if True:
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
        parser.exit(status=1, message=f"kimi-flow: {error}\n")
    print(destination)
    return 0
