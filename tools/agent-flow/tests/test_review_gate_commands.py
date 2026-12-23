"""The Claude command files and the review hard gate, run as the orchestrator would run them.

Examples and gate commands are extracted from the shipped Markdown, filled in, and executed, so a
`Review bundle` shape the resolver rejects or a gate chain that skips the resolver fails here
rather than at a provider slot after the round has launched.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from agent_flow.check import check_request
from agent_flow.exceptions import AgentFlowError
from review_probes import BUNDLE_LINES, BUNDLE_TEXT, build_probe_repository, render_request

pytestmark = pytest.mark.integration

CLAUDE = Path(__file__).resolve().parents[3] / "platforms/claude"
HARD_GATE = CLAUDE / "skills/workflows/review-hard-gate/SKILL.md"
REVIEW_SPEC = CLAUDE / "commands/review-spec.md"
REVIEW_CODE = CLAUDE / "commands/review-code.md"
ARTICLE_TEMPLATE = CLAUDE / "skills/workflows/article-review/CODEX-REQUEST-TEMPLATE.md"
ISSUE_FOLDER = "planning/example-issue"
REQUEST_PLACEHOLDER = "<abs-path-to-request>"
INVOCATION_PLACEHOLDER = "<the provider invocation>"
_FENCE = re.compile(r"^(```|~~~)")


def _heading_section(path: Path, heading: str) -> str:
    """Body under `heading` up to the next heading of the same or higher level, fences skipped."""
    level = len(heading) - len(heading.lstrip("#"))
    lines = path.read_text(encoding="utf-8").splitlines()
    collected: list[str] | None = None
    fenced = False
    for line in lines:
        if _FENCE.match(line.strip()):
            fenced = not fenced
        elif not fenced and line.startswith("#"):
            depth = len(line) - len(line.lstrip("#"))
            if collected is not None and depth <= level:
                break
            if line.strip() == heading:
                collected = []
                continue
        if collected is not None:
            collected.append(line)
    assert collected is not None, f"{path.name} has no {heading!r} section"
    return "\n".join(collected)


def _paragraph(path: Path, lead: str) -> str:
    paragraphs = path.read_text(encoding="utf-8").split("\n\n")
    matches = [paragraph for paragraph in paragraphs if paragraph.startswith(lead)]
    assert len(matches) == 1, f"{path.name} has {len(matches)} paragraphs opening {lead!r}"
    return matches[0]


def _fenced_lines(text: str) -> list[str]:
    fenced = False
    collected = []
    for line in text.splitlines():
        if _FENCE.match(line.strip()):
            fenced = not fenced
        elif fenced:
            collected.append(line.strip())
    return collected


def _bundle_examples(text: str) -> list[str]:
    """`Review bundle` example lines: fenced lines, or a double-backtick inline code span."""
    fenced = [line for line in _fenced_lines(text) if line.startswith("**Review bundle:**")]
    inline = re.findall(r"(?<!`)`` (\*\*Review bundle:\*\*[^\n]+?) ``(?!`)", text)
    return fenced + inline


def _review_spec_text() -> str:
    return _heading_section(REVIEW_SPEC, "### Step 0: Pre-flight")


def _review_code_text() -> str:
    return _paragraph(REVIEW_CODE, "**Bundle for Codex.**")


def _article_template_text() -> str:
    body = ARTICLE_TEMPLATE.read_text(encoding="utf-8")
    fence = re.search(r"^~~~markdown\n(.*?)^~~~$", body, re.MULTILINE | re.DOTALL)
    assert fence, "CODEX-REQUEST-TEMPLATE.md carries no ~~~markdown request body"
    return "```\n" + fence.group(1) + "```"


@pytest.mark.parametrize(
    "source",
    [
        pytest.param(_review_spec_text, id="review-spec-step-0"),
        pytest.param(_review_code_text, id="review-code-bundle-for-codex"),
        pytest.param(_article_template_text, id="article-request-template"),
    ],
)
def test_command_file_review_bundle_example_passes_the_check(source, tmp_path: Path) -> None:
    probes = build_probe_repository(tmp_path)
    issue_folder = probes.repository / ISSUE_FOLDER
    issue_folder.mkdir(parents=True)
    for name in ("spec-review-bundle.md", "article-review-bundle.md"):
        (issue_folder / name).write_text(BUNDLE_TEXT, encoding="utf-8")
    examples = _bundle_examples(source())
    assert len(examples) == 1, f"expected one **Review bundle:** example, found {examples}"

    line = (
        examples[0]
        .replace("<issue-folder>", ISSUE_FOLDER)
        .replace("<abs-path-to-bundle>", str(probes.external_bundle))
        .replace("<N>", str(BUNDLE_LINES))
    )
    assert not re.search(r"<[a-z-]+>", line), f"unfilled placeholder left in {line!r}"
    request = tmp_path / "request.md"
    request.write_text(
        render_request(probes.repository, scope="code bundle", context=line), encoding="utf-8"
    )

    try:
        summary = check_request(request)
    except AgentFlowError as error:
        pytest.fail(f"agent-flow check rejects the shipped example {line!r}: {error}")
    assert summary.endswith(" evidence=review bundle plus optional design")


@dataclass(frozen=True)
class _GateCommand:
    kind: str
    text: str


def _gate_commands() -> list[_GateCommand]:
    """Pre-launch runs and provider chains under the hard gate's launch section, in order."""
    section = _heading_section(HARD_GATE, "## Before the launch message")
    blocks = re.findall(r"^```bash\n(.*?)^```$", section, re.MULTILINE | re.DOTALL)
    commands = []
    for block in blocks:
        if INVOCATION_PLACEHOLDER in block:
            commands.append(_GateCommand("chain", block))
        elif "agent-flow check" in block:
            commands.append(_GateCommand("pre-launch", block))
    return commands


