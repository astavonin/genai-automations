"""Schema, rendering, atomic publication, and prepared-resource tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_flow.artifacts import publish_text
from agent_flow.exceptions import WorkflowViolationError
from agent_flow.invocation import PreparedInvocation
from agent_flow.output import render_review_output, validate_response


def _review() -> dict:
    return {
        "final_status": "REQUEST CHANGES",
        "summary": "Summary",
        "findings": [
            {
                "severity": "High",
                "title": "Failure",
                "evidence": "Evidence",
                "recommendation": "Fix",
            }
        ],
        "requirement_coverage": [
            {"requirement": "Requirement", "status": "partial", "notes": "Notes"}
        ],
        "verification_gaps": ["Gap"],
        "recommendation": "Change",
    }


def test_response_validation_and_rendering() -> None:
    result = validate_response("review", _review())
    rendered = render_review_output(result)
    assert "### High: Failure" in rendered
    assert "`partial` Requirement: Notes" in rendered
    assert "- Gap" in rendered


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda value: value.pop("summary"), "missing required field"),
        (lambda value: value.update(extra=True), "unsupported field"),
        (lambda value: value.update(findings={}), "must be an array"),
        (lambda value: value.update(final_status="UNKNOWN"), "must be one of"),
        (lambda value: value["findings"][0].update(title=1), "must be a string"),
        (lambda value: value["findings"][0].update(extra=1), "unsupported field"),
    ],
)
def test_response_validation_rejects_bad_shapes(mutate, message: str) -> None:
    value = _review()
    mutate(value)
    with pytest.raises(WorkflowViolationError, match=message):
        validate_response("review", value)


def test_response_validation_rejects_non_object() -> None:
    with pytest.raises(WorkflowViolationError, match="object"):
        validate_response("review", [])


def test_atomic_publication_replaces_content(tmp_path: Path) -> None:
    destination = tmp_path / "review.md"
    destination.write_text("old", encoding="utf-8")
    publish_text(destination, "new")
    assert destination.read_text(encoding="utf-8") == "new"
    assert not list(tmp_path.glob("*.tmp"))


def test_atomic_publication_cleans_temporary_file_on_replace_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    destination = tmp_path / "review.md"
    monkeypatch.setattr(
        "agent_flow.artifacts.os.replace", lambda *_: (_ for _ in ()).throw(OSError("disk"))
    )
    with pytest.raises(OSError, match="disk"):
        publish_text(destination, "partial")
    assert not destination.exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_prepared_invocation_closes_only_its_owned_directory(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    one = PreparedInvocation("review", tmp_path, "one", run_directory=first)
    two = PreparedInvocation("review", tmp_path, "two", run_directory=second)
    one.close()
    one.close()
    assert not first.exists()
    assert second.exists()
    with pytest.raises(RuntimeError):
        with one:
            pass
    with two:
        pass
    assert not second.exists()


def test_prepared_invocation_cleanup_does_not_mask_primary_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run = tmp_path / "run"
    run.mkdir()
    prepared = PreparedInvocation("review", tmp_path, "prompt", run_directory=run)

    def fail_cleanup(_path: Path) -> None:
        raise OSError("cleanup")

    monkeypatch.setattr("agent_flow.invocation.shutil.rmtree", fail_cleanup)
    with pytest.raises(ValueError, match="primary"):
        with prepared:
            raise ValueError("primary")
    assert "cleanup also failed" in capsys.readouterr().err


def test_prepared_invocation_cleanup_failure_fails_successful_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prepared = PreparedInvocation("review", tmp_path, "prompt", run_directory=tmp_path / "run")
    monkeypatch.setattr(
        "agent_flow.invocation.shutil.rmtree",
        lambda _path: (_ for _ in ()).throw(OSError("cleanup")),
    )
    with pytest.raises(OSError, match="cleanup"):
        with prepared:
            pass


def test_atomic_publication_registers_path_before_creation(tmp_path: Path) -> None:
    observations = []

    def register(path: Path) -> None:
        observations.append((path, path.exists()))

    publish_text(tmp_path / "review.md", "content", register)

    assert len(observations) == 1
    assert observations[0][1] is False
    assert not observations[0][0].exists()


def test_atomic_publication_registration_failure_creates_no_file(tmp_path: Path) -> None:
    def fail_registration(_path: Path) -> None:
        raise OSError("registry unavailable")

    with pytest.raises(OSError, match="registry unavailable"):
        publish_text(tmp_path / "review.md", "content", fail_registration)

    assert list(tmp_path.iterdir()) == []


def test_atomic_publication_cleans_file_on_write_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os

    class _FailWrite:
        def __init__(self, handle) -> None:
            self.handle = handle

        def __enter__(self):
            return self

        def write(self, _content):
            raise OSError("write")

        def __exit__(self, *args):
            self.handle.close()

    original_fdopen = os.fdopen
    monkeypatch.setattr(
        "agent_flow.artifacts.os.fdopen",
        lambda descriptor, mode, encoding: _FailWrite(
            original_fdopen(descriptor, mode, encoding=encoding)
        ),
    )
    with pytest.raises(OSError, match="write"):
        publish_text(tmp_path / "review.md", "content")
    assert not list(tmp_path.iterdir())


def test_atomic_publication_cleans_file_on_close_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os

    class _FailClose:
        def __init__(self, handle) -> None:
            self.handle = handle

        def __enter__(self):
            return self.handle

        def __exit__(self, *args):
            self.handle.close()
            raise OSError("close")

    original_fdopen = os.fdopen
    monkeypatch.setattr(
        "agent_flow.artifacts.os.fdopen",
        lambda descriptor, mode, encoding: _FailClose(
            original_fdopen(descriptor, mode, encoding=encoding)
        ),
    )
    with pytest.raises(OSError, match="close"):
        publish_text(tmp_path / "review.md", "content")
    assert not list(tmp_path.iterdir())
