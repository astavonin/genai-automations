#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# MIXED SUITE — read the failure before trusting or dismissing it.
#
# Most of this file asserts that config Markdown still contains particular
# sentences. 510 of the repo's 865 GREP calls are presence checks of that kind,
# and the suites' own comments record the limit: "not a guarantee", "loses to
# synonyms by construction", "nobody reads green as proof". Those pins exist
# because one rule is written at many prose sites and nothing else detects
# drift; as each subject moves into executable contract data or a tool with
# unit tests, its pins here should be deleted with it.
#
# BUT THIS FILE IS NOT UNIFORMLY ADVISORY. It also carries real gates —
# pointer resolution (does a `Read` target exist and is it non-empty), tool
# presence on PATH, cross-file numeric agreement, and shell-syntax checks via
# shellcheck. Those catch live defects, and an earlier blanket "HISTORICAL"
# banner here wrongly made them dismissible.
#
# Triage a failure by what it asserts, not by which file it is in:
#   - a pinned sentence changed, and the subject was replaced on purpose  -> expected
#   - a pointer resolves nowhere, a tool is missing, numbers disagree,
#     or shell text fails shellcheck                                      -> real defect
#
# Green is still not evidence that behaviour is correct.
# Do not add prose pins. New rules go in the owning tool's suite.
# ─────────────────────────────────────────────────────────────────────────────
# verify-workflow-safety.sh — gate-primitive regression tests for the workflow-safety milestone.
#
# Exercises the disk-checkable gate conditions defined in design §12.1 without invoking
# Claude Code. Uses a temporary directory for all fixtures; cleans up on exit.
#
# Exit codes: 0 = all tests passed, 1 = one or more tests failed.

# No `-e`. Every sibling suite in this directory runs `set -uo pipefail` for the same reason:
# an assertion here probes for things that are *supposed* to be absent, so a failing grep is
# data, not an error. Under errexit a bare `$(grep ...)` that matches nothing aborts the run
# mid-file — no FAIL line, no summary — which reads as "nothing to report" to a human and to
# an agent scanning output. That happened while this suite was being written.
set -uo pipefail

# Use /usr/bin/grep directly to avoid ugrep alias issues with POSIX character escaping.
GREP=/usr/bin/grep

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Section 0b re-invokes this script against a fixture config. In that mode we run Section 0,
# print the summary, and stop — both to keep the probe cheap and to stop 0b recursing.
SELF_PROBE=0
[ "${1:-}" = "--self-probe" ] && SELF_PROBE=1

# Bump when adding or removing an assertion. Asserted at the end so a section that silently
# skips itself shows up as a count mismatch instead of a green run — the sibling suite added
# the same counter after exactly that defect, and the abort this suite hit is that shape.
EXPECTED_TESTS=34

TMPDIR_ROOT=$(mktemp -d)
PASS=0
FAIL=0

cleanup() {
    rm -rf "$TMPDIR_ROOT"
}
trap cleanup EXIT

pass() {
    echo "  PASS: $1"
    PASS=$((PASS + 1))
}

# Two-argument form, matching the three sibling suites: $2 carries the observed-vs-expected
# detail, which for a config-extraction failure is the only thing that names the cause.
# `${2:-}` and the `if`, not `[ -n "$2" ] && echo ...`: assert_pass/assert_fail call this with
# one argument, and the terse form would return 1 there.
fail() {
    echo "  FAIL: $1"
    if [ -n "${2:-}" ]; then
        echo "        $2"
    fi
    FAIL=$((FAIL + 1))
}

# Run a test: assert the given command exits 0.
assert_pass() {
    local label="$1"
    shift
    if "$@" >/dev/null 2>&1; then
        pass "$label"
    else
        fail "$label (expected success, got failure)"
    fi
}

# Run a test: assert the given command exits non-zero.
assert_fail() {
    local label="$1"
    shift
    if ! "$@" >/dev/null 2>&1; then
        pass "$label"
    else
        fail "$label (expected failure, got success)"
    fi
}

