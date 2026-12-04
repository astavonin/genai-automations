"""CLI for codex-flow."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import cast

from ...exceptions import AgentFlowError
from ...progress import PROGRESS_MODES, ProgressConfig, ProgressMode
from .runner import resolve_progress_dir, run_implementation, run_review


def build_parser() -> argparse.ArgumentParser:
    """Create the top-level argument parser."""
    parser = argparse.ArgumentParser(
        prog="codex-flow",
        description="Run Codex implementation and review workflows from Markdown requests.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    implement_parser = subparsers.add_parser(
        "implement", help="Run an implementation workflow from a design document."
    )
    _add_progress_arguments(implement_parser)
    implement_parser.add_argument("request", type=Path, help="Path to the implementation request.")

    review_parser = subparsers.add_parser(
        "review", help="Run a review workflow from a review request."
    )
    _add_progress_arguments(review_parser)
    review_parser.add_argument("request", type=Path, help="Path to the review request.")

    progress_dir_parser = subparsers.add_parser(
        "progress-dir",
        help="Print the directory this request's progress logs land in, and exit.",
    )
    progress_dir_parser.add_argument(
        "request", type=Path, help="Path to the implementation or review request."
    )

    return parser


def _add_progress_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--progress",
        choices=PROGRESS_MODES,
        default="plain",
        help="Progress output mode. Progress is written to stderr.",
    )
    parser.add_argument(
        "--no-progress-log",
        action="store_true",
        help="Do not persist normalized progress events under the external codex-flow state dir.",
    )
    # Operator-reachable because a fixed ceiling is not. One run was killed at 3600.2s with 40
    # files already modified, and editing a module constant is not a recovery an operator has.
    parser.add_argument(
        "--idle-timeout",
        type=_positive,
        default=None,
        help="Seconds of silence before the run is terminated (default 900). Codex emits on "
        "every tool call, so silence means a stuck run rather than a slow one.",
    )
    parser.add_argument(
        "--total-timeout",
        type=_positive,
        default=None,
        help="Hard backstop in seconds for a run that keeps emitting (default 8h for implement, "
        "4h for review). Raise this for work that legitimately runs longer.",
    )


def _positive(value: str) -> float:
    parsed = float(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("timeout must be greater than zero")
    return parsed


def main(argv: list[str] | None = None) -> int:
    """Run the codex-flow CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)

    # Resolved before ProgressConfig is built: progress-dir reports where a log would go and runs
    # no workflow, so it carries none of the progress flags those attributes come from.
    if args.command == "progress-dir":
        try:
            print(resolve_progress_dir(args.request))
        except AgentFlowError as err:
            parser.exit(status=1, message=f"codex-flow: {err}\n")
        return 0

    progress_config = ProgressConfig(
        mode=cast(ProgressMode, args.progress),
        log_enabled=not args.no_progress_log,
    )

    try:
        backend_timeouts = {
            "idle_timeout": args.idle_timeout,
            "total_timeout": args.total_timeout,
        }
        if args.command == "implement":
            output_path = run_implementation(args.request, progress_config, **backend_timeouts)
        else:
            output_path = run_review(args.request, progress_config, **backend_timeouts)
    except AgentFlowError as err:
        parser.exit(status=1, message=f"codex-flow: {err}\n")

    print(output_path)
    return 0
