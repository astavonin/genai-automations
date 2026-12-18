"""Kimi home resolution, inherited environment, and preflight diagnostics."""

from __future__ import annotations

import ctypes
import errno
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import subprocess

import pytest

from agent_flow.backends.kimi import environment as kimi_environment
from agent_flow.backends.kimi.environment import (
    prepare_environment,
    require_inotify_headroom,  # bound at import, before conftest stubs the module attribute
    resolve_kimi_home,
)
from agent_flow.exceptions import WorkflowViolationError


def test_kimi_home_defaults_to_the_users_real_home(
    real_kimi_home_default: None,
) -> None:
    """The dedicated sanitized home was the default and broke authentication.

    OAuth tokens are per-home files, so a relocated home is an unauthenticated
    home: kimi-flow review failed with "provider managed:kimi-code has no
    credential configured" on a machine where interactive kimi worked.
    """
    assert resolve_kimi_home() == Path("/nonexistent-test-home") / ".kimi-code"


def test_kimi_home_override_still_redirects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AGENT_FLOW_KIMI_HOME", str(tmp_path / "custom"))
    assert resolve_kimi_home() == (tmp_path / "custom").resolve()


def test_environment_is_inherited_not_allowlisted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Filtering the environment cannot tell a needed credential from an unwanted one.

    The allowlist dropped every provider variable the user had not declared in
    config, which is the second half of the authentication failure above.
    """
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("SOME_PROVIDER_TOKEN", "carried-through")
    environment = prepare_environment(home, "review", ["kimi"], tmp_path, tmp_path, tmp_path)
    assert environment["SOME_PROVIDER_TOKEN"] == "carried-through"
    assert environment["KIMI_CODE_HOME"] == str(home)


def test_preflight_records_argv_and_permission_source(tmp_path: Path) -> None:
    """--auto is interactive-only: the CLI rejects it alongside --prompt.

    Headless runs therefore take permissions from the home's config, and the
    record says so rather than implying a flag was passed.
    """
    import json

    home = tmp_path / "home"
    home.mkdir()
    argv = ["kimi", "--prompt", "task", "--output-format", "stream-json"]
    prepare_environment(home, "review", argv, tmp_path, tmp_path, tmp_path / "state")
    record = next((tmp_path / "state" / "preflight").glob("*.json"))
    payload = json.loads(record.read_text(encoding="utf-8"))
    assert payload["permission_mode"] == "config-default"
    assert payload["argv"] == argv


def test_preflight_diagnostics_are_retained_under_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("agent_flow.backends.kimi.environment._MAX_PREFLIGHT_RECORDS", 2)
    home = tmp_path / "home"
    home.mkdir()
    for _ in range(4):
        prepare_environment(home, "review", ["kimi"], tmp_path, tmp_path, tmp_path / "state")
    assert len(list((tmp_path / "state" / "preflight").glob("*.json"))) == 2


def test_preflight_pruning_tolerates_peer_disappearance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "state"
    records = root / "preflight"
    records.mkdir(parents=True)
    for name in ("first.json", "second.json"):
        (records / name).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(kimi_environment, "_MAX_PREFLIGHT_RECORDS", 0)
    original_mtime = kimi_environment._preflight_mtime

    def remove_while_sorting(path: Path) -> int:
        modified = original_mtime(path)
        path.unlink()
        return modified

    monkeypatch.setattr(kimi_environment, "_preflight_mtime", remove_while_sorting)

    kimi_environment._prune_preflight_records(root)

    assert list(records.glob("*.json")) == []


def test_preflight_pruning_is_safe_under_concurrent_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(kimi_environment, "_MAX_PREFLIGHT_RECORDS", 2)
    home = tmp_path / "home"
    home.mkdir()

    def run_preflight(_index: int) -> None:
        prepare_environment(home, "review", ["kimi"], tmp_path, tmp_path, tmp_path / "state")

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(run_preflight, range(16)))

    assert len(list((tmp_path / "state" / "preflight").glob("*.json"))) == 2


def _write_setup_config(
    home: Path, provider: str = "managed:kimi-code", include_default: bool = True
) -> None:
    home.mkdir(exist_ok=True)
    default = 'default_model = "test-alias"\n\n' if include_default else ""
    (home / "config.toml").write_text(
        f"""{default}[providers."{provider}"]
