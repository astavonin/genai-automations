"""Provider-neutral preflight for a review request, run before any provider slot launches."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from .evidence import prepare_review_evidence
from .exceptions import AgentFlowError
from .markdown_parser import parse_review_request
from .workflow import ensure_repository


def check_request(request_path: Path) -> str:
    """Run the request-side launch checks of every provider; return the one-line PASS summary."""
    request = parse_review_request(request_path)
    ensure_repository(request.repository)
    with tempfile.TemporaryDirectory(prefix="agent-flow-check-") as staging:
        plan = prepare_review_evidence(request, Path(staging))
        semantics = json.loads(plan.manifest_path.read_text(encoding="utf-8"))["semantics"]
    return (
        f"PASS requirements={len(request.requirements)} "
        f"constraints={len(request.constraints)} "
        f"focus={len(request.review_focus)} "
        f"evidence={semantics}"
    )


def check_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="agent-flow check",
        description=(
            "Reject a review request any provider would reject at launch, before any slot starts."
        ),
    )
    parser.add_argument("request", type=Path)
    args = parser.parse_args(argv)
    try:
        print(check_request(args.request))
    except AgentFlowError as error:
        parser.exit(status=1, message=f"agent-flow: {error}\n")
    return 0
