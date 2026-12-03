"""Schema-rejection retry and rejected-payload retention.

Only the Claude backend has CLI-side schema enforcement (``--json-schema``).
``kimi`` has no equivalent flag, so its schema is advisory: a smoke review was
lost to ``requirement_coverage[0] is missing required field 'notes'`` with the
payload discarded, leaving nothing to tell model drift from an over-strict
schema.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_flow.contracts import ReviewRequest
from agent_flow.exceptions import WorkflowViolationError
from agent_flow.invocation import PreparedInvocation
from agent_flow.progress import ProgressConfig
from agent_flow.workflow import MAX_RESPONSE_ATTEMPTS, run_review

_VALID = {
    "final_status": "APPROVE",
    "summary": "Reviewed",
    "findings": [],
    "requirement_coverage": [],
    "verification_gaps": [],
    "recommendation": "Approve",
}

# The exact shape the live smoke test produced: a coverage entry without 'notes'.
_INVALID = {**_VALID, "requirement_coverage": [{"requirement": "r", "status": "met"}]}


class _Backend:
    name = "test-flow"
    display_name = "Test"
    exec_phase = "test_exec"

    def __init__(self, responses: list[dict]) -> None:
        self.responses = responses
        self.calls = 0

    def prepare_review(self, request: ReviewRequest) -> PreparedInvocation:
        return PreparedInvocation.transient("review", request.repository, "Review")

    def invoke(self, prepared, reporter, on_started=None):
        if on_started:
            on_started()
        self.calls += 1
        return self.responses[min(self.calls - 1, len(self.responses) - 1)]


def _request(tmp_path: Path) -> ReviewRequest:
    repository = tmp_path / "repo"
    repository.mkdir()
    request_path = tmp_path / "request.md"
    request_path.write_text("request", encoding="utf-8")
    return ReviewRequest(
        request_path=request_path,
        repository=repository,
        branch=None,
        review_scope="working-tree",
        output_file="out.md",
        date=None,
        requirements=[],
        constraints=[],
        evidence="",
        review_focus=[],
        raw_markdown="",
    )


def _config(tmp_path: Path) -> ProgressConfig:
    return ProgressConfig(
        namespace="test-flow",
        mode="quiet",
        state_home=tmp_path / "state",
        log_enabled=True,
    )


def test_an_invalid_response_is_retried_once_and_the_retry_is_accepted(
    tmp_path: Path,
) -> None:
    request = _request(tmp_path)
    backend = _Backend([_INVALID, _VALID])

    output = run_review(request, backend, tmp_path / "out.md", _config(tmp_path))

    assert backend.calls == 2
    assert output.exists()


def test_two_invalid_responses_fail_and_name_the_retained_payload(
    tmp_path: Path,
) -> None:
    request = _request(tmp_path)
    backend = _Backend([_INVALID])

    with pytest.raises(WorkflowViolationError) as error:
        run_review(request, backend, tmp_path / "out.md", _config(tmp_path))

    message = str(error.value)
    assert backend.calls == MAX_RESPONSE_ATTEMPTS
    assert "notes" in message
    assert f"after {MAX_RESPONSE_ATTEMPTS} attempts" in message
    assert "Rejected payload retained at" in message


def test_the_rejected_payload_is_readable_after_the_halt(tmp_path: Path) -> None:
    """The halt message must lead to the actual payload, not just a field name."""
    request = _request(tmp_path)
    backend = _Backend([_INVALID])

    with pytest.raises(WorkflowViolationError) as error:
        run_review(request, backend, tmp_path / "out.md", _config(tmp_path))

    retained = Path(
        str(error.value).rsplit("Rejected payload retained at ", 1)[1].rstrip(".")
    )
    body = retained.read_text(encoding="utf-8")
    assert "schema rejection" in body
    payload = json.loads(body.split("\n", 1)[1])
    assert payload["requirement_coverage"] == [{"requirement": "r", "status": "met"}]


def test_one_payload_is_retained_per_attempt(tmp_path: Path) -> None:
    request = _request(tmp_path)
    backend = _Backend([_INVALID])

    with pytest.raises(WorkflowViolationError):
        run_review(request, backend, tmp_path / "out.md", _config(tmp_path))

    records = list((tmp_path / "state").rglob("*-rejected-review-*.json"))
    assert len(records) == MAX_RESPONSE_ATTEMPTS


def test_a_valid_first_response_is_not_retried(tmp_path: Path) -> None:
    request = _request(tmp_path)
    backend = _Backend([_VALID])

    run_review(request, backend, tmp_path / "out.md", _config(tmp_path))

    assert backend.calls == 1
    assert list((tmp_path / "state").rglob("*-rejected-*.json")) == []
