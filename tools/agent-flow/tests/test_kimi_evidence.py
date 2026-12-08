"""Kimi evidence normalization and failure cases."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_flow.backends.kimi.evidence import prepare_review_evidence
from agent_flow.contracts import ReviewRequest
from agent_flow.exceptions import ValidationError


def _request(tmp_path: Path, context: str, scope: str = "design review") -> ReviewRequest:
    return ReviewRequest(
        request_path=tmp_path / "request.md",
        repository=tmp_path,
        branch=None,
        review_scope=scope,
        output_file="review.md",
        date=None,
        requirements=[],
        constraints=[],
        evidence="",
        review_focus=[],
        raw_markdown=f"# Review Request\n\n## Context\n\n{context}\n\n## Requirements\n",
    )


def test_design_only_accepts_annotated_relative_path(tmp_path: Path) -> None:
    design = tmp_path / "planning" / "design.md"
    design.parent.mkdir()
    design.write_text("design", encoding="utf-8")
    request = _request(tmp_path, "**Design doc:** `planning/design.md` *(if applicable)*")

    plan = prepare_review_evidence(request, tmp_path / "run")

    assert plan.entries[0].kind == "design"
    assert plan.entries[0].staged_path.read_text(encoding="utf-8") == "design"
    assert plan.entries[0].original == "planning/design.md"


def test_bundle_annotations_and_external_absolute_path(tmp_path: Path) -> None:
    external = tmp_path.parent / "external bundle.txt"
    external.write_text("bundle", encoding="utf-8")
    request = _request(tmp_path, f"**Review bundle:** `{external}` · **lines: 12**")

    plan = prepare_review_evidence(request, tmp_path / "run")

    assert plan.entries[0].line_count == 12
    assert plan.entries[0].staged_path.read_text(encoding="utf-8") == "bundle"


def test_bundle_annotation_accepts_backtick_quoted_line_count(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle.txt"
    bundle.write_text("bundle", encoding="utf-8")
    repository = Path(__file__).resolve().parents[3]
    template = repository / "platforms/claude/skills/workflows/planning/REVIEW-REQUEST-TEMPLATE.md"
    template_line = next(
        line
        for line in template.read_text(encoding="utf-8").splitlines()
        if line.startswith("**Review bundle:**")
    )
    context = template_line.replace("`<repo-relative path>`", f"`{bundle}`").replace("<N>", "12")
    request = _request(tmp_path, context)

    plan = prepare_review_evidence(request, tmp_path / "run")

    assert plan.entries[0].line_count == 12


def test_bundle_and_design_are_both_staged(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle.txt"
    bundle.write_text("code", encoding="utf-8")
    design = tmp_path / "design.md"
    design.write_text("design", encoding="utf-8")
    request = _request(
        tmp_path,
        f"**Review bundle:** `{bundle}` · **lines: 1**\n**Design doc:** `{design}`",
    )

    plan = prepare_review_evidence(request, tmp_path / "run")

    assert [entry.kind for entry in plan.entries] == ["bundle", "design"]


def test_none_design_does_not_replace_bundle(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle.txt"
    bundle.write_text("code", encoding="utf-8")
    request = _request(
        tmp_path,
        f"**Design doc:** none.\n**Review bundle:** `{bundle}` — 1 lines.",
    )
    plan = prepare_review_evidence(request, tmp_path / "run")
    assert [entry.kind for entry in plan.entries] == ["bundle"]


@pytest.mark.parametrize(
    "context",
    [
        "**Design doc:** planning/design.md",
        "**Design doc:** ``",
        "**Design doc:** `unterminated",
        "**Review bundle:** `a` `b`",
        "**Review bundle:** `a` — lines: zero",
    ],
)
def test_malformed_locators_fail_before_staging(tmp_path: Path, context: str) -> None:
    with pytest.raises(ValidationError):
        prepare_review_evidence(_request(tmp_path, context), tmp_path / "run")


@pytest.mark.parametrize(
    ("context", "message"),
    [
        ("**Design doc:** `missing.md`", "readable regular file"),
        ("**Design doc:** `../escape.md`", "escapes Repository"),
    ],
)
def test_unreadable_or_escaping_locator_fails_before_staging(
    tmp_path: Path, context: str, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        prepare_review_evidence(_request(tmp_path, context), tmp_path / "run")
    assert not (tmp_path / "run" / "evidence").exists()


def test_backtick_quoted_malformed_count_reports_the_count(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle.txt"
    bundle.write_text("bundle", encoding="utf-8")
    request = _request(tmp_path, f"**Review bundle:** `{bundle}` · **lines: `zero`**")

    with pytest.raises(ValidationError, match="malformed line-count annotation"):
        prepare_review_evidence(request, tmp_path / "run")


def test_duplicate_locator_fails(tmp_path: Path) -> None:
    design = tmp_path / "design.md"
    design.write_text("design", encoding="utf-8")
    context = f"**Design doc:** `{design}`\n**Design doc:** `{design}`"
    with pytest.raises(ValidationError, match="duplicated"):
        prepare_review_evidence(_request(tmp_path, context), tmp_path / "run")


def test_article_is_rejected_even_with_other_evidence(tmp_path: Path) -> None:
    design = tmp_path / "design.md"
    design.write_text("design", encoding="utf-8")
    context = f"**Article:** `draft.md`\n**Design doc:** `{design}`"
    with pytest.raises(ValidationError, match="does not support article"):
        prepare_review_evidence(_request(tmp_path, context), tmp_path / "run")


def test_option_scope_is_rejected_before_git(tmp_path: Path) -> None:
    design = tmp_path / "design.md"
    design.write_text("design", encoding="utf-8")
    request = _request(tmp_path, f"**Design doc:** `{design}`", scope="--output=x")
    with pytest.raises(ValidationError, match="option-shaped"):
        prepare_review_evidence(request, tmp_path / "run")


def test_missing_evidence_is_actionable(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="requires working-tree") as excinfo:
        prepare_review_evidence(_request(tmp_path, "no locators"), tmp_path / "run")
    assert str(excinfo.value).startswith("Review requires working-tree")
    assert "Kimi" not in str(excinfo.value)


@pytest.mark.parametrize("annotation", ["lines: 0", "lines: -5", "lines: 2 · lines: 3"])
def test_bundle_rejects_invalid_or_conflicting_counts(tmp_path: Path, annotation: str) -> None:
    bundle = tmp_path / "bundle.txt"
    bundle.write_text("code", encoding="utf-8")
    request = _request(tmp_path, f"**Review bundle:** `{bundle}` · {annotation}")
    with pytest.raises(ValidationError, match="line count|conflicting"):
        prepare_review_evidence(request, tmp_path / "run")