# The four values that define the §4 gate. Section 0 asserts each against the config, so a
# rule change in CLAUDE.md turns this suite red instead of leaving it green against a rule
# that no longer exists. Every gate model in this file is built from them — marker_grep,
# marker_state, and Section 2's fixture arithmetic — so a constants update reaches all of
# them at once.
MARKER_WINDOW=20
MARKER_PATTERN='^\*\*Status:\*\*'
MARKER_STATES='APPROVED|CHANGES REQUESTED|REJECTED'
# Anchored: an unanchored copy would also strip a mid-line occurrence.
MARKER_STRIP='s/^\*\*Status:\*\* //'

# The grep pattern the gates use, applied to a file: finds the status line.
marker_grep() {
    local file="$1"
    head -"$MARKER_WINDOW" "$file" | $GREP -m 1 "$MARKER_PATTERN"
}

# Extract just the state value after "**Status:** "
marker_state() {
    local file="$1"
    marker_grep "$file" | sed "$MARKER_STRIP"
}

# Check if a marker state is canonical (one of the states the config allows).
# The `-n` test is load-bearing: a malformed MARKER_STATES — empty, or with a leading or
# trailing `|` — makes tr emit an empty token, and without it an empty state would match
# and read as canonical. That is the one direction this gate must never fail.
is_canonical_state() {
    local state="$1" allowed
    while IFS= read -r allowed; do
        [ -n "$allowed" ] && [ "$state" = "$allowed" ] && return 0
    done < <(printf '%s\n' "$MARKER_STATES" | tr '|' '\n')
    return 1
}

# Check gate: marker exists AND state is canonical.
marker_gate_pass() {
    local file="$1"
    marker_grep "$file" >/dev/null 2>&1 || return 1
    local state
    state=$(marker_state "$file")
    is_canonical_state "$state"
}

# ---------------------------------------------------------------------------
# Section 0: the constants above must be the ones the config actually mandates
# ---------------------------------------------------------------------------
# Every other section here runs on synthetic fixtures and reads no config file, so before
# this section the suite validated the test author's memory of the gate rather than the
# gate itself. If CLAUDE.md changed its window, its grep pattern, or its allowed-state
# list, the suite stayed green while the readers enforced something else.
echo ""
echo "=== 0. Gate constants match the config that mandates them ==="

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CLAUDE_DIR="$REPO_ROOT/platforms/claude"
# Overridable so the extraction can be driven against a fixture config — Section 0b needs a
# document whose anchor is missing, and pointing at the real tree cannot produce one.
CLAUDE_MD="${CLAUDE_MD_OVERRIDE:-$CLAUDE_DIR/CLAUDE.md}"
MARKER_SKILL="$CLAUDE_DIR/skills/workflows/status-marker-verify/SKILL.md"

# Extract §4's values from the named section only. Whole-file greps were wrong twice over:
# an unrelated `Allowed states:` sentence elsewhere in the file produced a second match, and
# a stale duplicate of the command could satisfy the cross-check while the live statement
# disagreed. sed range from the §4 heading to the next `###` bounds it.
section_of() {   # section_of <file> <heading-regex>
    sed -n "/^#\{1,4\} $2/,/^#\{1,3\} /p" "$1" 2>/dev/null
}

# All three extractions pull the backtick-quoted tokens rather than a punctuation-delimited
# run. The earlier form terminated `cfg_states` on a period and the skill's on an em dash —
# an asymmetry that existed only because each document happens to punctuate that sentence
# differently, and that turned red on any benign reword.
states_of() {    # states_of <section-text> -> APPROVED|CHANGES REQUESTED|REJECTED
    printf '%s\n' "$1" | $GREP -o 'Allowed states:[^.]*' | head -1 \
        | $GREP -o '`[A-Z][A-Z ]*`' | tr -d '`' | paste -sd '|' -
}

cfg_section=$(section_of "$CLAUDE_MD" 'Review File Status-Marker Convention')
cfg_cmd=$(printf '%s\n' "$cfg_section" | $GREP -o 'Machine-readable via `[^`]*`' \
          | sed 's/^Machine-readable via `//; s/`$//')
