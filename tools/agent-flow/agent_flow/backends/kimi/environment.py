"""Kimi execution environment and per-run preflight diagnostics.

Kimi runs against the user's own Kimi home, the way the Codex and Claude
backends run against theirs. An earlier design relocated ``KIMI_CODE_HOME`` to a
dedicated sanitized home and filtered the environment to an allowlist, because
the ``kimi`` CLI has no ``--ignore-user-config`` equivalent the way ``codex``
does. That bought isolation nobody asked for and cost a second authentication
story: OAuth tokens are per-home files, so a relocated home is an
unauthenticated home, and ``kimi-flow review`` failed with "provider
managed:kimi-code has no credential configured" on a machine where interactive
``kimi`` worked fine.

What actually constrains a run is the agent profile passed with ``--agent-file``:
the reviewer profile grants ``Read``, ``Grep``, ``Glob`` and no subagents, so a
review cannot write regardless of what the user's config permits. That boundary
is independent of config suppression, which is why dropping the suppression does
not widen a review.

``AGENT_FLOW_KIMI_HOME`` still redirects the home for anyone who wants the old
isolation; it is an override now rather than the default.
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import tomllib
from datetime import UTC, datetime
from pathlib import Path

from ...artifacts import publish_text
from ...exceptions import WorkflowViolationError
from ...progress import resolve_state_home

_MAX_PREFLIGHT_RECORDS = 50
# Kimi opens one inotify instance per watched tree at startup (repository, skills
# directory, home). Four covers them with margin; fewer free and it crashes.
_INOTIFY_INSTANCES_NEEDED = 4
_INOTIFY_LIMIT_FILE = Path("/proc/sys/fs/inotify/max_user_instances")


def resolve_kimi_home() -> Path:
    configured = os.environ.get("AGENT_FLOW_KIMI_HOME")
    if configured:
        return Path(configured).expanduser().resolve()
    return Path.home() / ".kimi-code"


def resolve_kimi_binary() -> str:
    """Locate the kimi executable.

    The installer places it at ~/.kimi-code/bin/kimi and leaves PATH to the
    user's shell profile, so a bare "kimi" argv resolves interactively but not
    under a non-interactive caller, which is how agent-flow is invoked.
    """
    configured = os.environ.get("AGENT_FLOW_KIMI_BIN")
    if configured:
        return str(Path(configured).expanduser().resolve())
    found = shutil.which("kimi")
    if found:
        return found
    default = Path.home() / ".kimi-code" / "bin" / "kimi"
    if default.is_file() and os.access(default, os.X_OK):
        return str(default)
    raise WorkflowViolationError(
        "kimi executable not found: not on PATH, no AGENT_FLOW_KIMI_BIN, "
        f"and {default} is absent or not executable."
    )


def _inotify_init() -> int:
    """Return a new inotify descriptor, or -1 with errno set."""
    libc = ctypes.CDLL(None, use_errno=True)
    return libc.inotify_init1(os.O_CLOEXEC)


def require_inotify_headroom(needed: int = _INOTIFY_INSTANCES_NEEDED) -> None:
    """Fail fast when the per-user inotify instance limit is exhausted.

    Kimi's file watchers hit ``EMFILE`` on an exhausted limit, which it logs to
    ``kimi-code.log`` and then exits 0 with no JSON on stdout, so the only
    symptom ``kimi-flow`` can see is "completed without producing a final
    response". Probing by allocating is exact where counting ``/proc/*/fd``
    is not: the kernel counts per user, including processes this one cannot read.
    """
    if not sys.platform.startswith("linux"):
        return
    held: list[int] = []
    failure: int | None = None
    try:
        for _ in range(needed):
            descriptor = _inotify_init()
            if descriptor < 0:
                failure = ctypes.get_errno()
                break
            held.append(descriptor)
    finally:
        for descriptor in held:
            os.close(descriptor)
    if failure is None:
        return
    try:
        limit = _INOTIFY_LIMIT_FILE.read_text().strip()
    except OSError:
        limit = "unknown"
    raise WorkflowViolationError(
        f"kimi cannot start: only {len(held)} of {needed} inotify instances are free "
        f"({os.strerror(failure)}; fs.inotify.max_user_instances={limit}). Other "
        "desktop apps hold the rest; kimi would exit 0 with no output. Raise the "
        "limit: `sudo sysctl -w fs.inotify.max_user_instances=1024` (persist it in "
        "/etc/sysctl.d/), or close apps holding instances."
    )


def validate_kimi_setup(home: Path, model: str | None = None) -> None:
    require_inotify_headroom()
    config_path = home / "config.toml"
    if not config_path.is_file():
        raise WorkflowViolationError(
            f"kimi model is not configured for {home}: {config_path} is missing. "
            "Run `kimi-flow login` in a terminal or configure a default model."
        )

    environment = dict(os.environ)
    environment["KIMI_CODE_HOME"] = str(home)
    argv = [resolve_kimi_binary(), "doctor", "config"]
    try:
        result = subprocess.run(
            argv,
            cwd=home,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except subprocess.TimeoutExpired as error:
        raise WorkflowViolationError(
            "kimi configuration validation timed out after 30 seconds; "
            f"run `KIMI_CODE_HOME={home} kimi doctor config` to diagnose it."
        ) from error
    except OSError as error:
        raise WorkflowViolationError(
            f"kimi configuration validation failed to start: {error}"
        ) from error
    if result.returncode != 0:
        raise WorkflowViolationError(
            f"kimi configuration is invalid for {home}; "
            f"run `KIMI_CODE_HOME={home} kimi doctor config` for details."
        )

    provider = _model_provider(config_path, home, model)
    if provider.startswith("managed:") and not _has_managed_credentials(home):
        raise WorkflowViolationError(
            f"kimi authentication is not ready for {home}. "
            "Run `kimi-flow login` in a terminal and complete browser authorization."
        )


def _model_provider(config_path: Path, home: Path, override: str | None) -> str:
    try:
        with config_path.open("rb") as config_file:
            config = tomllib.load(config_file)
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise WorkflowViolationError(
            f"unable to read kimi model configuration from {config_path}: {error}"
        ) from error

    alias = override or config.get("default_model")
    if not isinstance(alias, str) or not alias:
        raise WorkflowViolationError(
            f"kimi model is not configured for {home}: default_model is missing. "
            "Run `kimi-flow login` or pass --model."
        )
    models = config.get("models")
    if not isinstance(models, dict) or not isinstance(models.get(alias), dict):
        raise WorkflowViolationError(
            f"kimi model {alias!r} is not defined in {config_path}; "
            "configure that alias or choose an existing model."
        )
    provider = models[alias].get("provider")
    providers = config.get("providers")
    if (
        not isinstance(provider, str)
        or not isinstance(providers, dict)
        or provider not in providers
    ):
        raise WorkflowViolationError(
            f"kimi model {alias!r} has no configured provider in {config_path}."
        )
    return provider


def _has_managed_credentials(home: Path) -> bool:
    try:
        return any(path.is_file() for path in (home / "credentials").glob("*.json"))
    except OSError:
        return False


def prepare_environment(
    home: Path,
    operation: str,
    argv: list[str],
    cwd: Path,
    repository: Path | None,
    state_home: Path | None = None,
    additional_directories: tuple[Path, ...] = (),
) -> dict[str, str]:
    """Return the child environment and record what this run was launched with.

    The environment is inherited rather than filtered: Kimi authenticates from
    files under its home and from provider credentials the user configured, and
    an allowlist cannot distinguish a needed credential from an unwanted one
    without reimplementing the CLI's own config schema.
    """
    environment = dict(os.environ)
    environment["KIMI_CODE_HOME"] = str(home)
    diagnostic = {
        "operation": operation,
        "repository": str(repository.resolve()) if repository is not None else None,
        "argv": argv,
        "cwd": str(cwd),
        "kimi_code_home": str(home),
        "additional_directories": [str(path) for path in additional_directories],
        "model_source": "command-line" if "--model" in argv else "home-default",
        "permission_mode": "auto" if "--auto" in argv else "config-default",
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
