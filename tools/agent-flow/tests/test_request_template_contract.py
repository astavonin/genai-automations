"""The shipped review-request template must satisfy the evidence contract Claude and Kimi enforce.

Observed 2026-12-04: a design review launched three providers from one request document. Codex
accepted it and ran; the Kimi slot exited 1 at launch, before any review happened, because
`prepare_review_evidence` found no resolvable evidence — the request pasted the design document
inline and its `Review Scope` named neither `working-tree` nor a Git revision. The Codex backend
reads the request document directly and never calls this function, so the asymmetry is invisible
until the slot that does call it is made mandatory.

These tests drive the real resolver against a request built from the shipped template's own field
shape, so a template that stops stating the requirement reds here rather than at launch time.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from agent_flow.backends.kimi.evidence import prepare_review_evidence
from agent_flow.exceptions import ValidationError
from agent_flow.markdown_parser import parse_review_request

REPO_ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = REPO_ROOT / "platforms/claude/skills/workflows/planning/REVIEW-REQUEST-TEMPLATE.md"

# A design review's scope names the document, not a diff — the exact shape that failed.
DESIGN_SCOPE = "planning/<goal>/issues/001-x/design.md"


def _git_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    # A `working-tree` scope diffs against HEAD, so a repository with no commits fails evidence
    # resolution for a reason that has nothing to do with the field under test.
    (path / ".gitkeep").write_text("", encoding="utf-8")
    env = {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
        "PATH": os.environ["PATH"],
    }
    subprocess.run(["git", "add", "-A"], cwd=path, check=True, env=env)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=path, check=True, env=env)
    return path


def _request_text(repository: Path, *, scope: str, design_field: str | None) -> str:
    context = "Brief description of what was changed and why.\n"
    if design_field is not None:
        context += f"\n**Design doc:** `{design_field}`\n"
    return f"""# Review Request — evidence contract

**Repository:** `{repository}`
**Branch:** `main`
**Review Scope:** {scope}
**Output File:** `out.md`
**Date:** 2026-12-04

---

## Context

{context}
---

## Requirements

- the review runs

---

## Constraints

- **Class:** `PRODUCT-SHIPPED`

---

## Observed-Failure Ledger

~~~markdown
No ledger exists for this work.
~~~

---

## Evidence

```bash
# no commands run for this fixture
```

---

## Review Focus

- correctness
"""


def _prepare(tmp_path: Path, *, scope: str, design_field: str | None):
    repository = _git_repo(tmp_path / "repo")
    if design_field is not None:
        target = repository / design_field
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# Design\n\nbody\n")
    request_path = tmp_path / "request.md"
    request_path.write_text(_request_text(repository, scope=scope, design_field=design_field))
    request = parse_review_request(request_path)
    return prepare_review_evidence(request, tmp_path / "run")


def test_design_scope_without_design_doc_field_is_rejected_at_launch(tmp_path):
    """The failure that happened: no diff-producing scope and no path field."""
    with pytest.raises(ValidationError) as excinfo:
        _prepare(tmp_path, scope=DESIGN_SCOPE, design_field=None)
    assert "Design doc" in str(excinfo.value)


def test_design_doc_field_makes_a_document_review_resolvable(tmp_path):
    """The fix: the field carries a readable repo-relative path."""
    plan = _prepare(
        tmp_path,
        scope=DESIGN_SCOPE,
        design_field="planning/goal/issues/001-x/design.md",
    )
    kinds = {entry.kind for entry in plan.entries}
    assert "design" in kinds


@pytest.mark.parametrize(
    "written",
    [
        "none",
        "`none`",
        "`none` — defect fix, no design document",
        "None",
    ],
    ids=["bare", "backticked", "backticked-with-reason", "capitalised"],
)
def test_the_no_design_sentinel_is_accepted_as_authors_actually_write_it(tmp_path, written):
    """Observed: `**Design doc:** `none` — ...` was rejected as the path "<repo>/none".

    Every other value in the template's Context block is backtick-quoted, so backticking the
    sentinel is what an author does — the template's own prose writes it that way. Matching the
    bare word only turned a correct "there is no design document" into a launch rejection.
    """
    repository = _git_repo(tmp_path / "repo")
    request_path = tmp_path / "request.md"
    text = _request_text(repository, scope="working-tree", design_field=None)
    request_path.write_text(
        text.replace(
            "Brief description of what was changed and why.",
            f"Brief description of what was changed and why.\n\n**Design doc:** {written}",
        )
    )
    plan = prepare_review_evidence(parse_review_request(request_path), tmp_path / "run")
    assert "design" not in {
        entry.kind for entry in plan.entries
    }, f"the sentinel written as {written!r} was treated as a path rather than as 'no design doc'"


def test_template_does_not_mark_the_design_doc_field_merely_optional():
    """`*(if applicable)*` is what let the field be omitted from a review that requires it.

    A document review has no diff, so for it the field is the only evidence source. The template
    must state when it is required rather than leaving it to the reader's judgement.
    """
    text = TEMPLATE.read_text()
    field_line = next(line for line in text.splitlines() if line.startswith("**Design doc:**"))
    assert not re.search(r"\(if applicable\)", field_line), (
        "REVIEW-REQUEST-TEMPLATE.md still marks **Design doc:** as merely optional; a "
        "document review omitting it loses the Claude and Kimi slots at launch"
    )
    assert "working-tree" in text and "revision" in text, (
        "the template does not name the two scopes that make **Design doc:** optional, so a "
        "reader cannot tell when it is required"
    )


def test_template_states_that_inline_paste_does_not_satisfy_the_field():
    """Pasting the document inline is what the failing request actually did."""
    text = TEMPLATE.read_text()
    assert "inline" in text.lower(), (
        "REVIEW-REQUEST-TEMPLATE.md does not say that pasting a document inline fails to "
        "satisfy **Design doc:** — the exact mistake that dropped a provider slot"
    )
