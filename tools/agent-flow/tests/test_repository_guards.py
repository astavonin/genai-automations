"""Regression guards for repository-level review evidence handling."""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_config_token_assertion_consumes_the_complete_input_stream() -> None:
    script = (REPO_ROOT / "tests" / "verify-config-consistency.sh").read_text(encoding="utf-8")

    fixed = "printf '%s\\n' \"$step3_body\" | $GREP -F '**No sections:**' >/dev/null \\"
    broken = "printf '%s\\n' \"$step3_body\" | $GREP -qF '**No sections:**' \\"
    assert fixed in script
    assert broken not in script
    early_exit = re.compile(
        r"printf '%s\\n' \"\$(?:record_block|step[3456]_body)\"\s*" r"\|\s*\$GREP -(?:q|m1)"
    )
    assert not early_exit.search(script)


def test_retained_review_runs_are_ignored_by_git() -> None:
    ignore_rules = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()

    assert "round-reviews/" in ignore_rules
