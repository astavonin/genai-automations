"""Real Git evidence and overlapping review-artifact lease tests."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from agent_flow.backends.kimi.evidence import prepare_review_evidence
from agent_flow.artifacts import publish_text
from agent_flow.contracts import ReviewRequest
from agent_flow.exceptions import WorkflowViolationError
from agent_flow.progress import repository_state_key
from agent_flow.repository import ReviewLease, snapshot_repository


def _git(repository: Path, *arguments: str) -> str:
    return subprocess.check_output(["git", *arguments], cwd=repository, text=True).strip()


def _request(repository: Path, scope: str, design: Path | None = None) -> ReviewRequest:
    design_field = f"**Design doc:** `{design}`\n" if design is not None else ""
    return ReviewRequest(
        request_path=repository / "request.md",
        repository=repository,
        branch=None,
        review_scope=scope,
        output_file="review.md",
        date=None,
        requirements=[],
        constraints=[],
        evidence="",
        review_focus=[],
        raw_markdown=f"# Review Request\n\n## Context\n\n{design_field}",
    )


def _repository(tmp_path: Path) -> Path:
    repository = tmp_path / "repo"
    repository.mkdir()
    _git(repository, "init", "-b", "main")
    _git(repository, "config", "user.name", "Agent Flow")
    _git(repository, "config", "user.email", "agent-flow@example.com")
    (repository / "source.txt").write_text("root\n", encoding="utf-8")
    _git(repository, "add", "source.txt")
    _git(repository, "commit", "-m", "Root")
    return repository


def test_single_revision_ignores_ambient_dirty_worktree(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    (repository / "source.txt").write_text("selected\n", encoding="utf-8")
    _git(repository, "add", "source.txt")
    _git(repository, "commit", "-m", "Selected")
    selected = _git(repository, "rev-parse", "HEAD")
    (repository / "source.txt").write_text("unrelated dirty\n", encoding="utf-8")

    plan = prepare_review_evidence(_request(repository, selected), tmp_path / "run")

    diff = plan.entries[0].staged_path.read_text(encoding="utf-8")
    assert "+selected" in diff
    assert "unrelated dirty" not in diff
    tree_source = plan.entries[1].staged_path / "source.txt"
    assert tree_source.read_text(encoding="utf-8") == "selected\n"
    (repository / "source.txt").write_text("changed after staging\n", encoding="utf-8")
    assert tree_source.read_text(encoding="utf-8") == "selected\n"


def test_root_revision_produces_root_patch(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    root = _git(repository, "rev-parse", "HEAD")

    plan = prepare_review_evidence(_request(repository, root), tmp_path / "run")

    assert "+root" in plan.entries[0].staged_path.read_text(encoding="utf-8")


def test_working_tree_records_untracked_paths(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    (repository / "source.txt").write_text("modified\n", encoding="utf-8")
    (repository / "new.txt").write_text("new\n", encoding="utf-8")

    plan = prepare_review_evidence(_request(repository, "working-tree"), tmp_path / "run")

    assert "+modified" in plan.entries[0].staged_path.read_text(encoding="utf-8")
    assert plan.entries[1].staged_path.read_text(encoding="utf-8").strip() == "new.txt"
    snapshot = plan.entries[2].staged_path / "new.txt"
    assert snapshot.read_text(encoding="utf-8") == "new\n"
    (repository / "new.txt").write_text("changed later\n", encoding="utf-8")
    assert snapshot.read_text(encoding="utf-8") == "new\n"


@pytest.mark.parametrize("scope", ["HEAD", "working-tree"])
def test_code_scope_and_design_are_both_staged(tmp_path: Path, scope: str) -> None:
    repository = _repository(tmp_path)
    design = repository / "design.md"
    design.write_text("design", encoding="utf-8")

    plan = prepare_review_evidence(_request(repository, scope, design=design), tmp_path / "run")

    kinds = [entry.kind for entry in plan.entries]
    assert "diff" in kinds
    assert "design" in kinds
    assert plan.entries[-1].staged_path.read_text(encoding="utf-8") == "design"


def test_peer_leases_cover_artifact_creation_and_temporary_publication(tmp_path: Path) -> None:
    first_output = tmp_path / "first.md"
    second_output = tmp_path / "second.md"
    temporary = tmp_path / ".second.md.tmp"
    with ReviewLease(tmp_path, first_output, tmp_path / "state") as first:
        with ReviewLease(tmp_path, second_output, tmp_path / "state") as second:
            second.register(temporary)
            assert second_output in first.allowed_paths()
            assert temporary in first.allowed_paths()
            publish_text(second_output, "second", second.register)
            assert second_output.exists()
            second_output.unlink()
            publish_text(second_output, "replacement", second.register)
            assert second_output.read_text(encoding="utf-8") == "replacement"
        assert second_output in first.allowed_paths(), "completed overlapping peer remains visible"
    assert not first_output.exists()


def test_duplicate_active_output_is_rejected(tmp_path: Path) -> None:
    output = tmp_path / "same.md"
    with ReviewLease(tmp_path, output, tmp_path / "state") as first:
        with pytest.raises(WorkflowViolationError, match="already active"):
            with ReviewLease(tmp_path, output, tmp_path / "state"):
                pass
        assert [path.name for path in (tmp_path / "state").rglob("*.json")] == [first.path.name]


@pytest.mark.parametrize("separator", ["..", "..."])
def test_revision_ranges_have_defined_diff_semantics(tmp_path: Path, separator: str) -> None:
    repository = _repository(tmp_path)
    base = _git(repository, "rev-parse", "HEAD")
    (repository / "source.txt").write_text("range\n", encoding="utf-8")
    _git(repository, "add", "source.txt")
    _git(repository, "commit", "-m", "Range")
    head = _git(repository, "rev-parse", "HEAD")

    plan = prepare_review_evidence(
        _request(repository, f"{base}{separator}{head}"), tmp_path / "run"
    )

    assert "+range" in plan.entries[0].staged_path.read_text(encoding="utf-8")


def test_merge_revision_uses_first_parent_and_records_parent_count(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    _git(repository, "checkout", "-b", "feature")
    (repository / "source.txt").write_text("feature\n", encoding="utf-8")
    _git(repository, "add", "source.txt")
    _git(repository, "commit", "-m", "Feature")
    _git(repository, "checkout", "main")
    (repository / "other.txt").write_text("other\n", encoding="utf-8")
    _git(repository, "add", "other.txt")
    _git(repository, "commit", "-m", "Other")
    _git(repository, "merge", "--no-ff", "feature", "-m", "Merge")
    merge = _git(repository, "rev-parse", "HEAD")

    plan = prepare_review_evidence(_request(repository, merge), tmp_path / "run")

    assert "+feature" in plan.entries[0].staged_path.read_text(encoding="utf-8")
    assert "2 parents" in plan.entries[0].original


def test_working_tree_snapshot_skips_symlink_descendants(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    tracked = repository / "alias"
    tracked.mkdir()
    (tracked / "old.txt").write_text("old\n", encoding="utf-8")
    _git(repository, "add", "alias/old.txt")
    _git(repository, "commit", "-m", "Tracked path")
    (tracked / "old.txt").unlink()
    tracked.rmdir()
    (repository / "real").mkdir()
    (repository / "real" / "current.txt").write_text("selected\n", encoding="utf-8")
    tracked.symlink_to("real", target_is_directory=True)

    plan = prepare_review_evidence(_request(repository, "working-tree"), tmp_path / "run")

    snapshot = plan.entries[2].staged_path
    assert (snapshot / "alias").is_symlink()
    assert (snapshot / "alias" / "current.txt").read_text(encoding="utf-8") == "selected\n"
    (repository / "real" / "current.txt").write_text("changed later\n", encoding="utf-8")
    assert (snapshot / "real" / "current.txt").read_text(encoding="utf-8") == "selected\n"
    metadata = json.loads((snapshot / ".agent-flow-symlinks.json").read_text(encoding="utf-8"))
    assert metadata == {"symlinks": {"alias": "real"}, "skipped_submodules": {}}


def test_working_tree_snapshot_skips_submodule_gitlink(tmp_path: Path) -> None:
    submodule_source = tmp_path / "submodule-source"
    submodule_source.mkdir()
    _git(submodule_source, "init", "-b", "main")
    _git(submodule_source, "config", "user.name", "Agent Flow")
    _git(submodule_source, "config", "user.email", "agent-flow@example.com")
    (submodule_source / "nested.txt").write_text("nested\n", encoding="utf-8")
    _git(submodule_source, "add", "nested.txt")
    _git(submodule_source, "commit", "-m", "Nested root")

    repository = _repository(tmp_path)
    # A local-path submodule add clones through a fresh subprocess that does not
    # inherit the parent repository's local config, so file transport must be
    # allowed via -c on the invocation itself, scoped to this one command only.
    _git(
        repository,
        "-c",
        "protocol.file.allow=always",
        "submodule",
        "add",
        str(submodule_source),
        "body",
    )
    _git(repository, "commit", "-m", "Add submodule")

    plan = prepare_review_evidence(_request(repository, "working-tree"), tmp_path / "run")

    snapshot = plan.entries[2].staged_path
    assert not (snapshot / "body").exists()
    metadata = json.loads((snapshot / ".agent-flow-symlinks.json").read_text(encoding="utf-8"))
    assert metadata["skipped_submodules"] == {"body": "git submodule (gitlink)"}


def test_stale_unlocked_lease_does_not_block_new_review_and_is_reclaimed(tmp_path: Path) -> None:
    state = tmp_path / "state"
    repository = tmp_path / "repo"
    repository.mkdir()
    output = repository / "review.md"
    directory = state / "coordination" / repository_state_key(repository)
    directory.mkdir(parents=True)
    stale = directory / "dead.json"
    stale.write_text(
        json.dumps({"status": "active", "start": 0, "end": None, "artifacts": [str(output)]}),
        encoding="utf-8",
    )

    with ReviewLease(repository, output, state) as first:
        assert output in first.allowed_paths()
    with ReviewLease(repository, output, state) as second:
        assert output in second.allowed_paths()
    assert not stale.exists()


def test_snapshot_tolerates_file_disappearing_before_stat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "source.txt"
    target.write_text("content", encoding="utf-8")
    original_stat = Path.stat
    fired = False

    def disappear_once(path: Path, *args, **kwargs):
        nonlocal fired
        if path == target and not fired:
            fired = True
            raise FileNotFoundError("peer removed the file")
        return original_stat(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", disappear_once)
    assert snapshot_repository(tmp_path) == {}
    assert fired
