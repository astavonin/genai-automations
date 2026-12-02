"""Sanitized Kimi execution environments and fail-closed trust checks."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ...artifacts import publish_text
from ...exceptions import ValidationError
from ...progress import resolve_state_home

_SYSTEM_ENVIRONMENT = {
    "HOME",
    "PATH",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TERM",
    "TMPDIR",
    "USER",
    "LOGNAME",
    "SHELL",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "NODE_EXTRA_CA_CERTS",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "NO_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
    "no_proxy",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
    "AWS_BEARER_TOKEN_BEDROCK",
    "AWS_DEFAULT_REGION",
    "AWS_REGION",
    "AWS_PROFILE",
}
_LEGACY_TRUST_STATE_NAMES = (
    "trust.json",
    "workspace-trust.json",
    "workspace_trust.json",
    "trusted-workspaces.json",
    "trusted_workspaces.json",
    "workspaces.json",
    "trust",
)
_RESERVED_CREDENTIAL_PREFIXES = (
    "KIMI_CODE_",
    "KIMI_MODEL_",
    "KIMI_LOOP_",
    "KIMI_MCP_",
    "KIMI_WEB_",
    "KIMI_LOG_",
    "KIMI_DISABLE_",
    "KIMI_SHELL_",
    "KIMI_TOKEN_",
    "KIMI_SUBAGENT_",
)
_RESERVED_CREDENTIAL_NAMES = {"PATH", "HOME", "SHELL", "USER", "LOGNAME", "TMPDIR"}
_MAX_PREFLIGHT_RECORDS = 50


def resolve_kimi_home() -> Path:
    configured = os.environ.get("AGENT_FLOW_KIMI_HOME")
    if configured:
        return Path(configured).expanduser().resolve()
    xdg_data = os.environ.get("XDG_DATA_HOME")
    if xdg_data:
        return Path(xdg_data).resolve() / "agent-flow" / "kimi-home"
    return Path.home() / ".local" / "share" / "agent-flow" / "kimi-home"


def prepare_environment(
    home: Path,
    operation: str,
    argv: list[str],
    cwd: Path,
    repository: Path | None,
    state_home: Path | None = None,
    additional_directories: tuple[Path, ...] = (),
) -> dict[str, str]:
    config, config_bytes = _load_config(home)
    _validate_config(config, home)
    persisted_trust, effective_trust = _validate_trust_state(
        home,
        repository,
        additional_directories,
    )
    environment = {name: value for name, value in os.environ.items() if name in _SYSTEM_ENVIRONMENT}
    for name in _provider_credential_variables(config):
        if name in os.environ:
            environment[name] = os.environ[name]
    environment["KIMI_CODE_HOME"] = str(home)
    if "KIMI_CODE_TRUST_WORKSPACE" in environment or any(
        name.startswith("KIMI_MODEL_") for name in environment
    ):
        raise ValidationError("Sanitized Kimi environment contains a forbidden runtime override.")
    diagnostic = {
        "operation": operation,
        "repository": str(repository.resolve()) if repository is not None else None,
        "argv": argv,
        "cwd": str(cwd),
        "kimi_code_home": str(home),
        "config_sha256": hashlib.sha256(config_bytes).hexdigest(),
        "environment_keys": sorted(environment),
        "model_source": "command-line" if "--model" in argv else "dedicated-home-default",
        "workspace_require_trust": config.get("workspace", {}).get("require_trust", True),
        "persisted_trust": persisted_trust,
        "project_mcp_present": bool(
            repository is not None and (repository / ".kimi-code" / "mcp.json").exists()
        ),
        "effective_workspace_trust": effective_trust,
        "preflight": "passed",
    }
    root = state_home or resolve_state_home(namespace="kimi-flow")
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    publish_text(
        root / "preflight" / f"{operation}-{timestamp}.json",
        json.dumps(diagnostic, indent=2) + "\n",
    )
    _prune_preflight_records(root)
    return environment


def _prune_preflight_records(root: Path) -> None:
    try:
        records = sorted(
            (root / "preflight").glob("*.json"),
            key=_preflight_mtime,
        )
    except OSError:
        return
    for expired in records[: max(0, len(records) - _MAX_PREFLIGHT_RECORDS)]:
        try:
            expired.unlink(missing_ok=True)
        except OSError:
            continue


def _preflight_mtime(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except FileNotFoundError:
        return -1


def _load_config(home: Path) -> tuple[dict[str, Any], bytes]:
    path = home / "config.toml"
    if not path.exists():
        return {}, b""
    raw = path.read_bytes()
    try:
        parsed = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ValidationError(f"Invalid dedicated Kimi config: {error}") from error
    return parsed, raw


def _validate_config(config: dict[str, Any], home: Path) -> None:
    workspace = config.get("workspace", {})
    if not isinstance(workspace, dict):
        raise ValidationError("Dedicated Kimi workspace config must be a table.")
    if config.get("hooks"):
        raise ValidationError("Dedicated Kimi home must not configure hooks.")
    if config.get("plugins"):
        raise ValidationError("Dedicated Kimi home must not configure plugins.")
    if workspace.get("require_trust") is False:
        raise ValidationError("Dedicated Kimi home must not disable workspace trust checks.")
    if (home / "mcp.json").exists():
        raise ValidationError("Dedicated Kimi home must not configure MCP servers.")
    plugins = home / "plugins"
    if plugins.exists() and any(plugins.iterdir()):
        raise ValidationError("Dedicated Kimi home must not contain installed plugins.")


def _validate_trust_state(
    home: Path,
    repository: Path | None,
    additional_directories: tuple[Path, ...],
) -> tuple[str, bool | None]:
    if repository is None:
        return "not-evaluated", None
    for name in _LEGACY_TRUST_STATE_NAMES:
        candidate = home / name
        if candidate.exists():
            raise ValidationError(f"Unsupported Kimi trust state: {candidate}")
    trust_directory = home / "workspace-trust"
    if not trust_directory.exists():
        return "none", False
    if not trust_directory.is_dir():
        raise ValidationError(f"Invalid Kimi trust store: {trust_directory} is not a directory.")
    targets = {repository.resolve(), *(path.resolve() for path in additional_directories)}
    unrelated = False
    for entry in trust_directory.iterdir():
        if not entry.is_file():
            raise ValidationError(f"Unknown Kimi trust-store entry: {entry}")
        try:
            payload = json.loads(entry.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValidationError(f"Unparseable Kimi trust record: {entry}: {error}") from error
        if (
            not isinstance(payload, dict)
            or not isinstance(payload.get("root"), str)
            or not isinstance(payload.get("trustedAt"), (int, float))
        ):
            raise ValidationError(f"Invalid Kimi trust record schema: {entry}")
        if Path(payload["root"]).resolve() in targets:
            raise ValidationError(f"Workspace has persisted Kimi trust: {payload['root']}")
        unrelated = True
    return ("unrelated-records" if unrelated else "none"), False


def _provider_credential_variables(config: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    providers = config.get("providers", {})
    if not isinstance(providers, dict):
        raise ValidationError("Dedicated Kimi providers config must be a table.")
    for provider in providers.values():
        if not isinstance(provider, dict):
            continue
        name = provider.get("api_key_env")
        if isinstance(name, str) and name:
            if (
                name in _RESERVED_CREDENTIAL_NAMES
                or name.startswith(_RESERVED_CREDENTIAL_PREFIXES)
                or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)
            ):
                raise ValidationError(f"Reserved or invalid provider credential variable: {name}")
            names.add(name)
    return names
