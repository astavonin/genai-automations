#!/usr/bin/env bash
# shellcheck disable=SC2016 # backticks in single quotes are literal Markdown, not expansions
# verify-planning-writers.sh — runs the projctl planning complete and record-status calls exactly
# as the config spells them.
#
# Each case builds a scratch progress tree in a temporary git repository, extracts a backticked
# `projctl planning complete|record-status …` call from a command or skill file, fills its
# placeholders, and runs it. A call the file no longer spells fails its case: a silent skip would
# hide the drift this suite exists to catch.
#
# Exit codes: 0 = all cases passed, 1 = one or more failed.

# No `-e`: a grep that finds nothing is data here, not an error.
set -uo pipefail

GREP=/usr/bin/grep
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CLAUDE="$ROOT/platforms/claude"
COMPLETE_MD="$CLAUDE/commands/complete.md"
CHECKPOINT_MD="$CLAUDE/skills/workflows/planning-checkpoint/SKILL.md"

for tool in projctl git python3; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "FAIL: '$tool' is not on PATH — every case runs it."
        exit 1
    fi
done

PASS=0
FAIL=0
pass() { echo "  PASS: $1"; PASS=$((PASS + 1)); }
fail() { echo "  FAIL: $1"; echo "        $2"; FAIL=$((FAIL + 1)); }

SCRATCH="$(mktemp -d)" || exit 1
trap 'rm -rf "$SCRATCH"' EXIT

# new_repo <name> — prints the path of a fresh git repository holding an empty planning directory.
new_repo() {
    local repo="$SCRATCH/$1"
    mkdir -p "$repo/planning"
    git -C "$repo" init -q
    printf '%s\n' "$repo"
}

# write_progress <repo> <active lines> <next lines> — a progress file with an empty finished list.
write_progress() {
    printf '# Current Work Progress\n\n**Last Updated:** 2026-01-01\n\n## Active\n%s\n\n## Recently merged\n\n## Next\n%s\n' \
        "$2" "$3" >"$1/planning/progress.md"
}

# tree_sum <repo> — one checksum line per file outside .git, to prove a refused call wrote nothing.
tree_sum() {
    (cd "$1" && find . -path ./.git -prune -o -type f -print0 | sort -z | xargs -0 sha256sum)
}

# next_section <progress file> — the file from its ## Next heading to the end.
next_section() {
    sed -n '/^## Next/,$p' "$1"
}

# spelled_call <file> <writer> [selector] — the first backticked call to <writer> in <file> that
# contains <selector>; empty when the file spells none.
spelled_call() {
    $GREP -o "\`projctl planning $2 [^\`]*\`" "$1" | $GREP -F -- "${3:-}" | head -n1 | tr -d '`'
}

# run_spelled <repo> <file> <writer> <selector> [name=value …] — runs the spelled call with each
# <name> placeholder filled, in <repo>. Sets RUN_OUT and RUN_RC; returns 1 with RUN_WHY set when
# the call is not spelled, keeps an unfilled placeholder, or does not invoke <writer>.
run_spelled() {
    local repo=$1 file=$2 writer=$3 selector=$4 call pair
    shift 4
    RUN_OUT="" RUN_RC="" RUN_WHY=""
    call="$(spelled_call "$file" "$writer" "$selector")"
    if [ -z "$call" ]; then
        RUN_WHY="${file#"$ROOT"/} spells no \`projctl planning $writer\` call${selector:+ containing '$selector'}"
        return 1
    fi
    for pair in "$@"; do
        call="${call//"<${pair%%=*}>"/${pair#*=}}"
    done
    if [[ "$call" == *"<"*">"* ]]; then
        RUN_WHY="placeholder left unfilled in: $call"
        return 1
    fi
    local -a argv
    mapfile -d '' -t argv < <(python3 -c 'import shlex, sys; sys.stdout.write("\0".join(shlex.split(sys.argv[1])))' "$call")
    if [ "${argv[0]:-}" != projctl ] || [ "${argv[1]:-}" != planning ] || [ "${argv[2]:-}" != "$writer" ]; then
        RUN_WHY="call does not invoke projctl planning $writer: $call"
        return 1
    fi
    RUN_OUT="$(cd "$repo" && "${argv[@]}" 2>&1)"
    RUN_RC=$?
    return 0
}

