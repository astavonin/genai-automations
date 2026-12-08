"""Contracts for Kimi flow-skill launchers and their shared case matrix."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_flow import cli as generic_cli
from agent_flow import rounds
from agent_flow import status

REPOSITORY = Path(__file__).resolve().parents[3]
SKILLS = REPOSITORY / "platforms/kimi/skills"
FIXTURE = Path(__file__).parent / "fixtures/kimi-command-cases.json"


def _contract() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("name", "command", "usage", "prompt"),
    [
        (
            "flow-review",
            "review",
            "Usage: /flow-review <review-request>",
            "Review request path?",
        ),
        (
            "flow-status",
            "status",
            "Usage: /flow-status <issue-folder>",
            "Issue folder path?",
        ),
    ],
)
def test_flow_skill_preserves_the_thin_literal_dispatch_contract(
    name: str, command: str, usage: str, prompt: str
) -> None:
    text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")

    assert f"name: {name}" in text
    assert "type: flow" in text
    assert "Later positional arguments are outside the supported contract." in text
    assert "`$0`" in text
    assert "`$1`" in text
    assert prompt in text
    assert usage in text
    assert f"agent-flow {command} --" in text
    assert "embedded single quote as `'\\''`" in text
    assert "Never evaluate the path or execute raw `$ARGUMENTS`." in text
    assert "repository root" in text
    assert "from `PATH`" in text
    assert "Do not retry" in text
    assert "End the turn after relaying." in text


def test_review_skill_uses_unbounded_background_execution_and_stops_after_relay() -> None:
    text = (SKILLS / "flow-review/SKILL.md").read_text(encoding="utf-8")

    assert "run_in_background=true" in text
    assert "disable_timeout=true" in text
    assert "automatic completion notification" in text
    assert "do not poll" in text
    assert "Do not open, summarize or interpret the published artifact" in text
    assert "`COMPLETE` is an execution verdict, not approval." in text


def test_status_skill_discloses_model_cost_and_builtin_status_boundary() -> None:
    text = (SKILLS / "flow-status/SKILL.md").read_text(encoding="utf-8")

    assert "costs one main-model turn" in text
    assert "agent-flow status -- <issue-folder>` directly" in text
    assert "Built-in `/status`" in text
    assert "exit-127 `command not found`" in text


def test_case_matrix_registry_and_required_failure_cases_are_complete() -> None:
    contract = _contract()
    cases = contract["cases"]
    unchecked = contract["unchecked"]
    case_ids = [case["id"] for case in cases]
    unchecked_ids = [item["id"] for item in unchecked]

    assert len(case_ids) == len(set(case_ids))
    assert len(unchecked_ids) == len(set(unchecked_ids))
    assert set(case_ids) == set(contract["registry"]["cases"])
    assert set(unchecked_ids) == set(contract["registry"]["unchecked"])
    assert {"TUI-01", "TUI-02", "ENGINE-01", "LIVE-01"} == set(unchecked_ids)
    assert {
        "ARG-03",
        "ARG-04",
        "ARG-06",
        "ARG-07",
        "PATH-01",
        "PATH-03",
        "ERR-01",
        "ERR-03",
    } <= set(case_ids)
    for case in cases:
        assert case["id"].split("-")[0] == case["requirement"]
        assert case["command"] in {"review", "status"}
        assert case["expected"]
    assert {case["requirement"] for case in cases} == set(contract["requirements"])
    relay_error = next(case for case in cases if case["id"] == "ERR-02")
    assert rounds.REQUEST_PREPARATION in relay_error["expected"]["stderr"]


def test_review_cli_separator_preserves_one_hostile_request_path(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    request = Path("planning/a b/'quote';$(touch BAD)/--request.md")
    artifact = Path("run/review.md")
    seen = {}
    parsed_request = object()

    def fake_parse(value):
        seen["request"] = value
        return parsed_request

    def fake_run(value, config):
        seen["run_request"] = value
        return artifact

    monkeypatch.setattr(rounds, "parse_round_request", fake_parse)
    monkeypatch.setattr(rounds, "run_round_review", fake_run)

    assert generic_cli.main(["review", "--", str(request)]) == 0
    assert seen == {"request": request, "run_request": parsed_request}
    assert capsys.readouterr().out == f"{artifact}\n"


def test_status_cli_separator_preserves_an_option_shaped_issue_path(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen = {}

    def fake_status(value):
        seen["issue"] = value
        return "NO ACTIVE WORKFLOW"

    monkeypatch.setattr(status, "render_run_status", fake_status)

    assert generic_cli.main(["status", "--", "--status"]) == 0
    assert seen == {"issue": Path("--status")}
    assert capsys.readouterr().out == "NO ACTIVE WORKFLOW\n"
