#!/usr/bin/env bash
# Exercise platform selection and Kimi credential boundaries with an isolated HOME.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PASS=0
FAIL=0
TMP_ROOT="$(mktemp -d)"
FAKE_HOME="$TMP_ROOT/home"
trap 'rm -rf "$TMP_ROOT"' EXIT

for tool in zsh rsync cmp; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        printf 'FAIL: %s is required for sync-configs verification\n' "$tool" >&2
        exit 1
    fi
done

pass() {
    printf 'PASS: %s\n' "$1"
    PASS=$((PASS + 1))
}

fail() {
    printf 'FAIL: %s\n' "$1" >&2
    FAIL=$((FAIL + 1))
}

assert_status() {
    local label=$1 actual=$2
    if [ "$actual" -eq 0 ]; then pass "$label"; else fail "$label (exit $actual)"; fi
}

assert_selected() {
    local label=$1 output=$2 platform=$3 expected=$4
    local present=false
    if [[ "$output" == *"Backing up $platform..."* ]]; then present=true; fi
    if [ "$present" = "$expected" ]; then
        pass "$label: $platform selected=$expected"
    else
        fail "$label: $platform selected=$present, expected $expected"
    fi
}

assert_contains() {
    local label=$1 output=$2 expected=$3
    if [[ "$output" == *"$expected"* ]]; then pass "$label"; else fail "$label (missing $expected)"; fi
}

assert_omits() {
    local label=$1 output=$2 forbidden=$3
    if [[ "$output" != *"$forbidden"* ]]; then pass "$label"; else fail "$label (found $forbidden)"; fi
}

selection_case() {
    local label=$1 claude=$2 codex=$3 kimi=$4
    shift 4
    local output status
    output="$(HOME="$FAKE_HOME" zsh "$ROOT/sync-configs.sh" sync --dry-run "$@" 2>&1)"
    status=$?
    assert_status "$label exits successfully" "$status"
    assert_selected "$label" "$output" Claude "$claude"
    assert_selected "$label" "$output" Codex "$codex"
    assert_selected "$label" "$output" Kimi "$kimi"
}

mkdir -p \
    "$FAKE_HOME/.claude" \
    "$FAKE_HOME/.codex" \
    "$FAKE_HOME/.kimi-code/agents" \
    "$FAKE_HOME/.kimi-code/credentials" \
    "$FAKE_HOME/.kimi-code/sessions" \
    "$FAKE_HOME/.kimi-code/logs"
printf 'fixture agent\n' > "$FAKE_HOME/.kimi-code/agents/coder.md"
printf 'fixture provider config\n' > "$FAKE_HOME/.kimi-code/config.toml"
printf 'fixture MCP config\n' > "$FAKE_HOME/.kimi-code/mcp.json"
printf 'fixture credential\n' > "$FAKE_HOME/.kimi-code/credentials/token.json"
printf 'fixture session\n' > "$FAKE_HOME/.kimi-code/sessions/session.json"
printf 'fixture log\n' > "$FAKE_HOME/.kimi-code/logs/agent.log"
mkdir -p "$FAKE_HOME/.kimi-code/skills/home-only"
printf 'home-only skill\n' > "$FAKE_HOME/.kimi-code/skills/home-only/SKILL.md"

selection_case "default selection" true true true
selection_case "Claude only" true false false --claude
selection_case "Codex only" false true false --codex
selection_case "Kimi only" false false true --kimi
selection_case "Claude and Kimi" true false true --claude --kimi
selection_case "Codex and Kimi" false true true --codex --kimi

sync_output="$(HOME="$FAKE_HOME" zsh "$ROOT/sync-configs.sh" sync --dry-run --kimi 2>&1)"
assert_status "Kimi sync dry-run exits successfully" "$?"
assert_contains "Kimi sync includes agents" "$sync_output" "agents/coder.md"
for protected in config.toml mcp.json credentials/token.json sessions/session.json logs/agent.log; do
    assert_omits "Kimi sync excludes $protected" "$sync_output" "$protected"
done

install_output="$(HOME="$FAKE_HOME" zsh "$ROOT/sync-configs.sh" install --dry-run --kimi 2>&1)"
assert_status "Kimi install dry-run exits successfully" "$?"
assert_contains "Kimi install includes agents" "$install_output" "agents/coder.md"
assert_contains "Kimi install includes designer" "$install_output" "agents/designer.md"
assert_contains "Kimi install includes coding guidance" "$install_output" "CODING.md"
assert_contains "Kimi install includes review protocol" "$install_output" "REVIEW-PROTOCOL.md"
assert_contains "Kimi install includes regression guidance" "$install_output" "skills/workflows/regression-test/SKILL.md"
assert_contains "Kimi install includes flow-review" "$install_output" "skills/flow-review/SKILL.md"
assert_contains "Kimi install includes flow-status" "$install_output" "skills/flow-status/SKILL.md"
assert_contains "Kimi dry run exposes home-only skill deletion" "$install_output" "deleting skills/home-only/SKILL.md"
for protected in config.toml mcp.json credentials/token.json sessions/session.json logs/agent.log; do
    assert_omits "Kimi install excludes $protected" "$install_output" "$protected"
done

reject_output="$(printf 'n\n' | HOME="$FAKE_HOME" zsh "$ROOT/sync-configs.sh" install --kimi 2>&1)"
reject_status=$?
if [ "$reject_status" -ne 0 ]; then
    pass "interactive Kimi install rejection exits nonzero"
else
    fail "interactive Kimi install rejection exits nonzero"
fi
assert_contains "interactive Kimi install confirmation is visible" "$reject_output" "Continue? [y/N]"
if [ -f "$FAKE_HOME/.kimi-code/skills/home-only/SKILL.md" ]; then
    pass "rejected install preserves the home-only skill"
else
    fail "rejected install deleted the home-only skill"
fi

HOME="$FAKE_HOME" zsh "$ROOT/sync-configs.sh" install --kimi --force >/dev/null 2>&1
assert_status "isolated real Kimi install exits successfully" "$?"
if cmp -s "$ROOT/platforms/kimi/agents/coder.md" "$FAKE_HOME/.kimi-code/agents/coder.md"; then
    pass "real install copies the allowed agent file"
else
    fail "real install copies the allowed agent file"
fi
for required in agents/designer.md CODING.md REVIEW-PROTOCOL.md skills/workflows/regression-test/SKILL.md skills/domains/testing/SKILL.md skills/flow-review/SKILL.md skills/flow-status/SKILL.md; do
    if cmp -s "$ROOT/platforms/kimi/$required" "$FAKE_HOME/.kimi-code/$required"; then
        pass "real install copies $required"
    else
        fail "real install copies $required"
    fi
done
for protected in config.toml mcp.json credentials/token.json sessions/session.json logs/agent.log; do
    if [ -f "$FAKE_HOME/.kimi-code/$protected" ]; then
        pass "real install preserves $protected"
    else
        fail "real install deleted $protected"
    fi
done
if [ ! -e "$FAKE_HOME/.kimi-code/config.toml.example" ]; then
    pass "real install does not overwrite provider config with the example"
else
    fail "real install copied config.toml.example"
fi
if [ ! -e "$FAKE_HOME/.kimi-code/skills/home-only/SKILL.md" ]; then
    pass "real install removes the previewed home-only included skill"
else
    fail "real install retained the previewed home-only included skill"
fi

printf '%d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