echo "== flat-status: /complete finishes a flat folder's own status record =="
# Regression: on 2026-12-21 /complete skipped a flat folder's own status record, because its
# steps named only the milestone and epic records.
repo="$(new_repo flat-status)"
mkdir -p "$repo/planning/g/flat-item"
printf '# Flat item\n\n**Status:** implementation complete\n**Notes:** in flight\n' \
    >"$repo/planning/g/flat-item/status.md"
write_progress "$repo" \
    '- `planning/g/flat-item/` — implementation: complete' \
    '- `planning/g/flat-item/` — follow-up work'
if ! run_spelled "$repo" "$COMPLETE_MD" complete "" \
    folder=planning/g/flat-item/ text="merged as abc1234" notes=abc1234 title="Flat item"; then
    fail "flat-status" "$RUN_WHY; status.md still reads '$($GREP -m1 '^\*\*Status:\*\*' "$repo/planning/g/flat-item/status.md")'"
elif [ "$RUN_RC" -ne 0 ]; then
    fail "flat-status" "complete exited $RUN_RC: $RUN_OUT"
else
    fs_bad=""
    $GREP -qx '\*\*Status:\*\* merged ✅' "$repo/planning/g/flat-item/status.md" \
        || fs_bad="${fs_bad}status.md phase not merged ✅; "
    fs_status="$(cd "$repo" && projctl planning status 2>&1)"
    fs_status_rc=$?
    if [ "$fs_status_rc" -ne 0 ]; then
        fs_bad="${fs_bad}planning status exited $fs_status_rc: $fs_status; "
    elif [[ "$fs_status" == *"planning/g/flat-item"* ]]; then
        fs_bad="${fs_bad}planning status still lists the folder; "
    fi
    next_section "$repo/planning/progress.md" | $GREP -qF '`planning/g/flat-item/` — ' \
        && fs_bad="${fs_bad}keyed ## Next bullet survived; "
    if [ -z "$fs_bad" ]; then pass "flat-status"; else fail "flat-status" "$fs_bad"; fi
fi

echo "== W17: planning-checkpoint's status call reaches a keyed milestone row, and reports a missing record =="
repo="$(new_repo w17)"
mkdir -p "$repo/planning/g/milestone-01/issues/7-x" "$repo/planning/g/flat-none"
printf '# Milestone 01\n\n**Status:** in progress\n\n| Issue | Folder | Phase | Notes |\n|---|---|---|---|\n| #7 | `planning/g/milestone-01/issues/7-x/` | design 📝 | |\n' \
    >"$repo/planning/g/milestone-01/status.md"
write_progress "$repo" "" ""
if ! run_spelled "$repo" "$CHECKPOINT_MD" record-status "" issue_folder=planning/g/milestone-01/issues/7-x/ new_phase="implementing 🔨"; then
    fail "W17 sets the Phase cell of the keyed milestone row" "$RUN_WHY"
elif [ "$RUN_RC" -ne 0 ] || ! $GREP -qF '| #7 | `planning/g/milestone-01/issues/7-x/` | implementing 🔨 |' "$repo/planning/g/milestone-01/status.md"; then
    fail "W17 sets the Phase cell of the keyed milestone row" "exit $RUN_RC: $RUN_OUT"
else
    pass "W17 sets the Phase cell of the keyed milestone row"
fi
if ! run_spelled "$repo" "$CHECKPOINT_MD" record-status "" issue_folder=planning/g/flat-none/ new_phase="implementing 🔨"; then
    fail "W17 prints the no-record absent: line for a flat folder with no status file" "$RUN_WHY"
elif [ "$RUN_RC" -ne 0 ] || [[ "$RUN_OUT" != *"absent:"*"no status.md from the folder up to planning/"* ]]; then
    fail "W17 prints the no-record absent: line for a flat folder with no status file" "exit $RUN_RC: $RUN_OUT"
