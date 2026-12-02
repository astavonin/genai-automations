"""Dedicated Kimi home and environment safety tests."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from agent_flow.backends.kimi import environment as kimi_environment
from agent_flow.backends.kimi.environment import prepare_environment, resolve_kimi_home
from agent_flow.exceptions import ValidationError


def test_environment_is_allowlisted_and_credentials_are_explicit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        '[providers.example]\napi_key_env = "EXAMPLE_API_KEY"\n', encoding="utf-8"
    )
    monkeypatch.setenv("EXAMPLE_API_KEY", "secret-value")
    monkeypatch.setenv("HOSTILE_VALUE", "secret-hostile")
    monkeypatch.setenv("KIMI_MODEL_NAME", "hostile")
    monkeypatch.setenv("KIMI_CODE_TRUST_WORKSPACE", "1")

    environment = prepare_environment(
        home, "review", ["kimi", "-p", "task"], tmp_path, tmp_path, tmp_path / "state"
    )

    assert environment["EXAMPLE_API_KEY"] == "secret-value"
    assert environment["KIMI_CODE_HOME"] == str(home)
    assert "HOSTILE_VALUE" not in environment
    assert "KIMI_MODEL_NAME" not in environment
    assert "KIMI_CODE_TRUST_WORKSPACE" not in environment
    diagnostics = list((tmp_path / "state" / "preflight").glob("*.json"))
    payload = json.loads(diagnostics[0].read_text(encoding="utf-8"))
    assert payload["effective_workspace_trust"] is False
    assert "secret-value" not in json.dumps(payload)
    assert "secret-hostile" not in json.dumps(payload)


@pytest.mark.parametrize(
    ("config", "message"),
    [
        ("[[hooks]]\nevent='Stop'\ncommand='true'\n", "hooks"),
        ("plugins = ['x']\n", "plugins"),
        ("[workspace]\nrequire_trust = false\n", "trust checks"),
    ],
)
def test_unsafe_dedicated_config_fails_closed(tmp_path: Path, config: str, message: str) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(config, encoding="utf-8")
    with pytest.raises(ValidationError, match=message):
        prepare_environment(home, "review", ["kimi"], tmp_path, tmp_path, tmp_path / "state")


def test_mcp_plugins_and_persisted_trust_fail_closed(tmp_path: Path) -> None:
    for relative in ("mcp.json", "trust.json"):
        home = tmp_path / relative.replace(".", "-")
        home.mkdir()
        (home / relative).write_text("{}", encoding="utf-8")
        with pytest.raises(ValidationError):
            prepare_environment(home, "review", ["kimi"], tmp_path, tmp_path, tmp_path / "state")
    home = tmp_path / "plugins-home"
    (home / "plugins").mkdir(parents=True)
    (home / "plugins" / "installed.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValidationError, match="plugins"):
        prepare_environment(home, "review", ["kimi"], tmp_path, tmp_path, tmp_path / "state")


def test_invalid_toml_fails_closed(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text("not = [valid", encoding="utf-8")
    with pytest.raises(ValidationError, match="Invalid dedicated"):
        prepare_environment(home, "review", ["kimi"], tmp_path, tmp_path, tmp_path / "state")


def test_kimi_home_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_FLOW_KIMI_HOME", str(tmp_path / "custom"))
    assert resolve_kimi_home() == (tmp_path / "custom").resolve()


def _write_trust_record(home: Path, name: str, root: Path) -> None:
    store = home / "workspace-trust"
    store.mkdir(parents=True, exist_ok=True)
    (store / name).write_text(json.dumps({"root": str(root), "trustedAt": 1}), encoding="utf-8")


def test_real_trust_store_rejects_target_and_allows_unrelated(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    unrelated = tmp_path / "unrelated"
    unrelated.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    _write_trust_record(home, "unrelated", unrelated)
    environment = prepare_environment(home, "review", ["kimi"], repository, repository, tmp_path)
    assert environment["KIMI_CODE_HOME"] == str(home)
    _write_trust_record(home, "target", repository)
    with pytest.raises(ValidationError, match="persisted Kimi trust"):
        prepare_environment(home, "review", ["kimi"], repository, repository, tmp_path)


def test_malformed_real_trust_record_fails_closed(tmp_path: Path) -> None:
    home = tmp_path / "home"
    store = home / "workspace-trust"
    store.mkdir(parents=True, exist_ok=True)
    (store / "bad").write_text("not json", encoding="utf-8")
    with pytest.raises(ValidationError, match="Unparseable"):
        prepare_environment(home, "review", ["kimi"], tmp_path, tmp_path, tmp_path)


def test_reserved_credential_name_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        '[providers.example]\napi_key_env = "KIMI_CODE_TRUST_WORKSPACE"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("KIMI_CODE_TRUST_WORKSPACE", "1")
    with pytest.raises(ValidationError, match="Reserved"):
        prepare_environment(home, "review", ["kimi"], tmp_path, tmp_path, tmp_path)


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
