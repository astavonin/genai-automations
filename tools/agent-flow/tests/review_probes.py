"""A throwaway Git repository holding one review request per evidence-locator probe shape.

The shapes are the ones on which standalone Codex and the evidence-resolving Kimi and Claude
slots disagreed; the check, parity and Codex-acceptance tests all read this one builder.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

BUNDLE_TEXT = "===== review-pack: src/current.py =====\nprint('ok')\n"
BUNDLE_LINES = 2
OUTPUT_FILE = "reviews/codex-review.md"


@dataclass(frozen=True)
class ProbeRepository:
    repository: Path
    external_bundle: Path
    requests: dict[str, Path]

    def request(self, probe: str) -> Path:
        return self.requests[probe]


def render_request(
    repository: Path,
    *,
    scope: str,
    context: str,
    header: str = "",
    context_heading: str = "## Context",
    output_file: str = OUTPUT_FILE,
) -> str:
    """Return a grammar-valid review request; only the evidence fields vary."""
    return f"""# Review Request — evidence probe

**Repository:** `{repository}`
**Review Scope:** `{scope}`
**Output File:** `{output_file}`
{header}
{context_heading}

{context}

## Requirements

- The reviewed text does what it claims
- Nothing outside it regresses

## Constraints

- Review only

## Observed-Failure Ledger

No ledger exists for this work.

## Evidence

```bash
pytest
```

## Review Focus

- correctness
- test quality
- compatibility
"""


def _probe_shapes(repository: Path, external_bundle: Path) -> dict[str, dict[str, str]]:
    design = "`docs/design.md`"
    return {
        "A": {"scope": "code bundle", "context": "**Review bundle:** bundle.txt"},
        "B": {
            "scope": "code bundle",
            "context": f"**Review bundle:** {repository / 'bundle.txt'} (lines: 2)",
        },
        "C": {
            "scope": "code bundle",
            "context": "**Review bundle:** `bundle.txt` · **lines: `2`**",
        },
        "D": {
            "scope": "design review",
            "context": "The design, pasted inline.\n\n### Goal\n\nShip the widget.",
        },
        "E": {"scope": "docs/design.md", "context": "**Design doc:** none"},
        "F": {"scope": "design-review", "context": f"**Design doc:** {design}"},
        "G": {
            "scope": "design review",
            "context": f"**Design doc:** {design}",
            "context_heading": "## 1. Context",
        },
        "H": {
            "scope": "design review",
            "context": "Design review.",
            "header": f"**Design doc:** {design}\n",
        },
        "I": {
            "scope": "design review",
            "context": f"**Design doc:** {design}\n**Article:** `docs/article.md`",
        },
        "J": {"scope": "--all", "context": f"**Design doc:** {design}"},
        "K": {"scope": "code bundle", "context": "**Review bundle:** `bundle.txt` (2 lines)"},
        "L": {
            "scope": "code bundle",
            "context": "**Review bundle:** `bundle.txt` — packed by review-pack.sh",
        },
        "M": {"scope": "code bundle", "context": f"**Review bundle:** `{external_bundle}`"},
        "N": {
            "scope": "code bundle",
            "context": f"**Review bundle:** `../{external_bundle.parent.name}/bundle.txt`",
        },
        "working-tree": {"scope": "working-tree", "context": "**Design doc:** none"},
    }


PROBES = ("A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M", "N")


def _git(repository: Path, *arguments: str) -> None:
    subprocess.run(["git", *arguments], cwd=repository, check=True, capture_output=True)


def build_probe_repository(root: Path) -> ProbeRepository:
    """Create the repository, its committed sources, and one request per probe under it."""
    repository = root / "repo"
    (repository / "docs").mkdir(parents=True)
    (repository / "docs" / "design.md").write_text("# Design\n\nShip the widget.\n", "utf-8")
    (repository / "docs" / "article.md").write_text("# Article\n", "utf-8")
    (repository / "bundle.txt").write_text(BUNDLE_TEXT, "utf-8")
    external_bundle = root / "scratchpad" / "bundle.txt"
    external_bundle.parent.mkdir()
    external_bundle.write_text(BUNDLE_TEXT, "utf-8")

    requests = {}
    (repository / "requests").mkdir()
    for name, shape in _probe_shapes(repository, external_bundle).items():
        path = repository / "requests" / f"{name}.md"
        path.write_text(render_request(repository, **shape), "utf-8")
        requests[name] = path

    _git(repository, "init", "-q")
    _git(repository, "config", "user.name", "agent-flow probe")
    _git(repository, "config", "user.email", "probe@example.com")
    _git(repository, "add", ".")
    _git(repository, "commit", "-q", "-m", "probe baseline")
    return ProbeRepository(repository, external_bundle, requests)
