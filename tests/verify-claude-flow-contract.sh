#!/usr/bin/env bash
# Bind claude-flow's emitted CLI surface to the installed binary.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNNER="$ROOT/tools/agent-flow/agent_flow/backends/claude/runner.py"
pass=0
fail=0
check() {
    if [ "$2" -eq 0 ]; then pass=$((pass + 1)); else
        printf 'FAIL: %s\n' "$1" >&2
        fail=$((fail + 1))
    fi
}
if ! command -v claude >/dev/null 2>&1; then
    printf 'FAIL: claude is required on PATH for the CLI contract check\n' >&2
    exit 1
fi
help_output="$(claude --help)"
for flag in --safe-mode --strict-mcp-config --disable-slash-commands --no-session-persistence --output-format --json-schema --tools --permission-mode --add-dir --model; do
    grep -qF -- "$flag" "$RUNNER"
    check "runner uses $flag" "$?"
    grep -qF -- "$flag" <<< "$help_output"
    check "installed Claude supports $flag" "$?"
done
for mode in dontAsk bypassPermissions; do
    grep -qF -- "$mode" "$RUNNER"
    check "runner uses permission mode $mode" "$?"
    grep -qF -- "$mode" <<< "$help_output"
    check "installed Claude accepts permission mode $mode" "$?"
done
FIXTURE="$ROOT/tools/agent-flow/tests/fixtures/claude-2.1.220-success-envelope.json"
[ -s "$FIXTURE" ]
check "real sanitized Claude response envelope fixture exists" "$?"
python3 -c 'import json,sys; p=json.load(open(sys.argv[1])); assert p["type"] == "result" and p["is_error"] is False and isinstance(p["structured_output"], dict) and isinstance(p["result"], str)' "$FIXTURE"
check "captured envelope binds result and structured_output" "$?"
grep -qF '"claude_version": "2.1.220"' "$FIXTURE"
check "fixture records the supported Claude version" "$?"
printf '%d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