cfg_cmd_n=$(printf '%s\n' "$cfg_section" | $GREP -c 'Machine-readable via `')
cfg_window=$(printf '%s' "$cfg_cmd" | sed -n "s/^head -\([0-9]\{1,\}\) .*/\1/p")
cfg_pattern=$(printf '%s' "$cfg_cmd" | sed -n "s/.*grep -m 1 '\(.*\)'\$/\1/p")
cfg_states=$(states_of "$cfg_section")
cfg_prose_window=$(printf '%s\n' "$cfg_section" \
                   | sed -n 's/.*within the first \([0-9]\{1,\}\) lines.*/\1/p' | head -1)

# The guard earns its place by checking the values PARSE, not merely that they are non-empty:
# every comparison below is against a non-empty literal, so an empty extraction already
# reddens its own assertion. What nothing else covers is a window that is not a number or a
# state list that is not three fields — an extraction that succeeded on the wrong text.
state_count=$(printf '%s\n' "$cfg_states" | tr '|' '\n' | $GREP -c .)
if [ "$cfg_cmd_n" = "1" ] && printf '%s' "$cfg_window" | $GREP -qx '[0-9]\{1,\}' \
   && [ -n "$cfg_pattern" ] && [ "$state_count" = "3" ]; then
    pass "§4 parses: exactly one command, a numeric window, a pattern, three states"
else
    fail "§4 parses: exactly one command, a numeric window, a pattern, three states" \
         "matches=$cfg_cmd_n window='$cfg_window' pattern='$cfg_pattern' states='$cfg_states' ($state_count fields)"
fi

if [ "$cfg_window" = "$MARKER_WINDOW" ]; then
    pass "gate window matches CLAUDE.md §4 (head -$MARKER_WINDOW)"
else
    fail "gate window matches CLAUDE.md §4" "config says '$cfg_window', suite uses '$MARKER_WINDOW'"
fi

# §4 states the window twice — in the runnable command and in prose. They can drift apart.
if [ "$cfg_prose_window" = "$cfg_window" ]; then
    pass "§4's prose window agrees with its own runnable command"
else
    fail "§4's prose window agrees with its own runnable command" \
         "prose says '$cfg_prose_window', command says '$cfg_window'"
fi

if [ "$cfg_pattern" = "$MARKER_PATTERN" ]; then
    pass "gate grep pattern matches CLAUDE.md §4"
else
    fail "gate grep pattern matches CLAUDE.md §4" \
         "config says '$cfg_pattern', suite uses '$MARKER_PATTERN'"
fi

if [ "$cfg_states" = "$MARKER_STATES" ]; then
    pass "allowed states match CLAUDE.md §4 ($MARKER_STATES)"
else
    fail "allowed states match CLAUDE.md §4" "config says '$cfg_states', suite uses '$MARKER_STATES'"
fi

# The convention is restated in the fragment the review commands invoke. A disagreement means
# a review file can satisfy the command that wrote it and fail the gate that reads it.
skill_states=$(states_of "$(section_of "$MARKER_SKILL" 'Convention')")
if [ -n "$skill_states" ] && [ "$skill_states" = "$cfg_states" ]; then
    pass "status-marker-verify agrees with CLAUDE.md §4 on the allowed states"
else
    fail "status-marker-verify agrees with CLAUDE.md §4 on the allowed states" \
         "skill='$skill_states' claude='$cfg_states'"
fi

# Every site that restates the runnable gate command must agree with §4. The needle is built
# from the EXTRACTED §4 values, not from this suite's constants — building it from the
# constants made the assertion green on the very divergence it names, since it then compared
# the site against the suite rather than against §4.
gate_sites="skills/workflows/status-marker-verify/SKILL.md
agents/reviewer.md"

# Placeholders differ per site (<file>, <review_file>, "$REVIEW", a literal path), so compare
# the invariant part: the window and the pattern in one head|grep pipeline.
needle_head="head -$cfg_window"
needle_grep="grep -m 1 '$cfg_pattern'"
mismatched=""
site_count=0
while IFS= read -r rel; do
    [ -n "$rel" ] || continue
    f="$CLAUDE_DIR/$rel"
    if [ ! -f "$f" ]; then mismatched="$mismatched  $rel (file absent)\n"; continue; fi
    site_count=$((site_count + 1))
    # Every line holding the gate pipeline must carry §4's window and §4's pattern.
    while IFS= read -r line; do
        case "$line" in
            *"$needle_head"*"$needle_grep"*) ;;
            *) mismatched="$mismatched  $rel: $(printf '%s' "$line" | sed 's/^[[:space:]]*//' | cut -c1-90)\n" ;;
        esac
    done < <($GREP -h "grep -m 1 '" "$f")
