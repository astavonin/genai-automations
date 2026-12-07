"""Real-Git evidence isolation for neutral working-tree reviews."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from agent_flow.progress import ProgressConfig
from agent_flow.rounds import run_round_review
from test_rounds import _install_backends, _request

pytestmark = pytest.mark.integration


def _git(repository: Path, *arguments: str) -> None:
    subprocess.run(
        ["git", *arguments],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
    )


def test_working_tree_excludes_current_and_previous_review_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request_path = _request(tmp_path)
    request_path.write_text(
        request_path.read_text(encoding="utf-8").replace("`design review`", "`working-tree`"),
        encoding="utf-8",
    )
    repository = tmp_path / "repo"
    previous = repository / "planning" / "issue" / "round-reviews" / "run-old"
    previous.mkdir(parents=True)
    (previous / "old-provider.json").write_text("old review", encoding="utf-8")
    _git(repository, "init")
    _git(repository, "config", "user.name", "agent-flow tests")
    _git(repository, "config", "user.email", "agent-flow@example.invalid")
    _git(repository, "add", "-f", ".")
    _git(repository, "commit", "-m", "Baseline")
    _install_backends(monkeypatch)

    artifact = run_round_review(request_path, ProgressConfig())

    evidence = artifact.parent / "evidence"
    assert "round-reviews" not in (evidence / "untracked-files.txt").read_text(encoding="utf-8")
    assert not (evidence / "working-tree" / "planning" / "issue" / "round-reviews").exists()
    assert "old-provider.json" not in (evidence / "working-tree.diff").read_text(encoding="utf-8")