def _console_script_directory() -> Path:
    script = Path(sys.executable).parent / "agent-flow"
    assert script.is_file(), f"the test interpreter's environment has no agent-flow: {script}"
    return script.parent


def _run_gate_command(command: _GateCommand, request: Path, recorder: Path) -> int:
    assert "'" not in str(request)
    script = command.text.replace(REQUEST_PLACEHOLDER, str(request)).replace(
        INVOCATION_PLACEHOLDER, f"printf 'ran\\n' >> {shlex.quote(str(recorder))}"
    )
    environment = dict(os.environ)
    environment["PATH"] = f"{_console_script_directory()}{os.pathsep}{environment['PATH']}"
    return subprocess.run(
        ["bash", "-c", script], env=environment, capture_output=True, text=True, check=False
    ).returncode


def _recorded_launches(recorder: Path) -> int:
    return len(recorder.read_text().splitlines()) if recorder.exists() else 0


def _split(commands: list[_GateCommand]) -> tuple[list[_GateCommand], list[_GateCommand]]:
    pre_launch = [command for command in commands if command.kind == "pre-launch"]
    chains = [command for command in commands if command.kind == "chain"]
    assert chains, "the hard gate carries no chain ending in <the provider invocation>"
    return pre_launch, chains


def test_gate_chain_keeps_a_request_the_resolver_rejects_from_every_provider(
    tmp_path: Path,
) -> None:
    probes = build_probe_repository(tmp_path / "probes")
    recorder = tmp_path / "launches.txt"
    _, chains = _split(_gate_commands())

    exits = [_run_gate_command(chain, probes.request("A"), recorder) for chain in chains]

    assert _recorded_launches(recorder) == 0, "a chain launched a provider on probe A"
    assert all(code != 0 for code in exits)


def test_gate_pre_launch_check_runs_first_and_stops_a_rejected_request(tmp_path: Path) -> None:
    probes = build_probe_repository(tmp_path / "probes")
    recorder = tmp_path / "launches.txt"
    commands = _gate_commands()
    pre_launch, _ = _split(commands)

    assert len(pre_launch) == 1, "the hard gate needs exactly one standalone agent-flow check run"
    assert commands[0].kind == "pre-launch", "the pre-launch check must precede every chain"
    assert _run_gate_command(pre_launch[0], probes.request("A"), recorder) == 1
    assert _recorded_launches(recorder) == 0


def test_gate_launches_each_provider_once_for_an_accepted_request(tmp_path: Path) -> None:
    probes = build_probe_repository(tmp_path / "probes")
    recorder = tmp_path / "launches.txt"
    pre_launch, chains = _split(_gate_commands())

    assert [
        _run_gate_command(command, probes.request("C"), recorder) for command in pre_launch
    ] == [0]
    exits = [_run_gate_command(chain, probes.request("C"), recorder) for chain in chains]

    assert exits == [0] * len(chains)
    assert _recorded_launches(recorder) == len(chains)


def test_gate_chain_rechecks_a_request_edited_after_the_pre_launch_check(tmp_path: Path) -> None:
    probes = build_probe_repository(tmp_path / "probes")
    recorder = tmp_path / "launches.txt"
    pre_launch, chains = _split(_gate_commands())
    request = probes.request("C")
    assert [_run_gate_command(command, request, recorder) for command in pre_launch] == [0]

    request.write_text(probes.request("A").read_text(encoding="utf-8"), encoding="utf-8")
    exits = [_run_gate_command(chain, request, recorder) for chain in chains]

    assert all(code != 0 for code in exits)
    assert _recorded_launches(recorder) == 0


def test_gate_section_no_longer_exempts_a_separate_check_step() -> None:
    section = _heading_section(HARD_GATE, "## Before the launch message")

    assert "rather than running it as a separate step" not in section


def test_gate_chain_form_applies_to_both_provider_clis() -> None:
    section = _heading_section(HARD_GATE, "## Before the launch message")
    applies_to = [line for line in section.splitlines() if "Bash calls each take this form" in line]

    assert len(applies_to) == 1, "the sentence introducing the chain form is missing"
    assert "`codex-flow`" in applies_to[0] and "`kimi-flow`" in applies_to[0]