done <<EOF
$gate_sites
EOF

if [ "$site_count" -lt 2 ]; then
    fail "all 2 gate restatement sites were found and read" "read only $site_count"
elif [ -z "$mismatched" ]; then
    pass "all $site_count sites restating the gate command agree with §4 (head -$cfg_window)"
else
    fail "all $site_count sites restating the gate command agree with §4 (head -$cfg_window)" \
         "$(printf "%b" "$mismatched")"
fi

if [ "$SELF_PROBE" -eq 1 ]; then
    echo ""
    echo "========================================"
    echo "Results: $PASS passed, $FAIL failed"
    echo "========================================"
    exit 0
fi

# ---------------------------------------------------------------------------
# Section 0b: Section 0 must report, not abort, when extraction finds nothing
# ---------------------------------------------------------------------------
# Regression test. An earlier form of Section 0 used bare `$(grep ...)` under `set -e`: with
# the §4 anchor absent the run died mid-file — zero FAIL lines, no summary, exit 1 — and the
# guard meant to catch exactly that never executed. Silence read as success. This drives the
# real suite against a config whose anchor is gone and asserts the run still *reports*.
echo ""
echo "=== 0b. Extraction failure is reported, not fatal ==="

T="$TMPDIR_ROOT/extraction"
mkdir -p "$T"
sed 's/Machine-readable via /Checked via /' "$CLAUDE_DIR/CLAUDE.md" >"$T/no-anchor.md"

if $GREP -q 'Machine-readable via ' "$T/no-anchor.md"; then
    fail "fixture actually removes the extraction anchor" "the sed did not match — fixture is not exercising the case"
else
    pass "fixture actually removes the extraction anchor"
fi

# Run this same script with the fixture substituted in. CLAUDE_MD_OVERRIDE is the only reason
# CLAUDE_MD is indirect; without it the case cannot be reached from a test at all.
# `|| true` is load-bearing even though this suite has no `-e` today: the probe exits non-zero
# by design, so if errexit is ever restored this assignment would abort the outer run at the
# very line meant to detect that — the guard would take the whole suite down with it.
probe=$(CLAUDE_MD_OVERRIDE="$T/no-anchor.md" bash "$0" --self-probe 2>&1) || true

if printf '%s\n' "$probe" | $GREP -q '^  FAIL: §4 parses'; then
    pass "missing anchor produces a named FAIL line"
else
    fail "missing anchor produces a named FAIL line" \
         "no '§4 parses' FAIL in output; first lines: $(printf '%s\n' "$probe" | head -3 | tr '\n' '/')"
fi

# The summary line is the assertion that matters: it is what proves the run reached the end
# rather than dying at the extraction.
if printf '%s\n' "$probe" | $GREP -q '^Results: [0-9]\{1,\} passed, [0-9]\{1,\} failed$'; then
    pass "missing anchor still reaches the Results summary"
else
    fail "missing anchor still reaches the Results summary" \
         "no Results line — the run aborted mid-file, which is the defect this guards"
fi

# ---------------------------------------------------------------------------
# Section 1: Marker grep — canonical states and pre-convention files
# ---------------------------------------------------------------------------
echo ""
echo "=== 1. Marker grep: canonical states ==="

T="$TMPDIR_ROOT/marker_grep"
mkdir -p "$T"

# APPROVED fixture
cat >"$T/approved.md" <<'EOF'
# Review Summary

**Status:** APPROVED

Some content here.
EOF
assert_pass "APPROVED: marker line found" marker_grep "$T/approved.md"
RESULT=$(marker_state "$T/approved.md")
[ "$RESULT" = "APPROVED" ] && pass "APPROVED state is exactly 'APPROVED'" || fail "APPROVED state mismatch: got '$RESULT'"
assert_pass "APPROVED: gate passes" marker_gate_pass "$T/approved.md"