else
    pass "W17 prints the no-record absent: line for a flat folder with no status file"
fi

echo "== Unkeyed milestone status.md: both writers leave it byte-identical, and only the FR-10 Next bullet goes =="
repo="$(new_repo unkeyed)"
folder=planning/g/milestone-15/issues/145-x/
mkdir -p "$repo/$folder"
# Shaped like the planning skill's milestone template: no row keyed by a folder.
printf '# Milestone 15: Performance Predictability\n\n**Status:** 40%% complete (2/5 epics done)\n**Timeline:** On track\n\n## Epics\n\n- 🔶 Epic [&31](URL): Latency optimization (2/4 issues closed)\n\n## Blockers\n\n- none\n' \
    >"$repo/planning/g/milestone-15/status.md"
cp "$repo/planning/g/milestone-15/status.md" "$SCRATCH/unkeyed-status.md"
write_progress "$repo" "- \`$folder\` — implementation: complete" \
    "$(printf -- '- `%s` — re-measure later\n- `%s`: colon-separated note' "$folder" "$folder")"
uk_bad=""
if ! run_spelled "$repo" "$CHECKPOINT_MD" record-status "" issue_folder="$folder" new_phase="implementing 🔨"; then
    uk_bad="${uk_bad}$RUN_WHY; "
elif [ "$RUN_RC" -ne 0 ] || [[ "$RUN_OUT" != *"status: absent:"*"planning/g/milestone-15/status.md"* ]]; then
    uk_bad="${uk_bad}W17 did not print absent: naming the milestone status.md (exit $RUN_RC: $RUN_OUT); "
fi
if ! run_spelled "$repo" "$COMPLETE_MD" complete "" folder="$folder" text="merged as abc1234" notes=abc1234 title="Item 145"; then
    uk_bad="${uk_bad}$RUN_WHY; "
elif [ "$RUN_RC" -ne 0 ] || [[ "$RUN_OUT" != *"status: absent:"*"planning/g/milestone-15/status.md"* ]]; then
    uk_bad="${uk_bad}complete did not print absent: naming the milestone status.md (exit $RUN_RC: $RUN_OUT); "
fi
cmp -s "$SCRATCH/unkeyed-status.md" "$repo/planning/g/milestone-15/status.md" \
    || uk_bad="${uk_bad}the unkeyed status.md changed; "
uk_next="$(next_section "$repo/planning/progress.md")"
[[ "$uk_next" == *"\`$folder\` — re-measure later"* ]] && uk_bad="${uk_bad}the FR-10 headed bullet survived; "
[[ "$uk_next" == *"\`$folder\`: colon-separated note"* ]] || uk_bad="${uk_bad}the colon-separated bullet was removed; "
if [ -z "$uk_bad" ]; then
    pass "an unkeyed milestone status.md is reported absent and kept byte-identical; only the FR-10 Next bullet is removed"
else
    fail "an unkeyed milestone status.md is reported absent and kept byte-identical; only the FR-10 Next bullet is removed" "$uk_bad"
fi

echo "== Work items: complete replaces a non-terminal overview line, and a repeat call is unchanged =="
repo="$(new_repo overview)"
mkdir -p "$repo/planning/g/item-4"
printf '# Goal g\n\n## Work items\n- `planning/g/item-4/` — Item four, implementing 🔨\n' >"$repo/planning/g/overview.md"
write_progress "$repo" '- `planning/g/item-4/` — implementation: complete' ""
ov_args=(folder=planning/g/item-4/ text="merged as abc1234" notes=abc1234 title="Item four")
if ! run_spelled "$repo" "$COMPLETE_MD" complete "" "${ov_args[@]}"; then
    fail "complete ends the keyed Work items line in merged ✅" "$RUN_WHY"
