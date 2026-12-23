"""`agent-flow check`: the request-side launch checks of every provider, run before any slot."""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from agent_flow import check
from agent_flow.backends.claude.runner import ClaudeBackend
from agent_flow.backends.codex.runner import CodexBackend
from agent_flow.backends.kimi.runner import KimiBackend
from agent_flow.exceptions import AgentFlowError
from agent_flow.markdown_parser import parse_review_request
from agent_flow.repository import ReviewLease
from review_probes import PROBES, ProbeRepository, build_probe_repository, render_request
from test_kimi_flow import _install_fake_kimi

Outcome = tuple[str, str]


@pytest.fixture(scope="module")
def probes(tmp_path_factory: pytest.TempPathFactory) -> ProbeRepository:
    return build_probe_repository(tmp_path_factory.mktemp("probes"))


def _check(request: Path) -> tuple[int, str, str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            code = check.check_main([str(request)])
        except SystemExit as exit_:
            code = int(exit_.code or 0)
    return code, stdout.getvalue(), stderr.getvalue()


def _check_outcome(request: Path) -> Outcome:
    code, _, stderr = _check(request)
    if code == 0:
        return ("accept", "")
    return ("reject", stderr.removeprefix("agent-flow: ").rstrip("\n"))


def _backend_outcome(backend, request_path: Path) -> Outcome:
    request = parse_review_request(request_path)
    try:
        prepared = backend.prepare_review(request)
    except AgentFlowError as error:
        return ("reject", str(error))
    with prepared:
        return ("accept", "")


def _console_check(request: Path, **environment: str) -> subprocess.CompletedProcess[str]:
    script = Path(sys.executable).parent / "agent-flow"
    assert script.is_file(), f"the test interpreter's environment has no agent-flow: {script}"
    return subprocess.run(
        [str(script), "check", str(request)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, **environment},
    )


def _tree(root: Path) -> dict[str, bytes | None]:
    return {
        str(path.relative_to(root)): path.read_bytes() if path.is_file() else None
        for path in sorted(root.rglob("*"))
    }


@pytest.mark.integration
@pytest.mark.parametrize("probe", ["A", "B", "L"])
def test_check_rejects_bundle_locators_the_resolver_refuses(
    probes: ProbeRepository, probe: str
) -> None:
    code, stdout, stderr = _check(probes.request(probe))

    assert code == 1
    assert stdout == ""
    assert stderr.startswith("agent-flow: Review bundle ")
    assert stderr.count("\n") == 1


@pytest.mark.integration
@pytest.mark.parametrize("probe", ["C", "K"])
def test_check_accepts_backticked_bundle_locators(probes: ProbeRepository, probe: str) -> None:
    code, stdout, stderr = _check(probes.request(probe))

    assert code == 0
    assert stdout.startswith("PASS ")
    assert stderr == ""


@pytest.mark.integration
@pytest.mark.parametrize("probe", PROBES)
def test_check_verdict_and_message_match_kimi_and_claude_at_launch(
    probes: ProbeRepository, probe: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_kimi(tmp_path, monkeypatch)
    request = probes.request(probe)

    checked = _check_outcome(request)

    assert checked == _backend_outcome(KimiBackend(), request)
    assert checked == _backend_outcome(ClaudeBackend(), request)


@pytest.mark.integration
@pytest.mark.parametrize("probe", ["D", "E", "F", "I", "J"])
def test_standalone_codex_still_accepts_requests_the_resolver_refuses(
    probes: ProbeRepository, probe: str
) -> None:
    assert _backend_outcome(CodexBackend(), probes.request(probe)) == ("accept", "")


@pytest.mark.integration
@pytest.mark.parametrize(
    ("case", "message"),
    [
        ("missing-section", "agent-flow: Missing required section: Review Focus"),
        ("missing-request", "agent-flow: Request file not found: "),
        ("missing-repository", "agent-flow: Repository does not exist: "),
    ],
)
def test_check_failure_prints_one_message_from_the_raising_step(
    probes: ProbeRepository, tmp_path: Path, case: str, message: str
) -> None:
    request = tmp_path / "request.md"
    design = probes.repository / "docs" / "design.md"
    if case == "missing-section":
        text = render_request(probes.repository, scope="code bundle", context="")
        request.write_text(text.split("## Review Focus")[0], encoding="utf-8")
    elif case == "missing-repository":
        text = render_request(
            tmp_path / "no-such-repository",
            scope="design review",
            context=f"**Design doc:** `{design}`",
        )
        request.write_text(text, encoding="utf-8")

    result = _console_check(request)

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr.startswith(message)
    assert result.stderr.count("\n") == 1
    assert "Traceback" not in result.stderr


@pytest.mark.integration
@pytest.mark.parametrize(
    ("probe", "semantics"),
    [
        ("C", "review bundle plus optional design"),
        ("working-tree", "working-tree plus any supplied bundle/design"),
    ],
)
def test_check_success_prints_counts_then_evidence_semantics(
    probes: ProbeRepository, probe: str, semantics: str
) -> None:
    result = _console_check(probes.request(probe))

    assert result.returncode == 0
    assert result.stdout == f"PASS requirements=2 constraints=1 focus=3 evidence={semantics}\n"
    assert result.stderr == ""


@pytest.mark.integration
@pytest.mark.parametrize("probe", ["C", "working-tree", "E"])
def test_check_removes_its_staging_directory_on_pass_and_on_staging_failure(
    probes: ProbeRepository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, probe: str
) -> None:
    owned = tmp_path / "temporary-root"
    owned.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(owned))
    staged_in: list[Path] = []
    real_prepare = check.prepare_review_evidence

    def recording_prepare(request, run_directory: Path):
        staged_in.append(run_directory)
        return real_prepare(request, run_directory)

    monkeypatch.setattr(check, "prepare_review_evidence", recording_prepare)

    code, _, _ = _check(probes.request(probe))

    assert code == (1 if probe == "E" else 0)
    assert [path.parent for path in staged_in] == [owned]
    assert list(owned.iterdir()) == []


def test_check_removes_its_staging_directory_when_interrupted(
    probes: ProbeRepository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owned = tmp_path / "temporary-root"
    owned.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(owned))

    def interrupted_prepare(request, run_directory: Path):
        (run_directory / "partial.txt").write_text("staged", encoding="utf-8")
        raise KeyboardInterrupt

    monkeypatch.setattr(check, "prepare_review_evidence", interrupted_prepare)

    with pytest.raises(KeyboardInterrupt):
        check.check_request(probes.request("C"))

    assert list(owned.iterdir()) == []


@pytest.mark.integration
def test_check_takes_no_lease_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    probes = build_probe_repository(tmp_path / "probes")
    state = tmp_path / "state"
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    request_path = probes.request("C")
    request = parse_review_request(request_path)

    with ReviewLease(probes.repository, request.output_path):
        repository_before, state_before = _tree(probes.repository), _tree(state)
        request_before = request_path.read_bytes()

        code, _, _ = _check(request_path)

        assert code == 0
        assert _tree(probes.repository) == repository_before
        assert _tree(state) == state_before
        assert request_path.read_bytes() == request_before


@pytest.mark.integration
def test_check_loads_no_provider_backend(probes: ProbeRepository) -> None:
    program = (
        "import sys\n"
        "from agent_flow.check import check_request\n"
        f"check_request(__import__('pathlib').Path({str(probes.request('C'))!r}))\n"
        "print(sorted(m for m in sys.modules if m.startswith('agent_flow.backends')))\n"
    )

    result = subprocess.run(
        [sys.executable, "-c", program], capture_output=True, text=True, check=True
    )

    assert result.stdout == "[]\n"