# CHANGES REQUESTED fixture
cat >"$T/changes_requested.md" <<'EOF'
# Review Summary

**Status:** CHANGES REQUESTED

Some content.
EOF
assert_pass "CHANGES REQUESTED: marker line found" marker_grep "$T/changes_requested.md"
RESULT=$(marker_state "$T/changes_requested.md")
[ "$RESULT" = "CHANGES REQUESTED" ] && pass "CHANGES REQUESTED state exact" || fail "CHANGES REQUESTED state mismatch: got '$RESULT'"
assert_pass "CHANGES REQUESTED: gate passes (state is canonical)" marker_gate_pass "$T/changes_requested.md"

# REJECTED fixture (N3 from review-v2)
cat >"$T/rejected.md" <<'EOF'
# Review Summary

**Status:** REJECTED

Some content.
EOF
assert_pass "REJECTED: marker line found" marker_grep "$T/rejected.md"
RESULT=$(marker_state "$T/rejected.md")
[ "$RESULT" = "REJECTED" ] && pass "REJECTED state exact" || fail "REJECTED state mismatch: got '$RESULT'"
assert_pass "REJECTED: gate passes (state is canonical)" marker_gate_pass "$T/rejected.md"

# Pre-convention file — marker line IS found (it starts with **Status:**) but
# the state value is not canonical (contains emoji and words), so the full gate fails.
# This is how the gate actually works: the grep finds the line; then the state check
# rejects non-canonical values. A pre-convention file fails the state check.
cat >"$T/pre_convention.md" <<'EOF'
# Review Summary

**Status:** ✅ Approved - Ready for Implementation

Some content.
EOF
# The raw grep finds the line (the pattern only checks the prefix)
assert_pass "Pre-convention: raw grep finds marker line (prefix matches)" marker_grep "$T/pre_convention.md"
# But the full gate must fail because the state is not canonical
assert_fail "Pre-convention: full gate fails (state is not canonical)" marker_gate_pass "$T/pre_convention.md"

# No status marker at all
cat >"$T/no_marker.md" <<'EOF'
# Review Summary

Some content without any status.
EOF
assert_fail "No marker: raw grep returns nothing" marker_grep "$T/no_marker.md"
assert_fail "No marker: full gate fails" marker_gate_pass "$T/no_marker.md"

# One reject fixture per distinct rejection mode. The pre-convention fixture above differs
# from canonical in three ways at once (emoji, case, trailing words), so it cannot show which
# rule does the rejecting. These isolate one deviation each — is_canonical_state is the only
# definition of "canonical" in this file, and it was rewritten from a `case` statement.
reject_fixture() {   # reject_fixture <name> <marker-line>
    printf '# Review Summary\n\n%s\n\nBody.\n' "$2" >"$T/$1.md"
}
reject_fixture case_variant   '**Status:** Approved'
reject_fixture trailing_ws    '**Status:** APPROVED '
reject_fixture empty_value    '**Status:**'
printf '# Review Summary\r\n\r\n**Status:** APPROVED\r\n' >"$T/crlf.md"

# The realistic near-miss: the convention exists because agents write mixed case.
assert_fail "Case variant 'Approved' is not canonical"      marker_gate_pass "$T/case_variant.md"
assert_fail "Trailing whitespace is not canonical"          marker_gate_pass "$T/trailing_ws.md"
assert_fail "Bare '**Status:**' with no value is not canonical" marker_gate_pass "$T/empty_value.md"
assert_fail "CRLF line ending is not canonical"             marker_gate_pass "$T/crlf.md"

# The empty-token fail-open guard in is_canonical_state, exercised directly: a malformed
# constant must not make an empty state read as canonical.
(
    MARKER_STATES='APPROVED|REJECTED|'
    is_canonical_state ""
) && fail "empty state rejected when MARKER_STATES has a trailing separator" \
          "is_canonical_state '' returned 0 — the fail-open guard is gone" \
  || pass "empty state rejected when MARKER_STATES has a trailing separator"

# ---------------------------------------------------------------------------
# Section 2: Marker location — within the window MARKER_WINDOW names
# ---------------------------------------------------------------------------
echo ""
echo "=== 2. Marker location: within first $MARKER_WINDOW lines ==="