elif [ "$RUN_RC" -ne 0 ] || ! $GREP -qx -- '- `planning/g/item-4/` — Item four, merged ✅' "$repo/planning/g/overview.md"; then
    fail "complete ends the keyed Work items line in merged ✅" "exit $RUN_RC: $RUN_OUT; overview: $(cat "$repo/planning/g/overview.md")"
else
    pass "complete ends the keyed Work items line in merged ✅"
fi
run_spelled "$repo" "$COMPLETE_MD" complete "" "${ov_args[@]}"
if [ "$RUN_RC" = 0 ] && [[ "$RUN_OUT" == *"overview: unchanged:"* ]]; then
    pass "a second identical complete call prints unchanged: for the overview record"
else
    fail "a second identical complete call prints unchanged: for the overview record" "exit $RUN_RC: $RUN_OUT${RUN_WHY:+ $RUN_WHY}"
fi

echo "== Refusals: a malformed tree exits 1 and a symlinked overview.md exits 2, both writing nothing =="
repo="$(new_repo malformed)"
mkdir -p "$repo/planning/g/item-5"
write_progress "$repo" "$(printf -- '- `planning/g/item-5/` — implementation: complete\n- not an entry')" ""
before="$(tree_sum "$repo")"
run_spelled "$repo" "$COMPLETE_MD" complete "" folder=planning/g/item-5/ text="merged" notes=abc1234 title="Item five"
if [ "$RUN_RC" = 1 ] && [ "$before" = "$(tree_sum "$repo")" ]; then
    pass "a malformed Active line makes complete exit 1 with no record changed"
else
    fail "a malformed Active line makes complete exit 1 with no record changed" "exit $RUN_RC: $RUN_OUT${RUN_WHY:+ $RUN_WHY}"
fi
repo="$(new_repo symlink)"
mkdir -p "$repo/planning/g/item-6"
printf '# Goal g\n\n## Work items\n' >"$repo/overview-target.md"
ln -s ../../overview-target.md "$repo/planning/g/overview.md"
write_progress "$repo" '- `planning/g/item-6/` — implementation: complete' ""
before="$(tree_sum "$repo")"
run_spelled "$repo" "$COMPLETE_MD" complete "" folder=planning/g/item-6/ text="merged" notes=abc1234 title="Item six"
if [ "$RUN_RC" = 2 ] && [ "$before" = "$(tree_sum "$repo")" ]; then
    pass "a symlinked overview.md makes complete exit 2 with no record changed"
else
    fail "a symlinked overview.md makes complete exit 2 with no record changed" "exit $RUN_RC: $RUN_OUT${RUN_WHY:+ $RUN_WHY}"
fi

echo "== Call sites: verify runs only after /complete's trim =="
cs_bad=""
for f in commands/verify.md commands/mr.md commands/review-mr.md \
    skills/workflows/planning-checkpoint/SKILL.md skills/workflows/review-planning-update/SKILL.md; do
    $GREP -qF 'projctl planning verify' "$CLAUDE/$f" && cs_bad="${cs_bad}$f still runs projctl planning verify; "
done
[ "$($GREP -cF 'projctl planning verify' "$COMPLETE_MD")" -eq 1 ] \
    || cs_bad="${cs_bad}complete.md does not run projctl planning verify exactly once; "
$GREP -F 'projctl planning verify' "$COMPLETE_MD" | $GREP -qF 'Trim `## Recently merged`' \
    || cs_bad="${cs_bad}complete.md's verify is not on its trim step; "
[ "$($GREP -oF 'projctl planning complete ' "$COMPLETE_MD" | wc -l)" -eq 1 ] \
    || cs_bad="${cs_bad}complete.md does not hold exactly one projctl planning complete call; "
$GREP -qF 'projctl planning record-status' "$COMPLETE_MD" && cs_bad="${cs_bad}complete.md holds a record-status call; "
if [ -z "$cs_bad" ]; then
    pass "the write sites run no projctl planning verify; complete.md runs it once, on its trim, beside one complete call and no record-status"
else
    fail "the write sites run no projctl planning verify; complete.md runs it once, on its trim, beside one complete call and no record-status" "$cs_bad"
fi

echo ""
echo "Results: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
