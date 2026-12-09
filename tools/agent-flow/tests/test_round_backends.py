"""Neutral adapter parity with the real backend invocation contracts."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_flow.backends.claude.runner import ClaudeBackend
from agent_flow.backends.codex.runner import CodexBackend
from agent_flow.backends.kimi.runner import KimiBackend
from agent_flow.evidence import prepare_review_evidence
from agent_flow.markdown_parser import parse_round_request
from test_kimi_flow import _install_fake_kimi
from test_rounds import _request

pytestmark = pytest.mark.integration


def test_round_adapters_share_prompt_evidence_and_run_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_kimi(tmp_path, monkeypatch)
    request = parse_round_request(_request(tmp_path)).review
    run = request.repository / "planning" / "issue" / "round-reviews" / "run-test"
    run.mkdir(parents=True)
    plan = prepare_review_evidence(request, run)
    prompt = "one shared neutral prompt"

    codex = CodexBackend().prepare_round_review(request, run, plan, prompt)
    claude = ClaudeBackend().prepare_round_review(request, run, plan, prompt)
    kimi = KimiBackend(state_home=run / "progress").prepare_round_review(request, run, plan, prompt)

    assert codex.prompt == prompt
    assert claude.prompt == prompt
    assert claude.additional_directories == (run,)
    assert claude.manifest_path == plan.manifest_path
    assert kimi.prompt == prompt
    assert kimi.prompt_path.read_text(encoding="utf-8") == prompt
    assert "Invoke the `agent-flow-review` skill" in (run / "agent.md").read_text(encoding="utf-8")
    assert (run / "skills" / "agent-flow-review" / "SKILL.md").is_file()
    assert kimi.manifest_path == plan.manifest_path
    assert str(run) in kimi.argv

    kimi.close()

    assert run.is_dir()
    assert plan.manifest_path.is_file()
