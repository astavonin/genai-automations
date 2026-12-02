"""Legacy editable-finder compatibility in fresh interpreters."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


def _finder_script(package_root: Path, expression: str) -> str:
    return f"""
import importlib.abc
import importlib.util
import runpy
import sys

class LegacyFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname != "codex_flow":
            return None
        package = [{str(package_root / "codex_flow")!r}]
        return importlib.util.spec_from_file_location(
            "codex_flow", package[0] + "/__init__.py", submodule_search_locations=package
        )

sys.meta_path.insert(0, LegacyFinder())
{expression}
"""


def _run_isolated(package_root: Path, expression: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["/usr/bin/python3", "-I", "-c", _finder_script(package_root, expression)],
        cwd="/tmp",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )


def test_legacy_finder_requires_codex_first_and_then_supports_generic_import() -> None:
    root = Path(__file__).resolve().parents[1]
    direct = _run_isolated(root, "import agent_flow")
    assert direct.returncode != 0
    assert "ModuleNotFoundError" in direct.stderr

    legacy = _run_isolated(
        root,
        "import codex_flow; import agent_flow; print(codex_flow.__version__, agent_flow.__version__)",
    )
    assert legacy.returncode == 0, legacy.stderr
    assert legacy.stdout.strip() == "0.1.0 0.1.0"


def test_legacy_finder_supports_python_module_entry_point() -> None:
    root = Path(__file__).resolve().parents[1]
    result = _run_isolated(
        root,
        'sys.argv=["codex_flow", "--help"]; runpy.run_module("codex_flow", run_name="__main__")',
    )
    assert result.returncode == 0, result.stderr
    assert "Run Codex implementation and review workflows" in result.stdout


def _legacy_distribution(root: Path) -> None:
    package = root / "codex_flow"
    package.mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        """
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"
[project]
name = "codex-flow"
version = "0.0.1"
requires-python = ">=3.12"
[project.scripts]
codex-flow = "codex_flow.cli:main"
""".strip(),
        encoding="utf-8",
    )
    (package / "__init__.py").write_text('__version__ = "legacy"\n', encoding="utf-8")
    (package / "cli.py").write_text(
        """
import sys

def main():
    if "--help" in sys.argv:
        print("legacy codex-flow")
    else:
        print("legacy command")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
""".strip(),
        encoding="utf-8",
    )
    (package / "__main__.py").write_text(
        "from .cli import main\nraise SystemExit(main())\n", encoding="utf-8"
    )


def _command(arguments: list[str], cwd: Path, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        arguments,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def _assert_current_commands(bin_dir: Path, python: Path, repository: Path, request: Path) -> None:
    for command in ("agent-flow", "codex-flow", "kimi-flow", "claude-flow"):
        _command([str(bin_dir / command), "--help"], repository)
    for subcommand in ("implement", "review"):
        _command([str(bin_dir / "codex-flow"), subcommand, "--help"], repository)
    progress = _command([str(bin_dir / "codex-flow"), "progress-dir", str(request)], repository)
    assert "codex-flow" in progress
    _command([str(python), "-m", "codex_flow", "--help"], repository)


def _request_fixture(tmp_path: Path) -> tuple[Path, Path]:
    repository = tmp_path / "repo"
    repository.mkdir()
    request = tmp_path / "design.md"
    request.write_text(
        f"""
# Design — Migration

## 3. Implementation Context

**Repository:** `{repository}`

**Functional Requirements:**
- Migrate

**Non-Functional Requirements:**
- Preserve compatibility

**Constraints:**
- None

**Verification:**
```bash
true
```

**Context Files:**
- README.md
""".strip(),
        encoding="utf-8",
    )
    return repository, request


def test_editable_pip_upgrade_owns_legacy_and_new_commands(tmp_path: Path) -> None:
    legacy = tmp_path / "legacy"
    _legacy_distribution(legacy)
    environment = tmp_path / "venv"
    subprocess.check_call(["/usr/bin/python3", "-m", "venv", str(environment)])
    python = environment / "bin" / "python"
    _command([str(python), "-m", "pip", "install", "-e", str(legacy)], tmp_path)
    assert _command([str(python), "-m", "codex_flow", "--help"], tmp_path) == "legacy codex-flow\n"
    assert _command([str(environment / "bin" / "codex-flow"), "--help"], tmp_path) == (
        "legacy codex-flow\n"
    )
    _command([str(python), "-m", "pip", "uninstall", "-y", "codex-flow"], tmp_path)
    root = Path(__file__).resolve().parents[1]
    _command([str(python), "-m", "pip", "install", "-e", str(root)], tmp_path)
    repository, request = _request_fixture(tmp_path)
    _assert_current_commands(environment / "bin", python, repository, request)


def test_pipx_upgrade_owns_legacy_and_new_commands(tmp_path: Path) -> None:
    legacy = tmp_path / "legacy"
    _legacy_distribution(legacy)
    pipx_home = tmp_path / "pipx-home"
    bin_dir = tmp_path / "bin"
    env = os.environ.copy()
    env.update(
        {
            "PIPX_HOME": str(pipx_home),
            "PIPX_BIN_DIR": str(bin_dir),
            "PIPX_MAN_PATH": str(tmp_path / "man"),
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        }
    )
    _command(["pipx", "install", "--python", "/usr/bin/python3", "-e", str(legacy)], tmp_path, env)
    assert _command([str(bin_dir / "codex-flow"), "--help"], tmp_path, env) == (
        "legacy codex-flow\n"
    )
    _command(["pipx", "uninstall", "codex-flow"], tmp_path, env)
    root = Path(__file__).resolve().parents[1]
    _command(["pipx", "install", "--python", "/usr/bin/python3", "-e", str(root)], tmp_path, env)
    repository, request = _request_fixture(tmp_path)
    _assert_current_commands(
        bin_dir,
        pipx_home / "venvs" / "agent-flow" / "bin" / "python",
        repository,
        request,
    )