T="$TMPDIR_ROOT/marker_location"
mkdir -p "$T"

# Marker on line 2 (immediately after H1, no blank line)
{
    printf "# Review Summary\n"
    printf "**Status:** APPROVED\n"
} >"$T/line2.md"
assert_pass "Marker on line 2 found" marker_grep "$T/line2.md"

# Marker on the last line inside the window
{
    printf "# Review Summary\n"
    for i in $(seq 1 $((MARKER_WINDOW - 2))); do printf "line %d\n" "$i"; done
    printf "**Status:** APPROVED\n"
} >"$T/line20.md"
LINE_COUNT=$(wc -l <"$T/line20.md")
[ "$LINE_COUNT" -eq "$MARKER_WINDOW" ] && pass "line20.md has exactly $MARKER_WINDOW lines" || fail "line20.md has $LINE_COUNT lines" "expected $MARKER_WINDOW"
assert_pass "Marker on line $MARKER_WINDOW found" marker_grep "$T/line20.md"

# Marker one line past the window — must NOT be found
{
    printf "# Review Summary\n"
    for i in $(seq 1 $((MARKER_WINDOW - 1))); do printf "line %d\n" "$i"; done
    printf "**Status:** APPROVED\n"
} >"$T/line21.md"
assert_fail "Marker on line $((MARKER_WINDOW + 1)) not found (beyond head -$MARKER_WINDOW)" marker_grep "$T/line21.md"

# ---------------------------------------------------------------------------
# Section 7: push fragment failure path
# ---------------------------------------------------------------------------
echo ""
echo "=== 7. Push fragment: mock projctl sync push failure → skill succeeds with warning ==="

T="$TMPDIR_ROOT/push_failure"
mkdir -p "$T/bin"

# Mock projctl that fails on sync push
cat >"$T/bin/projctl" <<'EOF'
#!/usr/bin/env bash
if [ "${1:-}" = "sync" ] && [ "${2:-}" = "push" ]; then
    echo "Error: Google Drive not mounted" >&2
    exit 1
fi
exit 0
EOF
chmod +x "$T/bin/projctl"

# The fragment logic: run push, capture exit code, surface warning but return 0.
# This simulates what the skill markdown instructs: push failure must not fail the skill.
run_push_fragment() {
    local projctl_bin="$1"
    if "$projctl_bin" sync push 2>/dev/null; then
        return 0
    fi
    # Push failed: surface warning to stderr but return success (skill does not fail)
    echo "⚠️  workflow-safety: planning push failed" >&2
    return 0
}

# Skill must return 0 even when push fails
assert_pass "push_fragment: push failure → skill returns success (0)" run_push_fragment "$T/bin/projctl"

# Warning must contain 'workflow-safety'
WARNING_OUT=$(run_push_fragment "$T/bin/projctl" 2>&1)
echo "$WARNING_OUT" | $GREP -q 'workflow-safety' \
    && pass "push_fragment: warning contains 'workflow-safety'" \
    || fail "push_fragment: warning missing 'workflow-safety'"

# Section 8 ("fix-loop cap mechanism — the shared fragment plus the three fix loops") used to
# sit here: nine assertions over fix-loop-round/SKILL.md and the three *-fix-loop commands,
# all deleted with those same files. The whole section retires with its subject rather than
# being left to error on a missing file or pass vacuously on an empty population. The design
# behind this deletion counted eight retiring workflow-safety assertions; the ninth —
# "'final clean review' (case-insensitive) is absent from all three fix loops, including
# frontmatter" — was not in that count. Recorded here as a finding about that arithmetic, not
# silently absorbed into it.

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
total=$((PASS + FAIL))
if [ "$total" -eq "$EXPECTED_TESTS" ]; then
    pass "all $EXPECTED_TESTS assertions ran"
else
    fail "all $EXPECTED_TESTS assertions ran" \
         "ran $total — a section skipped itself, or EXPECTED_TESTS is stale"
fi

echo ""
echo "========================================"
echo "Results: $PASS passed, $FAIL failed"
echo "========================================"

if [ "$FAIL" -gt 0 ]; then
    exit 1
fi
exit 0
