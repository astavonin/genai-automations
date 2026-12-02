"""Bind backend-owned diagnostics and public options to operator documentation."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from agent_flow.backends.claude import cli as claude_cli
from agent_flow.backends.codex import cli as codex_cli
from agent_flow.backends.kimi import cli as kimi_cli

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")


def _literal_fragments(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        return [
            value.value
            for value in node.values
            if isinstance(value, ast.Constant)
            and isinstance(value.value, str)
            and value.value.strip()
        ]
    return []


def _diagnostic_messages(source: str, backend: str) -> list[list[str]]:
    messages = []
    prefixes = ("codex exec ", f"{backend} ")
    tree = ast.parse(source)
    functions = [
        node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    for function in functions:
        assignments = {}
        for node in ast.walk(function):
            if isinstance(node, ast.Assign) and _literal_fragments(node.value):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        assignments[target.id] = node.value
        for node in ast.walk(function):
            if (
                not isinstance(node, ast.Call)
                or not isinstance(node.func, ast.Name)
                or node.func.id != "WorkflowViolationError"
                or not node.args
            ):
                continue
            argument = node.args[0]
            if isinstance(argument, ast.Name):
                argument = assignments.get(argument.id, argument)
            fragments = _literal_fragments(argument)
            if fragments and fragments[0].startswith(prefixes):
                messages.append(fragments)
    return messages


def _assert_diagnostics_documented(backend: str, readme: str) -> None:
    source = (ROOT / "agent_flow" / "backends" / backend / "runner.py").read_text(encoding="utf-8")
    messages = _diagnostic_messages(source, backend)
    assert messages
    documentation_lines = readme.splitlines()
    for fragments in messages:
        assert any(
            all(fragment.strip() in line for fragment in fragments) for line in documentation_lines
        ), f"Undocumented {backend} diagnostic: {' '.join(fragments)}"


@pytest.mark.parametrize("backend", ["codex", "kimi", "claude"])
def test_owned_runtime_error_literals_are_documented(backend: str) -> None:
    _assert_diagnostics_documented(backend, README)


def test_assigned_deadline_diagnostics_cannot_evade_documentation_guard() -> None:
    with pytest.raises(AssertionError, match="timeout after"):
        _assert_diagnostics_documented(
            "kimi",
            README.replace(
                "- `kimi total timeout after N seconds.` / "
                "`kimi idle timeout after N seconds.` — the named deadline expired "
                "and the process group was terminated.\n",
                "",
            ),
        )


@pytest.mark.parametrize(
    "option",
    [
        "--output",
        "--model",
        "--total-timeout",
        "--idle-timeout",
        "kimi-flow login",
        "agent-flow claude",
    ],
)
def test_public_runtime_options_are_documented(option: str) -> None:
    assert option in README


@pytest.mark.parametrize("parser", [kimi_cli.build_parser, claude_cli.build_parser])
def test_new_backends_accept_documented_runtime_options(parser) -> None:
    args = parser().parse_args(
        [
            "review",
            "--output",
            "review.md",
            "--model",
            "alias",
            "--total-timeout",
            "10",
            "--idle-timeout",
            "2",
            "request.md",
        ]
    )
    assert args.output == "review.md"
    assert args.total_timeout == 10
    assert args.idle_timeout == 2


@pytest.mark.parametrize("option", ["--output", "--model", "--total-timeout", "--idle-timeout"])
def test_codex_cli_does_not_gain_unspecified_options(option: str) -> None:
    with pytest.raises(SystemExit):
        codex_cli.build_parser().parse_args(["review", option, "x", "request.md"])