type = "kimi"

[models."test-alias"]
provider = "{provider}"
model = "test"
""",
        encoding="utf-8",
    )


def _stub_doctor(monkeypatch: pytest.MonkeyPatch, returncode: int = 0) -> None:
    monkeypatch.setattr(kimi_environment, "resolve_kimi_binary", lambda: "/fake/kimi")
    monkeypatch.setattr(
        kimi_environment.subprocess,
        "run",
        lambda argv, **kwargs: subprocess.CompletedProcess(argv, returncode),
    )


def test_setup_requires_a_default_model_when_no_override_is_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    _write_setup_config(home, include_default=False)
    _stub_doctor(monkeypatch)

    with pytest.raises(WorkflowViolationError, match="default_model is missing"):
        kimi_environment.validate_kimi_setup(home)


def test_setup_rejects_an_unknown_model_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    _write_setup_config(home)
    _stub_doctor(monkeypatch)

    with pytest.raises(WorkflowViolationError, match="unknown-alias.*not defined"):
        kimi_environment.validate_kimi_setup(home, "unknown-alias")


def test_setup_surfaces_invalid_configuration_before_model_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    _write_setup_config(home)
    _stub_doctor(monkeypatch, returncode=1)

    with pytest.raises(WorkflowViolationError, match="configuration is invalid"):
        kimi_environment.validate_kimi_setup(home)


def test_setup_bounds_configuration_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    _write_setup_config(home)
    monkeypatch.setattr(kimi_environment, "resolve_kimi_binary", lambda: "/fake/kimi")

    def expire_doctor(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"])

    monkeypatch.setattr(kimi_environment.subprocess, "run", expire_doctor)

    with pytest.raises(WorkflowViolationError, match="validation timed out after 30 seconds"):
        kimi_environment.validate_kimi_setup(home)


def test_non_oauth_provider_does_not_require_managed_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    _write_setup_config(home, provider="custom")
    _stub_doctor(monkeypatch)

    kimi_environment.validate_kimi_setup(home)


def test_exhausted_inotify_limit_fails_before_kimi_launches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression: kimi exited 0 with no output when the per-user inotify limit was full.

    Two spec-review launches reported only "completed without producing a final
    response"; the cause, EMFILE on a watcher, was visible only in kimi-code.log.
    """
    closed: list[int] = []
    grants = iter([10, 11])

    def init() -> int:
        descriptor = next(grants, -1)
        if descriptor < 0:
            ctypes.set_errno(errno.EMFILE)
        return descriptor

    monkeypatch.setattr(kimi_environment, "_inotify_init", init)
    monkeypatch.setattr(kimi_environment.os, "close", closed.append)

    with pytest.raises(WorkflowViolationError, match=r"only 2 of 4 inotify instances.*sysctl"):
        require_inotify_headroom()
    assert closed == [10, 11]


def test_inotify_headroom_passes_and_releases_what_it_probed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    closed: list[int] = []
    counter = iter(range(20, 30))
    monkeypatch.setattr(kimi_environment, "_inotify_init", lambda: next(counter))
    monkeypatch.setattr(kimi_environment.os, "close", closed.append)

    require_inotify_headroom()

    assert closed == [20, 21, 22, 23]


def test_setup_checks_inotify_headroom_before_anything_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def exhausted() -> None:
        raise WorkflowViolationError("inotify exhausted")

    monkeypatch.setattr(kimi_environment, "require_inotify_headroom", exhausted)

    with pytest.raises(WorkflowViolationError, match="inotify exhausted"):
        kimi_environment.validate_kimi_setup(tmp_path / "missing-home")
