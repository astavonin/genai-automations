"""Single-request-snapshot lifecycle regression tests."""

from __future__ import annotations

from pathlib import Path

from agent_flow.contracts import ReviewRequest
from agent_flow.invocation import PreparedInvocation
from agent_flow.workflow import run_review


class _Backend:
    name = "test-flow"
    display_name = "Test"
    exec_phase = "test_exec"

    def prepare_review(self, request: ReviewRequest) -> PreparedInvocation:
        request.request_path.write_text("changed on disk to another repository", encoding="utf-8")
        return PreparedInvocation.transient("review", request.repository, "Review")

    def invoke(self, prepared, reporter, on_started=None):
        if on_started:
            on_started()
        return {
            "final_status": "APPROVE",
            "summary": "Reviewed",
            "findings": [],
            "requirement_coverage": [],
            "verification_gaps": [],
            "recommendation": "Approve",
        }


def test_request_snapshot_controls_repository_and_output_after_source_changes(
    tmp_path: Path,
) -> None:
    repository_a = tmp_path / "repo-a"
    repository_b = tmp_path / "repo-b"
    repository_a.mkdir()
    repository_b.mkdir()
    request_path = tmp_path / "request.md"
    request_path.write_text("original", encoding="utf-8")
    request = ReviewRequest(
        request_path=request_path,
        repository=repository_a,
        branch=None,
        review_scope="working-tree",
        output_file="planning/review.md",
        date=None,
        requirements=["Review"],
        constraints=["Review only"],
        evidence="true",
        review_focus=["correctness"],
        raw_markdown="original request bytes",
    )

    destination = run_review(request, _Backend(), request.output_path)

    assert destination == repository_a / "planning" / "review.md"
    assert destination.exists()
    assert not (repository_b / "planning" / "review.md").exists()
    assert request_path.read_text(encoding="utf-8") == "changed on disk to another repository"
