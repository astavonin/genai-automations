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
# presence on PATH, cross-file numeric agreement, and shellcheck-based
# shell-syntax checks. Those catch live defects, and an earlier blanket "HISTORICAL"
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
# verify-config-consistency.sh — cross-file invariants for the Claude config corpus.
#
# The config is a pointer graph: a rule lives in one file and other files point at it. Two
# failure modes follow, and neither is visible in a diff:
#
#   1. A pointer stops resolving. `git diff` cannot show this at all when the target is a
#      directory — git does not track empty directories, so a `references/` pointer at an
#      emptied directory appears in no diff.
#   2. Two declared copies of one rule drift apart. This has happened: a phase procedure
#      ordered a blind `projctl sync pull` for months after the command file replaced it
#      with a drift check, because nothing compared them.
#
# Scope is deliberately narrow — `Read <path>` directives and the one severity table that
# names its own mirrors. A guard over every `~/.claude/...` token in the corpus is red on
# false positives: several are runtime-created, deliberately empty, or literal placeholders.
#
# Boundary with tests/verify-workflow-safety.sh, which also compares config files: that suite
# owns the §4 status-marker gate end to end — its own gate model against the config, and every
# site restating that one rule — because its remaining sections depend on those values being
# right. This suite owns cross-file agreement for rules no suite models. A new declared-mirror
# set with no behavioural model behind it belongs here; another statement of the marker gate
# belongs in that suite's Section 0 site list.
#
# Exit codes: 0 = all tests passed, 1 = one or more failed.

set -uo pipefail

GREP=/usr/bin/grep
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CLAUDE="$ROOT/platforms/claude"
# The four orchestrator-only concerns left CLAUDE.md in the 2026-12-11 split, because that
# file is injected into every subagent and 72% of it served the main session alone.
ORCHESTRATION="$CLAUDE/skills/workflows/orchestration/SKILL.md"

# The Command-files section near the end of this suite extracts Markdown sections through
# docgate's extract-section rather than carrying a second fence-aware parser here — one
# implementation needs no agreement test. A missing package would otherwise skip those
# assertions silently, which this repository treats as worse than no gate at all: fail the
# whole run now, loudly, rather than let the rest of the suite report a clean pass with
# part of it never checked.
if ! command -v extract-section >/dev/null 2>&1; then
    echo "FAIL: docgate is not installed — the 'extract-section' console script is not on PATH."
    echo "      Install it before running this suite: pip install -e $ROOT/tools/docgate"
    exit 1
fi

# fix-mr.md's shell-text assertions pipe extracted blocks to shellcheck — same reasoning as
# extract-section above: a missing tool must fail the whole run loudly, not silently skip part of it.
if ! command -v shellcheck >/dev/null 2>&1; then
    echo "FAIL: shellcheck is not installed — required by the fix-mr.md shell-text assertions."
    echo "      Install it before running this suite (e.g. apt install shellcheck)."
    exit 1
fi

# Bump when adding or removing an assertion. Asserted at the end so a block that silently
# skips itself shows up as a count mismatch instead of a green run — the sibling suite
# (verify-workflow-safety.sh) added this counter for the same reason; this suite had none,
# which is finding T3 in planning/genai-automations/appendix-page-type.
EXPECTED_TESTS=126

PASS=0
FAIL=0
pass() { echo "  PASS: $1"; PASS=$((PASS + 1)); }
fail() { echo "  FAIL: $1"; echo "        $2"; FAIL=$((FAIL + 1)); }

# Paths that legitimately do not resolve inside the repo mirror.
#   plans/            — created by the harness at runtime
#   agent-memory/     — live per-agent memory content, never backed up (may hold proprietary notes)
#   projects/.../     — a literal ellipsis in prose, not a path
#   memory/           — .gitignore'd: "Auto-memory (may contain proprietary information)"
is_exempt() {
    case "$1" in
        plans|plans/*|agent-memory|agent-memory/*|memory|memory/*) return 0 ;;
        *"..."*|*"<"*) return 0 ;;
        *) return 1 ;;
    esac
}

echo "== Read-pointer resolution =="

# Every `Read ~/.claude/<path>` in the corpus must resolve to a non-empty file or a
# non-empty directory under platforms/claude/. This is the guard the compaction needs:
# it replaced restatements with pointers, so an unresolvable pointer is now the way a
# rule goes missing, and it goes missing silently — the reader just finds nothing.
missing=""
checked=0
while IFS= read -r target; do
    rel=${target#\~/.claude/}
    is_exempt "$rel" && continue
    checked=$((checked + 1))
    path="$CLAUDE/$rel"
    if [ -d "$path" ]; then
        [ -n "$(ls -A "$path" 2>/dev/null)" ] || missing="$missing$target (empty directory)\n"
    elif [ -f "$path" ]; then
        [ -s "$path" ] || missing="$missing$target (empty file)\n"
    else
        missing="$missing$target (absent)\n"
    fi
done < <($GREP -rhoE '(^|[[:space:]])Read ~/\.claude/[A-Za-z0-9_./-]+' \
             --include='*.md' "$CLAUDE" | sed -E 's/.*Read //' | sort -u)

if [ "$checked" -eq 0 ]; then
    fail "Read pointers resolve" "extracted no pointers — the extraction regex is broken"
elif [ -z "$missing" ]; then
    pass "all $checked distinct Read pointers resolve to non-empty targets"
else
    fail "all $checked distinct Read pointers resolve to non-empty targets" "$(printf "%b" "$missing")"
fi

# The D4 shape: a skill says "See `references/` ..." and that directory holds nothing, so
# the path resolves and the reader is sent to an empty room. An empty references/ with no
# pointer at it is clutter, not a defect — git does not track empty directories, so several
# exist only in the working tree. Test the pair, not the directory alone.
dangling=""
checked_refs=0
while IFS= read -r skill; do
    $GREP -qE '(See|see) `references/`|references/ directory' "$skill" || continue
    checked_refs=$((checked_refs + 1))
    refs="$(dirname "$skill")/references"
    [ -d "$refs" ] || { dangling="$dangling$skill → references/ (absent)\n"; continue; }
    [ -n "$(ls -A "$refs" 2>/dev/null)" ] || dangling="$dangling$skill → references/ (empty)\n"
done < <(find "$CLAUDE" -name 'SKILL.md')

# T3: this loop previously had no non-emptiness guard, unlike its two siblings in this file
# (checked -eq 0, n_src -eq 0 above/below) — if the body never runs, $dangling stays empty
# and the assertion passes vacuously, exactly like a skipped test reporting green.
if [ "$checked_refs" -eq 0 ]; then
    fail "every skill pointing at references/ has a non-empty one" "matched 0 SKILL.md files referencing references/ — the extraction is broken, not clean"
elif [ -z "$dangling" ]; then
    pass "every skill pointing at references/ has a non-empty one ($checked_refs checked)"
else
    fail "every skill pointing at references/ has a non-empty one" "$(printf "%b" "$dangling")"
fi

echo "== Declared mirror agreement =="

# regression-test/SKILL.md → "Review Severities" names its own mirrors and states that a
# severity disagreeing across copies makes Claude and Codex reach different verdicts inside
# the same review. It is the one rule in the config that documents its duplication; assert
# what it asserts about itself.
sev_rows() {   # emit the "| condition | severity |" rows of the severity table
    $GREP -E '^\| .+ \| (Critical|High|Medium|Low) \|$' "$1" | sed 's/[[:space:]]\+/ /g' | sort
}

SRC="$CLAUDE/skills/workflows/regression-test/SKILL.md"
MIRROR="$CLAUDE/skills/domains/quality-attributes/references/review-checklist.md"

src_rows=$(sev_rows "$SRC")
mirror_rows=$(sev_rows "$MIRROR")
n_src=$(printf '%s\n' "$src_rows" | $GREP -c . || true)

if [ "$n_src" -eq 0 ]; then
    fail "severity table found in regression-test/SKILL.md" "extracted no rows"
elif [ "$src_rows" = "$mirror_rows" ]; then
    pass "severity table ($n_src rows) is identical in regression-test and review-checklist"
else
    fail "severity table ($n_src rows) is identical in regression-test and review-checklist" \
         "$(diff <(printf '%s\n' "$src_rows") <(printf '%s\n' "$mirror_rows") | head -12)"
fi

# The tracking-file entry cap lives in one place — planning/SKILL.md → "Separate Tracking from
# Design" — and two files reach it by heading text: communication/SKILL.md, which is loaded for
# every reply, and planning/references/templates.md, whose own copy of the rule was deleted in
# favour of the pointer. Renaming the heading breaks both silently: a pointer into a heading
# leaves no trace in a diff of the pointing file, which is the failure mode at the top of this
# suite. Assert the anchor, the word bound the pointers advertise, and both pointers.
TRACK_SRC="$CLAUDE/skills/workflows/planning/SKILL.md"
TRACK_ANCHOR='### Separate Tracking from Design'
tc_bad=""
$GREP -qF "$TRACK_ANCHOR" "$TRACK_SRC" \
    || tc_bad="${tc_bad}planning/SKILL.md no longer carries the '$TRACK_ANCHOR' heading both pointers name; "
$GREP -qF '≤ 25 Words' "$TRACK_SRC" \
    || tc_bad="${tc_bad}planning/SKILL.md no longer states the per-entry word bound the pointers advertise; "
for tc_ptr in "$CLAUDE/skills/domains/communication/SKILL.md" \
              "$CLAUDE/skills/workflows/planning/references/templates.md"; do
    $GREP -qF 'Separate Tracking from Design' "$tc_ptr" \
        || tc_bad="${tc_bad}${tc_ptr#"$CLAUDE"/} no longer points at the cap; "
done

if [ -z "$tc_bad" ]; then
    pass "the tracking-file entry cap keeps its anchor heading and word bound, and both declared pointers still name it"
else
    fail "the tracking-file entry cap keeps its anchor heading and word bound, and both declared pointers still name it" "$tc_bad"
fi

# Same two-pointer shape as the cap above: "Compression Has a Floor" in communication/SKILL.md is
# reached by heading text from CLAUDE.md → Verbosity and from review-mr.md's Step 8, where it is the
# only thing giving that step's "short and human-readable" requirement any teeth. A rename leaves no
# trace in either pointing file's diff.
CHF_SRC="$CLAUDE/skills/domains/communication/SKILL.md"
CHF_ANCHOR='## Compression Has a Floor'
chf_bad=""
$GREP -qF "$CHF_ANCHOR" "$CHF_SRC" \
    || chf_bad="${chf_bad}communication/SKILL.md no longer carries the '$CHF_ANCHOR' heading both pointers name; "
for chf_ptr in "$CLAUDE/CLAUDE.md" "$CLAUDE/commands/review-mr.md"; do
    $GREP -qF 'Compression Has a Floor' "$chf_ptr" \
        || chf_bad="${chf_bad}${chf_ptr#"$CLAUDE"/} no longer points at it; "
done

if [ -z "$chf_bad" ]; then
    pass "the 'Compression Has a Floor' anchor survives and both declared pointers still name it"
else
    fail "the 'Compression Has a Floor' anchor survives and both declared pointers still name it" "$chf_bad"
fi

echo "== Change-class label sets agree across architecture, review-checklist, and testing tables =="

# M1 (code review main-2b1a277): the four class labels grade three independent tables. A class
# present in the architecture definition with no row in a grading table lets a reviewer improvise
# a severity, silently, for every finding in that review. Extraction is bound to each table's own
# first column (a line starting `| \`LABEL\` |`), not to any backtick mention of a label in
# surrounding prose, and bounded to each table's own section heading so a same-named label
# elsewhere in the file is never picked up.
#
# The guard's precondition: a class label is all-caps with hyphens (`[A-Z][A-Z-]*`). A label added in
# any other shape — lowercase, digits, an underscore — is invisible to the extractor and the sets
# still compare equal. Widening the character class is the wrong fix: it starts matching other
# backticked first columns inside the same heading-bounded range. Keep the convention instead.
#
# DESIGN-TEMPLATE.md's own header spelling (`**Class:** CI | TEST | ...`) is deliberately excluded
# — it is unbackticked and not a table row, so including it would false-red the one site that
# cannot use backticks.
class_labels() {   # $1: file  $2: heading line (fixed-string prefix match)
    awk -v h="$2" 'index($0,h)==1{f=1;next} f && /^#/{exit} f' "$1" \
        | $GREP -oE '^\| `[A-Z][A-Z-]*` \|' \
        | $GREP -oE '`[A-Z][A-Z-]*`' | sort -u
}

ARCH_CLASS="$CLAUDE/skills/domains/architecture/SKILL.md"
CHECKLIST_CLASS="$CLAUDE/skills/domains/quality-attributes/references/review-checklist.md"
TESTING_CLASS="$CLAUDE/skills/domains/testing/SKILL.md"

arch_class_labels=$(class_labels "$ARCH_CLASS" "## Change Class")
checklist_class_labels=$(class_labels "$CHECKLIST_CLASS" "## Change Class Calibration")
testing_class_labels=$(class_labels "$TESTING_CLASS" "### How many tests is the right number")

n_arch_class=$(printf '%s\n' "$arch_class_labels" | $GREP -c . || true)
if [ "$n_arch_class" -eq 0 ]; then
    fail "the four class labels are extracted from architecture/SKILL.md's Change Class table" "extraction found none"
elif [ "$arch_class_labels" = "$checklist_class_labels" ] && [ "$arch_class_labels" = "$testing_class_labels" ]; then
    pass "the class label set ($n_arch_class labels) agrees across architecture, review-checklist, and testing tables"
else
    fail "the class label set agrees across architecture, review-checklist, and testing tables" \
         "architecture=$(printf '%s' "$arch_class_labels" | tr '\n' ' ') checklist=$(printf '%s' "$checklist_class_labels" | tr '\n' ' ') testing=$(printf '%s' "$testing_class_labels" | tr '\n' ' ')"
fi

echo "== Assertion Correctness heading and its mutation-discipline bullet both survive =="

# extract-section anchors on the literal heading, level marker included, so a demoted or
# renamed heading reds here as a missing anchor — distinct from the bullet surviving the
# file but drifting out of this section, which a whole-file grep cannot tell apart.
t_ac_raw=$(extract-section "$TESTING_CLASS" '### Assertion Correctness (mandatory)' 2>&1)
t_ac_status=$?
if [ "$t_ac_status" -ne 0 ]; then
    t_ac_bad="testing/SKILL.md heading '### Assertion Correctness (mandatory)' unresolvable (extract-section exit $t_ac_status): $t_ac_raw"
elif ! printf '%s\n' "$t_ac_raw" | $GREP -qF 'Whoever adds or widens an assertion runs its mutation'; then
    t_ac_bad="testing/SKILL.md mutation-discipline bullet lead-in not found inside the Assertion Correctness section body"
else
    t_ac_bad=""
fi
if [ -z "$t_ac_bad" ]; then
    pass "the Assertion Correctness (mandatory) heading and its mutation-discipline bullet both survive"
else
    fail "the Assertion Correctness (mandatory) heading and its mutation-discipline bullet both survive" "$t_ac_bad"
fi

echo "== Command roster =="

# CLAUDE.md classifies commands rather than listing them, but it names the seven phase
# commands inline. Each must exist, or a phase has no entry point.
phase_cmds="research design review-design implement review-code verify complete"
absent=""
for c in $phase_cmds; do
    [ -f "$CLAUDE/commands/$c.md" ] || absent="$absent /$c"
done
if [ -z "$absent" ]; then
    pass "all 7 phase commands named in CLAUDE.md exist under commands/"
else
    fail "all 7 phase commands named in CLAUDE.md exist under commands/" "missing:$absent"
fi

# The no-phase-slot bullet is the classification's other inline enumeration. /review-spec is
# the newest member and the one with two ways to go wrong: named there with no command file
# behind it (a classification pointing at nothing), or promoted into the phase-command bullet,
# which asserts "these seven advance the workflow" and would then be counting eight.
CLAUDE_MD_ROSTER="$CLAUDE/CLAUDE.md"
noslot_line=$($GREP -m1 -F '**Workflow commands with no phase slot**' "$CLAUDE_MD_ROSTER")
phase_line=$($GREP -m1 -F '**Phase commands**' "$CLAUDE_MD_ROSTER")
bad=""
if [ -z "$noslot_line" ] || [ -z "$phase_line" ]; then
    bad="the command classification bullets were not found in CLAUDE.md"
else
    printf '%s' "$noslot_line" | $GREP -qF '`/review-spec`' \
        || bad="the no-phase-slot bullet does not name /review-spec; "
    printf '%s' "$phase_line" | $GREP -qF '`/review-spec`' \
        && bad="${bad}/review-spec appears in the seven-phase-command bullet; "
    [ -f "$CLAUDE/commands/review-spec.md" ] \
        || bad="${bad}commands/review-spec.md is absent; "
fi
if [ -z "$bad" ]; then
    pass "/review-spec is classified as a workflow command with no phase slot and its command file exists"
else
    fail "/review-spec is classified as a workflow command with no phase slot and its command file exists" "$bad"
fi


echo "== review-planning-update: no dangling optional-parameter mechanism =="

# A documented-but-unpassed optional parameter made an appendix review silently derive a
# milestone status.md that "writes to nothing" — the fix removes the parameter rather than
# propagating it to every call site: the fragment's Step 1/2 skip condition is now derived
# structurally from the issue-folder path (no milestone-XX segment), so there is nothing to
# pass and nothing to keep in sync. Guard the deletion: no "Caller may specify"
# optional-parameter mechanism should reappear in the shared-fragment corpus, and the removed
# parameter name must not reappear anywhere.
bad=""
opt_hits=$($GREP -rl 'Caller [Mm]ay [Ss]pecify' --include='*.md' "$CLAUDE/skills" || true)
[ -n "$opt_hits" ] && bad="${bad}Caller-may-specify mechanism reintroduced in: $opt_hits\n"
status_file_hits=$($GREP -rl 'status_file' --include='*.md' "$CLAUDE" || true)
[ -n "$status_file_hits" ] && bad="${bad}status_file reappeared in: $status_file_hits\n"
if [ -z "$bad" ]; then
    pass "no optional-parameter mechanism or status_file has reappeared"
else
    fail "no optional-parameter mechanism or status_file has reappeared" "$(printf "%b" "$bad")"
fi

echo "== No file references a bare or planning/-prefixed book/ path segment, or the goal=book literal =="

# planning/genai-automations/article-review-facts-only deletes every planning/book/ rule.
# A bare "book/milestone-XX/..." spelling (the form commands/review-article.md's deleted
# Path pattern note used to substitute in) is the same path convention without the
# planning/ prefix, so a prefix-only guard would miss its reinstatement. goal=book carries
# no trailing slash, so it needs its own literal rather than widening to a bare \bbook\b,
# which would fire on ordinary prose.
book_hits=$($GREP -rlE '\bbook/|goal=book' --include='*.md' "$CLAUDE" || true)
if [ -z "$book_hits" ]; then
    pass "no file under platforms/claude/ references a book/ path segment or the goal=book literal"
else
    fail "no file under platforms/claude/ references a book/ path segment or the goal=book literal" "$book_hits"
fi

echo "== SCOPES.md carries no per-agent scope assignment =="

# Per-agent scope assignment dissolved when /review-article moved to the standard
# three-identical-slots shape; a reintroduced "*(Agent N)*" tag would silently resurrect
# scope-differentiated dispatch.
SCOPES="$CLAUDE/skills/workflows/article-review/SCOPES.md"
agent_hits=$($GREP -nE '\*\(Agent [0-9]+( and Agent [0-9]+)?\)\*' "$SCOPES" || true)
if [ -z "$agent_hits" ]; then
    pass "SCOPES.md carries no *(Agent N)* scope assignment"
else
    fail "SCOPES.md carries no *(Agent N)* scope assignment" "$agent_hits"
fi

echo "== Every SCOPES.md criterion reaches the Requirements bullets, Review Focus, and the label mapping, except the declared Scope 1.1 exclusion =="

# Scope 5 carried no requirements bullet, Review Focus entry, or label-mapping row, so
# Codex and Kimi excluded it silently while review-article.md asserted all three slots
# receive every scope. Criterion IDs are derived from SCOPES.md's own numbered items
# rather than pinned here, so a scope SCOPES.md adds later is covered the same way.
# Review Focus sits inside CODEX-REQUEST-TEMPLATE.md's ~~~markdown fence, invisible to
# extract-section's own heading scan from the outer document, so the fence body is lifted
# into a scratch file and re-extracted from there.
CODEX_REQ="$CLAUDE/skills/workflows/article-review/CODEX-REQUEST-TEMPLATE.md"
sp_reqs_body=$(extract-section "$SCOPES" '## Codex Review-Request Requirements' 2>&1)
sp_reqs_rc=$?
sp_mapping_body=$(extract-section "$SCOPES" '## Codex Label → Scope Criterion Mapping' 2>&1)
sp_mapping_rc=$?
sp_template_body=$(extract-section "$CODEX_REQ" '# Article Review — Codex/Kimi Review-Request Template' 2>&1)
sp_template_rc=$?
scope_parity_bad=""
if [ "$sp_reqs_rc" -ne 0 ] || [ "$sp_mapping_rc" -ne 0 ] || [ "$sp_template_rc" -ne 0 ]; then
    scope_parity_bad="one of the channel sections could not be extracted (reqs rc=$sp_reqs_rc, mapping rc=$sp_mapping_rc, template rc=$sp_template_rc)"
else
    sp_fence_tmp=$(mktemp)
    printf '%s\n' "$sp_template_body" | awk '/^~~~/{f=!f;next} f' > "$sp_fence_tmp"
    sp_focus_body=$(extract-section "$sp_fence_tmp" '## Review Focus' 2>&1)
    sp_focus_rc=$?
    rm -f "$sp_fence_tmp"
    if [ "$sp_focus_rc" -ne 0 ]; then
        scope_parity_bad="could not extract ## Review Focus from the request fence (rc=$sp_focus_rc)"
    fi
fi
if [ -z "$scope_parity_bad" ]; then
    while IFS= read -r sp_heading; do
        [ -z "$sp_heading" ] && continue
        sp_scope_num=$(printf '%s' "$sp_heading" | $GREP -oE 'Scope [0-9]+' | $GREP -oE '[0-9]+')
        sp_scope_body=$(extract-section "$SCOPES" "$sp_heading" 2>/dev/null)
        sp_item_nums=$(printf '%s\n' "$sp_scope_body" | $GREP -oE '^[0-9]+\.' | tr -d '.')
        for sp_item_num in $sp_item_nums; do
            sp_id="${sp_scope_num}.${sp_item_num}"
            [ "$sp_id" = "1.1" ] && continue
            sp_id_pat=$(printf '%s' "$sp_id" | sed 's/\./\\./')
            printf '%s' "$sp_reqs_body" | $GREP -qE "\(${sp_id_pat}[,)]" \
                || scope_parity_bad="${scope_parity_bad}${sp_id} missing from the Requirements bullets; "
            printf '%s' "$sp_focus_body" | $GREP -qE "\(${sp_id_pat}[,)]" \
                || scope_parity_bad="${scope_parity_bad}${sp_id} missing from Review Focus; "
            printf '%s' "$sp_mapping_body" | $GREP -qF "Scope ${sp_id} " \
                || scope_parity_bad="${scope_parity_bad}${sp_id} missing from the label mapping table; "
        done
    done < <($GREP -oE '^## Scope [0-9]+ — .*' "$SCOPES")
fi
if [ -z "$scope_parity_bad" ]; then
    pass "every SCOPES.md criterion reaches the Requirements bullets, Review Focus, and the label mapping, except the declared Scope 1.1 exclusion"
else
    fail "every SCOPES.md criterion reaches the Requirements bullets, Review Focus, and the label mapping, except the declared Scope 1.1 exclusion" "$scope_parity_bad"
fi

echo "== Article review-request template's ~~~markdown fence carries Review bundle, not the two refused field names =="

# **Review bundle:** occurs three times in this file: a prose lead-in and a backticked
# mention outside the fence, and the real field inside it. A whole-file grep is satisfied
# by either decoy, so the field is pinned inside the fenced request body alone.
bundle_fence_body=$(extract-section "$CODEX_REQ" '# Article Review — Codex/Kimi Review-Request Template' 2>&1)
bundle_fence_rc=$?
bundle_fence_bad=""
if [ "$bundle_fence_rc" -ne 0 ] || [ -z "$bundle_fence_body" ]; then
    bundle_fence_bad="could not extract the template body (rc=$bundle_fence_rc)"
else
    bundle_fence=$(printf '%s\n' "$bundle_fence_body" | awk '/^~~~/{f=!f;next} f')
    printf '%s\n' "$bundle_fence" | $GREP -qE '^\*\*Review bundle:\*\*' \
        || bundle_fence_bad="${bundle_fence_bad}no **Review bundle:** field at line start inside the fence; "
    printf '%s\n' "$bundle_fence" | $GREP -qE '^\*\*Article:\*\*' \
        && bundle_fence_bad="${bundle_fence_bad}refused **Article:** field present inside the fence; "
    printf '%s\n' "$bundle_fence" | $GREP -qE '^\*\*Companion code repo:\*\*' \
        && bundle_fence_bad="${bundle_fence_bad}refused **Companion code repo:** field present inside the fence; "
fi
if [ -z "$bundle_fence_bad" ]; then
    pass "the article review-request template's fenced request body carries a Review bundle field and neither refused field name"
else
    fail "the article review-request template's fenced request body carries a Review bundle field and neither refused field name" "$bundle_fence_bad"
fi

echo "== No command file instructs writing a refused Context field name =="

# prepare_review_evidence() refuses **Article:** and **Companion code repo:** as Context
# field names wherever they land, whatever the value; review-spec.md cited a precedent
# that had already lost both fields and reinstated the companion-repo one. Scoped to files
# that mention ## Context at all, since review-article.md's own **Article:** is its output
# template's title field, unrelated to a request's Context section.
ctx_field_bad=""
for ctx_f in "$CLAUDE"/commands/*.md; do
    $GREP -qF '## Context' "$ctx_f" || continue
    $GREP -qE '\*\*Article:\*\*' "$ctx_f" && ctx_field_bad="${ctx_field_bad}$(basename "$ctx_f") names **Article:**; "
    $GREP -qE '\*\*Companion code repo:\*\*' "$ctx_f" && ctx_field_bad="${ctx_field_bad}$(basename "$ctx_f") names **Companion code repo:**; "
done
if [ -z "$ctx_field_bad" ]; then
    pass "no file under platforms/claude/commands/ instructs writing a refused Context field name"
else
    fail "no file under platforms/claude/commands/ instructs writing a refused Context field name" "$ctx_field_bad"
fi

echo "== None of the three single-provider carve-out records survives =="

# §5 of planning/genai-automations/article-review-facts-only names three exact records of
# the carve-out that let /review-article run with only Claude plus Codex. The three-provider
# cap is uniform only if none of the three can silently come back.
RHG="$CLAUDE/skills/workflows/review-hard-gate/SKILL.md"
CRP="$CLAUDE/skills/domains/quality-attributes/references/consensus-review-protocol.md"
RA="$CLAUDE/commands/review-article.md"
bad=""
$GREP -qF 'One exemption' "$RHG" && bad="${bad}review-hard-gate/SKILL.md's 'One exemption' record is back; "
$GREP -qF 'Review of an **article**' "$CRP" && bad="${bad}consensus-review-protocol.md's Agent cap article row is back; "
$GREP -qF 'sanctioned exception' "$RA" && bad="${bad}review-article.md's 'The sanctioned exception' record is back; "
if [ -z "$bad" ]; then
    pass "none of the three single-provider carve-out records survives"
else
    fail "none of the three single-provider carve-out records survives" "$bad"
fi

echo "== page-type/SKILL.md and APPENDIX-SPEC-TEMPLATE.md are gone, and SPEC-TEMPLATE.md's fact contract has operative content in every section =="

# The fragment and the appendix template own nothing once their five rules are deleted or
# relocated; a stray pointer left anywhere targets a file that no longer exists — scanned
# across tools/docgate too, since that tree sat outside the original sweep's scope. Each
# of the fact contract's four sections is checked for the content that makes it operative,
# not just its heading: a trimmed-back §3 that kept its own title would otherwise pass.
SPEC_TEMPLATE="$CLAUDE/skills/workflows/planning/SPEC-TEMPLATE.md"
bad=""
[ -e "$CLAUDE/skills/workflows/page-type/SKILL.md" ] && bad="${bad}page-type/SKILL.md still exists; "
[ -e "$CLAUDE/skills/workflows/planning/APPENDIX-SPEC-TEMPLATE.md" ] && bad="${bad}APPENDIX-SPEC-TEMPLATE.md still exists; "
pt_refs=$($GREP -rl 'page-type/SKILL\.md' --include='*.md' --include='*.py' "$CLAUDE" "$ROOT/tools/docgate" || true)
[ -n "$pt_refs" ] && bad="${bad}page-type/SKILL.md still referenced in: $pt_refs; "
at_refs=$($GREP -rl 'APPENDIX-SPEC-TEMPLATE\.md' --include='*.md' --include='*.py' "$CLAUDE" "$ROOT/tools/docgate" || true)
[ -n "$at_refs" ] && bad="${bad}APPENDIX-SPEC-TEMPLATE.md still referenced in: $at_refs; "
$GREP -qF '## 2. Claims' "$SPEC_TEMPLATE" || bad="${bad}SPEC-TEMPLATE.md is missing '## 2. Claims'; "
$GREP -qF '| ID | Claim | Source | Verified by |' "$SPEC_TEMPLATE" || bad="${bad}§2's claims table header is gone; "
$GREP -qF '## 3. Source Requirements' "$SPEC_TEMPLATE" || bad="${bad}SPEC-TEMPLATE.md is missing '## 3. Source Requirements'; "
for sr in SR1 SR2 SR3 SR4 SR5 SR6 SR7 SR8; do
    $GREP -qF "**${sr}:**" "$SPEC_TEMPLATE" || bad="${bad}$sr is gone from §3; "
done
$GREP -qF '## 4. Terminology Contract' "$SPEC_TEMPLATE" || bad="${bad}SPEC-TEMPLATE.md is missing '## 4. Terminology Contract'; "
$GREP -qF '**Definition:**' "$SPEC_TEMPLATE" || bad="${bad}§4's Definition field is gone; "
$GREP -qF '**Invariants:**' "$SPEC_TEMPLATE" || bad="${bad}§4's Invariants field is gone; "
$GREP -qF '## 5. Verification Procedure' "$SPEC_TEMPLATE" || bad="${bad}SPEC-TEMPLATE.md is missing '## 5. Verification Procedure'; "
for field in Establishes Method 'Ran on' 'Run date' 'Side effects' Conclusion; do
    $GREP -qF "**${field}:**" "$SPEC_TEMPLATE" || bad="${bad}§5's **${field}:** field is gone; "
done
if [ -z "$bad" ]; then
    pass "page-type/SKILL.md and APPENDIX-SPEC-TEMPLATE.md are absent and unreferenced anywhere including tools/docgate, and SPEC-TEMPLATE.md's §2-§5 fact contract carries operative content"
else
    fail "page-type/SKILL.md and APPENDIX-SPEC-TEMPLATE.md are absent and unreferenced anywhere including tools/docgate, and SPEC-TEMPLATE.md's §2-§5 fact contract carries operative content" "$bad"
fi

echo "== SCOPES.md carries scope headings for exactly 1, 2 and 5 =="

# Scope 2A folded into Scope 2 as one criterion set and Scopes 3-4 were deleted outright; a
# dropped or re-separated scope must be caught whatever heading level it survives at — Scope
# 2A shipped as a ### subsection, so a ## -only pin would green on exactly that survival.
scope_numbers=$($GREP -oE '^#{2,3} Scope [0-9A-Za-z]+' "$SCOPES" | $GREP -oE '[0-9A-Za-z]+$' | sort -u | tr '\n' ' ')
if [ "$scope_numbers" = "1 2 5 " ]; then
    pass "SCOPES.md carries scope headings for exactly 1, 2 and 5, at any heading level"
else
    fail "SCOPES.md carries scope headings for exactly 1, 2 and 5, at any heading level" "found: $scope_numbers"
fi

echo "== SPEC-TEMPLATE.md's ## Rules section carries the [UNVERIFIED:] hedging rule by its own clauses, and names neither [VERIFY:] nor /write =="

# [UNVERIFIED: occurs three times in SPEC-TEMPLATE.md: §2's prose, §2's example cell, and
# the ## Rules bullet that is the actual rule. A whole-file grep for the token is satisfied
# by either decoy, so the rule is pinned by its own distinctive clauses inside ## Rules.
rules_body=$(extract-section "$SPEC_TEMPLATE" '## Rules' 2>&1)
rules_rc=$?
bad=""
if [ "$rules_rc" -ne 0 ] || [ -z "$rules_body" ]; then
    bad="could not extract SPEC-TEMPLATE.md's ## Rules section (rc=$rules_rc)"
else
    printf '%s\n' "$rules_body" | $GREP -qF '[UNVERIFIED:' || bad="${bad}## Rules carries no [UNVERIFIED:] rule; "
    printf '%s\n' "$rules_body" | $GREP -qF 'travels verbatim' || bad="${bad}the 'travels verbatim' clause is gone; "
    printf '%s\n' "$rules_body" | $GREP -qF 'hedged or absent' || bad="${bad}the 'hedged or absent' clause is gone; "
fi
$GREP -qF '[VERIFY:' "$SPEC_TEMPLATE" && bad="${bad}[VERIFY:] token present; "
$GREP -qF '/write' "$SPEC_TEMPLATE" && bad="${bad}/write reference present; "
if [ -z "$bad" ]; then
    pass "SPEC-TEMPLATE.md's ## Rules section carries the [UNVERIFIED:] hedging rule by its own clauses, and names neither [VERIFY:] nor /write"
else
    fail "SPEC-TEMPLATE.md's ## Rules section carries the [UNVERIFIED:] hedging rule by its own clauses, and names neither [VERIFY:] nor /write" "$bad"
fi

echo "== SCOPES.md's Scope 2 body and its Requirements bullet carry the same new-claim instruction and verdict vocabulary =="

# The vocabulary publishes twice — Scope 2.8's criterion body and the Codex Review-Request
# Requirements bullet — and a whole-file grep is satisfied by whichever copy a one-sided
# rename left standing. Both sites are checked, each scoped to its own section, so a rename
# in either alone reds.
scope2_body=$(extract-section "$SCOPES" '## Scope 2 — Facts Accuracy' 2>&1)
scope2_rc=$?
vp_reqs_body=$(extract-section "$SCOPES" '## Codex Review-Request Requirements' 2>&1)
vp_reqs_rc=$?
verdict_bad=""
if [ "$scope2_rc" -ne 0 ] || [ -z "$scope2_body" ]; then
    verdict_bad="${verdict_bad}could not extract ## Scope 2 — Facts Accuracy (rc=$scope2_rc); "
fi
if [ "$vp_reqs_rc" -ne 0 ] || [ -z "$vp_reqs_body" ]; then
    verdict_bad="${verdict_bad}could not extract ## Codex Review-Request Requirements (rc=$vp_reqs_rc); "
fi
if [ -z "$verdict_bad" ]; then
    printf '%s\n' "$scope2_body" | $GREP -qF '**New-claim verification.**' || verdict_bad="${verdict_bad}Scope 2 body: no new-claim-verification criterion; "
    printf '%s\n' "$scope2_body" | $GREP -qF '`correct`' || verdict_bad="${verdict_bad}Scope 2 body: verdict 'correct' missing; "
    printf '%s\n' "$scope2_body" | $GREP -qF '`wrong`' || verdict_bad="${verdict_bad}Scope 2 body: verdict 'wrong' missing; "
    printf '%s\n' "$scope2_body" | $GREP -qF '`unknown`' || verdict_bad="${verdict_bad}Scope 2 body: verdict 'unknown' missing; "
    printf '%s\n' "$scope2_body" | $GREP -qF 'also files it as an ordinary factual finding' || verdict_bad="${verdict_bad}Scope 2 body: the dual-filing sentence is missing; "
    printf '%s\n' "$vp_reqs_body" | $GREP -qF '`correct`' || verdict_bad="${verdict_bad}Requirements bullet: verdict 'correct' missing; "
    printf '%s\n' "$vp_reqs_body" | $GREP -qF '`wrong`' || verdict_bad="${verdict_bad}Requirements bullet: verdict 'wrong' missing; "
    printf '%s\n' "$vp_reqs_body" | $GREP -qF '`unknown`' || verdict_bad="${verdict_bad}Requirements bullet: verdict 'unknown' missing; "
fi
if [ -z "$verdict_bad" ]; then
    pass "SCOPES.md's Scope 2 body and its Requirements bullet carry the same new-claim instruction and verdict vocabulary"
else
    fail "SCOPES.md's Scope 2 body and its Requirements bullet carry the same new-claim instruction and verdict vocabulary" "$verdict_bad"
fi

echo "== /review-article takes the article as positional 2 (default draft.md, admitted as a readable regular file, re-passed on re-run and recorded in the review header) and the companion repo as positional 3 =="

# Row A. Two spans of review-article.md. The default-location row already carries a
# `draft.md` decoy inside ### 1, so a bare presence grep on it proves nothing: the
# canonical-article paragraph is cut on its own and pinned by a paired predicate (the
# default-only qualifier present AND no clause targeting draft.md unconditionally). The
# ordering is read off one ## Usage line, because swapping the two optional placeholders
# on that line alone leaves every token in the file present. The readable-regular-file
# admission is asserted here although no §5 site row covers it: no shipped clause carried it.
ap_para() { printf '%s\n' "$1" | AP_PAT="$2" awk -v RS= '$0 ~ ENVIRON["AP_PAT"]' | tr '\n' ' ' | tr -s ' '; }
usage_body=$(extract-section "$RA" '## Usage' 2>&1)
usage_rc=$?
loc_body=$(extract-section "$RA" '### 1. Locate required files' 2>&1)
loc_rc=$?
after_body=$(extract-section "$RA" '## After Resolving Findings' 2>&1)
after_rc=$?
out_body=$(extract-section "$RA" '## Output' 2>&1)
out_rc=$?
bad=""
if [ "$usage_rc" -ne 0 ] || [ -z "$usage_body" ]; then
    bad="${bad}could not extract review-article.md's ## Usage (rc=$usage_rc); "
else
    printf '%s\n' "$usage_body" | $GREP -qE '^/review-article .*<article-path>.*<companion-repo-path>' \
        || bad="${bad}## Usage: no single invocation line names <article-path> ahead of <companion-repo-path>; "
    # The three-argument line satisfies the ordering grep, so a two-argument line needs its own exclusion.
    printf '%s\n' "$usage_body" | $GREP -qE '^/review-article <[^ >]*> <companion-repo-path>' \
        && bad="${bad}## Usage: a two-argument line names <companion-repo-path> as positional 2; "
fi
if [ "$after_rc" -ne 0 ] || [ -z "$after_body" ]; then
    bad="${bad}could not extract review-article.md's ## After Resolving Findings (rc=$after_rc); "
else
    # Scoped to the item-2 line: a span-wide grep would pass on any other line naming <article-path>.
    printf '%s\n' "$after_body" | $GREP -qE '^2\. Re-run `/review-article`.*<article-path>' \
        || bad="${bad}## After Resolving Findings: item 2 does not re-pass <article-path>; "
fi
if [ "$out_rc" -ne 0 ] || [ -z "$out_body" ]; then
    bad="${bad}could not extract review-article.md's ## Output (rc=$out_rc); "
else
    # The **Article:** title line is the decoy for a bare 'Article' match; bind the distinct label.
    printf '%s\n' "$out_body" | $GREP -qE '^\*\*Article path:\*\* <resolved article path>' \
        || bad="${bad}## Output: the header block has no **Article path:** line; "
fi
if [ "$loc_rc" -ne 0 ] || [ -z "$loc_body" ]; then
    bad="${bad}could not extract review-article.md's ### 1. Locate required files (rc=$loc_rc); "
else
    loc_flat=$(printf '%s\n' "$loc_body" | tr '\n' ' ' | tr -s ' ')
    canon=$(ap_para "$loc_body" 'canonical article filename')
    printf '%s\n' "$loc_body" | $GREP -qE '^\| Article \| `<issue-folder>/draft\.md`' \
        || bad="${bad}### 1: the default-location Article row naming <issue-folder>/draft.md is gone; "
    printf '%s' "$loc_flat" | $GREP -qF 'a third, if given, is the companion-repo-path override' \
        || bad="${bad}### 1: the declaration naming the third positional as the companion repo is gone; "
    printf '%s' "$loc_flat" | $GREP -qF 'a second positional argument, if one is given, is the companion-repo-path' \
        && bad="${bad}### 1: the declaration naming the second positional as the companion repo is back; "
    printf '%s' "$canon" | $GREP -qF 'An absent selected candidate is a stop' \
        || bad="${bad}### 1: the canonical-article paragraph no longer scopes its stop to the selected candidate; "
    # Cross-absence half of the pair above: the superseded clause can be re-added *beside* the
    # candidate-scoped one rather than replacing it, which restores the contradiction with the
    # admission paragraph while the presence check above stays satisfied.
    printf '%s' "$canon" | $GREP -qF 'Only when the default candidate was selected' \
        && bad="${bad}### 1: the superseded default-only stop clause is back beside the candidate-scoped one; "
    printf '%s' "$canon" | $GREP -qE 'targets `draft\.md`' \
        && bad="${bad}### 1: the canonical-article paragraph targets draft.md unconditionally; "
    printf '%s' "$loc_flat" | $GREP -qF 'pass the path explicitly' \
        && bad="${bad}### 1: the deleted 'pass the path explicitly' sentence is back; "
    printf '%s' "$loc_flat" | $GREP -qF 'admitted only as a readable regular file' \
        || bad="${bad}### 1: the readable-regular-file admission clause (FR-3) is gone; "
    printf '%s' "$loc_flat" | $GREP -qF 'stops the command and reports the path' \
        || bad="${bad}### 1: the admission no longer stops the command and reports the path; "
fi
msg="/review-article takes the article as positional 2 (default draft.md, admitted as a readable regular file, re-passed on re-run and recorded in the review header) and the companion repo as positional 3"
if [ -z "$bad" ]; then pass "$msg"; else fail "$msg" "$bad"; fi

echo "== The evidence.md slot is named in SPEC-TEMPLATE.md's ## Rules and /spec's Step 4 =="

# Row B. `evidence` already occurs in ## Rules (the 'Prior research is not evidence' bullet),
# so each conjunct binds to the backticked filename plus the clause naming what crosses,
# never to the bare word.
ev_rules=$(extract-section "$SPEC_TEMPLATE" '## Rules' 2>&1)
ev_rules_rc=$?
ev_step4=$(extract-section "$CLAUDE/commands/spec.md" '### Step 4: Post-write' 2>&1)
ev_step4_rc=$?
bad=""
if [ "$ev_rules_rc" -ne 0 ] || [ -z "$ev_rules" ]; then
    bad="${bad}could not extract SPEC-TEMPLATE.md's ## Rules (rc=$ev_rules_rc); "
else
    ev_line=$(printf '%s\n' "$ev_rules" | $GREP -F '`evidence.md`')
    printf '%s' "$ev_line" | $GREP -qF 'Only §5 rows cross' \
        || bad="${bad}## Rules: no bullet naming \`evidence.md\` with 'Only §5 rows cross'; "
    printf '%s' "$ev_line" | $GREP -qF 'spans both files' \
        || bad="${bad}## Rules: the \`evidence.md\` bullet lost 'spans both files'; "
    # Parent-folder wording keeps both clauses above green, so the location needs its own pin.
    printf '%s' "$ev_line" | $GREP -qF "The file sits in the spec's own folder, and" \
        || bad="${bad}## Rules: the \`evidence.md\` bullet no longer places the file in the spec's own folder; "
fi
if [ "$ev_step4_rc" -ne 0 ] || [ -z "$ev_step4" ]; then
    bad="${bad}could not extract spec.md's ### Step 4: Post-write (rc=$ev_step4_rc); "
else
    ev_flat=$(printf '%s\n' "$ev_step4" | tr '\n' ' ' | tr -s ' ')
    printf '%s' "$ev_flat" | $GREP -qF 'stages in `<issue-folder>/evidence.md`, the spec'"'"'s sibling' \
        || bad="${bad}Step 4: no line pointing at <issue-folder>/evidence.md as the spec's sibling; "
    printf '%s' "$ev_flat" | $GREP -qF 'Do not re-run `/spec` for it' \
        || bad="${bad}Step 4: the do-not-re-run-/spec clause is gone; "
fi
msg="The evidence.md slot is named in SPEC-TEMPLATE.md's ## Rules and /spec's Step 4"
if [ -z "$bad" ]; then pass "$msg"; else fail "$msg" "$bad"; fi

echo "== Every downstream consumer of the article names the resolved article, not a bare draft.md =="

# Row C. Three clauses, one per file, each bound as presence of the resolved-article phrase
# AND absence of draft.md inside its own paragraph: a bare exclusion greens a clause
# repointed at another fixed article or stripped of its reference, and a bare presence
# greens one that names both. The template is read outside its ~~~markdown fence — the
# existing fence assertion binds the other half of the same body.
bad=""
dc_bundle=$(extract-section "$RA" '### 3. Build the review bundle, enumerate and pre-read files' 2>&1); dc_bundle_rc=$?
dc_tmpl=$(extract-section "$CODEX_REQ" '# Article Review — Codex/Kimi Review-Request Template' 2>&1); dc_tmpl_rc=$?
dc_scope1=$(extract-section "$SCOPES" '## Scope 1 — Code Accuracy' 2>&1); dc_scope1_rc=$?
if [ "$dc_bundle_rc" -ne 0 ] || [ "$dc_tmpl_rc" -ne 0 ] || [ "$dc_scope1_rc" -ne 0 ]; then
    bad="could not extract a span (### 3 rc=$dc_bundle_rc, template rc=$dc_tmpl_rc, Scope 1 rc=$dc_scope1_rc); "
else
    dc_p=$(ap_para "$dc_bundle" '^Concatenate ')
    printf '%s' "$dc_p" | $GREP -qE 'Concatenate `spec\.md`, the resolved article, and' \
        || bad="${bad}### 3: the concatenation clause does not name the resolved article; "
    printf '%s' "$dc_p" | $GREP -qF 'draft.md' && bad="${bad}### 3: the concatenation clause names draft.md; "
    dc_out=$(printf '%s\n' "$dc_tmpl" | awk '/^~~~/{f=!f;next} !f')
    dc_p=$(ap_para "$dc_out" '^\*\*Review bundle:\*\*')
    printf '%s' "$dc_p" | $GREP -qE 'Concatenate `spec\.md`, the resolved article, and' \
        || bad="${bad}CODEX-REQUEST-TEMPLATE.md: the Review bundle lead-in does not name the resolved article; "
    printf '%s' "$dc_p" | $GREP -qF 'draft.md' && bad="${bad}CODEX-REQUEST-TEMPLATE.md: the Review bundle lead-in names draft.md; "
    dc_p=$(ap_para "$dc_scope1" '^\*\*Article-wide commit hash:\*\*')
    printf '%s' "$dc_p" | $GREP -qF 'the resolved article MUST declare the companion-repo commit' \
        || bad="${bad}SCOPES.md Scope 1: the article-wide commit hash rule does not name the resolved article; "
    printf '%s' "$dc_p" | $GREP -qF 'draft.md' && bad="${bad}SCOPES.md Scope 1: the article-wide commit hash rule names draft.md; "
    # 'the resolved article' already occurs in the declaration half, so bind the comparison half's own wording.
    printf '%s' "$dc_p" | $GREP -qF 'every permalink hash in the resolved article is compared' \
        || bad="${bad}SCOPES.md Scope 1: the permalink comparison does not name the resolved article; "
fi
msg="Every downstream consumer of the article names the resolved article, not a bare draft.md"
if [ -z "$bad" ]; then pass "$msg"; else fail "$msg" "$bad"; fi

echo "== spec-verify scans an **Article:**-headed spec instead of exiting 0 unscanned =="

# The deleted main-kind no-scan branch used to skip every **Article:**-headed spec before
# spec_main() ever parsed its §2<->§5 claim graph. A broken graph on such a spec must now
# surface as a reported GRAPH/FAIL line, not the silent "nothing to scan" exit the branch
# used to produce.
sv_dir=$(mktemp -d) && [ -d "$sv_dir" ] || sv_dir=""
if [ -z "$sv_dir" ]; then
    fail "spec-verify scans an **Article:**-headed spec rather than exiting 0 unscanned" \
         "mktemp -d failed to create a scratch directory"
else
    cat > "$sv_dir/spec.md" <<'SPECEOF'
# Spec — Test Article

**Article:** `test-article`
**Companion repo:** none
**Status:** Draft

## 1. Scope

### In Scope

- test

## 2. Claims

| ID | Claim | Source | Verified by |
|----|-------|--------|-------------|
| C1 | real claim | test source | V1 |
| C2 | broken claim | test source | V9 |

## 5. Verification Procedure

### V1 — establishes C1

**Establishes:** C1
**Method:** documentation lookup
**Ran on:** `test.md`
**Run date:** 2026-01-01
**Side effects:** none

```bash
true
```

    ok

**Conclusion:** `ok`
SPECEOF
    sv_out=$(spec-verify "$sv_dir" 2>&1); sv_rc=$?
    rm -rf "$sv_dir"
    if [ "$sv_rc" -ne 0 ]; then
        fail "spec-verify scans an **Article:**-headed spec rather than exiting 0 unscanned" \
             "exit $sv_rc: $sv_out"
    elif printf '%s' "$sv_out" | $GREP -qF 'nothing to scan'; then
        fail "spec-verify scans an **Article:**-headed spec rather than exiting 0 unscanned" \
             "the no-scan branch fired: $sv_out"
    elif ! printf '%s' "$sv_out" | $GREP -qF 'C2 is verified by V9, which is no §5 row'; then
        fail "spec-verify scans an **Article:**-headed spec rather than exiting 0 unscanned" \
             "the broken §2<->§5 claim graph was not reported: $sv_out"
    else
        pass "spec-verify scans an **Article:**-headed spec and reports its broken §2<->§5 claim graph"
    fi
fi

echo "== Templates named in CLAUDE.md's numbered-heading exemption exist =="

# CLAUDE.md's Markdown Writing section names the templates that are the sole exemption to the
# unnumbered-heading rule. Nothing checked that the named files actually exist, so a typo'd
# or renamed template (e.g. SPEC-FACT-TEMPLATE.md for the real SPEC-TEMPLATE.md) would
# silently exempt the wrong file and un-exempt the right one.
CLAUDE_MD="$CLAUDE/CLAUDE.md"
tmpl_line=$($GREP -m1 -F 'The only exceptions are docs generated from' "$CLAUDE_MD")
tmpl_names=$(printf '%s' "$tmpl_line" | $GREP -oE '[A-Z][A-Z-]*TEMPLATE\.md')
n_tmpl_names=$(printf '%s\n' "$tmpl_names" | $GREP -c . || true)
if [ "$n_tmpl_names" -eq 0 ]; then
    fail "template names extracted from CLAUDE.md's numbered-heading exemption" "extraction found none — sentence may have changed"
else
    absent=""
    while IFS= read -r name; do
        [ -n "$name" ] || continue
        found=$(find "$CLAUDE" -name "$name" 2>/dev/null | head -1)
        [ -z "$found" ] && absent="$absent$name\n"
    done <<EOF
$tmpl_names
EOF
    if [ -z "$absent" ]; then
        pass "all $n_tmpl_names template(s) named in CLAUDE.md's numbered-heading exemption exist"
    else
        fail "all template(s) named in CLAUDE.md's numbered-heading exemption exist" "$(printf "%b" "$absent")"
    fi
fi

echo "== Codex quality-attributes SKILL.md carries the widened Minimality item (I5 / FR-5) =="

# codex-flow review runs with --ignore-user-config --ignore-rules and reads only bundled
# resources plus the request document, so this file is the only place a Codex design or code
# review ever sees the widened Minimality criterion.
#
# H3: a single anchor on the trailing "flag what serves neither" clause does not separate the
# widened form from a reversion to public-API-surface-only scope — that reversion keeps the
# same trailing clause, so the old single-phrase check stayed green on it. Require BOTH scope
# clauses the widening adds: the mechanism-wide one and the implementation-wide one. Dropping
# either half, or reducing the whole item to the bare noun "minimality", now fails; the two
# markers are otherwise stable text, independent of which noun phrase follows "no larger than".
#
# Bound to the "- minimality:" bullet line itself, not a whole-file search: this file also
# carries a disclosure sentence (M9) that names both clause phrases in prose to explain what
# this check binds to, and a whole-file grep is satisfied by that sentence even when the
# bullet above it is reduced to a bare noun or reverted — the exact vacuous-check shape this
# finding exists to close.
QA_SKILL="$ROOT/tools/codex-flow/codex_flow/resources/skills/domains/quality-attributes/SKILL.md"
if [ ! -f "$QA_SKILL" ]; then
    fail "quality-attributes SKILL.md carries the widened Minimality item, not a bare noun" \
         "file not found: $QA_SKILL"
else
    min_line=$($GREP -m1 -E '^- minimality:' "$QA_SKILL")
    if [ -n "$min_line" ] \
       && printf '%s' "$min_line" | $GREP -qF 'the mechanism is no larger than' \
       && printf '%s' "$min_line" | $GREP -qF 'the implementation is no larger than the approved design requires'; then
        pass "quality-attributes SKILL.md carries the widened Minimality item, not a bare noun"
    else
        fail "quality-attributes SKILL.md carries the widened Minimality item, not a bare noun" \
             "the '- minimality:' bullet line ('$min_line') must carry both scope clauses ('the mechanism is no larger than ...' and 'the implementation is no larger than the approved design requires') — mirror absent, reduced to a bare noun, or reverted to public-API-surface-only scope"
    fi
fi

echo "== doc-metrics: shipped corpus measures, and the published constants match the package =="

# The `doc-metrics` command (tools/docgate) owns the detector list, the accepted From: values
# and every threshold; this config publishes prose copies of the first two. Both mirrors were
# guarded by tests/verify-doc-metrics.sh, which was retired with the shell script it tested —
# its unit coverage moved to tools/docgate/tests/ and its cross-file assertions moved here.
#
# The Python side is read BY IMPORT, never by re-parsing the source: an assertion that greps
# metrics.py pins a source line, while an import pins the value the tool actually uses.
DESIGN_TEMPLATE="$CLAUDE/skills/workflows/planning/DESIGN-TEMPLATE.md"
AGENT_DOC="$CLAUDE/agents/architecture-research-planner.md"
CODEX_DOC="$ROOT/platforms/codex/skills/architecture-research-planner/SKILL.md"
KIMI_DOC="$ROOT/platforms/kimi/skills/architecture-research-planner/SKILL.md"

# Value of a `NAME: <n> ...` summary line in doc-metrics output. Empty when the command did
# not run at all, which every caller below treats as a failure rather than as a zero.
metric() { printf '%s\n' "$1" | $GREP -m1 "^$2:" | awk '{print $2}'; }

# I1: the shipped template is the mechanism's own dogfood case — every Cost:/Misses: field is
# present, every requirement bullet carries a real From: tag, and the prose trips no register
# detector. L1 (code review main-2b1a277): this loop covered COST/MISSES/FROM/UNTAGGED only, so a
# REGISTER hit (a "deliberately" that snuck into §6) stayed green here even though the template
# itself violates the rule its own tool enforces.
tmpl_out=$(doc-metrics "$DESIGN_TEMPLATE" 2>&1); tmpl_rc=$?
bad=""
[ "$tmpl_rc" -eq 0 ] || bad="doc-metrics exited $tmpl_rc; "
# The counter list is the source of truth for the result strings below — a counter added
# here without a sibling edit elsewhere still makes this loop catch it, but the message
# itself must not go on saying "seven" once an eighth joins.
i1_counters=(COST MISSES FROM UNTAGGED REGISTER TESTNAMES NOROW)
for counter in "${i1_counters[@]}"; do
    v=$(metric "$tmpl_out" "$counter")
    [ "$v" = "0" ] || bad="$bad$counter=${v:-<no line>}; "
done
# L-B: ${#i1_counters[@]} is derived from the list it describes, so "all N counters" is
# true however short the list is — a counter added to render() and never added here would
# be uncovered with nothing red. Read the tool's own summary labels from the measured
# output instead, and require each to be asserted-zero above or declared exempt.
# CEILING and UNSLOTTED are exempt: CEILING can legitimately turn non-zero as a healthy
# template grows, and UNSLOTTED is already non-zero on the shipped template (its own
# preamble and Writing Rules section carry no template slot).
i1_exempt=(CEILING UNSLOTTED)
while IFS= read -r label; do
    [ -n "$label" ] || continue
    exempted=0
    for c in "${i1_counters[@]}" "${i1_exempt[@]}"; do
        [ "$label" = "$c" ] && exempted=1 && break
    done
    [ "$exempted" -eq 1 ] \
        || bad="${bad}summary label $label is neither asserted zero above nor declared exempt; "
done < <(awk '/^REGISTER:/{f=1} f' <<<"$tmpl_out" | $GREP -oE '^[A-Z][A-Z0-9_]*:' | tr -d ':')
# L3: '^[A-Z]+:' fails open on a counter spelled with a digit or underscore (NOROW2:,
# NO_ROW:) — neither asserted zero nor flagged — and fails loud on an all-caps section
# heading ending in a colon, which the table prints before the summary block below. Widened
# to '^[A-Z][A-Z0-9_]*:' and bound to the summary block (from the first 'REGISTER:' line
# onward), which the table and any detail blocks above it never reach.
i1_desc="the shipped DESIGN-TEMPLATE.md reports zero on all ${#i1_counters[@]} design-field/register/abstraction counters, and every summary label the tool prints is either asserted here or declared exempt"
if [ -z "$bad" ]; then
    pass "$i1_desc"
else
    fail "$i1_desc" \
         "$bad$(printf '\n%s' "$tmpl_out" | tail -8)"
fi

# I2: four copies of the detector list — the package constant plus the three authoring skills.
# Discovery is by the loose `deliberately|...` line shape, so another publication site joins
# the comparison by existing rather than by being remembered; the exact-match count then
# catches a detector added to one copy alone, in either direction.
detector_list=$(python3 -c 'from docgate.metrics import REGISTER_DETECTOR_LIST; print(REGISTER_DETECTOR_LIST)' 2>/dev/null)
if [ -z "$detector_list" ]; then
    fail "the detector list is published verbatim in exactly the three authoring skills" \
         "importing REGISTER_DETECTOR_LIST from docgate.metrics produced nothing — is tools/docgate installed?"
else
    bad=""
    for doc in "$AGENT_DOC" "$CODEX_DOC" "$KIMI_DOC"; do
        n=$($GREP -c -x -F "$detector_list" "$doc" || true)
        [ "$n" = "1" ] || bad="$bad${doc#"$ROOT"/}: $n verbatim copy(ies), want 1; "
    done
    declared=$(printf '%s\n%s\n%s\n' "${AGENT_DOC#"$ROOT"/}" "${CODEX_DOC#"$ROOT"/}" "${KIMI_DOC#"$ROOT"/}" | sort)
    discovered=$($GREP -rl -xE 'deliberately\|.*' --include='*.md' "$ROOT/platforms" 2>/dev/null \
        | sed "s#^$ROOT/##" | sort)
    [ "$declared" = "$discovered" ] || bad="${bad}publication sites differ: $(diff <(printf '%s\n' "$declared") <(printf '%s\n' "$discovered") | tr '\n' ' '); "
    if [ -z "$bad" ]; then
        pass "the detector list imported from docgate.metrics is published verbatim, exactly once, in exactly the three authoring skills"
    else
        fail "the detector list imported from docgate.metrics is published verbatim, exactly once, in exactly the three authoring skills" "$bad"
    fi
fi

# I3: the five From: values are documented once, in DESIGN-TEMPLATE.md §3 guidance. Extraction
# is bound to the "Five values" line alone — the same paragraph carries an earlier `From:`
# mention and the adjacent decision-vs-analysis line repeats `analysis` and adds `assumption`,
# either of which a read of every backtick token in the guidance would miscount as a sixth.
pkg_from=$(python3 -c 'from docgate.metrics import FROM_VALUE_KINDS; print("\n".join(sorted(FROM_VALUE_KINDS)))' 2>/dev/null)
tmpl_line=$($GREP -m1 -F 'Five values,' "$DESIGN_TEMPLATE")
if [ -z "$pkg_from" ]; then
    fail "the From: value list in DESIGN-TEMPLATE.md §3 equals docgate.metrics' accepted set" \
         "importing FROM_VALUE_KINDS from docgate.metrics produced nothing — is tools/docgate installed?"
elif [ -z "$tmpl_line" ]; then
    fail "the From: value list in DESIGN-TEMPLATE.md §3 equals docgate.metrics' accepted set" \
         "no 'Five values,' line found in ${DESIGN_TEMPLATE#"$ROOT"/}"
else
    tmpl_from=$(printf '%s' "$tmpl_line" | $GREP -oE '`[a-z]+' | tr -d '`' | sort -u)
    if [ "$tmpl_from" = "$pkg_from" ]; then
        pass "the From: value list in DESIGN-TEMPLATE.md §3 equals docgate.metrics' accepted set"
    else
        fail "the From: value list in DESIGN-TEMPLATE.md §3 equals docgate.metrics' accepted set" \
             "$(diff <(printf '%s\n' "$tmpl_from") <(printf '%s\n' "$pkg_from") | sed 's/^</  only in template: /; s/^>/  only in package: /')"
    fi
fi

# I4: the corpus this tool governs must itself be measurable. Four config files once carried a
# ``` block nesting another ```, which inverts fence parity and makes the run exit BLOCKER —
# invisible in review, since an unbalanced fence reads as ordinary Markdown.
#
# The `== <path> ==` header count is asserted alongside the exit code because exit 0 and zero
# BLOCKERs are also what a tool that measured NOTHING reports: a stub exiting 0, or one that
# only ever reads its first argument, passes the other two checks unchanged.
corpus_files=()
while IFS= read -r -d '' f; do corpus_files+=("$f"); done \
    < <(find "$ROOT/platforms" -name '*.md' -print0 | sort -z)
if [ "${#corpus_files[@]}" -eq 0 ]; then
    fail "every Markdown file under platforms/ measures at exit 0" "found no .md files under platforms/"
else
    out=$(doc-metrics "${corpus_files[@]}" 2>&1); rc=$?
    blockers=$(printf '%s\n' "$out" | $GREP -c '^BLOCKER' || true)
    measured=$(printf '%s\n' "$out" | $GREP -c '^== ' || true)
    if [ "$rc" -eq 0 ] && [ "$blockers" -eq 0 ] && [ "$measured" -eq "${#corpus_files[@]}" ]; then
        pass "all ${#corpus_files[@]} Markdown file(s) under platforms/ measure at exit 0"
    else
        fail "all ${#corpus_files[@]} Markdown file(s) under platforms/ measure at exit 0" \
             "exit=$rc, $blockers BLOCKER line(s), $measured of ${#corpus_files[@]} measured: $(printf '%s\n' "$out" | $GREP '^BLOCKER' | head -5)"
    fi
fi

# I5: the tool is a command on PATH, not a script under ~/.claude/scripts/. A site left on the
# old name is silently un-runnable after tools/docgate replaces it, so check both halves: every
# invoking site carries the bare command, and the retired filename appears nowhere.
invoking_sites="commands/verify-docs.md commands/design.md agents/architecture-research-planner.md skills/workflows/planning/DESIGN-TEMPLATE.md"
bad=""
n_invoking=0
for rel in $invoking_sites; do
    n_invoking=$((n_invoking + 1))
    $GREP -qE '(^|[[:space:]`])doc-metrics([[:space:]`]|$)' "$CLAUDE/$rel" \
        || bad="$bad$rel (no bare \`doc-metrics\` invocation); "
done
old_name=$($GREP -rl 'doc-metrics\.sh' "$ROOT/platforms" 2>/dev/null | sed "s#^$ROOT/##" | tr '\n' ' ')
[ -n "$old_name" ] && bad="${bad}retired filename doc-metrics.sh still named in: $old_name"
if [ -z "$bad" ]; then
    pass "all $n_invoking invoking site(s) call the bare doc-metrics command, and doc-metrics.sh is named nowhere under platforms/"
else
    fail "all $n_invoking invoking site(s) call the bare doc-metrics command, and doc-metrics.sh is named nowhere under platforms/" "$bad"
fi

# I6: the agent doc fences its own detector list so publishing it is a mention, not a use.
# I4 only proves the file measures; nothing else proves the fence still holds.
agent_out=$(doc-metrics "$AGENT_DOC" 2>&1)
agent_reg=$(metric "$agent_out" REGISTER)
if [ "$agent_reg" = "0" ]; then
    pass "the agent doc publishing the detector list does not trip its own detector"
else
    fail "the agent doc publishing the detector list does not trip its own detector" \
         "REGISTER=${agent_reg:-<no line>} :: $(printf '%s\n' "$agent_out" | tail -8)"
fi

DESIGN_CMD="$CLAUDE/commands/design.md"
VERIFY_DOCS_CMD="$CLAUDE/commands/verify-docs.md"
anchor="the query, not the result"

# Word-to-number/ordinal helpers shared by I7 (read-item count) and I10 (kind count) below —
# both pin a declared count against a bullet list the suite counts independently, the same
# idiom /ticket's d_at-adjacent block below uses for fix-loop-round/SKILL.md's obligation count.
word2num() { case "$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" in
    one) echo 1;; two) echo 2;; three) echo 3;; four) echo 4;; five) echo 5;;
    six) echo 6;; seven) echo 7;; eight) echo 8;; nine) echo 9;; ten) echo 10;; *) echo 0;; esac; }
word2ord() { case "$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" in
    first) echo 1;; second) echo 2;; third) echo 3;; fourth) echo 4;; fifth) echo 5;;
    sixth) echo 6;; seventh) echo 7;; eighth) echo 8;; ninth) echo 9;; tenth) echo 10;; *) echo 0;; esac; }

# I7: /verify-docs' Step 2 read-item and Step 3 blocker 11 both exist for TESTNAMES/NOROW,
# scoped to the design.md run and naming the Writing Rules entry they enforce, and the
# read-item/mechanical/judgement counts in the lead-in sentence are derived and compared
# against the item list rather than pinned as a fixed sentence — adding a fifth read-item
# without moving all three must leave the fourth misreported as mechanical.
i7_bad=""
step2_lead=$($GREP -oE 'Read (one|two|three|four|five|six|seven|eight|nine|ten) things from the output\. The first (one|two|three|four|five|six|seven|eight|nine|ten) are mechanical; only the (first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth) needs judgement:' "$VERIFY_DOCS_CMD" || true)
n_step2_lead=$(printf '%s\n' "$step2_lead" | $GREP -c . || true)
if [ "$n_step2_lead" -ne 1 ]; then
    i7_bad="${i7_bad}found $n_step2_lead 'Read N things from the output...' lead-in sentence(s), want exactly 1; "
elif ! awk '/^Read (one|two|three|four|five|six|seven|eight|nine|ten) things from the output\./{f=1;next} f&&/^\*\*Spec fact scan\.\*\*/{found=1;exit} END{exit !found}' "$VERIFY_DOCS_CMD"; then
    # M-C: existence-after-start, not a bare grep for the terminator — a hoisted or
    # renamed '**Spec fact scan.**' would otherwise leave the range below silently open
    # to EOF (T7/FR-8 above use this same probe).
    i7_bad="${i7_bad}Step 2 list terminator '**Spec fact scan.**' not found after the lead-in — the list would silently widen to EOF; "
else
    step2_total=$(word2num "$(printf '%s' "$step2_lead" | awk '{print $2}')")
    step2_mech=$(word2num "$(printf '%s' "$step2_lead" | awk '{print $9}')")
    step2_judge=$(word2ord "$(printf '%s' "$step2_lead" | awk '{print $14}')")
    # L-A: widened from '^- \*\*' to the file's sibling bullet shape, so an item added
    # indented, numbered, or without the bold opener is still counted.
    # L5: also counts a markerless bold lead-in paragraph ('**Fifth item.** …', this
    # corpus's commonest rule shape besides a list marker) — the one shape the marker-only
    # pattern above still missed.
    step2_items=$(awk '/^Read (one|two|three|four|five|six|seven|eight|nine|ten) things from the output\./{f=1;next} f&&/^\*\*Spec fact scan\.\*\*/{exit} f' "$VERIFY_DOCS_CMD" \
        | $GREP -cE '^[ ]*([0-9]+\.|[-*+]) +|^\*\*[A-Z]' || true)
    [ "$step2_total" -eq "$step2_items" ] \
        || i7_bad="${i7_bad}lead-in declares $step2_total read-item(s) but the Step 2 list carries $step2_items; "
    [ "$step2_mech" -eq "$((step2_total - 1))" ] \
        || i7_bad="${i7_bad}lead-in's mechanical count ($step2_mech) is not total-minus-one ($((step2_total - 1))); "
    [ "$step2_judge" -eq "$step2_total" ] \
        || i7_bad="${i7_bad}lead-in's judgement ordinal does not name the last of $step2_total item(s); "
fi

# Bound to the read-item's own opener, not to a free TESTNAMES:/NOROW: co-occurrence: that
# looser form also matches blocker 11 below, so a scope word deleted from the read-item alone
# still reads present — borrowed from the blocker-11 line that carries the same two tokens.
readitem_opener='`TESTNAMES:` and `NOROW:`'
n_readitem=$($GREP -cF -- "$readitem_opener" "$VERIFY_DOCS_CMD" || true)
# Declared up front, not only inside the else branch, so I9 below can read it under
# `set -u` even on a run where this opener was not found.
readitem=""
if [ "$n_readitem" -ne 1 ]; then
    i7_bad="${i7_bad}read-item opener occurs $n_readitem time(s), want exactly 1; "
else
    readitem=$($GREP -F -- "$readitem_opener" "$VERIFY_DOCS_CMD")
    printf '%s' "$readitem" | $GREP -q 'design\.md' || i7_bad="${i7_bad}read-item not scoped to the design.md run; "
    printf '%s' "$readitem" | $GREP -q 'Writing Rules' || i7_bad="${i7_bad}read-item does not name the Writing Rules entry; "
    printf '%s' "$readitem" | $GREP -q 'verify-config-consistency\.sh' || i7_bad="${i7_bad}read-item carries no disclosure sentence; "
    printf '%s' "$readitem" | $GREP -qF -- "$anchor" || i7_bad="${i7_bad}read-item does not keep the phrase '$anchor'; "
    # M2: design §5.5/§6 require both counters classified as blockers OUTSIDE the
    # design-field table — checked separately from scope/naming above, since
    # reclassifying either counter as a warning in Step 2 stayed green without this.
    printf '%s' "$readitem" | $GREP -qF 'must both be 0' \
        || i7_bad="${i7_bad}read-item does not state both counters must be 0; "
    printf '%s' "$readitem" | $GREP -qF 'blockers, outside the design-field table' \
        || i7_bad="${i7_bad}read-item does not classify both counters as blockers outside the design-field table; "
fi
# L-E: selected by content (a numbered line naming TESTNAMES) rather than by ordinal —
# '^11\.' hijacks on any earlier column-0 numbered list reaching 11, and reds on a
# harmless renumbering that changes no rule.
# L4: content selection alone has no occurrence guard — a decoy column-0 numbered line
# naming TESTNAMES anywhere in blockers 1-10 would hijack -m1's extraction and the five
# state greps below would then grade the decoy instead. Counted first, as I7 already does
# for readitem_opener above.
n_blocker11=$($GREP -cE '^[0-9]+\..*TESTNAMES' "$VERIFY_DOCS_CMD" || true)
if [ "$n_blocker11" -ne 1 ]; then
    i7_bad="${i7_bad}found $n_blocker11 numbered blocker(s) naming TESTNAMES, want exactly 1; "
    blocker11=""
else
    blocker11=$($GREP -E '^[0-9]+\..*TESTNAMES' "$VERIFY_DOCS_CMD")
    # Each state checked separately — an alternation here passes on naming only one, and
    # blocker 11's reason text is entirely about NOROW, so a realistic trim that drops
    # TESTNAMES from the blocker survives an alternation unnoticed.
    printf '%s' "$blocker11" | $GREP -q 'TESTNAMES' || i7_bad="${i7_bad}blocker does not name TESTNAMES; "
    printf '%s' "$blocker11" | $GREP -q 'NOROW' || i7_bad="${i7_bad}blocker does not name NOROW; "
    printf '%s' "$blocker11" | $GREP -qi 'renamed' || i7_bad="${i7_bad}blocker reason omits the renamed-heading state; "
    printf '%s' "$blocker11" | $GREP -qi 'absent' || i7_bad="${i7_bad}blocker reason omits the absent-section state; "
    printf '%s' "$blocker11" | $GREP -qi 'resolved-but-empty' || i7_bad="${i7_bad}blocker reason omits the resolved-but-empty state; "
fi
if [ -z "$i7_bad" ]; then
    pass "verify-docs.md reads TESTNAMES/NOROW as one blocker read-item carrying the anchor phrase and the must-both-be-0/outside-the-design-field-table wording, the numbered blocker names both counters and all three missing-row states, and the read-item/mechanical/judgement counts match the Step 2 list"
else
    fail "verify-docs.md reads TESTNAMES/NOROW as one blocker read-item carrying the anchor phrase and the must-both-be-0/outside-the-design-field-table wording, the numbered blocker names both counters and all three missing-row states, and the read-item/mechanical/judgement counts match the Step 2 list" "$i7_bad"
fi

# I8: the sixth Writing Rule's anchor phrase reaches both DESIGN-TEMPLATE.md and /design
# Step 4 verbatim, exactly once each, each carrying its own disclosure sentence and (on the
# design.md side) both new counter labels — Step 4 is the delivery path FR-4 exists for, so a
# second, undisclosed copy anywhere in the file, including outside Step 4, is the failure mode
# a whole-file grep with no occurrence count and no span cannot see.
i8_bad=""
# M1 (template side): a whole-file occurrence count passes when the rule is relocated out
# of '## Writing Rules' into any other section, since nothing moved the count's scope with
# it. Bound to the span instead, with the same existence-after-start probe the other spans
# in this block carry, so a hoisted or renamed '---' separator cannot widen it to EOF.
if ! awk '/^## Writing Rules/{f=1;next} f&&/^---$/{found=1;exit} END{exit !found}' "$DESIGN_TEMPLATE"; then
    i8_bad="${i8_bad}DESIGN-TEMPLATE.md: span terminator '---' not found after '## Writing Rules' — the span would silently widen to EOF; "
    tmpl_wr_span=""
else
    tmpl_wr_span=$(awk '/^## Writing Rules/{f=1;next} f&&/^---$/{exit} f' "$DESIGN_TEMPLATE")
fi
n_tmpl_anchor=$($GREP -oF -- "$anchor" "$DESIGN_TEMPLATE" | wc -l | tr -d ' ')
if ! $GREP -qF -- '### Step 4:' "$DESIGN_CMD"; then
    i8_bad="${i8_bad}commands/design.md: span start '### Step 4:' not found; "
    step4_span=""
elif ! awk '/^### Step 4:/{f=1;next} f&&/^### Step 5:/{found=1;exit} END{exit !found}' "$DESIGN_CMD"; then
    # M-C: existence-after-start, not a bare grep — a hoisted or renamed '### Step 5:'
    # would otherwise leave this range silently open to EOF. Terminated on '### Step 5:'
    # rather than '## Output': the latter sits past Step 5, so a bullet relocated out of
    # Step 4 into Step 5 stayed inside the old span and read as present.
    i8_bad="${i8_bad}commands/design.md: span terminator '### Step 5:' not found after '### Step 4:' — the span would silently widen to EOF; "
    step4_span=""
else
    step4_span=$(awk '/^### Step 4:/{f=1;next} f&&/^### Step 5:/{exit} f' "$DESIGN_CMD")
fi
n_cmd_anchor=$(printf '%s\n' "$step4_span" | $GREP -oF -- "$anchor" | wc -l | tr -d ' ')
# L1: grep -cF counts matching LINES, so a second undisclosed copy appended to the same
# line as the real one stayed invisible — the failure mode this comment's own purpose
# names. Counted via grep -oF | wc -l instead, which counts true occurrences. The want
# value is 2, not 1: each disclosure sentence below deliberately quotes the anchor
# phrase a second time to name what it pins, so 2 is the legitimate shape and a THIRD,
# undisclosed copy anywhere in the span is what this now catches.
[ "$n_tmpl_anchor" -eq 2 ] \
    || i8_bad="${i8_bad}anchor phrase occurs $n_tmpl_anchor time(s) in DESIGN-TEMPLATE.md, want exactly 2 (the rule plus its own disclosure sentence); "
[ "$n_cmd_anchor" -eq 2 ] \
    || i8_bad="${i8_bad}anchor phrase occurs $n_cmd_anchor time(s) inside /design Step 4, want exactly 2 (the clause plus its own disclosure sentence); "

# H-A: pin each file's operative clause by a literal its own disclosure sentence does not
# contain — the disclosure names the clause descriptively rather than re-quoting it, so
# this count stays 1 and is not conflated with the anchor's deliberate double occurrence
# above. Counted via grep -oF | wc -l, not matching lines, so deleting just the rule's
# content reddens even though the line that held it still exists.
tmpl_operative='Name the query, not the result'
cmd_operative='derive is named as the query, not the result'
n_tmpl_op=$(printf '%s\n' "$tmpl_wr_span" | $GREP -oF -- "$tmpl_operative" | wc -l | tr -d ' ')
n_cmd_op=$(printf '%s\n' "$step4_span" | $GREP -oF -- "$cmd_operative" | wc -l | tr -d ' ')
[ "$n_tmpl_op" -eq 1 ] \
    || i8_bad="${i8_bad}operative clause occurs $n_tmpl_op time(s) within ## Writing Rules in DESIGN-TEMPLATE.md, want exactly 1 — zero means deleted or relocated out of the section, more than one means duplicated; "
[ "$n_cmd_op" -eq 1 ] \
    || i8_bad="${i8_bad}operative clause occurs $n_cmd_op time(s) inside /design Step 4, want exactly 1 — zero means deleted or relocated out of the step, more than one means duplicated; "

if [ "$n_tmpl_anchor" -eq 2 ]; then
    tmpl_anchor_line=$($GREP -F -- "$anchor" "$DESIGN_TEMPLATE")
    printf '%s' "$tmpl_anchor_line" | $GREP -q 'verify-config-consistency\.sh' \
        || i8_bad="${i8_bad}DESIGN-TEMPLATE.md's anchor sentence carries no disclosure sentence; "
fi
if [ "$n_cmd_anchor" -eq 2 ]; then
    cmd_anchor_line=$(printf '%s\n' "$step4_span" | $GREP -F -- "$anchor")
    printf '%s' "$cmd_anchor_line" | $GREP -q 'verify-config-consistency\.sh' \
        || i8_bad="${i8_bad}commands/design.md's anchor sentence carries no disclosure sentence; "
    printf '%s' "$cmd_anchor_line" | $GREP -qF 'TESTNAMES' \
        || i8_bad="${i8_bad}commands/design.md's reporting clause does not name TESTNAMES; "
    printf '%s' "$cmd_anchor_line" | $GREP -qF 'NOROW' \
        || i8_bad="${i8_bad}commands/design.md's reporting clause does not name NOROW; "
fi
if [ -z "$i8_bad" ]; then
    pass "the sixth Writing Rule's operative clause reaches DESIGN-TEMPLATE.md's Writing Rules and /design Step 4 exactly once each, the anchor phrase is pinned twice at each site (the rule plus its own disclosure), each site's disclosure names verify-config-consistency.sh, and Step 4's clause names both counters"
else
    fail "the sixth Writing Rule's operative clause reaches DESIGN-TEMPLATE.md's Writing Rules and /design Step 4 exactly once each, the anchor phrase is pinned twice at each site (the rule plus its own disclosure), each site's disclosure names verify-config-consistency.sh, and Step 4's clause names both counters" "$i8_bad"
fi

# I9: the template entry names architecture/SKILL.md and the TESTNAMES label, and carries
# none of the pointed-at section's three prohibition forms within its own span — two of
# those literals sit in the template's own §5/§6 guidance, so the check binds to the entry's
# own line, not the file — and the verify-docs.md read-item names the entry back.
i9_bad=""
if [ "$n_tmpl_anchor" -ne 2 ]; then
    i9_bad="no single DESIGN-TEMPLATE.md entry carries the anchor phrase at its expected count (found $n_tmpl_anchor, want 2); "
else
    entry="$tmpl_anchor_line"
    printf '%s' "$entry" | $GREP -q 'architecture/SKILL\.md' \
        || i9_bad="${i9_bad}entry does not name architecture/SKILL.md; "
    printf '%s' "$entry" | $GREP -q 'TESTNAMES' || i9_bad="${i9_bad}entry does not name the TESTNAMES counter; "
    printf '%s' "$entry" | $GREP -qF 'not implementations' \
        && i9_bad="${i9_bad}entry restates the 'not implementations' parenthetical; "
    printf '%s' "$entry" | $GREP -qF 'not file names' \
        && i9_bad="${i9_bad}entry restates the 'not file names' parenthetical; "
    printf '%s' "$entry" | $GREP -qF 'Files-changed tables are **not** part of design docs' \
        && i9_bad="${i9_bad}entry restates the Files-changed tables sentence; "
fi
# L2: the former readback conjunct here was tautological — $readitem is selected by the
# literal `TESTNAMES:` and `NOROW:`, which already contains TESTNAMES — and its other half
# duplicated an assertion I7 already makes on the same extracted line (readitem's own
# 'Writing Rules' check above). Deleted rather than bound, since binding left a dead check.
#
# M2: FR-2's negative half (checked above) is asserted; nothing asserted the positive
# half — that the pointed-at section still carries the prohibition it backs. Checked
# directly against $ARCH_CLASS, with its own existence-after-start probe, rather than
# reusing the template's negative-grep variables above, since this probes a different
# file for presence rather than absence.
if ! $GREP -q '^## Required Design Doc Sections' "$ARCH_CLASS"; then
    i9_bad="${i9_bad}architecture/SKILL.md no longer carries '## Required Design Doc Sections'; "
elif ! awk '/^## Required Design Doc Sections/{f=1;next} f&&/^## Architecture Reviews/{found=1;exit} END{exit !found}' "$ARCH_CLASS"; then
    i9_bad="${i9_bad}architecture/SKILL.md: span terminator '## Architecture Reviews' not found after the heading — the span would silently widen to EOF; "
else
    arch_sections_span=$(awk '/^## Required Design Doc Sections/{f=1;next} f&&/^## Architecture Reviews/{exit} f' "$ARCH_CLASS")
    prohibition_survives=0
    printf '%s' "$arch_sections_span" | $GREP -qF 'not implementations' && prohibition_survives=1
    printf '%s' "$arch_sections_span" | $GREP -qF 'not file names' && prohibition_survives=1
    printf '%s' "$arch_sections_span" | $GREP -qF 'Files-changed tables are **not** part of design docs' && prohibition_survives=1
    [ "$prohibition_survives" -eq 1 ] \
        || i9_bad="${i9_bad}architecture/SKILL.md's Required Design Doc Sections no longer carries any of the three prohibition forms the template entry points at; "
fi
if [ -z "$i9_bad" ]; then
    pass "the template entry names architecture/SKILL.md and TESTNAMES, carries none of the pointed-at section's three prohibition forms, and architecture/SKILL.md's Required Design Doc Sections still carries the heading and at least one prohibition form"
else
    fail "the template entry names architecture/SKILL.md and TESTNAMES, carries none of the pointed-at section's three prohibition forms, and architecture/SKILL.md's Required Design Doc Sections still carries the heading and at least one prohibition form" "$i9_bad"
fi

# I10: the agent doc's counter-kind lead-in's declared numeral matches the bullet list it
# summarises, and the fourth kind bullet naming TESTNAMES/NOROW is found by its own
# list-marker shape ("- **"), scoped to that list — a shape the Quality Checks clearance
# item cannot match, since it opens "- [ ] For a design doc," — so deleting the kind bullet
# cannot fall through to the clearance item and still report present.
i10_bad=""
kinds_lead=$($GREP -oE '(One|Two|Three|Four|Five|Six|Seven|Eight|Nine) kinds of counter, with different scopes:' "$AGENT_DOC" || true)
n_kinds_lead=$(printf '%s\n' "$kinds_lead" | $GREP -c . || true)
if [ "$n_kinds_lead" -ne 1 ]; then
    i10_bad="${i10_bad}found $n_kinds_lead 'N kinds of counter, with different scopes:' lead-in(s), want exactly 1; "
elif ! awk '/kinds of counter, with different scopes:/{f=1;next} f&&/^[ \t]*A non-zero exit is not a result/{found=1;exit} END{exit !found}' "$AGENT_DOC"; then
    # M-C: existence-after-start, not a bare grep — a hoisted or renamed terminator would
    # otherwise leave this range silently open to EOF.
    i10_bad="${i10_bad}span terminator 'A non-zero exit is not a result' not found after the lead-in — the kind list would silently widen to EOF; "
else
    declared_kinds=$(word2num "$(printf '%s' "$kinds_lead" | awk '{print $1}')")
    kinds_span=$(awk '/kinds of counter, with different scopes:/{f=1;next} f&&/^[ \t]*A non-zero exit is not a result/{exit} f' "$AGENT_DOC")
    # L-A: widened from '^[ \t]*- \*\*' to the file's sibling bullet shape, so a kind
    # added indented, numbered, or without the bold opener is still counted.
    # L5: also counts a markerless bold lead-in paragraph, the shape the marker-only
    # pattern above still missed.
    n_kinds=$(printf '%s\n' "$kinds_span" | $GREP -cE '^[ ]*([0-9]+\.|[-*+]) +|^\*\*[A-Z]' || true)
    [ "$n_kinds" -eq "$declared_kinds" ] \
        || i10_bad="${i10_bad}lead-in declares $declared_kinds kind(s) but the list carries $n_kinds bullet(s); "
    # L18: '^[ ]*', matching the sibling patterns above — GNU grep expands \t to a tab
    # here, not the literal backslash-t a POSIX-only grep would need, so '[ \t]' asked
    # for a wider class than this repo's tooling ever runs against.
    kind_bullet=$(printf '%s\n' "$kinds_span" | $GREP -E '^[ ]*- \*\*' | $GREP -F 'TESTNAMES' | $GREP -F 'NOROW' || true)
    n_kind_bullet=$(printf '%s\n' "$kind_bullet" | $GREP -c . || true)
    [ "$n_kind_bullet" -eq 1 ] \
        || i10_bad="${i10_bad}found $n_kind_bullet counter-kind bullet(s) naming both TESTNAMES and NOROW, want exactly 1; "
fi
clearance=$($GREP -E '^- \[ \] For a design doc, `TESTNAMES`' "$AGENT_DOC" | $GREP -F 'NOROW' || true)
n_clearance=$(printf '%s\n' "$clearance" | $GREP -c . || true)
[ "$n_clearance" -eq 1 ] \
    || i10_bad="${i10_bad}found $n_clearance Quality Checks clearance item(s) naming both counters, want exactly 1; "
if [ -z "$i10_bad" ]; then
    pass "architecture-research-planner.md's counter taxonomy carries a fourth kind (TESTNAMES/NOROW) found by its own bullet marker, its clearance item, and a lead-in whose kind count matches the bullet list"
else
    fail "architecture-research-planner.md's counter taxonomy carries a fourth kind (TESTNAMES/NOROW) found by its own bullet marker, its clearance item, and a lead-in whose kind count matches the bullet list" "$i10_bad"
fi

# === Discovered-work scope ask (mechanism-proportionality step 3a) =========================
#
# One rule, two implementation paths that cannot see each other: agents/coder.md reaches no
# Codex path (build_implementation_prompt loads six bundled resources and that file is not
# among them), and the bundled resource is outside sync-configs.sh's include list. So the
# only thing holding the two copies together is these two assertions.
#
# Both bind to the clause, not the file. A file-level grep for "discovered work" is satisfied
# by any prose mentioning it — including a comment like this one — which is the defect four
# review rounds of step 2 kept finding.

CODER_DOC="$CLAUDE/agents/coder.md"
EXT_IMPL="$ROOT/tools/codex-flow/codex_flow/resources/skills/workflows/external-implementation/SKILL.md"

# S1: coder.md item 3 carries both halves on the item line — the origin-independent scope
# rule and the size figure. A reversion to "matches the approved design (no scope creep)"
# keeps the noun "scope" and loses both.
item3=$($GREP -m 1 '^3\. \*\*Scope:\*\*' "$CODER_DOC" || true)
if [ -n "$item3" ] \
    && printf '%s' "$item3" | $GREP -q 'whether or not you originated it' \
    && printf '%s' "$item3" | $GREP -q 'git diff --stat'; then
    pass "coder.md item 3 carries the origin-independent scope rule and the size figure"
else
    fail "coder.md item 3 carries the origin-independent scope rule and the size figure" \
         "item 3 line: ${item3:-<no '3. **Scope:**' line found>}"
fi

# S2: the bundled mirror carries the same rule and routes it to open_issues on the prefix
# line itself. That file already has four other open_issues sentences, so a file-level check
# for the token would stay green with this one deleted.
ext_line=$($GREP -m 1 'Scope: BLOCKED' "$EXT_IMPL" || true)
if [ -n "$ext_line" ] \
    && printf '%s' "$ext_line" | $GREP -q 'open_issues' \
    && $GREP -q 'whether or not you originated it' "$EXT_IMPL"; then
    pass "the bundled external-implementation skill mirrors the scope ask and routes it to open_issues"
else
    fail "the bundled external-implementation skill mirrors the scope ask and routes it to open_issues" \
         "Scope: BLOCKED line: ${ext_line:-<not found>}"
fi

# S3: /verify's attribution step (step 3b). Span-scoped, not file-scoped — `verify.md` already
# carries `git diff` and `origin/master` elsewhere (step 2a), so a file-level grep for either
# proves nothing about this step. The span runs from the step 8 opener to the next numbered step
# (`/^9\. /`), not the next `## ` — mechanism-proportionality step 7 inserts step 9 (the
# comment-gate run) between step 8 and the next heading, and a `^## ` terminator would swallow
# it, letting step 9's own copy of `refs/remotes/origin/HEAD` keep this assertion green after
# step 8's own resolution line was deleted. Also pins the `BASE=` assignment itself (not just the
# resolution token it fixes) and asserts step 9's content — the comment-gate invocation — has not
# leaked into step 8's own span.
VERIFY_DOC="$CLAUDE/commands/verify.md"
span=$(awk '/^8\. \*\*Attribution/{f=1} f&&/^9\. /{exit} f' "$VERIFY_DOC")
s3_bad=""
if [ -z "$span" ]; then
    s3_bad="no step 8 span found; "
else
    printf '%s' "$span" | $GREP -q 'refs/remotes/origin/HEAD' \
        || s3_bad="${s3_bad}span missing 'refs/remotes/origin/HEAD'; "
    printf '%s' "$span" | $GREP -q 'ls-files --others' \
        || s3_bad="${s3_bad}span missing 'ls-files --others'; "
    printf '%s' "$span" | $GREP -q 'say so in one line' \
        || s3_bad="${s3_bad}span missing 'say so in one line'; "
    printf '%s' "$span" | $GREP -qF 'BASE=$(git symbolic-ref' \
        || s3_bad="${s3_bad}span missing 'BASE=\$(git symbolic-ref'; "
    printf '%s' "$span" | $GREP -qF 'comment-gate.sh' \
        && s3_bad="${s3_bad}comment-gate.sh leaked into step 8's span from step 9; "
fi
if [ -z "$s3_bad" ]; then
    pass "/verify's attribution step resolves the base, sees unstaged files, documents the no-source skip, and carries no comment-gate.sh leaked in from step 9"
else
    fail "/verify's attribution step resolves the base, sees unstaged files, documents the no-source skip, and carries no comment-gate.sh leaked in from step 9" "$s3_bad"
fi

# S4: diagnose.md Step 5's attribution check (step 3c). Bound to the bullet, not the file --
# "Belongs to" also appears in this suite's own comments and could appear in Step 6's prose.
# The withhold-nothing rule is the load-bearing half: an earlier design dropped the entry, and
# three reviewers rated losing a real observed failure as High.
DIAGNOSE_DOC="$CLAUDE/commands/diagnose.md"
bullet=$(awk '/Check the root cause against this work/{f=1} f{print; exit}' "$DIAGNOSE_DOC")
if [ -n "$bullet" ] \
    && printf '%s' "$bullet" | $GREP -q '\*\*Belongs to:\*\*' \
    && printf '%s' "$bullet" | $GREP -q 'Still write the entry'; then
    pass "diagnose.md Step 5 attributes a root cause and still records it when it belongs elsewhere"
else
    fail "diagnose.md Step 5 attributes a root cause and still records it when it belongs elsewhere" \
         "bullet: ${bullet:-<no attribution bullet found>}"
fi

# === Trigger-6 deletion and the closed list (mechanism-proportionality step 4) ============
#
# design.md §6 T1-T6. Trigger 6 (a review finding confirmed to reproduce) is deleted from the
# observed-failure trigger list; item 3 absorbs its admission predicate as a run criterion that
# reaches every consumer, including the ones outside the fragment's `Read` reach. The gate also
# gains a representable no-test outcome — a closed list of four `### Out of Scope` clauses plus
# six waiver categories — and the three "no Critical/High finding is fixed without a test"
# clauses yield to a discharge stated in the coder's fix response. Six assertions, each bound to
# a literal or a section, not to prose that could be reworded without changing behaviour.

CODEX_DIR="$ROOT/platforms/codex"
SRC_RT="$CLAUDE/skills/workflows/regression-test/SKILL.md"
CHECKLIST="$CLAUDE/skills/domains/quality-attributes/references/review-checklist.md"
# F13: defined again here, beside the two fragments this whole block reads, rather than relying
# on the copy an unrelated block up-file happens to set — that copy exists for its own assertion,
# and reordering blocks would abort this one under `set -u` far from the actual fault.
VERIFY_DOC="$CLAUDE/commands/verify.md"
# F14: arrays, not space-joined strings — a path containing whitespace would silently word-split
# wrong under the old form, and every consumer below already needs `"${T1_ROOTS[@]}"` quoting.
T1_ROOTS=("$ROOT/platforms" "$ROOT/tools/agent-flow/agent_flow/resources")

# Declared here, not inside T7's guarded branch below: the Premise Question and Adjudication blocks
# (near the end of this file) dereference this unconditionally under `set -u`, so a scalar
# assigned only inside a conditional is the wrong shape for something read unconditionally —
# unlike T1_ROOTS (an array), a never-set `$REVIEW_DESIGN_DOC` has no nounset exemption and
# aborts the whole suite with no summary the moment it is first read.
REVIEW_DESIGN_DOC="$CLAUDE/commands/review-design.md"

echo "== T1: the eight struck trigger-6 literals occur nowhere under the config roots, over a non-empty, existing corpus =="

# T1: deleting trigger 6 must not leave any of its own wording, or the two literals it carried,
# behind at the five sites §5 rewrites plus the fragment's own "only alternative" framing
# (repeated at two more files). Roots exclude tests/ deliberately — this comment and the ones
# below quote the forbidden literals for documentation, and a self-referential red here would
# make the assertion unmaintainable.
#
# F5: an absence-only scan has no positive control — typo both roots and every literal still
# reads "absent" over a corpus that was never searched. Assert the roots resolve to directories
# and that the scan actually walked a non-zero number of files before trusting the negative result.
t1_bad=""
n_t1_scanned=0
for r in "${T1_ROOTS[@]}"; do
    [ -d "$r" ] || t1_bad="${t1_bad}root '$r' is not a directory — the corpus scan would run over nothing; "
    root_count=$(find -L "$r" -type f -name '*.md' 2>/dev/null | wc -l | tr -d ' ')
    [ "$root_count" -gt 0 ] || t1_bad="${t1_bad}0 Markdown files found under '$r' — that root's corpus scan ran over nothing; "
    n_t1_scanned=$((n_t1_scanned + root_count))
done

# F11: the pass message names how many literals were checked, counted from the list itself
# rather than hand-copied, so the two cannot drift apart.
t1_literals=(
    "confirmed to reproduce" "trigger 6" "only alternative" "review finding H3"
    "not an observed failure at all" "flags a missing ledger entry as High"
    "cannot clear re-review" "a prior review report in the issue folder"
)
# F10: the failure detail keeps the count (useful at a glance) and now also appends the
# file:line hits already in hand instead of discarding them — T4's loop below already does this.
for lit in "${t1_literals[@]}"; do
    hits=$($GREP -rniF "$lit" "${T1_ROOTS[@]}" 2>/dev/null || true)
    [ -n "$hits" ] && t1_bad="$t1_bad'$lit': $(printf '%s\n' "$hits" | wc -l) occurrence(s) — $(printf '%s' "$hits" | tr '\n' ' '); "
done
if [ -z "$t1_bad" ]; then
    pass "both config roots exist, $n_t1_scanned Markdown file(s) are in scope, and none of the ${#t1_literals[@]} struck trigger-6 literals occur under them"
else
    fail "both config roots exist, a non-empty corpus is in scope, and none of the ${#t1_literals[@]} struck trigger-6 literals occur under them" "$t1_bad"
fi

echo "== T2: the trigger list closes at five, and item 3's run criterion reaches all six routed sites =="

# T2: item 3's widening is the replacement admission predicate. Checked per delivery route, not
# per file — a route left on the old review-finding-specific wording still fires trigger 6's
# behaviour on whichever consumer reads it, invisibly. The unit is the numbered item or the
# mirrored statement, matched case-sensitively, with an absence half on the same unit.
RUN_CRITERION="reproduced by running the code"
# H3: the routed-site half below used to accept the criterion on ANY line of the file, which a
# strike-and-park mutation satisfies by leaving the bare substring in unrelated prose (proven at
# testing/SKILL.md and the bundled code-review/SKILL.md) while the real trigger list no longer
# carries it. Anchor on a stable token that co-occurs with the criterion at every site in the
# design's own replacement text ("...reproduced by running the code, whoever reported it
# first") and require both on the SAME line — the same binding T2 already does for source item
# 3 via the numbered-item extraction.
RUN_ANCHOR="whoever reported it first"
t2_bad=""
owcf=$(awk '/^## What Counts as an Observed Failure/{f=1;next} f && /^### /{exit} f' "$SRC_RT")
# H3: a sixth trigger item shipped as a bullet, or indented, is invisible to a bare `^[0-9]+\. `
# count — widen to any list-item shape so an evasion by formatting still moves the count off 5.
n_items=$(printf '%s\n' "$owcf" | $GREP -cE '^[ ]*([0-9]+\.|[-*+]) +')
highest=$(printf '%s\n' "$owcf" | $GREP -oE '^[0-9]+' | sort -n | tail -1)
item3=$(printf '%s\n' "$owcf" | $GREP -m1 -E '^3\. ')
[ "$n_items" -eq 5 ] || t2_bad="${t2_bad}trigger list has $n_items items, want 5; "
[ "$highest" = "5" ] || t2_bad="${t2_bad}trigger list's highest ordinal is '$highest', want 5; "
printf '%s' "$item3" | $GREP -qF "$RUN_CRITERION" || t2_bad="${t2_bad}source item 3 does not carry '$RUN_CRITERION'; "
printf '%s' "$item3" | $GREP -q 'review finding' && t2_bad="${t2_bad}source item 3 still names 'review finding'; "

routed_sites=(
    "$CHECKLIST"
    "$CODEX_DIR/AGENTS.md"
    "$CODEX_DIR/skills/domains/testing/SKILL.md"
    "$CODEX_DIR/skills/domains/code-quality/references/code-review-checklist.md"
    "$ROOT/tools/codex-flow/codex_flow/resources/skills/workflows/code-review/SKILL.md"
    "$ROOT/tools/codex-flow/codex_flow/resources/skills/workflows/external-implementation/SKILL.md"
)
# H2: each site's own trigger-statement opener, positionally paired with routed_sites above. A
# same-line criterion+anchor check alone is satisfied by a decoy occurrence anywhere in the file
# — C7 only forbids quoting absence-half literals, so a disclosure sentence quoting the run
# criterion is a realistic decoy — so the criterion's one surviving occurrence must also fall on
# its own site's real trigger statement, not merely co-occur with the anchor somewhere else.
routed_anchors=(
    "Determine whether the diff fixes a failure"
    "**Observed-failure regression pass:**"
    "Add a deterministic regression test"
    "Every failure that actually occurred"
    "Determine whether the change fixes a failure"
    "When the implementation fixes a failure"
)
# F12: `n_routed` used to just count words in a static list — a tautology that always equalled
# 6 regardless of the corpus. It now only increments when the file genuinely exists and is
# non-empty, so a deleted or emptied site drops the count and fails structurally.
n_routed=0
for i in "${!routed_sites[@]}"; do
    f="${routed_sites[$i]}"
    opener="${routed_anchors[$i]}"
    if [ ! -s "$f" ]; then
        t2_bad="${t2_bad}${f#"$ROOT"/}: file missing or empty — the routed-site scan ran over nothing; "
        continue
    fi
    n_routed=$((n_routed + 1))
    # H2: exactly one occurrence in the whole file — a strike-and-park mutation that guts the
    # real trigger statement but leaves (or adds) the criterion elsewhere, e.g. quoted in a C7
    # disclosure, pushes this off 1 even when that surviving occurrence sits beside the anchor.
    crit_count=$($GREP -cF "$RUN_CRITERION" "$f" || true)
    if [ "$crit_count" -ne 1 ]; then
        t2_bad="${t2_bad}${f#"$ROOT"/}: '$RUN_CRITERION' occurs $crit_count time(s), want exactly 1 — a decoy occurrence can hide a gutted trigger statement; "
        continue
    fi
    line=$($GREP -F "$RUN_CRITERION" "$f")
    if ! printf '%s' "$line" | $GREP -qF "$RUN_ANCHOR"; then
        t2_bad="${t2_bad}${f#"$ROOT"/}: does not carry '$RUN_CRITERION' with '$RUN_ANCHOR' on the same line — the criterion may be parked in unrelated prose; "
    fi
    if ! printf '%s' "$line" | $GREP -qF "$opener"; then
        t2_bad="${t2_bad}${f#"$ROOT"/}: the criterion's line does not carry its own trigger statement's opener ('$opener') — the criterion may have been relocated away from the real trigger statement; "
    fi
    printf '%s' "$line" | $GREP -q 'review finding' && t2_bad="${t2_bad}${f#"$ROOT"/}: still names 'review finding' on that line; "
done

obs_line=$($GREP -m1 -F '**Observed in:**' "$SRC_RT")
printf '%s' "$obs_line" | $GREP -qF 'the run that reproduced it' \
    || t2_bad="${t2_bad}Observed in template line does not carry 'the run that reproduced it'; "

if [ "$n_routed" -eq 6 ] && [ -z "$t2_bad" ]; then
    pass "the trigger list closes at five, item 3 carries the run criterion at the source and all $n_routed routed sites, and no unit names 'review finding'"
else
    fail "the trigger list closes at five, item 3 carries the run criterion at the source and all routed sites, and no unit names 'review finding'" "routed=$n_routed; $t2_bad"
fi

echo "== T3: the closed list, the Rule/Waiver discharge pins, the checklist mirror, and verify.md's re-resolution =="

# T3: one assertion spanning every site the closed list touches — the four `### Out of Scope`
# clauses and their two decidable tests, the closure sentence's three literals, `## Rule` and
# `## Waiver`'s discharge-set pin, review-checklist.md's mirror, and verify.md Step 6c/6d's
# ordered re-resolution replacing the old in-place `out-of-scope` grant.
t3_bad=""
oos_section=$(awk '/^### Out of Scope/{f=1;next} f && /^## /{exit} f' "$SRC_RT")
# F1: `^- \*\*[A-Z]` misses a lowercase-titled or `*`-bulleted fifth clause, so a mutation that
# adds one in either shape leaves the count reading 4 undisturbed. Widen the count to any bullet
# marker followed by a bold run, so an added clause is counted regardless of its own formatting.
# H3: F1's fix still required the bold run — a seventh clause added indented or unbolded still
# passed. Count any list-item shape (any marker, indented, bold or not) instead.
# H1 (round 3): the widened pattern still required a bullet marker (-, *, +) and missed the
# numbered-item alternation its three siblings (n_items, n_cats, n_steps) already carry — a
# fifth clause shipped as a numbered item (5. **Superseded coverage** — ...) was invisible to
# it and the count still read 4.
n_clauses=$(printf '%s\n' "$oos_section" | $GREP -cE '^[ ]*([0-9]+\.|[-*+]) +')
[ "$n_clauses" -eq 4 ] || t3_bad="${t3_bad}### Out of Scope has $n_clauses clause bullets, want 4; "

# F1 / F9: each clause's own bullet line, extracted by its exact title — this both asserts the
# title is present *in the source* (previously pinned only in the checklist mirror below) and
# gives each clause-body literal a line to bind to, so a literal migrated to the wrong clause, or
# a clause renamed out from under its sentence, is caught instead of passing on a section-wide
# grep that cannot tell which bullet supplied the match.
no_repo_line=$($GREP -m1 -E '^- \*\*No repository component\*\*' "$SRC_RT")
nothing_line=$($GREP -m1 -E '^- \*\*Nothing assertable changed\*\*' "$SRC_RT")
thirdparty_line=$($GREP -m1 -E '^- \*\*Third-party behaviour only\*\*' "$SRC_RT")
analysed_line=$($GREP -m1 -E '^- \*\*Analysed, did not reproduce\*\*' "$SRC_RT")
[ -n "$no_repo_line" ] || t3_bad="${t3_bad}### Out of Scope missing the 'No repository component' bullet; "
[ -n "$nothing_line" ] || t3_bad="${t3_bad}### Out of Scope missing the 'Nothing assertable changed' bullet; "
[ -n "$thirdparty_line" ] || t3_bad="${t3_bad}### Out of Scope missing the 'Third-party behaviour only' bullet; "
[ -n "$analysed_line" ] || t3_bad="${t3_bad}### Out of Scope missing the 'Analysed, did not reproduce' bullet; "
printf '%s' "$nothing_line" | $GREP -qF 'leaves nothing assertable' \
    || t3_bad="${t3_bad}Nothing assertable changed does not carry the fix-by-deletion sentence in its own bullet; "
printf '%s' "$thirdparty_line" | $GREP -qF 'no line of repository code between the input and the assertion' \
    || t3_bad="${t3_bad}Third-party behaviour only missing its structural test in its own bullet; "
printf '%s' "$analysed_line" | $GREP -qF '<what was reported> — analysed, does not reproduce:' \
    || t3_bad="${t3_bad}Analysed, did not reproduce missing its Reason template in its own bullet; "

closure=$($GREP -m1 -F 'the complete set of self-service' "$SRC_RT")
printf '%s' "$closure" | $GREP -qF 'names the clause it claims' || t3_bad="${t3_bad}closure sentence missing 'names the clause it claims'; "
printf '%s' "$closure" | $GREP -qF 'one of the six categories' || t3_bad="${t3_bad}closure sentence missing 'one of the six categories'; "
printf '%s' "$closure" | $GREP -qF 'the closed list' || t3_bad="${t3_bad}closure sentence missing 'the closed list'; "

rule_sec=$(awk '/^## Rule/{f=1;next} f && /^## /{exit} f' "$SRC_RT")
waiver_sec=$(awk '/^## Waiver/{f=1;next} f && /^## /{exit} f' "$SRC_RT")
printf '%s\n' "$rule_sec" | $GREP -qF 'a test, a named clause, or an approved waiver' \
    || t3_bad="${t3_bad}## Rule does not carry the full discharge set; "
printf '%s\n' "$waiver_sec" | $GREP -qF 'a test, a named clause, or an approved waiver' \
    || t3_bad="${t3_bad}## Waiver does not carry the full discharge set; "
# H4: the green-re-run paragraph's old exclusive sentence contradicted the three-way closure
# stated two sentences above it in the same section — guard against its reintroduction now that
# the replacement scopes it to the test arm.
printf '%s\n' "$rule_sec" | $GREP -qF 'Only a test that asserts the specific symptom closes the gate' \
    && t3_bad="${t3_bad}## Rule still carries the old exclusive green-re-run sentence ('...closes the gate' unscoped to the test arm); "

# F8: the design and the shipped disclosure both say "this step" — review-checklist.md's Test
# Quality Pass Step 3, not the file at large. A file-wide grep is satisfied by the mirror
# relocated anywhere else in the file (probed: moving the whole block out of Step 3 still
# passes). Scope to the Step 3 span, from its own heading to the next mandatory pass.
checklist_step3=$(awk '/\*\*Step 3 — Observed-failure regression coverage:\*\*/{f=1;next} f && /^### Cross-Site Consistency Pass/{exit} f' "$CHECKLIST")
[ -n "$checklist_step3" ] || t3_bad="${t3_bad}review-checklist.md Test Quality Pass Step 3 extraction is empty — the heading anchor may have moved; "
for title in "No repository component" "Nothing assertable changed" "Third-party behaviour only" "Analysed, did not reproduce"; do
    printf '%s\n' "$checklist_step3" | $GREP -qF "$title" || t3_bad="${t3_bad}review-checklist.md Step 3 missing clause title '$title'; "
done
for cat in "unavailable environment" "harness or provider defect" "destructive reproduction" "non-deterministic race" "workflow-instruction defect" "vacuous test"; do
    printf '%s\n' "$checklist_step3" | $GREP -qiF "$cat" || t3_bad="${t3_bad}review-checklist.md Step 3 missing category name '$cat'; "
done
printf '%s\n' "$checklist_step3" | $GREP -qF 'behaviour the repository can assert on' \
    || t3_bad="${t3_bad}review-checklist.md Step 3 missing Nothing assertable changed's decidable test; "
printf '%s\n' "$checklist_step3" | $GREP -qF 'no line of repository code sits between the input and the assertion' \
    || t3_bad="${t3_bad}review-checklist.md Step 3 missing Third-party behaviour only's structural test; "

verify_6c=$(awk '/\*\*Step 6c/{f=1} f && /\*\*Step 6d/{exit} f' "$VERIFY_DOC")
verify_6d=$(awk '/\*\*Step 6d — On failure, BLOCK/{f=1} f && /^7\. \*\*On-device/{exit} f' "$VERIFY_DOC")
printf '%s\n' "$verify_6c" | $GREP -qF 'blank the **Test:** field' || t3_bad="${t3_bad}verify.md Step 6c missing 'blank the **Test:** field'; "
printf '%s\n' "$verify_6c" | $GREP -qF 're-resolve it through the closed list' || t3_bad="${t3_bad}verify.md Step 6c missing 're-resolve it through the closed list'; "
printf '%s\n' "$verify_6c" | $GREP -qF 'update the **Test:** field and stop' || t3_bad="${t3_bad}verify.md Step 6c missing 'update the **Test:** field and stop'; "
printf '%s\n' "$verify_6c" | $GREP -qF 'record the clause in place' || t3_bad="${t3_bad}verify.md Step 6c missing 'record the clause in place'; "
printf '%s\n' "$verify_6d" | $GREP -qF 're-resolve it through the closed list' || t3_bad="${t3_bad}verify.md Step 6d recovery missing 're-resolve it through the closed list'; "
printf '%s\n' "$verify_6d" | $GREP -qF "the issue's next" || t3_bad="${t3_bad}verify.md Step 6d recovery does not name the issue's-next owner; "
$GREP -qF 'in place to `out-of-scope`' "$VERIFY_DOC" && t3_bad="${t3_bad}verify.md still carries the old in-place out-of-scope grant; "

if [ -z "$t3_bad" ]; then
    pass "the closed list's four clauses, the closure sentence, the Rule/Waiver discharge pins, the checklist mirror, and verify.md's Step 6c/6d re-resolution are all present"
else
    fail "the closed list's four clauses, the closure sentence, the Rule/Waiver discharge pins, the checklist mirror, and verify.md's Step 6c/6d re-resolution are all present" "$t3_bad"
fi

echo "== T4: the waiver count reads six at every quantifying statement, with no five/four remnant =="

# T4: the unit is a statement, not a file — five statements sit in regression-test/SKILL.md
# alone (the template line, the opener, the list's own highest item, the awk pattern, and its
# BLOCKER message), one each in CLAUDE.md and testing/SKILL.md. The absence half reuses T1's
# roots.
t4_bad=""
n_t4_statements=0
$GREP -qF '6 vacuous-test>' "$SRC_RT" || t4_bad="${t4_bad}Waiver category template line's highest option is not 6; "
n_t4_statements=$((n_t4_statements + 1))
$GREP -qF 'these six is not valid' "$SRC_RT" || t4_bad="${t4_bad}Allowed categories opener does not read six; "
n_t4_statements=$((n_t4_statements + 1))
$GREP -qE '^6\. \*\*Vacuous test\*\*' "$SRC_RT" || t4_bad="${t4_bad}category list's highest item is not 6; "
n_t4_statements=$((n_t4_statements + 1))

# F2: a presence test on item 6 alone never notices a seventh category appended after it — the
# count statement would still read six while the list itself no longer closes at six. Bound the
# span to the enumeration itself (its own opener to the paragraph that follows the list) and
# assert both the item count and the highest ordinal inside it.
# H3: bounding to `**Allowed categories**`'s own span and requiring `^[0-9]+\. \*\*` still missed
# a seventh category placed after the span's end anchor (`Every waiver requires`, itself outside
# the count) or shaped as a bullet or indented line inside it. Count over the whole `## Waiver`
# section instead ($waiver_sec, already extracted above) with any list-item shape.
n_cats=$(printf '%s\n' "$waiver_sec" | $GREP -cE '^[ ]*([0-9]+\.|[-*+]) +')
highest_cat=$(printf '%s\n' "$waiver_sec" | $GREP -oE '^[ ]*[0-9]+' | sed 's/^ *//' | sort -n | tail -1)
[ "$n_cats" -eq 6 ] || t4_bad="${t4_bad}## Waiver section holds $n_cats list-item(s) (numbered, bulleted, or indented), want 6 waiver categories; "
[ "$highest_cat" = "6" ] || t4_bad="${t4_bad}## Waiver section's highest numbered-item ordinal is '$highest_cat', want 6; "
n_t4_statements=$((n_t4_statements + 1))

# F15: `[1-6]` and `1-6 —` used to be file-wide, so unrelated prose gaining either token later
# would false-red this check even though the hard gate itself is untouched. Bind both to the
# `## Hard Gate` fenced awk block specifically, the same fence-counting extraction this file
# already uses for the rejection-block check above.
hard_gate_fence=$(awk '
  /^## Hard Gate/ { f=1 }
  f && /^```/ { fence++; if (fence == 1) next; else exit }
  f && fence == 1 { print }
' "$SRC_RT")
[ -n "$hard_gate_fence" ] || t4_bad="${t4_bad}## Hard Gate fenced block extraction is empty — the fence anchor may have moved; "
printf '%s\n' "$hard_gate_fence" | $GREP -qF '[1-6]' || t4_bad="${t4_bad}hard-gate awk fence does not match [1-6]; "
n_t4_statements=$((n_t4_statements + 1))
printf '%s\n' "$hard_gate_fence" | $GREP -qF '1-6 —' || t4_bad="${t4_bad}hard-gate awk fence's BLOCKER message does not read 1-6; "
n_t4_statements=$((n_t4_statements + 1))

# F16: the two "gate closes on one of three" sentences (CLAUDE.md and testing/SKILL.md word the
# waiver clause slightly differently — "an approved waiver" vs. "a user-approved waiver") shipped
# with no assertion at all. Pin the shared prefix both wordings carry.
$GREP -qF 'one of six narrow categories' "$CLAUDE/CLAUDE.md" || t4_bad="${t4_bad}CLAUDE.md does not read six narrow categories; "
n_t4_statements=$((n_t4_statements + 1))
$GREP -qF 'one of six narrow categories' "$CLAUDE/skills/domains/testing/SKILL.md" || t4_bad="${t4_bad}testing/SKILL.md does not read six narrow categories; "
n_t4_statements=$((n_t4_statements + 1))
$GREP -qF 'The gate closes on one of three: a test, a named clause, or' "$CLAUDE/CLAUDE.md" \
    || t4_bad="${t4_bad}CLAUDE.md discharge-set sentence ('the gate closes on one of three...') is missing or reworded; "
$GREP -qF 'The gate closes on one of three: a test, a named clause, or' "$CLAUDE/skills/domains/testing/SKILL.md" \
    || t4_bad="${t4_bad}testing/SKILL.md discharge-set sentence ('the gate closes on one of three...') is missing or reworded; "

for lit in "these five" "five narrow categories" "four waiver categories"; do
    hits=$($GREP -rniF "$lit" "${T1_ROOTS[@]}" 2>/dev/null || true)
    [ -n "$hits" ] && t4_bad="${t4_bad}'$lit' still occurs: $(printf '%s' "$hits" | tr '\n' ' '); "
done
$GREP -rE 'Waiver category.*\[1-5\]' "${T1_ROOTS[@]}" >/dev/null 2>&1 && t4_bad="${t4_bad}a Waiver category reading [1-5] still exists; "
if [ -z "$t4_bad" ]; then
    pass "the waiver count reads six at all $n_t4_statements quantifying statements, the category list closes at 6, and no five/four remnant survives under the config roots"
else
    fail "the waiver count reads six at all $n_t4_statements quantifying statements, the category list closes at 6, and no five/four remnant survives under the config roots" "$t4_bad"
fi

echo "== D-h: the orchestrator-only split holds — owned, reachable, and not reabsorbed =="

# Four sections left CLAUDE.md because that file is injected into every subagent and 72% of it
# served the main session alone. Three independent ways to undo that, and the first review of this
# split pinned only one of them: ownership is hard to undo by accident, reachability is one deleted
# Read line, and reabsorption under any heading but H1 passed the first form of this check.
# IDs and accumulators are unique across the suite on purpose: this block first shipped as a
# second `D-d` sharing `dd_bad` with the example-description block, which worked only because
# execution order reset it first — two unrelated assertions one reorder away from merging their
# failure strings under one verdict, which is the defect this block was split out of D-c to fix.
dh_bad=""
DH_POINTER='skills/workflows/orchestration/SKILL.md'
# One distinctive body token per section, so a reabsorbed section is caught by its content rather
# than by a heading an editor can rename. Chosen to appear exactly once, in the owner only.
while IFS='|' read -r dh_sec dh_tok; do
    [ -n "$dh_sec" ] || continue
    $GREP -qE "^#+ $dh_sec" "$ORCHESTRATION" \
        || dh_bad="${dh_bad}orchestration/SKILL.md no longer owns '$dh_sec'; "
    # Heading at ANY level, not just H1 -- `## Planning Structure` pasted back into CLAUDE.md
    # defeated the `^# ` form while restoring the full subagent token cost.
    $GREP -qE "^#+ $dh_sec" "$CLAUDE_MD" \
        && dh_bad="${dh_bad}CLAUDE.md has reabsorbed the '$dh_sec' heading — it is injected into every subagent; "
    $GREP -qF "$dh_tok" "$ORCHESTRATION" \
        || dh_bad="${dh_bad}orchestration/SKILL.md lost '$dh_sec' content token; "
    $GREP -qF "$dh_tok" "$CLAUDE_MD" \
        && dh_bad="${dh_bad}CLAUDE.md carries '$dh_sec' body text under some other heading; "
done <<'DH_SECTIONS'
Commit Message Format|No body, no bullet points, no second sentence
Planning Structure|One folder per epic (slug derived from epic title)
Post-Write Actions|Ask exactly once per file, immediately after writing
CI Platform Management|A tracker round-trip is slow and sometimes unavailable
DH_SECTIONS

# Reachability. Ownership without a reader is a file nobody loads: before the split these rules
# arrived by injection and could not be lost without deleting text, and now they arrive through one
# Read line.
$GREP -qF "Read ~/.claude/$DH_POINTER" "$CLAUDE/commands/refresh.md" \
    || dh_bad="${dh_bad}commands/refresh.md no longer reads orchestration/SKILL.md, so the moved rules never load; "
# The pointer in CLAUDE.md is what tells the main session the file exists at all.
$GREP -qF "$DH_POINTER" "$CLAUDE_MD" \
    || dh_bad="${dh_bad}CLAUDE.md no longer points at orchestration/SKILL.md; "
# References run both ways. The first sweep fixed every pointer INTO the moved sections and missed
# the one pointing out of them: `see Critical Rules` was local while the text lived in CLAUDE.md and
# dangles now that it does not, because Critical Rules stayed behind.
# Whole file, not a section: the first form of this check scoped to '## CI Platform Management'
# and the reference turned out to sit in the next section down, so extract-section returned a body
# without it and the conjunct passed vacuously. A reference out of the owner can be anywhere in it.
# The qualified form carries the file path between 'see' and 'Critical Rules', so a plain substring
# match on the bare phrase discriminates without needing to know which section holds it.
$GREP -qF 'see Critical Rules' "$ORCHESTRATION" \
    && dh_bad="${dh_bad}orchestration/SKILL.md has an unqualified 'see Critical Rules' — that section stayed in CLAUDE.md; "
# A reference to a moved section that still says it is in CLAUDE.md resolves nowhere.
$GREP -qF 'see Commit Message Format above' "$CLAUDE_MD" \
    && dh_bad="${dh_bad}CLAUDE.md still says a moved section is 'above'; "

if [ -z "$dh_bad" ]; then
    pass "all four moved sections are owned by orchestration/SKILL.md by heading and body token, absent from CLAUDE.md, and reachable through /refresh"
else
    fail "all four moved sections are owned by orchestration/SKILL.md by heading and body token, absent from CLAUDE.md, and reachable through /refresh" "$dh_bad"
fi

echo "== D-i: the fix pass mandates a measured net size, and its frontmatter agrees =="

# fix-pass/SKILL.md deferred the net-size question to "the caller", no caller took it, and
# round-verdict/SKILL.md separately makes "the fix added mechanism rather than subtracting it" one
# of three signals the next-round verdict must rest on. Nothing produced the number, and a fix pass
# measured at +806 words stated that verdict without it. The mandate shipped with no assertion at
# all, so deleting the paragraph left all nine suites green -- which is the defect this closes.
di_bad=""
FIXPASS_SRC="$CLAUDE/skills/workflows/fix-pass/SKILL.md"
di_section=$(extract-section "$FIXPASS_SRC" '## Instruction — report every deletion not attributable to a finding' 2>&1)
di_rc=$?
if [ "$di_rc" -ne 0 ] || [ -z "$di_section" ]; then
    di_bad="${di_bad}extract-section on fix-pass/SKILL.md's deletion-report section failed or was empty (rc=$di_rc): $di_section; "
else
    # Operative content, not the heading: a pin on the instruction's title survived inversion of
    # the rule beneath it in an earlier round of this corpus.
    while IFS='|' read -r di_what di_lit; do
        [ -n "$di_lit" ] || continue
        printf '%s\n' "$di_section" | $GREP -qF "$di_lit" \
            || di_bad="${di_bad}fix-pass/SKILL.md's deletion-report section no longer states $di_what; "
    done <<'DI_CONJUNCTS'
that the net size is measured rather than estimated|measured, not estimated
the prose measurement|`doc-metrics` `TOTAL` before and after
the code measurement|git diff --numstat
that the measurement is not the caller's to skip|the **measurement** is not optional
DI_CONJUNCTS
fi
# The frontmatter is the routing surface a caller reads first. It stated the exact deferral this
# change withdraws, which is how the deferral went untaken the first time.
di_desc=$($GREP -m1 '^description:' "$FIXPASS_SRC")
printf '%s\n' "$di_desc" | $GREP -qF 'net-size measurement of its own' \
    && di_bad="${di_bad}fix-pass/SKILL.md's description still gives the measurement to the caller, contradicting its own body; "
# Rejecting the retired phrase alone leaves any other wording of the same deferral green, so the
# replacement is pinned as present rather than the old one merely pinned as absent.
printf '%s\n' "$di_desc" | $GREP -qF 'the measurement is mandated here' \
    || di_bad="${di_bad}fix-pass/SKILL.md's description no longer states that the measurement is mandated by the fragment; "
# The signal this mandate feeds is pinned by the bounded-correction block, which extracts
# round-verdict's '## What the reason rests on' and binds the signal to its row with its evidence
# cell. A second whole-file grep here would be a weaker copy of a check that already exists.

if [ -z "$di_bad" ]; then
    pass "fix-pass/SKILL.md mandates a measured net size with both mechanisms named, its frontmatter no longer defers the measurement, and round-verdict still asks for the signal"
else
    fail "fix-pass/SKILL.md mandates a measured net size with both mechanisms named, its frontmatter no longer defers the measurement, and round-verdict still asks for the signal" "$di_bad"
fi

echo "== T5: category 6's conditions and prohibition are mirrored in the checklist, and never self-serviced =="

# T5: the two inspectable conditions, the drift carve-out, and the control prohibition must
# survive at both the source and the pasted checklist copy — a mirror missing the carve-out
# would let the checklist classify the repository's own presence assertions as vacuous, and one
# missing the prohibition could accept a compensating control that is itself a test.
t5_bad=""
cat6=$($GREP -m1 -E '^6\. \*\*Vacuous test\*\*' "$SRC_RT")
for lit in "asserts the same expression the fix wrote" "mirrors the production control flow" "is not a restatement" "cannot be another test"; do
    printf '%s' "$cat6" | $GREP -qF "$lit" || t5_bad="${t5_bad}regression-test/SKILL.md category 6 missing '$lit'; "
done
# F8: bind to the same Step 3 span T3 extracts, not the whole checklist file.
for lit in "asserts the same expression the fix wrote" "mirrors the production control flow" "is not a restatement" "cannot be another test"; do
    printf '%s\n' "$checklist_step3" | $GREP -qF "$lit" || t5_bad="${t5_bad}review-checklist.md Step 3 missing '$lit'; "
done
# The drift carve-out is conditional, and both halves of that have to survive at both copies.
# Three providers read the unconditional form three different ways in one round: one graded a
# slogan-pin as satisfying the gate, one as vacuous, one as self-contradictory. The carve-out
# without its condition reads as a blanket grant, and without the arm distinction it reads as
# permission to close a behavioural failure on a text pin.
for lit in "proved by mutation" "not the same as satisfying the gate's test arm" "with the pin as its compensating control"; do
    printf '%s' "$cat6" | $GREP -qF "$lit" || t5_bad="${t5_bad}regression-test/SKILL.md category 6's carve-out is unconditional again — missing '$lit'; "
done
for lit in "proved per conjunct" "not the same as satisfying the gate's test arm" "with the pin as its compensating control"; do
    printf '%s\n' "$checklist_step3" | $GREP -qF "$lit" || t5_bad="${t5_bad}review-checklist.md Step 3's carve-out is unconditional again — missing '$lit'; "
done
# F7: re-extract `### Out of Scope` locally instead of reading T3's `$oos_section` — the two
# assertions used to share one extraction, so a break in T3's copy silently vacuous-passed this
# negative check too (an empty section contains no clause reading 'restates the implementation'
# either), and reordering the blocks would have made that failure mode invisible here.
t5_oos_section=$(awk '/^### Out of Scope/{f=1;next} f && /^## /{exit} f' "$SRC_RT")
[ -n "$t5_oos_section" ] || t5_bad="${t5_bad}### Out of Scope extraction is empty — cannot verify no clause admits a self-service vacuous-test exit; "
printf '%s\n' "$t5_oos_section" | $GREP -qF 'restates the implementation' \
    && t5_bad="${t5_bad}an ### Out of Scope clause reads 'restates the implementation' — the vacuous-test judgement has become self-service; "
if [ -z "$t5_bad" ]; then
    pass "category 6's two conditions, drift carve-out, and control prohibition are mirrored in review-checklist.md, and no Out of Scope clause admits a self-service vacuous-test exit"
else
    fail "category 6's two conditions, drift carve-out, and control prohibition are mirrored in review-checklist.md, and no Out of Scope clause admits a self-service vacuous-test exit" "$t5_bad"
fi

echo "== T6: the ordered check, the per-site discharge wording, and the roster rewrite =="

# T6: the widest single assertion — the four-step ordered check, the five discharge literals at
# review-fix.md, the one surviving proof-of-fix site (with the old absolute mandate gone), and
# the Who-writes-it roster naming /fix-mr's Fix Chain as the sole writer of a reproduced-defect
# entry, with both deleted loop names rejected. STILL OPEN's case-sensitive scope lived in
# review-iterate.md and retired with it (bounded-correction).
t6_bad=""
bwt=$(awk '/^## Before Writing the Test/{f=1;next} f && /^## /{exit} f' "$SRC_RT")
step1=$(printf '%s\n' "$bwt" | $GREP -m1 -E '^1\. ')
step2=$(printf '%s\n' "$bwt" | $GREP -m1 -E '^2\. ')
step3=$(printf '%s\n' "$bwt" | $GREP -m1 -E '^3\. ')
step4=$(printf '%s\n' "$bwt" | $GREP -m1 -E '^4\. ')
# H3: a fifth step added as a bullet, or indented, is invisible to a bare `^[0-9]+\. ` count —
# widen to any list-item shape, same as T2's and T4's.
n_steps=$(printf '%s\n' "$bwt" | $GREP -cE '^[ ]*([0-9]+\.|[-*+]) +')
# F3: `n_steps -eq 4` plus first-line greps of steps 1-2 never looked at steps 3-4, so replacing
# either with "Reserved." — or renumbering the list 1,2,2,4 — still passed. Require the ordinal
# sequence itself, in order, and pin one literal per step.
ordinals=$(printf '%s\n' "$bwt" | $GREP -oE '^[0-9]+' | tr '\n' ' ' | sed 's/ $//')
[ "$n_steps" -eq 4 ] || t6_bad="${t6_bad}Before Writing the Test has $n_steps numbered steps, want 4; "
[ "$ordinals" = "1 2 3 4" ] || t6_bad="${t6_bad}Before Writing the Test's ordinal sequence is '$ordinals', want '1 2 3 4'; "
printf '%s' "$step1" | $GREP -qF 'Out of Scope' || t6_bad="${t6_bad}step 1 does not route the Out of Scope clauses; "
printf '%s' "$step1" | $GREP -qF 'six waiver' || t6_bad="${t6_bad}step 1 does not route all six waiver categories; "
printf '%s' "$step2" | $GREP -qF 'at the level the selection table names' || t6_bad="${t6_bad}step 2 missing 'at the level the selection table names'; "
printf '%s' "$step3" | $GREP -qF 'Consolidate near-duplicates' || t6_bad="${t6_bad}step 3 missing 'Consolidate near-duplicates'; "
printf '%s' "$step4" | $GREP -qF 'Otherwise write a new test' || t6_bad="${t6_bad}step 4 missing 'Otherwise write a new test'; "
printf '%s\n' "$bwt" | $GREP -qF 'An extended test satisfies' || t6_bad="${t6_bad}section missing 'An extended test satisfies'; "

REVFIX="$CLAUDE/commands/review-fix.md"
# F16: "The discharge governs the test, not the ledger." ships at review-fix.md with no
# assertion pinning it — added to the same per-site literal set the other four discharge
# phrases already use.
# H3: the no-self-serve body was pinned only by its bold lead ("Do not self-serve a
# waiver") — restoring round 2's inverted wording ("this command judges it" / "record it
# yourself and proceed") after the bold lead left the suite green, since nothing pinned the
# body's own who-decides clause. Add the literal.
# review-code-fix-loop.md and review-iterate.md carried byte-identical copies of this same
# wording before bounded-correction deleted both; review-fix.md is the one surviving site.
for lit in "unless a clause in" "the user has approved a waiver" "discharge retires the" \
           "State the discharge in your fix response" "Do not self-serve a waiver" \
           "The discharge governs the test, not the ledger." "decides outside"; do
    $GREP -qF "$lit" "$REVFIX" || t6_bad="${t6_bad}${REVFIX#"$ROOT"/} missing '$lit'; "
done
$GREP -qF 'No Critical or High finding is considered fixed without a corresponding test change' "$REVFIX" \
    && t6_bad="${t6_bad}${REVFIX#"$ROOT"/} still carries the old absolute test mandate; "

who_writes=$($GREP -m1 -F '**Who writes it:**' "$SRC_RT")
printf '%s' "$who_writes" | $GREP -qF 'entry for any defect that reproduced' \
    || t6_bad="${t6_bad}Who writes it does not name a writer of a reproduced-defect entry; "
printf '%s' "$who_writes" | $GREP -qF '/fix-mr' \
    || t6_bad="${t6_bad}Who writes it does not name /fix-mr's Fix Chain; "
printf '%s' "$who_writes" | $GREP -qF 'self-service `out-of-scope`' \
    || t6_bad="${t6_bad}Who writes it does not admit a self-service out-of-scope; "
# bounded-correction retired both loop names from this sentence; neither may resurface.
printf '%s' "$who_writes" | $GREP -qF '/review-code-fix-loop' && t6_bad="${t6_bad}Who writes it still names the deleted /review-code-fix-loop; "
printf '%s' "$who_writes" | $GREP -qF '/review-iterate' && t6_bad="${t6_bad}Who writes it still names the deleted /review-iterate; "

if [ -z "$t6_bad" ]; then
    pass "the ordered check, review-fix.md's discharge wording, and the Who-writes-it roster all hold, with no deleted command named"
else
    fail "the ordered check, review-fix.md's discharge wording, and the Who-writes-it roster all hold, with no deleted command named" "$t6_bad"
fi

echo "== T7: the §3-admission rule (mechanism-proportionality step 6) reaches all three sites, each inside its own span, byte-identical on the shared domain clause, pinned by one anchor phrase =="

# T7: design.md §5 ships the same rule as three independently-authored lines — the source
# paragraph in architecture/SKILL.md, the template note in DESIGN-TEMPLATE.md, and the review
# flag in review-design.md — so nothing but an assertion binding all three together catches one
# of them drifting, being deleted, or being relocated out of the span that scopes it. Deliberately
# reuses T1_ROOTS (both config roots) for the absence half below rather than declaring a fresh
# root pair — same corpus, same guard, and this comment is the record of that reuse.
#
# Placed after the T6 block for numeric reading order (T1..T6, then T7) — still after the T1
# block itself, since T1_ROOTS must already be in scope. Moved above T1, `${#T1_ROOTS[@]}`
# on an unset array raises an unbound-variable error under `set -u` (element expansion
# `"${T1_ROOTS[@]}"` alone does not, in bash 4.4+). Left unguarded, that error abandons the
# compound command it sits in, leaves `n_t7_scanned` unset, and the later pass-line
# interpolation of that variable aborts the whole suite at exit 1 — losing every remaining
# assertion and printing no summary. The existence guard below, tested before any length or
# element expansion, converts that mid-suite abort into a single named FAIL while letting the
# suite run to completion.
t7_bad=""
if [ "${T1_ROOTS+set}" = set ]; then
    [ "${#T1_ROOTS[@]}" -eq 2 ] || t7_bad="${t7_bad}T1_ROOTS has ${#T1_ROOTS[@]} element(s), want 2; "
    for r in "${T1_ROOTS[@]}"; do
        [ -d "$r" ] || t7_bad="${t7_bad}root '$r' is not a directory — the absence-half scan would run over nothing; "
    done
    # F5-style positive control (see T1 above): an absence-only scan below has no positive
    # control of its own, so confirm the scan actually walks a non-zero file count first.
    n_t7_scanned=$(find "${T1_ROOTS[@]}" -type f -name '*.md' 2>/dev/null | wc -l | tr -d ' ')
    [ "$n_t7_scanned" -gt 0 ] || t7_bad="${t7_bad}0 Markdown files found under the config roots — the absence-half scan ran over nothing; "

    T7_ANCHOR="a failure mode of the environment"
    # CM1: the two endpoint tokens of the shared domain clause used to be the only thing pinned
    # (via t7_common below) — each occurring somewhere on the line, in any order, with anything
    # between them. A meaning-inverting or scope-narrowing edit to the prose between the tokens
    # left both green. Extract the whole clause between them and compare it byte-for-byte across
    # sites instead of trusting the endpoints alone.
    T7_DOMAIN_START="It covers Functional Requirement"
    T7_DOMAIN_END="limitation of the environment"

    # Reuses ARCH_CLASS and DESIGN_TEMPLATE, already declared above for the class-label and
    # doc-metrics checks, and REVIEW_DESIGN_DOC declared at top level beside T1_ROOTS, rather
    # than redeclaring any of the three under new names.
    t7_files=("$ARCH_CLASS" "$DESIGN_TEMPLATE" "$REVIEW_DESIGN_DOC")
    t7_starts=(
        "### What each class demands"
        "## 3. Implementation Context"
        "**Flag (design-level concerns):**"
    )
    t7_ends=(
        "### Choosing between them"
        "## 4. Architecture Overview"
        "**Ticket Constraint Guardrail"
    )
    # Both domain-clause halves (scope, then carve-out), the two class literals the rule is
    # scoped to, the tag under test, and the escape route — every one of the three lines carries
    # all six, on the same line as the anchor phrase.
    t7_common=(
        '`CI`' '`TEST`' '`analysis`' '## 8. Open Questions'
        'Constraint bullets alike' 'limitation of the environment'
    )
    t7_domain_clauses=()

    for i in "${!t7_files[@]}"; do
        f="${t7_files[$i]}"
        start="${t7_starts[$i]}"
        end="${t7_ends[$i]}"
        name="${f#"$ROOT"/}"

        if [ ! -f "$f" ]; then
            t7_bad="${t7_bad}$name: file does not resolve; "
            continue
        fi
        $GREP -qF "$start" "$f" || { t7_bad="${t7_bad}$name: span start '$start' not found; "; continue; }
        # CM2: existence alone doesn't prove order. A terminator hoisted above the span start (or
        # renamed away) leaves the awk range below with no closing match once `s` has been seen,
        # so the range silently runs to EOF — the exact widening this guard exists to catch.
        # Probe with the extraction's own index()-after-index() semantics rather than a bare grep.
        awk -v s="$start" -v e="$end" 'index($0,s){f=1; next} f && index($0,e){found=1; exit} END{exit !found}' "$f" \
            || { t7_bad="${t7_bad}$name: span terminator '$end' not found after '$start' — the span would silently widen to EOF; "; continue; }

        t7_span=$(awk -v s="$start" -v e="$end" 'index($0,s){f=1} f && index($0,e){exit} f' "$f")

        # Occurrences, not lines: `grep -cF` reads 1 for a second copy appended to the rule's own
        # line, because it counts matching lines, not matches — this corpus bans manual line
        # wrapping, so the whole rule is one line and a same-line decoy must still redden.
        whole_count=$($GREP -oiF "$T7_ANCHOR" "$f" | wc -l | tr -d ' ')
        [ "$whole_count" -eq 1 ] || t7_bad="${t7_bad}$name: anchor phrase occurs $whole_count time(s) in the whole file, want exactly 1; "

        span_count=$(printf '%s\n' "$t7_span" | $GREP -oiF "$T7_ANCHOR" | wc -l | tr -d ' ')
        if [ "$span_count" -ne 1 ]; then
            # CM4: a gutted or absent rule line makes every literal check below vacuous — one
            # deleted sentence used to fan out into 8 derived failures stacked on the 2 real ones.
            t7_bad="${t7_bad}$name: anchor phrase occurs $span_count time(s) inside its own span ('$start' .. '$end'), want exactly 1 — deleted, relocated out of span, or a second copy; "
            continue
        fi

        rule_line=$(printf '%s\n' "$t7_span" | $GREP -F "$T7_ANCHOR")
        for lit in "${t7_common[@]}"; do
            printf '%s' "$rule_line" | $GREP -qF "$lit" || t7_bad="${t7_bad}$name: rule line missing '$lit'; "
        done
        printf '%s' "$rule_line" | $GREP -q 'PRODUCT' && t7_bad="${t7_bad}$name: rule line names 'PRODUCT' — FR-3 keeps this rule off both high classes; "

        if [ "$f" = "$REVIEW_DESIGN_DOC" ]; then
            printf '%s' "$rule_line" | $GREP -qF 'flag as Medium' || t7_bad="${t7_bad}$name: rule line missing 'flag as Medium'; "
        else
            printf '%s' "$rule_line" | $GREP -qF '## Clarifications' || t7_bad="${t7_bad}$name: rule line missing '## Clarifications'; "
            printf '%s' "$rule_line" | $GREP -qF '`decision <date>`' || t7_bad="${t7_bad}$name: rule line missing '\`decision <date>\`'; "
        fi

        # Fixed-string extraction, matching CM2's index()-after-index() discipline above: sed's
        # interpolated `${T7_DOMAIN_START}.*${T7_DOMAIN_END}` (a) aborts on stderr if either anchor
        # ever carries a regex metacharacter, leaving t7_domain_clauses empty and every `[ -n ... ]`
        # comparison below silently skipped while the pass banner still claims byte-identity; and
        # (b) is regex-greedy, so a drifted clause plus a pristine copy appended on the same line
        # extracts the trailing (last) copy instead of catching the drift. index()/substr() takes
        # the first start token, then the first end token after it, with no regex involved.
        domain_clause=$(printf '%s' "$rule_line" | awk -v s="$T7_DOMAIN_START" -v e="$T7_DOMAIN_END" '
            {
                si = index($0, s)
                if (si == 0) { exit }
                rest = substr($0, si)
                ei = index(rest, e)
                if (ei == 0) { exit }
                print substr(rest, 1, ei + length(e) - 1)
            }')
        if [ -n "$domain_clause" ]; then
            t7_domain_clauses[i]="$domain_clause"
        else
            t7_bad="${t7_bad}$name: domain clause anchors ('$T7_DOMAIN_START' .. '$T7_DOMAIN_END') not found on the rule line — cannot compare for byte-identity; "
        fi
    done

    # CM1: compare the extracted clause pairwise against the first site's, only when both sides
    # actually extracted one — a site that already failed above (and already carries its own
    # message) shouldn't also report a spurious mismatch against an empty placeholder. Iterate
    # every site index, not a hardcoded pair, so a future fourth site added to t7_files is
    # compared too; index 0 against itself is a trivial no-op equality.
    for i in "${!t7_files[@]}"; do
        if [ -n "${t7_domain_clauses[0]:-}" ] && [ -n "${t7_domain_clauses[i]:-}" ] \
            && [ "${t7_domain_clauses[i]}" != "${t7_domain_clauses[0]}" ]; then
            t7_bad="${t7_bad}${t7_files[$i]#"$ROOT"/}: shared domain clause differs from ${t7_files[0]#"$ROOT"/} — not byte-identical; "
        fi
    done

    # Absence half: the anchor phrase must resolve to exactly these three files under both config
    # roots. A fourth uncontrolled copy in a fourth file is invisible to the per-site loop above,
    # which only ever looks at the three named files — this is the only half that catches it.
    # `-i`, matching T1's sibling scan above: a sentence-initial capitalised fourth copy is
    # otherwise invisible to a case-sensitive `-F` match.
    anchor_files=$($GREP -rliF "$T7_ANCHOR" "${T1_ROOTS[@]}" 2>/dev/null | sort -u)
    expected_files=$(printf '%s\n' "${t7_files[@]}" | sort -u)
    [ "$anchor_files" = "$expected_files" ] \
        || t7_bad="${t7_bad}anchor phrase resolves outside the three named sites — found: $(printf '%s' "$anchor_files" | tr '\n' ' '); "
else
    t7_bad="T1_ROOTS is unset — T7 must run after the T1 block, which declares it; "
fi

if [ -z "$t7_bad" ]; then
    pass "the §3-admission rule reaches all three sites inside their own spans, each carries the shared domain clause byte-identically and no 'PRODUCT' literal, and the anchor phrase resolves to exactly these three files across $n_t7_scanned Markdown file(s) under the config roots"
else
    fail "the §3-admission rule reaches all three sites inside their own spans, each carries the shared domain clause byte-identically and no 'PRODUCT' literal, and the anchor phrase resolves to exactly these three files under the config roots" "$t7_bad"
fi

# === The comment gate (mechanism-proportionality step 7) ====================================
#
# design.md §5 ships the comment-ratio gate across five prose sites: four spans of
# commands/verify.md (the tier-1 linter-discovery sub-item, the tier-3a step-9 run site, the
# Requirements bullet, and the Failure Handling recovery item) plus one span of
# agents/coder.md (the Comments-list rule and its ticket-reference qualification). T-a binds
# the four verify.md spans together; T-b binds the coder.md span and absence-checks it against
# a second copy under either config root, the same two roots T1/T7 already declare. S3 above is also
# edited in place for this step: it now re-terminates at the next numbered step instead of the
# next `## ` heading, since step 9 sits between step 8 and that heading, and it pins the new
# `BASE=` assignment plus the absence of a leaked comment-gate.sh reference.

echo "== T-a: /verify's four comment-gate spans carry their pinned literals, each inside its own span (mechanism-proportionality step 7) =="

# T-a: each span is read with `awk '/opener/{f=1;next} f&&/terminator/{exit} f'` — the `next` is
# what stops a numbered-step opener from matching a numbered-step terminator and exiting on its
# own first line. Occurrences, not lines, throughout: this corpus bans manual line wrapping, so
# a whole rule is often one line and a same-line decoy must still redden.
ta_bad=""

# Linter Discovery span: '**Linter Discovery Process:**' -> '**Language-Specific Linters:**'.
# Anchored on the no-configuration clause, which is unique to the one sub-item step 7 adds —
# a deleted or relocated sub-item drops the anchor from the span entirely.
ld_span=$(awk '/\*\*Linter Discovery Process:\*\*/{f=1;next} f&&/\*\*Language-Specific Linters:\*\*/{exit} f' "$VERIFY_DOC")
if [ -z "$ld_span" ]; then
    ta_bad="${ta_bad}Linter Discovery span not found; "
else
    ld_anchor='ships no linter configuration into the repo under verification'
    n_ld_anchor=$(printf '%s\n' "$ld_span" | $GREP -oiF "$ld_anchor" | wc -l | tr -d ' ')
    if [ "$n_ld_anchor" -ne 1 ]; then
        ta_bad="${ta_bad}Linter Discovery span: no-configuration clause occurs $n_ld_anchor time(s), want exactly 1; "
    else
        ld_line=$(printf '%s\n' "$ld_span" | $GREP -F "$ld_anchor")
        # 'missing_docs' retired with Rust support; the rule retires with its subject.
        for lit in 'ERA001' 'revive'; do
            printf '%s' "$ld_line" | $GREP -qF "$lit" || ta_bad="${ta_bad}Linter Discovery sub-item missing '$lit'; "
        done
    fi
fi

# Step-9 span: '9. **Comment ratio' -> the next numbered step or the next '## ', whichever first.
step9_span=$(awk '/^9\. \*\*Comment ratio/{f=1;next} f&&(/^[0-9]+\. /||/^## /){exit} f' "$VERIFY_DOC")
step9_opener=$($GREP -n '^9\. \*\*Comment ratio' "$VERIFY_DOC" | head -1 | cut -d: -f1)
step8_opener=$($GREP -n '^8\. \*\*Attribution' "$VERIFY_DOC" | head -1 | cut -d: -f1)
if [ -z "$step9_span" ]; then
    ta_bad="${ta_bad}step-9 span not found; "
else
    n_invoke=$(printf '%s\n' "$step9_span" | $GREP -oiF 'comment-gate.sh' | wc -l | tr -d ' ')
    [ "$n_invoke" -eq 1 ] || ta_bad="${ta_bad}step-9 span: comment-gate.sh invocation occurs $n_invoke time(s), want exactly 1; "

    printf '%s\n' "$step9_span" | $GREP -qF 'BASE=$(git symbolic-ref' \
        || ta_bad="${ta_bad}step-9 span missing the 'BASE=\$(git symbolic-ref' assignment — a bare resolution line with no BASE= in front satisfies a looser pin; "
    printf '%s\n' "$step9_span" | $GREP -qF 'git remote show origin' \
        || ta_bad="${ta_bad}step-9 span missing the 'git remote show origin' fallback half of the assignment; "
    printf '%s\n' "$step9_span" | $GREP -qF '${BASE:?' \
        || ta_bad="${ta_bad}step-9 span missing the '\${BASE:?' guard — a hardcoded base branch would drop this; "
    printf '%s\n' "$step9_span" | $GREP -qF 'Exit `0` means the scan ran' \
        || ta_bad="${ta_bad}step-9 span missing the exit-contract phrase 'Exit \`0\` means the scan ran' — its absence lets a caller wire &&; "

    warn_line=$(printf '%s\n' "$step9_span" | $GREP -F 'and do not stop the run')
    if [ -z "$warn_line" ]; then
        ta_bad="${ta_bad}step-9 span missing 'and do not stop the run'; "
    else
        printf '%s' "$warn_line" | $GREP -qF '`BLOCK` and any flag — a bare suppression, an unreferenced `TODO`, an over-long comment run, a planning reference — is a failure' \
            || ta_bad="${ta_bad}the same sentence does not carry the \`BLOCK\`-and-any-flag failure clause — a WARN/BLOCK swap between the two verdict sentences keeps every literal in isolation but separates this pair; "

        # The pairing above catches a literal two-way swap but not a one-sided rewrite —
        # changing only the first verdict word keeps both pinned literals in place while
        # inverting which verdict the sentence says does not stop the run. Isolate the
        # non-stopping sentence itself (line start to its own period) and require it to name
        # `WARN`, not `BLOCK`.
        stopping_sentence=$(printf '%s' "$warn_line" | $GREP -oE '^[[:space:]]*[^.]*and do not stop the run\.')
        if [ -z "$stopping_sentence" ]; then
            ta_bad="${ta_bad}could not isolate the non-stopping sentence ending in 'and do not stop the run.'; "
        elif printf '%s' "$stopping_sentence" | $GREP -qF '`BLOCK`'; then
            ta_bad="${ta_bad}the non-stopping sentence names \`BLOCK\` — a one-sided verdict-word rewrite; "
        elif ! printf '%s' "$stopping_sentence" | $GREP -qF '`WARN`'; then
            ta_bad="${ta_bad}the non-stopping sentence does not name \`WARN\`; "
        fi
    fi

    if [ -n "$step9_opener" ] && [ -n "$step8_opener" ]; then
        [ "$step9_opener" -gt "$step8_opener" ] \
            || ta_bad="${ta_bad}step-9 opener (line $step9_opener) is not after step-8 opener (line $step8_opener); "
    else
        ta_bad="${ta_bad}could not locate the step-8 or step-9 opener line number; "
    fi

    # The invocation names ~/.claude/scripts/comment-gate.sh (the installed location); resolve
    # that filename under platforms/claude/scripts/ (the shipped location) instead of asserting
    # the installed path literally, which the test tree never populates.
    invoked=$(printf '%s\n' "$step9_span" | $GREP -oE '[^[:space:]]*comment-gate\.sh' | head -1)
    if [ -z "$invoked" ]; then
        ta_bad="${ta_bad}step-9 span: could not extract the invoked script path; "
    else
        resolved="$CLAUDE/scripts/$(basename "$invoked")"
        [ -f "$resolved" ] \
            || ta_bad="${ta_bad}invoked path '$invoked' does not resolve under platforms/claude/scripts/ (looked for $resolved) — a rename on one side without the other is otherwise invisible; "
    fi
fi

# '## Requirements' span: '## Requirements' -> '## Failure Handling'.
req_span=$(awk '/^## Requirements/{f=1;next} f&&/^## Failure Handling/{exit} f' "$VERIFY_DOC")
if [ -z "$req_span" ]; then
    ta_bad="${ta_bad}## Requirements span not found; "
else
    n_req=$(printf '%s\n' "$req_span" | $GREP -oiF 'Comment ratio run over every changed file' | wc -l | tr -d ' ')
    if [ "$n_req" -ne 1 ]; then
        ta_bad="${ta_bad}## Requirements span: 'Comment ratio run over every changed file' occurs $n_req time(s), want exactly 1; "
    else
        # The escape clause is the requirement's only path to "all checks pass" when the
        # gate flags a genuine false positive — without it the bullet is unconditionally
        # unsatisfiable on any run that hits one.
        req_line=$(printf '%s\n' "$req_span" | $GREP -F 'Comment ratio run over every changed file')
        printf '%s' "$req_line" | $GREP -qF "or each is reported as a pre-authorized false positive — satisfied by the stop-for-the-user's-decision handoff in Failure Handling item 8" \
            || ta_bad="${ta_bad}## Requirements bullet missing the pre-authorized-false-positive escape clause; "
    fi
fi

# '## Failure Handling' span: '## Failure Handling' -> '## Execution Order is Critical'.
fh_span=$(awk '/^## Failure Handling/{f=1;next} f&&/^## Execution Order is Critical/{exit} f' "$VERIFY_DOC")
if [ -z "$fh_span" ]; then
    ta_bad="${ta_bad}## Failure Handling span not found; "
else
    n_fh_block=$(printf '%s\n' "$fh_span" | $GREP -oiF '`BLOCK`' | wc -l | tr -d ' ')
    if [ "$n_fh_block" -ne 1 ]; then
        ta_bad="${ta_bad}## Failure Handling span: '\`BLOCK\`' occurs $n_fh_block time(s), want exactly 1; "
    else
        fh_line=$(printf '%s\n' "$fh_span" | $GREP -F '`BLOCK`')
        # The stop-for-the-user's-decision clause is what the Requirements escape clause
        # above points at by name ("Failure Handling item 8") — dropping it here breaks that
        # pointer even if the Requirements literal itself survives.
        for lit in 'delete the body comments the code does not need' \
                   'give a bare suppression marker its reason' \
                   'do not edit the constants' \
                   "report it and stop for the user's decision"; do
            printf '%s' "$fh_line" | $GREP -qF "$lit" || ta_bad="${ta_bad}## Failure Handling item missing '$lit'; "
        done
    fi
fi

if [ -z "$ta_bad" ]; then
    pass "/verify's four comment-gate spans (linter discovery, step 9, Requirements, Failure Handling) each carry their pinned literals"
else
    fail "/verify's four comment-gate spans (linter discovery, step 9, Requirements, Failure Handling) each carry their pinned literals" "$ta_bad"
fi

echo "== T-b: agents/coder.md's Comments span carries the body-comment rule and the TODOs ticket qualification, with no second copy under either config root (mechanism-proportionality step 7) =="

# T-b: `### Comments` -> `### Linter Suppressions`, the section that follows it and carries
# adjacent flag vocabulary a loose whole-file match would otherwise accept. Occurrences, not
# lines, throughout. Reuses T1_ROOTS (already declared and directory-checked by the T1 block
# above, which this section runs after) rather than declaring a fresh root pair.
CODER_DOC="$CLAUDE/agents/coder.md"
tb_bad=""
# Declared unconditionally, not inside the span-found branch below — the absence-half scan
# further down needs it regardless of whether the span itself resolved, and referencing an
# unset variable under `set -u` would abort the whole suite rather than failing this one block.
rule_lit='Body comments are for the genuinely unusual.'
if [ "${T1_ROOTS+set}" != set ]; then
    tb_bad="T1_ROOTS is unset — T-b must run after the T1 block, which declares it; "
else
    comments_span=$(awk '/^### Comments/{f=1;next} f&&/^### Linter Suppressions/{exit} f' "$CODER_DOC")
    if [ -z "$comments_span" ]; then
        tb_bad="${tb_bad}### Comments span not found; "
    else
        n_rule=$(printf '%s\n' "$comments_span" | $GREP -oiF "$rule_lit" | wc -l | tr -d ' ')
        if [ "$n_rule" -ne 1 ]; then
            tb_bad="${tb_bad}body-comment rule occurs $n_rule time(s) in the Comments span, want exactly 1; "
        else
            rule_line=$(printf '%s\n' "$comments_span" | $GREP -F "$rule_lit")
            printf '%s' "$rule_line" | $GREP -qF 'body-comment lines against added code lines' \
                || tb_bad="${tb_bad}rule line missing 'body-comment lines against added code lines'; "
        fi

        n_todo=$(printf '%s\n' "$comments_span" | $GREP -oiF 'TODOs carrying a ticket reference' | wc -l | tr -d ' ')
        [ "$n_todo" -eq 1 ] || tb_bad="${tb_bad}'TODOs carrying a ticket reference' occurs $n_todo time(s) in the Comments span, want exactly 1; "
    fi

    # Absence half: the rule occurs in this one file and nowhere else under either config root —
    # mirrors T7's own absence-half pattern over the same T1_ROOTS pair, run unconditionally
    # (like T7's) rather than gated on the span checks above, with `2>/dev/null` covering a
    # non-directory root the loop below already flags.
    for r in "${T1_ROOTS[@]}"; do
        [ -d "$r" ] || tb_bad="${tb_bad}root '$r' is not a directory — the absence-half scan would run over nothing; "
    done
    rule_files=$($GREP -rliF "$rule_lit" "${T1_ROOTS[@]}" 2>/dev/null | sort -u)
    [ "$rule_files" = "$CODER_DOC" ] \
        || tb_bad="${tb_bad}body-comment rule found outside agents/coder.md: $(printf '%s' "$rule_files" | tr '\n' ' '); "
fi

if [ -z "$tb_bad" ]; then
    pass "agents/coder.md's Comments span carries the body-comment rule and the TODOs ticket qualification, with no second copy under either config root"
else
    fail "agents/coder.md's Comments span carries the body-comment rule and the TODOs ticket qualification, with no second copy under either config root" "$tb_bad"
fi

echo "== Command files: research.md and review-mr.md's shared Prior Context contract =="

# Seven assertions over the prose of two public command files. A missing anchor is a real
# content regression — the requirement text moved, was renamed, or was deleted — so each
# extraction's own failure becomes that row's failure message rather than a separate one.
RESEARCH_MD="$CLAUDE/commands/research.md"
REVIEW_MR_MD="$CLAUDE/commands/review-mr.md"

research_raw=$(extract-section "$RESEARCH_MD" "## Output" 2>&1)
research_status=$?
research_output=""
research_error=""
if [ "$research_status" -eq 0 ]; then research_output="$research_raw"; else research_error="$research_raw"; fi

step2b_raw=$(extract-section "$REVIEW_MR_MD" "### Step 2b" 2>&1)
step2b_status=$?
step2b_output=""
step2b_error=""
if [ "$step2b_status" -eq 0 ]; then step2b_output="$step2b_raw"; else step2b_error="$step2b_raw"; fi

step3b_raw=$(extract-section "$REVIEW_MR_MD" "### Step 3b" 2>&1)
step3b_status=$?
step3b_output=""
step3b_error=""
if [ "$step3b_status" -eq 0 ]; then step3b_output="$step3b_raw"; else step3b_error="$step3b_raw"; fi

prior_rows_value() {   # $1: extracted section text — the first integer following PRIOR_CONTEXT_ROWS
    printf '%s' "$1" | $GREP -oE 'PRIOR_CONTEXT_ROWS[^0-9]{1,20}[0-9]+' | $GREP -oE '[0-9]+$' | head -1
}

# Rows 1-6 branch on the captured exit status, not on emptiness: `extract-section` exits 0
# with an empty body for a real-but-empty section, and that case is not the same failure as
# a missing anchor — collapsing them under `[ -z "$output" ]` reported "extraction failed:"
# with a blank reason either way.
#
# Rows 1, 2, and 4 also bind their required tokens to one sentence rather than to the whole
# extracted section: a rewrite that keeps every required token but reverses what the
# sentence says (e.g. "paste the whole run, and drop nothing") previously stayed green,
# because co-occurrence anywhere in the section is not the same claim as one sentence making
# it. Each bound sentence is pulled out with its own `**Lead-in:**` marker in the command
# file and extracted here with `[^.]*\.`, which cannot cross the period into a neighboring
# sentence — so a token that legitimately recurs elsewhere in the same paragraph (row 4's
# "epic", row 1's "never") does not leak into the check.

# Row 1: a silently truncated slice reading as full coverage is the exact property §1 of
# the design faults the old digest for losing.
if [ "$research_status" -ne 0 ]; then
    fail "research.md's ## Output states the 'N of M shown' disclosure" "extraction failed (exit $research_status): $research_error"
elif [ -z "$research_output" ]; then
    fail "research.md's ## Output states the 'N of M shown' disclosure" "anchor found, section body is empty"
else
    third_line=$(printf '%s' "$research_output" | $GREP -oE '\*\*Third line:\*\*[^.]*\.' | head -1)
    if [ -z "$third_line" ]; then
        fail "research.md's ## Output states the 'N of M shown' disclosure" \
             "no '**Third line:**' sentence found in the extracted section"
    elif printf '%s' "$third_line" | $GREP -qF 'N of M shown' \
         && ! printf '%s' "$third_line" | $GREP -qiE 'is gone|no longer|retired|was '; then
        pass "research.md's ## Output states the 'N of M shown' disclosure"
    else
        fail "research.md's ## Output states the 'N of M shown' disclosure" "sentence: $third_line"
    fi
fi

# Row 2: pasting either producer heading closes the section early and everything after it
# escapes doc-metrics's skip — measured at four sections and ~816 words (design §5.2).
if [ "$research_status" -ne 0 ]; then
    fail "research.md's ## Output names ## Roadmap and ## Prior decisions as dropped" "extraction failed (exit $research_status): $research_error"
elif [ -z "$research_output" ]; then
    fail "research.md's ## Output names ## Roadmap and ## Prior decisions as dropped" "anchor found, section body is empty"
else
    dropped_sentence=$(printf '%s' "$research_output" | $GREP -oE '\*\*Dropped:\*\*[^.]*\.' | head -1)
    if [ -z "$dropped_sentence" ]; then
        fail "research.md's ## Output names ## Roadmap and ## Prior decisions as dropped" \
             "no '**Dropped:**' sentence found in the extracted section"
    elif printf '%s' "$dropped_sentence" | $GREP -qF '## Roadmap' \
         && printf '%s' "$dropped_sentence" | $GREP -qF '## Prior decisions' \
         && printf '%s' "$dropped_sentence" | $GREP -qiE '\bdropped\b' \
         && ! printf '%s' "$dropped_sentence" | $GREP -qiE '\b(not|never|nothing|no longer)\b'; then
        pass "research.md's ## Output names ## Roadmap and ## Prior decisions as dropped"
    else
        fail "research.md's ## Output names ## Roadmap and ## Prior decisions as dropped" "sentence: $dropped_sentence"
    fi
fi

# Row 3: without the shape gate, a projctl installed before this change returns the old
# digest at exit 0, and pasting it whole is the same escape as row 2 by a different route.
if [ "$research_status" -ne 0 ]; then
    fail "research.md's ## Output gates reduction on the five-column header row" "extraction failed (exit $research_status): $research_error"
elif [ -z "$research_output" ]; then
    fail "research.md's ## Output gates reduction on the five-column header row" "anchor found, section body is empty"
else
    gate_sentence=$(printf '%s' "$research_output" | $GREP -oE '\*\*Gate:\*\*[^.]*\.' | head -1)
    if [ -z "$gate_sentence" ]; then
        fail "research.md's ## Output gates reduction on the five-column header row" \
             "no '**Gate:**' sentence found in the extracted section"
    else
        missing_cols=""
        for col in score tier repo path heading; do
            printf '%s' "$gate_sentence" | $GREP -qF "\`$col\`" || missing_cols="$missing_cols $col"
        done
        # "only when" is the conditional itself, not just the word "gate" (which the lead-in
        # marker would otherwise supply for free) — a descriptive rewrite that drops the
        # gate keeps the column list and "header row" but has nothing to put here.
        if [ -z "$missing_cols" ] && printf '%s' "$gate_sentence" | $GREP -qi 'header row' \
           && printf '%s' "$gate_sentence" | $GREP -qF 'only when'; then
            pass "research.md's ## Output gates reduction on the five-column header row"
        else
            fail "research.md's ## Output gates reduction on the five-column header row" \
                 "missing column token(s):$missing_cols; or no 'header row'/'only when' phrase; sentence: $gate_sentence"
        fi
    fi
fi

# Row 4: the ticket body silently re-dropped is the defect this whole change exists to fix.
if [ "$step2b_status" -ne 0 ]; then
    fail "review-mr.md's ### Step 2b retains the ticket description verbatim" "extraction failed (exit $step2b_status): $step2b_error"
elif [ -z "$step2b_output" ]; then
    fail "review-mr.md's ### Step 2b retains the ticket description verbatim" "anchor found, section body is empty"
else
    retain_sentence=$(printf '%s' "$step2b_output" | $GREP -oE '\*\*Retained verbatim:\*\*[^.]*\.' | head -1)
    if [ -z "$retain_sentence" ]; then
        fail "review-mr.md's ### Step 2b retains the ticket description verbatim" \
             "no '**Retained verbatim:**' sentence found in the Step 2b section"
    elif printf '%s' "$retain_sentence" | $GREP -qiF "issue's description" \
         && printf '%s' "$retain_sentence" | $GREP -qi 'verbatim' \
         && ! printf '%s' "$retain_sentence" | $GREP -qiF 'epic'; then
        pass "review-mr.md's ### Step 2b retains the ticket description verbatim"
    else
        fail "review-mr.md's ### Step 2b retains the ticket description verbatim" "sentence: $retain_sentence"
    fi
fi

# Row 5: Codex runs with --ignore-user-config --ignore-rules, so the bundled review-request
# document is the only way the table reaches it — losing this silently drops the table for
# that reviewer alone, with nothing else in the suite able to notice. Requires a positive
# verb ("lands in" / "paste") on the same line as both tokens, not just their co-occurrence
# — "review-request" and "## Context" both survive a flip to "Do not copy ... into the
# review-request's ## Context section", so the verb and a bounded negation guard carry the
# check instead of the two nouns alone.
if [ "$step3b_status" -ne 0 ]; then
    fail "review-mr.md's ### Step 3b routes the table into the review-request's ## Context section" \
         "extraction failed (exit $step3b_status): $step3b_error"
elif [ -z "$step3b_output" ]; then
    fail "review-mr.md's ### Step 3b routes the table into the review-request's ## Context section" \
         "anchor found, section body is empty"
else
    context_line=$(printf '%s\n' "$step3b_output" | $GREP -F 'review-request' | $GREP -F '## Context')
    apos="'"
    neg_pattern="(do not|don${apos}t|never)[^.]*(land|paste|copy)"
    if [ -z "$context_line" ]; then
        fail "review-mr.md's ### Step 3b routes the table into the review-request's ## Context section" \
             "no single line names both 'review-request' and '## Context'"
    elif printf '%s' "$context_line" | $GREP -qiE 'lands in|paste' \
         && ! printf '%s' "$context_line" | $GREP -qiE "$neg_pattern"; then
        pass "review-mr.md's ### Step 3b routes the table into the review-request's ## Context section"
    else
        fail "review-mr.md's ### Step 3b routes the table into the review-request's ## Context section" \
             "line lacks a positive verb (lands in / paste), or a negation survives: $context_line"
    fi
fi

# Row 6: a repo-specific path in a public command file. The pre-commit hook's path-leak
# scan is the constraint's only other seam, and it catches a work-directory prefix, not a
# bare path segment — this line must name no path at all.
if [ "$step3b_status" -ne 0 ]; then
    fail "review-mr.md's ### Step 3b wiring instruction names no path" "extraction failed (exit $step3b_status): $step3b_error"
elif [ -z "$step3b_output" ]; then
    fail "review-mr.md's ### Step 3b wiring instruction names no path" "anchor found, section body is empty"
else
    ci_line=$(printf '%s\n' "$step3b_output" | $GREP -F 'what CI selects')
    if [ -z "$ci_line" ]; then
        fail "review-mr.md's ### Step 3b wiring instruction names no path" "no line contains 'what CI selects'"
    elif printf '%s' "$ci_line" | $GREP -qF '/'; then
        fail "review-mr.md's ### Step 3b wiring instruction names no path" "the 'what CI selects' line contains a '/': $ci_line"
    else
        pass "review-mr.md's ### Step 3b wiring instruction names no path"
    fi
fi

# Row 7: two consumers slicing at different bounds with nothing saying so. Both sides must
# extract successfully before comparing — two failed extractions would otherwise both read
# as empty and compare equal, passing while neither file states a bound.
research_rows=$(prior_rows_value "$research_output")
step3b_rows=$(prior_rows_value "$step3b_output")
if [ -z "$research_rows" ] || [ -z "$step3b_rows" ]; then
    fail "research.md and review-mr.md declare the same PRIOR_CONTEXT_ROWS value" \
         "research.md extracted '$research_rows', review-mr.md extracted '$step3b_rows' — one or both are empty"
elif [ "$research_rows" = "$step3b_rows" ]; then
    pass "research.md and review-mr.md declare the same PRIOR_CONTEXT_ROWS value ($research_rows)"
else
    fail "research.md and review-mr.md declare the same PRIOR_CONTEXT_ROWS value" \
         "research.md=$research_rows review-mr.md=$step3b_rows"
fi

# Row 8: a consumer that omits --limit reads the whole unbounded run while still declaring a
# 40-row bound, so the declared bound and the rows pasted diverge silently. Both commands
# must pass --limit with PRIOR_CONTEXT_ROWS as its value.
limit_missing=""
$GREP -qF -- 'search docs "<query>" --limit <PRIOR_CONTEXT_ROWS>' "$RESEARCH_MD" || limit_missing="$limit_missing research.md"
$GREP -qF -- 'search docs "<query>" --limit <PRIOR_CONTEXT_ROWS>' "$REVIEW_MR_MD" || limit_missing="$limit_missing review-mr.md"
if [ -z "$limit_missing" ]; then
    pass "research.md and review-mr.md pass --limit <PRIOR_CONTEXT_ROWS> to search docs"
else
    fail "research.md and review-mr.md pass --limit <PRIOR_CONTEXT_ROWS> to search docs" \
         "missing in:$limit_missing"
fi

# Every agent that takes outside content points at the one place the rule lives. The
# fragment is the single source; an agent file rewritten without the pointer loses the
# rule silently, which is the drift this pins.
uc_fragment="$CLAUDE/skills/workflows/untrusted-content/SKILL.md"
uc_missing=""
for uc_agent in "$CLAUDE"/agents/*.md; do
    $GREP -qF 'untrusted-content/SKILL.md' "$uc_agent" || uc_missing="$uc_missing $(basename "$uc_agent")"
done
if [ ! -s "$uc_fragment" ]; then
    fail "every agent points at the untrusted-content fragment" \
         "the fragment itself is missing or empty at skills/workflows/untrusted-content/SKILL.md"
elif [ -n "$uc_missing" ]; then
    fail "every agent points at the untrusted-content fragment" \
         "no pointer in:$uc_missing"
else
    pass "every agent points at the untrusted-content fragment"
fi

echo "== Command files: review-mr.md's cut gate =="

# Observed 2026-10-13: a real /review-mr run printed "1 cosmetic, 0 theoretical", skipped the cut
# question, and ended the turn with "Next: decide whether to cut" — so Steps 7 and 8 never ran either.
# Root cause was a firing condition nobody stated: the question reads absurd at 0/0, so a run infers a
# skip threshold and 1/0 falls under it. These properties keep that closed, all in Step 6. The two
# count-routing checks are deliberately both kept: the positive pin catches a reworded re-add of the
# counts, the negative one catches a verbatim revert, and each survives the mutant the other kills.
CUT_SECTION=$(extract-section "$CLAUDE/commands/review-mr.md" '### Step 6' 2>/dev/null)
cut_bad=""
if [ -z "$CUT_SECTION" ]; then
    cut_bad="review-mr.md Step 6 did not extract; "
else
    printf '%s\n' "$CUT_SECTION" | $GREP -qF 'N + M ≥ 1' \
        || cut_bad="${cut_bad}Step 6 states no firing condition for the cut question (expected the literal 'N + M ≥ 1') — a run infers a threshold and skips at 1/0; "
    printf '%s\n' "$CUT_SECTION" | $GREP -qF '0 cosmetic, 0 theoretical' \
        || cut_bad="${cut_bad}Step 6 names no zero-count exception (expected the literal '0 cosmetic, 0 theoretical'), which is what makes the firing condition inferable rather than stated; "
    # Subject-bound: a generic "in the turn that reaches this step" satisfies a loose pin even with the
    # ask obligation moved onto something else, which was a surviving mutant of the first version.
    printf '%s\n' "$CUT_SECTION" | $GREP -qF 'Ask in the turn that reaches' \
        || cut_bad="${cut_bad}Step 6 no longer binds the same-turn obligation to the ask (expected 'Ask in the turn that reaches'); "
    printf '%s\n' "$CUT_SECTION" | $GREP -qF 'printed by the cut question below and nowhere else' \
        || cut_bad="${cut_bad}Step 6 no longer routes the cosmetic/theoretical counts to the question alone, so showing them stops implying asking; "
    printf '%s\n' "$CUT_SECTION" | $GREP -qF 'then the `cosmetic` and `theoretical` counts' \
        && cut_bad="${cut_bad}Step 6's display list prints the counts again, so showing them no longer implies asking; "
fi

if [ -z "$cut_bad" ]; then
    pass "/review-mr's cut gate keeps its firing condition, zero-count exception, same-turn ask obligation, and single print site for the counts"
else
    fail "/review-mr's cut gate keeps its firing condition, zero-count exception, same-turn ask obligation, and single print site for the counts" "$cut_bad"
fi

echo "== In-command step execution: the surviving turn-binding pin =="

# Observed 2026-11-18: a review command's adjudication stage was announced in prose with no
# agents launched. The compensating control was originally three site-scoped pins — this one,
# plus one at fix-loop-round/SKILL.md's below-cap re-entry and one at round-verdict/SKILL.md's
# below-cap converse. bounded-correction deleted fix-loop-round/SKILL.md outright (pin 2's
# subject) and removed the below-cap route round-verdict/SKILL.md described (pin 3's referent),
# since both routes they guarded are gone — keeping either as a
# prohibition against reintroducing a route that no longer exists would pin a rule with no
# subject, which fix-pass/SKILL.md's own reach-for-deletion table classifies as an unsupported
# claim. Pin 1 is what survives: the adjudication section's own launch verb ("Launch") bound to the turn that reaches
# it, plus the companion clause naming the two no-launch routes.
tbs_bad=""

# The literal must also occur exactly once in its own extracted section (a same-section decoy
# copy stays invisible under a bare -qF match) and resolve to no second copy under either
# config root; FR-2's own carve-out is pinned separately, since it is a scope clause with no
# verb of its own to count.
TBS_ADJ_LIT='Launch both adjudicators in the turn that reaches this section'
TBS_FR2_LIT='An empty unresolved set and an unresolved required path are the only two routes out of §5 without adjudicators'
# The clause whose misreading caused a prior observed failure: authorship independence gates
# the pass's launch, not only how its verdict is recorded. That makes it a one-literal pin, so
# it lands here rather than as a new block: this is the already-extracted adjudication section
# the pin belongs inside.
TBS_AUTH_LIT='Authorship independence governs how a verdict is **recorded**, never whether the pass **runs**.'

# Branch on the captured exit status, not emptiness — rows 1-6 above use the same idiom: a
# renamed anchor (exit 1) and a real-but-empty section (exit 0) are different failures.
tbs_adj_raw=$(extract-section "$CLAUDE/skills/domains/quality-attributes/references/consensus-review-protocol.md" '## 5. Two agents adjudicate, once' 2>&1)
tbs_adj_status=$?
if [ "$tbs_adj_status" -ne 0 ]; then
    tbs_bad="${tbs_bad}consensus-review-protocol.md §5 did not extract (exit $tbs_adj_status): $tbs_adj_raw; "
elif [ -z "$tbs_adj_raw" ]; then
    tbs_bad="${tbs_bad}consensus-review-protocol.md §5 anchor found, section body is empty; "
else
    tbs_adj_n=$(printf '%s\n' "$tbs_adj_raw" | $GREP -oF "$TBS_ADJ_LIT" | wc -l | tr -d ' ')
    [ "$tbs_adj_n" -eq 1 ] \
        || tbs_bad="${tbs_bad}§5's launch-binding sentence occurs $tbs_adj_n time(s) in its own section, want exactly 1 (expected '$TBS_ADJ_LIT'); "

    # FR-2's companion clause, pinned separately so deleting only this clause still reds the block.
    printf '%s\n' "$tbs_adj_raw" | $GREP -qF "$TBS_FR2_LIT" \
        || tbs_bad="${tbs_bad}§5 does not name the two no-launch routes FR-2 requires (expected '$TBS_FR2_LIT'); "

    # M1: the authorship-independence clause, pinned the same way as the launch-binding
    # sentence above — exactly once in its own section, so a decoy copy elsewhere in that section stays
    # invisible under a bare -qF match.
    tbs_auth_n=$(printf '%s\n' "$tbs_adj_raw" | $GREP -oF "$TBS_AUTH_LIT" | wc -l | tr -d ' ')
    [ "$tbs_auth_n" -eq 1 ] \
        || tbs_bad="${tbs_bad}§5's authorship-independence clause occurs $tbs_auth_n time(s) in its own section, want exactly 1 (expected '$TBS_AUTH_LIT'); "
fi

# Absence half: the literal resolves to only the one file that states it under either config
# root, so a divergent duplicate elsewhere also reds this block. F5-style positive control
# (see T1/T7 above).
if [ "${T1_ROOTS+set}" = set ]; then
    n_tbs_scanned=$(find "${T1_ROOTS[@]}" -type f -name '*.md' 2>/dev/null | wc -l | tr -d ' ')
    if [ "$n_tbs_scanned" -eq 0 ]; then
        tbs_bad="${tbs_bad}0 Markdown files found under the config roots — the absence-half scan ran over nothing; "
    else
        tbs_adj_files=$($GREP -rliF "$TBS_ADJ_LIT" "${T1_ROOTS[@]}" 2>/dev/null | sort -u)
        [ "$tbs_adj_files" = "$CLAUDE/skills/domains/quality-attributes/references/consensus-review-protocol.md" ] \
            || tbs_bad="${tbs_bad}§5's launch-binding sentence resolves outside consensus-review-protocol.md: $(printf '%s' "$tbs_adj_files" | tr '\n' ' '); "
        # M1's own absence half, same shape: no divergent copy of the authorship clause
        # elsewhere under either config root.
        tbs_auth_files=$($GREP -rliF "$TBS_AUTH_LIT" "${T1_ROOTS[@]}" 2>/dev/null | sort -u)
        [ "$tbs_auth_files" = "$CLAUDE/skills/domains/quality-attributes/references/consensus-review-protocol.md" ] \
            || tbs_bad="${tbs_bad}§5's authorship-independence clause resolves outside consensus-review-protocol.md: $(printf '%s' "$tbs_auth_files" | tr '\n' ' '); "
    fi
else
    tbs_bad="${tbs_bad}T1_ROOTS is unset — the absence-half scan cannot run; "
fi

TBS_MSG="§5's adjudicator launch is bound to its own verb in the turn that reaches it, §5 also names the two no-launch routes and the authorship-independence clause, and each literal occurs exactly once in its own section and resolves to exactly one file under either config root"
if [ -z "$tbs_bad" ]; then
    pass "$TBS_MSG"
else
    fail "$TBS_MSG" "$tbs_bad"
fi

echo "== Command files: fix-mr.md's fetch/diff/placeholder shell text =="

# fix-mr.md is Markdown an agent reads, not a script a harness runs, so a regression in its
# shell text stays invisible until someone reads the right paragraph. These four give it a surface.
FIXMR="$CLAUDE/commands/fix-mr.md"
FIXMR_FETCH_CMD_COUNT=3      # Step 3a + Step 4a + Step 5b's guard block — bump when fix-mr.md gains or loses a fetch call
FIXMR_FORCED_REFSPEC_COUNT=5 # forced refspecs across those three lines — 2 + 2 + 1
FIXMR_TARGET_REFSPEC_COUNT=2 # of those, the ones naming <target_branch>; Step 5b's guard fetch names only <source_branch>
FIXMR_SHELL_BLOCK_COUNT=10   # ```bash/```sh/```shell fenced blocks in fix-mr.md — bump likewise

# Shared scope-limiters: confine every scan below to fix-mr.md's own fenced/inline shell text, never the whole file.
fixmr_fenced_lines() {   # emits only lines inside a ```bash/```sh/```shell fenced block
    awk '/^```(bash|sh|shell)/{f=1;next} /^```$/{f=0;next} f' "$FIXMR"
}
fixmr_full_block_containing() {   # $1: marker string; emits the first fenced block's full body containing it
    awk -v marker="$1" '
      /^```(bash|sh|shell)/ { buf=""; instream=1; next }
      /^```$/ { if (instream && index(buf, marker)) { printf "%s", buf; exit } instream=0; next }
      instream { buf = buf $0 "\n" }
    ' "$FIXMR"
}
fixmr_unsafe_placeholder() {   # emits lines carrying a <placeholder> outside single quotes/a comment
    awk '
      {
        in_dq=0; in_sq=0; hit=0
        n=length($0)
        for (i=1; i<=n; i++) {
          c=substr($0,i,1)
          if (!in_sq && c=="\"")   { in_dq = !in_dq; continue }
          if (!in_dq && c=="\047") { in_sq = !in_sq; continue }
          if (!in_sq && !in_dq && c=="#") { break }
          if (!in_sq && c=="<") {
            rest=substr($0,i)
            if (match(rest, /^<[A-Za-z0-9_-]+>/)) { hit=1 }
          }
        }
        if (hit) print
      }
    '
}

# 1: an unforced or name-swapped refspec breaks or misdirects the merge-base; scoped to fenced
# COMMAND lines. Arity is now per-line, since the new guard fetch names one branch, not two.
fetch_cmd_lines=$(fixmr_fenced_lines | $GREP -F 'git fetch origin' | $GREP -v '^[[:space:]]*echo ')
n_fetch_cmd=$(printf '%s\n' "$fetch_cmd_lines" | $GREP -c . || true)
unforced=$(printf '%s\n' "$fetch_cmd_lines" | $GREP -oE '[^+]<[A-Za-z_]+>:refs/remotes/origin/<[A-Za-z_]+>' || true)
forced_all=$(printf '%s\n' "$fetch_cmd_lines" | $GREP -oE '\+<[A-Za-z_]+>:refs/remotes/origin/<[A-Za-z_]+>' || true)
n_forced_total=$(printf '%s\n' "$forced_all" | $GREP -c . || true)
mismatched=$(printf '%s\n' "$forced_all" | $GREP -vE '^\+<([A-Za-z_]+)>:refs/remotes/origin/<\1>$' || true)
# Totals, not a per-line expectation derived from the line under test. Deriving `want` from
# whether the line already mentions <target_branch> is self-referential: deleting that refspec
# makes the line self-consistent at one, so the check passes on the corpus it should reject.
n_target_refspec=$(printf '%s\n' "$forced_all" | $GREP -cF '+<target_branch>:refs/remotes/origin/<target_branch>' || true)
arity_bad=""
[ "$n_forced_total" -eq "$FIXMR_FORCED_REFSPEC_COUNT" ] \
    || arity_bad="${arity_bad}expected $FIXMR_FORCED_REFSPEC_COUNT forced refspec(s) across all fetch lines, found $n_forced_total; "
[ "$n_target_refspec" -eq "$FIXMR_TARGET_REFSPEC_COUNT" ] \
    || arity_bad="${arity_bad}expected $FIXMR_TARGET_REFSPEC_COUNT '+<target_branch>:refs/remotes/origin/<target_branch>' refspec(s), found $n_target_refspec; "
if [ "$n_fetch_cmd" -ne "$FIXMR_FETCH_CMD_COUNT" ]; then
    fail "fix-mr.md has $FIXMR_FETCH_CMD_COUNT 'git fetch origin' command line(s), each refspec forced with a leading + and its source/destination names matching" \
         "found $n_fetch_cmd command line(s) — extraction drifted from the expected literal"
elif [ -n "$unforced" ]; then
    fail "fix-mr.md has $FIXMR_FETCH_CMD_COUNT 'git fetch origin' command line(s), each refspec forced with a leading + and its source/destination names matching" \
         "unforced refspec(s): $(printf '%s' "$unforced" | tr '\n' ' ')"
elif [ -n "$arity_bad" ]; then
    fail "fix-mr.md has $FIXMR_FETCH_CMD_COUNT 'git fetch origin' command line(s), each refspec forced with a leading + and its source/destination names matching" \
         "$arity_bad"
elif [ -n "$mismatched" ]; then
    fail "fix-mr.md has $FIXMR_FETCH_CMD_COUNT 'git fetch origin' command line(s), each refspec forced with a leading + and its source/destination names matching" \
         "refspec(s) with swapped source/destination placeholder names: $(printf '%s' "$mismatched" | tr '\n' ' ')"
else
    pass "fix-mr.md's $FIXMR_FETCH_CMD_COUNT 'git fetch origin' command line(s) carry $n_forced_total forced refspecs total, each line matching its own expected arity, none unforced, none with swapped names"
fi

# 2: --enable=check-unassigned-uppercase catches an ALL-CAPS var like BATCH that shellcheck's 0.9.0
# default otherwise presumes is an env var; SC2154 stays suppressed for a -z/-n-only use.
blocks_dir=$(mktemp -d) && [ -d "$blocks_dir" ] || blocks_dir=""
if [ -z "$blocks_dir" ]; then
    fail "fix-mr.md has $FIXMR_SHELL_BLOCK_COUNT fenced shell block(s), each clean under shellcheck -s bash" \
         "mktemp -d failed to create a scratch directory"
else
    awk -v dir="$blocks_dir" '
      /^```(bash|sh|shell)/ { n++; f=dir "/" n; print "" > f; next }
      /^```$/    { if (f) { close(f); f="" } ; next }
      f          { print >> f }
    ' "$FIXMR"
    n_blocks=$(find "$blocks_dir" -type f | wc -l)
    bad=""
    for blk in "$blocks_dir"/*; do
        [ -f "$blk" ] || continue
        sc_out=$(shellcheck -s bash --enable=check-unassigned-uppercase "$blk" 2>&1) || bad="$bad$(basename "$blk"): $sc_out\n"
    done
    rm -rf "$blocks_dir"
    if [ "$n_blocks" -ne "$FIXMR_SHELL_BLOCK_COUNT" ]; then
        fail "fix-mr.md has $FIXMR_SHELL_BLOCK_COUNT fenced shell block(s), each clean under shellcheck -s bash" \
             "found $n_blocks block(s) — extraction drifted from the expected literal"
    elif [ -n "$bad" ]; then
        fail "fix-mr.md has $FIXMR_SHELL_BLOCK_COUNT fenced shell block(s), each clean under shellcheck -s bash" "$(printf "%b" "$bad")"
    else
        pass "all $FIXMR_SHELL_BLOCK_COUNT fenced shell block(s) in fix-mr.md are clean under shellcheck -s bash"
    fi
fi

# 3: shell state does not cross a fence, so each block must keep its own branch, guard, and echo.
step3a_block=$(fixmr_full_block_containing 'Lens A: failed')
step3b_block=$(fixmr_full_block_containing 'review-pack.sh')
step4a_block=$(fixmr_full_block_containing 'flag: unavailable')
bad=""
if [ -z "$step3a_block" ]; then
    bad="${bad}Step 3a's block (containing 'Lens A: failed') not found — extraction broken; "
else
    printf '%s\n' "$step3a_block" | $GREP -qE '^if ! git fetch' \
        || bad="${bad}Step 3a's fetch is no longer branched on (missing leading 'if !'); "
    printf '%s\n' "$step3a_block" | $GREP -qE '^[[:space:]]*base=\$\(git merge-base' \
        || bad="${bad}Step 3a's block no longer assigns \$base; "
    printf '%s\n' "$step3a_block" | $GREP -qF -- '-z "$base"' \
        || bad="${bad}Step 3a's block assigns \$base but its -z \"\$base\" guard is gone; "
    n_stdout_echo=$(printf '%s\n' "$step3a_block" | $GREP -E '^[[:space:]]*echo ' | $GREP -v '>&2' | $GREP -c . || true)
    if [ "$n_stdout_echo" -ne 1 ]; then
        bad="${bad}Step 3a's block prints $n_stdout_echo value(s) to stdout via echo, expected exactly 1; "
    else
        printf '%s\n' "$step3a_block" | $GREP -qE '^[[:space:]]*echo "\$base"[[:space:]]*$' \
            || bad="${bad}Step 3a's block prints exactly one value to stdout but it is not \$base; "
    fi
fi
if [ -z "$step3b_block" ]; then
    bad="${bad}Step 3b's block (containing 'review-pack.sh') not found — extraction broken; "
else
    printf '%s\n' "$step3b_block" | $GREP -qE '^if ! git diff' \
        || bad="${bad}Step 3b's git diff is no longer branched on (missing leading 'if !'); "
    printf '%s\n' "$step3b_block" | $GREP -qE '^elif ! bash .*review-pack\.sh' \
        || bad="${bad}Step 3b's packer is no longer invoked in an arm branching on its exit status; "

    # M3: the invocation names the installed location; resolve it under the shipped
    # location, mirroring the comment-gate.sh check above.
    invoked_packer=$(printf '%s\n' "$step3b_block" | $GREP -oE '[^[:space:]]*review-pack\.sh' | head -1)
    if [ -z "$invoked_packer" ]; then
        bad="${bad}Step 3b's block: could not extract the invoked packer path; "
    else
        resolved_packer="$CLAUDE/scripts/$(basename "$invoked_packer")"
        [ -f "$resolved_packer" ] \
            || bad="${bad}invoked packer path '$invoked_packer' does not resolve under platforms/claude/scripts/ (looked for $resolved_packer); "
    fi
fi
if [ -z "$step4a_block" ]; then
    bad="${bad}Step 4a's block (containing 'flag: unavailable') not found — extraction broken; "
else
    printf '%s\n' "$step4a_block" | $GREP -qE '^[[:space:]]*base=\$\(git merge-base' \
        || bad="${bad}Step 4a's block reads \$base but no longer assigns it — it must re-derive its own merge-base; "
    printf '%s\n' "$step4a_block" | $GREP -qF -- '-z "$base"' \
        || bad="${bad}Step 4a's block assigns \$base but its -z \"\$base\" guard is gone; "
fi
if [ -z "$bad" ]; then
    pass "Step 3a branches on its fetch and echoes its guarded \$base exactly once, Step 3b's git diff is branched on with a leading 'if !' and the packer is invoked in an arm branching on its exit status, and Step 4a re-derives and guards its own \$base"
else
    fail "Step 3a branches on its fetch and echoes its guarded \$base exactly once, Step 3b's git diff is branched on with a leading 'if !' and the packer is invoked in an arm branching on its exit status, and Step 4a re-derives and guards its own \$base" "$bad"
fi

# 4: single quotes are required at every real point of use, not inside a comment, including Step 1a's shell use outside any fence.
placeholder_unsafe_hits=$(fixmr_fenced_lines | fixmr_unsafe_placeholder)
n_bash_blocks=$($GREP -cE '^```(bash|sh|shell)' "$FIXMR" || true)
step1a_line=$($GREP -m1 -F '**1a. One load.**' "$FIXMR")
step1a_span=$(printf '%s' "$step1a_line" | $GREP -oE '`[^`]*`' | head -1 | tr -d '`')
step1a_unsafe=$(printf '%s\n' "$step1a_span" | fixmr_unsafe_placeholder)
if [ "$n_bash_blocks" -ne "$FIXMR_SHELL_BLOCK_COUNT" ]; then
    fail "fix-mr.md has $FIXMR_SHELL_BLOCK_COUNT fenced shell block(s), no placeholder outside single quotes in any, plus Step 1a's inline command" \
         "found $n_bash_blocks block(s) — extraction drifted from the expected literal"
elif [ -z "$step1a_span" ]; then
    fail "fix-mr.md has $FIXMR_SHELL_BLOCK_COUNT fenced shell block(s), no placeholder outside single quotes in any, plus Step 1a's inline command" \
         "Step 1a's inline projctl command span was not found — extraction broken"
elif [ -n "$placeholder_unsafe_hits" ] || [ -n "$step1a_unsafe" ]; then
    fail "fix-mr.md has $FIXMR_SHELL_BLOCK_COUNT fenced shell block(s), no placeholder outside single quotes in any, plus Step 1a's inline command" \
         "fenced block(s): $placeholder_unsafe_hits Step 1a: $step1a_unsafe"
else
    pass "all $FIXMR_SHELL_BLOCK_COUNT fenced shell block(s) in fix-mr.md, plus Step 1a's inline projctl command, keep every placeholder single-quoted at its point of use"
fi

# 5: an unpaired or missing exit branch lets the extractor's error text reach a lens as a
# sanctioned decision; a deleted guard, stop, empty-body arm or re-emission is silent.
record_block=$(fixmr_full_block_containing 'record: absent')
bad=""
if [ -z "$record_block" ]; then
    bad="the block containing 'record: absent' was not found — extraction broken"
else
    n_calls=$(printf '%s\n' "$record_block" | $GREP -Fc 'extract-section "$design_doc"' || true)
    n_rc_checks=$(printf '%s\n' "$record_block" | $GREP -cE '^[[:space:]]*if \[ "\$sec[0-9]+_rc" -ne 0 \]; then' || true)
    n_guard=$(printf '%s\n' "$record_block" | $GREP -Fc 'command -v extract-section' || true)
    n_stop=$(printf '%s\n' "$record_block" | $GREP -cE '\[ "\$n_extracted" -eq 0 \]' || true)
    n_empty_arms=$(printf '%s\n' "$record_block" | $GREP -cE '^[[:space:]]*elif \[ -z "\$sec[0-9]+" \]; then' || true)
    n_reemits=$(printf '%s\n' "$record_block" | $GREP -Fc 'record="$record## ' || true)
    [ "$n_calls" -eq 4 ] || bad="${bad}found $n_calls extract-section invocation(s), expected 4; "
    [ "$n_rc_checks" -eq 4 ] || bad="${bad}found $n_rc_checks exit-status branch(es), expected 4; "
    [ "$n_guard" -eq 1 ] || bad="${bad}found $n_guard 'command -v extract-section' guard(s), expected exactly 1; "
    [ "$n_stop" -eq 1 ] || bad="${bad}found $n_stop 'n_extracted -eq 0' stop branch(es), expected exactly 1; "
    [ "$n_empty_arms" -eq 4 ] || bad="${bad}found $n_empty_arms empty-body arm(s), expected 4; "
    [ "$n_reemits" -eq 4 ] || bad="${bad}found $n_reemits anchor re-emission(s), expected 4; "

    # N is derived, not hardcoded, so the row survives a section-set change; adjacency is what
    # an inserted line or a swapped rc variable break.
    n_sections=0
    unpaired=""
    while IFS= read -r sec_n; do
        [ -n "$sec_n" ] || continue
        n_sections=$((n_sections + 1))
        capture_pat='^[[:space:]]*sec'"${sec_n}"'=\$\(extract-section'
        rc_pat='^[[:space:]]*sec'"${sec_n}"'_rc=\$\?[[:space:]]*$'
        if_pat='^[[:space:]]*if \[ "\$sec'"${sec_n}"'_rc" -ne 0 \]; then'
        next_line=$(printf '%s\n' "$record_block" | $GREP -A1 -E "$capture_pat" | tail -1)
        printf '%s' "$next_line" | $GREP -qE "$rc_pat" \
            || unpaired="${unpaired}sec${sec_n}_rc=\$? does not immediately follow sec${sec_n}=\$(extract-section...); "
        $GREP -qE "$if_pat" <<< "$record_block" \
            || unpaired="${unpaired}no 'if [ \"\$sec${sec_n}_rc\" -ne 0 ]' branch bound to sec${sec_n}; "
    done < <(printf '%s\n' "$record_block" | $GREP -oE 'sec[0-9]+=\$\(extract-section' | $GREP -oE '[0-9]+')
    [ "$n_sections" -eq 4 ] || bad="${bad}derived $n_sections section number(s) from secN=\$(extract-section lines, expected 4; "
    [ -n "$unpaired" ] && bad="${bad}$unpaired"
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's record block carries four extract-section invocations, each branched on its own exit status and paired to its own section, plus the preflight guard, the all-missing stop, the four empty-body arms, and the four anchor re-emissions"
else
    fail "fix-mr.md's record block carries four extract-section invocations, each branched on its own exit status and paired to its own section, plus the preflight guard, the all-missing stop, the four empty-body arms, and the four anchor re-emissions" "$bad"
fi

# Hoisted once — rows 6, 7, 9, and 13-18 below all read one of these four extracted bodies;
# one extraction each avoids repeated subprocess calls to the same sections.
step3_body=$(extract-section "$FIXMR" '### Step 3: Quorum' 2>/dev/null)
step4_body=$(extract-section "$FIXMR" '### Step 4: Approval Gate' 2>/dev/null)
step5_body=$(extract-section "$FIXMR" '### Step 5: Fix Chain' 2>/dev/null)
step6_body=$(extract-section "$FIXMR" '### Step 6: Post' 2>/dev/null)

# 6: the span stops at the next bold lead-in because the whole paragraph is one line and names
# the tool downstream, so a whole-line grep passes even with the Preflight mention rewritten away.
bad=""
if [ -z "$step3_body" ]; then
    bad="extract-section found no '### Step 3: Quorum' body in fix-mr.md — extraction broken"
else
    preflight_span=$(printf '%s\n' "$step3_body" \
        | $GREP -oE '\*\*Preflight:\*\*.*\*\*No sections:\*\*' | sed -E 's/\*\*No sections:\*\*$//')
    if [ -z "$preflight_span" ]; then
        bad="${bad}no '**Preflight:**' span found ahead of the next bold lead-in; "
    else
        printf '%s' "$preflight_span" | $GREP -qF 'extract-section' \
            || bad="${bad}'**Preflight:**' span does not name extract-section within its own bound; "
    fi
    printf '%s\n' "$step3_body" | $GREP -F '**No sections:**' >/dev/null \
        || bad="${bad}no '**No sections:**' lead-in found; "
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md Step 3's extracted body carries both record run-stopping arms (**Preflight:**, **No sections:**), each under its own lead-in"
else
    fail "fix-mr.md Step 3's extracted body carries both record run-stopping arms, each under its own lead-in" "$bad"
fi

# H3: the packed file must actually be routed to Lens A's dispatch — a producer with no
# consumer sentence leaves the lens grading whatever it was given before.
bad=""
if [ -z "$step3_body" ]; then
    bad="extract-section found no '### Step 3: Quorum' body in fix-mr.md — extraction broken"
else
    dispatch_line=$(printf '%s\n' "$step3_body" | $GREP -F '$packed_path' | $GREP -F 'short read')
    [ -n "$dispatch_line" ] \
        || bad="Step 3's body has no sentence naming \$packed_path and requiring a short-read report for Lens A"
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md Step 3's body routes \$packed_path and the printed lines count to Lens A's dispatch, with a short-read report instead of a vote"
else
    fail "fix-mr.md Step 3's body routes \$packed_path and the printed lines count to Lens A's dispatch, with a short-read report instead of a vote" "$bad"
fi

# 7: scoped to Step 4's own body and count-checked to exactly one match — a decoy earlier in the
# file, or a superseded line planted earlier in the same body, must not survive unchecked.
bad=""
if [ -z "$step4_body" ]; then
    bad="extract-section found no '### Step 4: Approval Gate' body in fix-mr.md — extraction broken"
else
    n_authority_lines=$(printf '%s\n' "$step4_body" | $GREP -cF '**Authority held:**')
    authority_line=$($GREP -m1 -F '**Authority held:**' <<< "$step4_body")
    if [ "$n_authority_lines" -ne 1 ]; then
        bad="found $n_authority_lines '**Authority held:**' line(s) within Step 4's extracted body, want exactly 1"
    else
        printf '%s' "$authority_line" | $GREP -qF 'the whole document' || bad="${bad}does not name 'the whole document'; "
        printf '%s' "$authority_line" | $GREP -qF 'the record' || bad="${bad}does not name 'the record'; "
        printf '%s' "$authority_line" | $GREP -qF 'record: absent' || bad="${bad}does not name 'record: absent'; "
        printf '%s' "$authority_line" | $GREP -qF 'real' || bad="${bad}does not name 'real'; "
        printf '%s' "$authority_line" | $GREP -qF 'by-design' || bad="${bad}does not name 'by-design'; "
        printf '%s' "$authority_line" | $GREP -qF 'Decision:' || bad="${bad}does not name the cited 'Decision:' clause; "
    fi
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's Step 4 **Authority held:** span names all three authority values (the whole document, the record, record: absent) and, for a real or by-design label, its cited Decision:, scoped to Step 4's own body"
else
    fail "fix-mr.md's Step 4 **Authority held:** span names all three authority values and the cited Decision:, scoped to Step 4's own body" "$bad"
fi

# 8: the only row that fails from the far side — a renamed template heading or an anchor typo
# silently drops that section from every record the command builds.
DESIGN_TEMPLATE="$CLAUDE/skills/workflows/planning/DESIGN-TEMPLATE.md"
record_anchors=$(printf '%s\n' "$record_block" \
    | $GREP -oE 'extract-section "\$design_doc" .[^'"'"']+.' \
    | sed -E "s/^extract-section \"\\\$design_doc\" '//; s/'\$//" | sort -u)
n_anchors=$(printf '%s\n' "$record_anchors" | $GREP -c . || true)
expected_anchors=$(printf '%s\n' \
    '## 2. Goals and Non-Goals' \
    '## 3. Implementation Context' \
    '## 4. Architecture Overview' \
    '## 7. Trade-offs and Alternatives' | sort -u)
bad=""
if [ "$n_anchors" -eq 0 ]; then
    bad="no anchor literals extracted from the record block — extraction broken"
elif [ "$record_anchors" != "$expected_anchors" ]; then
    bad="anchor set mismatch: $(diff <(printf '%s\n' "$expected_anchors") <(printf '%s\n' "$record_anchors") | tr '\n' ' ')"
else
    while IFS= read -r anchor; do
        [ -n "$anchor" ] || continue
        extract-section "$DESIGN_TEMPLATE" "$anchor" >/dev/null 2>&1 \
            || bad="${bad}extract-section exited nonzero for '$anchor' against DESIGN-TEMPLATE.md; "
    done <<EOF
$record_anchors
EOF
fi
if [ -z "$bad" ]; then
    pass "the record block's four anchor literals equal DESIGN-TEMPLATE.md's §2/§3/§4/§7 headings and each resolves with the real extractor"
else
    fail "the record block's four anchor literals equal DESIGN-TEMPLATE.md's §2/§3/§4/§7 headings and each resolves with the real extractor" "$bad"
fi

# 9: scoped to Step 3's body so a decoy figure cannot satisfy it by co-occurrence, and the figure
# is one anchored token — separate "25" and "30" checks both pass against "~250-300 words".
word_bound_line=$($GREP -m1 -F '**Word bound.**' <<< "$step3_body")
bad=""
if [ -z "$step3_body" ]; then
    bad="extract-section found no '### Step 3: Quorum' body in fix-mr.md — extraction broken"
elif [ -z "$word_bound_line" ]; then
    bad="no '**Word bound.**' lead-in found inside Step 3's body"
else
    printf '%s' "$word_bound_line" | $GREP -qE '~?25(–|-)30 words' \
        || bad="${bad}the word-bound line does not carry an anchored ~25-30 words figure: $word_bound_line; "
    printf '%s' "$word_bound_line" | $GREP -qF 'real' || bad="${bad}the word-bound line does not name a 'real' reply; "
    printf '%s' "$word_bound_line" | $GREP -qF 'by-design' || bad="${bad}the word-bound line does not name a 'by-design' reply; "
    printf '%s' "$word_bound_line" | $GREP -qF 'refuted' || bad="${bad}the word-bound line does not name a 'refuted' reply; "
    printf '%s' "$word_bound_line" | $GREP -qF 'by-design` + `propose`' \
        || bad="${bad}the word-bound line does not name the by-design + propose class — it may have been dropped, or widened to every propose reply; "
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md Step 3e states a ~25-30 word bound for a real reply's first sentence, a by-design reply, a refuted reply, and a by-design + propose reply's added sentence"
else
    fail "fix-mr.md Step 3e states a ~25-30 word bound for a real reply's first sentence, a by-design reply, a refuted reply, and a by-design + propose reply's added sentence" "$bad"
fi

# 10: the key lines at whatever depth `verdict:` sits at, inside the `- ordinal:` block of Step 2's
# one ```yaml fence — a sibling top-level mapping at the same depth must not satisfy this row.
step2_body=$(extract-section "$FIXMR" '### Step 2: Select Threads' 2>/dev/null)
bad=""
if [ -z "$step2_body" ]; then
    bad="extract-section found no '### Step 2: Select Threads' body in fix-mr.md — extraction broken"
else
    n_yaml_fences=$(printf '%s\n' "$step2_body" | $GREP -cE '^```yaml')
    step2_yaml=$(printf '%s\n' "$step2_body" | awk '/^```yaml/{f=1;next} /^```$/{if(f)exit} f')
    if [ "$n_yaml_fences" -ne 1 ]; then
        bad="Step 2's body carries $n_yaml_fences \`\`\`yaml fence(s), want exactly 1"
    elif [ -z "$step2_yaml" ]; then
        bad="no fenced \`\`\`yaml block found inside Step 2's extracted body"
    else
        ordinal_lineno=$(printf '%s\n' "$step2_yaml" | $GREP -nE '^[[:space:]]*- ordinal:' | head -1 | cut -d: -f1)
        if [ -z "$ordinal_lineno" ]; then
            bad="no '- ordinal:' sequence item found to anchor the thread row's block"
        else
            # Bounded to the span from `- ordinal:` to the next unindented key, so a sibling
            # mapping hoisted to the same depth falls outside it despite aligning with the keys.
            thread_block=$(printf '%s\n' "$step2_yaml" | tail -n "+$ordinal_lineno" \
                | awk 'NR==1{print;next} /^[^[:space:]]/{exit} {print}')
            thread_indent=$(printf '%s\n' "$thread_block" | $GREP -m1 -E '^[[:space:]]*verdict:' | $GREP -oE '^[[:space:]]*')
            if [ -z "$thread_indent" ]; then
                bad="no 'verdict:' key line found inside the thread row's own block to anchor its indentation depth"
            else
                for key in 'fix_adds:' 'disposition:' 'scope_decision:' 'branch_movement:'; do
                    printf '%s\n' "$thread_block" | $GREP -qE "^${thread_indent}${key}" \
                        || bad="${bad}no '${key}' key line found inside the thread row's own block, at its indentation depth; "
                done
                disposition_line=$(printf '%s\n' "$thread_block" | $GREP -m1 -E "^${thread_indent}disposition:")
                printf '%s' "$disposition_line" | $GREP -qF 'plus propose on a by-design row' \
                    || bad="${bad}the disposition: key line's trailing comment no longer scopes propose to a by-design row (reverted toward 'real only'); "
            fi
        fi
    fi
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md Step 2's single \`\`\`yaml fence opens fix_adds, disposition, scope_decision, and branch_movement inside the thread row's own block, at its indentation depth, and disposition's trailing comment scopes propose to a by-design row"
else
    fail "fix-mr.md Step 2's single \`\`\`yaml fence opens fix_adds, disposition, scope_decision, and branch_movement inside the thread row's own block, at its indentation depth, and disposition's trailing comment scopes propose to a by-design row" "$bad"
fi

# 11: keyed on the Carries cell alone, cut at the second and third pipe — the four names moved
# into the Approvable cell, or a decoy row ahead of the real one, must not satisfy this row.
bad=""
if [ -z "$step4_body" ]; then
    bad="extract-section found no '### Step 4: Approval Gate' body in fix-mr.md — extraction broken"
else
    n_adjudicated_rows=$(printf '%s\n' "$step4_body" | $GREP -cE '^\| *adjudicated thread *\|')
    adjudicated_row=$($GREP -m1 -E '^\| *adjudicated thread *\|' <<< "$step4_body")
    if [ "$n_adjudicated_rows" -ne 1 ]; then
        bad="found $n_adjudicated_rows '| adjudicated thread |' row(s) within Step 4's extracted body, want exactly 1"
    else
        carries_cell=$(printf '%s' "$adjudicated_row" | awk -F'|' '{print $3}')
        for field in 'fix_adds' 'disposition' 'scope_decision' 'branch_movement'; do
            printf '%s' "$carries_cell" | $GREP -qF "$field" \
                || bad="${bad}the adjudicated-thread row's Carries cell does not name '${field}'; "
        done
    fi
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md Step 4b's adjudicated-thread row's Carries cell names fix_adds, disposition, scope_decision, and branch_movement"
else
    fail "fix-mr.md Step 4b's adjudicated-thread row's Carries cell names fix_adds, disposition, scope_decision, and branch_movement" "$bad"
fi

# 12: scoped to Step 4's own body and count-checked to exactly one match — a superseded lead-in
# planted earlier in the same body must not survive alongside a gutted live line.
bad=""
if [ -z "$step4_body" ]; then
    bad="extract-section found no '### Step 4: Approval Gate' body in fix-mr.md — extraction broken"
else
    n_bm_lines=$(printf '%s\n' "$step4_body" | $GREP -cF '**4a. Branch-movement flag')
    bm_line=$($GREP -m1 -F '**4a. Branch-movement flag' <<< "$step4_body")
    if [ "$n_bm_lines" -ne 1 ]; then
        bad="found $n_bm_lines '**4a. Branch-movement flag' lead-in(s) within Step 4's extracted body, want exactly 1"
    else
        printf '%s' "$bm_line" | $GREP -qF 'refuted' || bad="${bad}does not name 'refuted'; "
        printf '%s' "$bm_line" | $GREP -qF 'by-design' || bad="${bad}does not name 'by-design'; "
        printf '%s' "$bm_line" | $GREP -qF 'unconditionally' || bad="${bad}does not say 'unconditionally'; "
        printf '%s' "$bm_line" | $GREP -qF 'the gate moves into that class' || bad="${bad}does not say 'the gate moves into that class'; "
        printf '%s' "$bm_line" | $GREP -qF 'A `real` + `propose` row sits outside this class' \
            || bad="${bad}the propose exclusion is not qualified to a real + propose row — it may be unqualified and wrongly catch a by-design + propose row; "
    fi
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's Step 4a branch-movement lead-in derives unconditionally and keys the reply class (refuted, by-design), including a row the gate moves into that class, and its propose exclusion is qualified to a real + propose row"
else
    fail "fix-mr.md's Step 4a branch-movement lead-in derives unconditionally and keys the reply class (refuted, by-design), including a row the gate moves into that class, and its propose exclusion is qualified to a real + propose row" "$bad"
fi

# 13: bound to each table's own span, not a shared count over all of Step 3's body — a decoy row
# added elsewhere and a genuine row deleted from either table can net the same total either way.
verdict_table_body=$(printf '%s\n' "$step3_body" | awk '
  /^\| Verdict \| Thread action \|$/ { f=1; next }
  f && /^\|---/ { next }
  f && /^\|/ { print; next }
  f { exit }
')
reply_table_body=$(printf '%s\n' "$step3_body" | awk '
  /^\| Verdict \| Reply \|$/ { f=1; next }
  f && /^\|---/ { next }
  f && /^\|/ { print; next }
  f { exit }
')
n_verdict_by_design=$(printf '%s\n' "$verdict_table_body" | $GREP -cE '^\| *by-design *\|')
n_reply_by_design=$(printf '%s\n' "$reply_table_body" | $GREP -cE '^\| *by-design *\|')
if [ -z "$step3_body" ]; then
    fail "fix-mr.md Step 3d's verdict table and Step 3e's reply table each carry exactly one by-design row" \
         "extract-section found no '### Step 3: Quorum' body in fix-mr.md — extraction broken"
elif [ -z "$verdict_table_body" ]; then
    fail "fix-mr.md Step 3d's verdict table and Step 3e's reply table each carry exactly one by-design row" \
         "no '| Verdict | Thread action |' table found in Step 3's body"
elif [ -z "$reply_table_body" ]; then
    fail "fix-mr.md Step 3d's verdict table and Step 3e's reply table each carry exactly one by-design row" \
         "no '| Verdict | Reply |' table found in Step 3's body"
elif [ "$n_verdict_by_design" -ne 1 ] || [ "$n_reply_by_design" -ne 1 ]; then
    fail "fix-mr.md Step 3d's verdict table and Step 3e's reply table each carry exactly one by-design row" \
         "verdict table has $n_verdict_by_design, reply table has $n_reply_by_design — each wants exactly 1"
else
    pass "fix-mr.md Step 3d's verdict table and Step 3e's reply table each carry exactly one by-design row"
fi

# 14: Step 4d's approval-buys table decides what force-pushes. M2: scoped to the table's own
# span, counting occurrences (grep -o) rather than lines (grep -c) over Step 4's whole body.
bad=""
if [ -z "$step4_body" ]; then
    bad="extract-section found no '### Step 4: Approval Gate' body in fix-mr.md — extraction broken"
else
    buys_table_body=$(printf '%s\n' "$step4_body" | awk '
      /^\| Row \| Approval buys \|$/ { f=1; next }
      f && /^\|---/ { next }
      f && /^\|/ { print; next }
      f { exit }
    ')
    n_fix_rows=$(printf '%s\n' "$buys_table_body" | $GREP -oF '`real` + `fix`' | $GREP -c . || true)
    fix_row=$(printf '%s\n' "$buys_table_body" | $GREP -m1 -F '`real` + `fix`')
    propose_row=$(printf '%s\n' "$buys_table_body" | $GREP -m1 -F '`real` + `propose`')
    decline_row=$(printf '%s\n' "$buys_table_body" | $GREP -m1 -F '`by-design` or `refuted`')
    if [ -z "$buys_table_body" ]; then
        bad="no '| Row | Approval buys |' table found within Step 4's extracted body"
    elif [ "$n_fix_rows" -ne 1 ]; then
        bad="found $n_fix_rows occurrence(s) of '\`real\` + \`fix\`' within the approval-buys table, want exactly 1"
    elif [ -z "$propose_row" ]; then
        bad="no '\`real\` + \`propose\`' table row found within Step 4's extracted body"
    elif [ -z "$decline_row" ]; then
        bad="no '\`by-design\` or \`refuted\`' table row found within Step 4's extracted body"
    else
        fix_buys=$(printf '%s' "$fix_row" | awk -F'|' '{print $3}')
        propose_buys=$(printf '%s' "$propose_row" | awk -F'|' '{print $3}')
        decline_buys=$(printf '%s' "$decline_row" | awk -F'|' '{print $3}')
        printf '%s' "$fix_buys" | $GREP -qF 'force-push' || bad="${bad}the real+fix row's Buys cell does not name the force-push; "
        printf '%s' "$fix_buys" | $GREP -qF "the run's own edit" || bad="${bad}the real+fix row's Buys cell does not name the run's own edit; "
        printf '%s' "$step4_body" | $GREP -qiF 'coder dispatch' \
            && bad="${bad}Step 4's body still names the coder dispatch, which this design deletes; "
        printf '%s' "$propose_buys" | $GREP -qiE 'force-push|coder dispatch' \
            && bad="${bad}the real+propose row's Buys cell wrongly names a force-push or coder dispatch; "
        printf '%s' "$decline_buys" | $GREP -qiE 'force-push|coder dispatch' \
            && bad="${bad}the by-design/refuted row's Buys cell wrongly names a force-push or coder dispatch; "
        # The qualifier is the pin, not just the sentence: without it the cell grants the added
        # sentence under fix (which FR-3 refuses) or to a refuted row (which nothing then stops).
        printf '%s' "$decline_buys" | $GREP -qF 'on a `by-design` row under `disposition: propose`, carrying the added sentence naming' \
            || bad="${bad}the by-design/refuted row's Buys cell does not scope the added propose sentence to a by-design row under propose; "
    fi
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md Step 4d's real+fix approval-buys row names the force-push and the run's own edit in its Buys cell, neither the real+propose nor by-design/refuted rows do, the coder dispatch appears nowhere in Step 4's body, and the by-design/refuted row's Buys cell names its added propose sentence"
else
    fail "fix-mr.md Step 4d's real+fix approval-buys row names the force-push and the run's own edit in its Buys cell, neither the real+propose nor by-design/refuted rows do, the coder dispatch appears nowhere in Step 4's body, and the by-design/refuted row's Buys cell names its added propose sentence" "$bad"
fi

# 15: the declined-row thread_action clause, count-checked to exactly one match — a revert to
# scoping thread_action to "on a real row" alone, or a surviving superseded line, must not pass.
n_gate_writer_lines=$(printf '%s\n' "$step4_body" | $GREP -cF '**The gate is the last writer of what it writes**')
gate_writer_line=$($GREP -m1 -F '**The gate is the last writer of what it writes**' <<< "$step4_body")
if [ -z "$step4_body" ]; then
    fail "fix-mr.md's gate-last-writer line covers a declined row's thread_action" \
         "extract-section found no '### Step 4: Approval Gate' body in fix-mr.md — extraction broken"
elif [ "$n_gate_writer_lines" -ne 1 ]; then
    fail "fix-mr.md's gate-last-writer line covers a declined row's thread_action" \
         "found $n_gate_writer_lines '**The gate is the last writer of what it writes**' line(s) within Step 4's extracted body, want exactly 1"
else
    bad=""
    printf '%s' "$gate_writer_line" | $GREP -qF 'on every row whose verdict or disposition it sets' \
        || bad="${bad}does not scope thread_action to every row whose verdict or disposition it sets; "
    printf '%s' "$gate_writer_line" | $GREP -qF "whatever Step 3d's table gives the verdict the decline just wrote" \
        || bad="${bad}does not derive a declined row's thread_action from Step 3d's table for its new verdict; "
    printf '%s' "$gate_writer_line" | $GREP -qF 'on a quorum `by-design` row whose `disposition` the gate writes' \
        || bad="${bad}does not add the third arm for a quorum by-design row whose disposition the gate writes — a by-design + propose row would reach the scope clause with no arm matching; "
    if [ -z "$bad" ]; then
        pass "fix-mr.md's gate-last-writer line covers a declined row's thread_action via Step 3d's table, and a quorum by-design row's via a third arm"
    else
        fail "fix-mr.md's gate-last-writer line covers a declined row's thread_action via Step 3d's table, and a quorum by-design row's via a third arm" "$bad"
    fi
fi

# 16: the push line — a valueless lease and a bare `git push` both parse cleanly, so the
# literal itself, not mere presence of `--force-with-lease`, is what this row must pin.
bad=""
if [ -z "$step5_body" ]; then
    bad="extract-section found no '### Step 5: Fix Chain' body in fix-mr.md — extraction broken"
else
    $GREP -qF -- "--force-with-lease='<source_branch>:<base_sha>'" <<< "$step5_body" \
        || bad="${bad}no push line carries an explicit lease value '<source_branch>:<base_sha>'; "
    $GREP -qF "'refs/heads/<source_branch>:refs/heads/<source_branch>'" <<< "$step5_body" \
        || bad="${bad}no push line carries the explicit refs/heads/ destination refspec; "
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's Step 5 push line carries an explicit --force-with-lease value and an explicit refs/heads/ destination refspec, both sourced from Step 5b's base SHA"
else
    fail "fix-mr.md's Step 5 push line carries an explicit --force-with-lease value and an explicit refs/heads/ destination refspec, both sourced from Step 5b's base SHA" "$bad"
fi

# 17: the guard block and the re-check. Each guard's command is pinned as its own executed
# `if`-condition line, scanned with echo lines excluded first (the way row 1's fetch extraction
# already excludes `echo`) — a bare substring match on the command name would still pass a
# mutant that relocates the command into its own BLOCKER: echo, leaving it out of the executed
# condition (the convention Step 3a and Step 4a already use elsewhere), since the substring
# would still appear inside the echo's message text. A count, not presence, guards against
# `exit 1` being replaced with `:` throughout the block: message and condition pins alone stay
# green on that mutant since neither the guard names nor the commands change, only the
# consequence of failing them. The two `-z` checks are pinned by name, since dropping them
# leaves two empty strings comparing equal, the hole design §5.2 names explicitly.
step5b_block=$(fixmr_full_block_containing 'checked-out-branch guard')
bad=""
if [ -z "$step5b_block" ]; then
    bad="Step 5b's guard block (containing 'checked-out-branch guard') not found — extraction broken"
else
    step5b_noecho=$(printf '%s\n' "$step5b_block" | $GREP -v '^[[:space:]]*echo ')
    for g in 'checked-out-branch guard' 'clean-tree guard' 'tip-authorship guard' 'tip-freshness guard'; do
        printf '%s\n' "$step5b_block" | $GREP -qF "$g" \
            || bad="${bad}guard block is missing the '$g'; "
    done
    printf '%s\n' "$step5b_noecho" | $GREP -qF 'if [ "$(git rev-parse --abbrev-ref HEAD)" != '"'"'<source_branch>'"'"' ]; then' \
        || bad="${bad}checked-out-branch guard's executed 'if' condition line is missing outside any echo line; "
    printf '%s\n' "$step5b_noecho" | $GREP -qF 'if ! git diff --quiet HEAD; then' \
        || bad="${bad}clean-tree guard's executed 'if' condition line is missing outside any echo line; "
    printf '%s\n' "$step5b_noecho" | $GREP -qF "tip_author=\$(git log -1 --format='%ae')" \
        || bad="${bad}tip-authorship guard's tip_author assignment is missing outside any echo line; "
    printf '%s\n' "$step5b_noecho" | $GREP -qF 'operator_email=$(git config user.email)' \
        || bad="${bad}tip-authorship guard's operator_email assignment is missing outside any echo line; "
    printf '%s\n' "$step5b_noecho" | $GREP -qF -- '-z "$tip_author"' \
        || bad="${bad}tip-authorship guard's -z \"\$tip_author\" empty-operand check is missing (two empty strings would otherwise compare equal); "
    printf '%s\n' "$step5b_noecho" | $GREP -qF -- '-z "$operator_email"' \
        || bad="${bad}tip-authorship guard's -z \"\$operator_email\" empty-operand check is missing (two empty strings would otherwise compare equal); "
    printf '%s\n' "$step5b_noecho" | $GREP -qF '"$tip_author" != "$operator_email"' \
        || bad="${bad}tip-authorship guard's inequality comparison is missing outside any echo line; "
    printf '%s\n' "$step5b_noecho" | $GREP -qF "if ! git fetch origin '+<source_branch>:refs/remotes/origin/<source_branch>'; then" \
        || bad="${bad}tip-freshness guard's fetch 'if' condition line is missing outside any echo line; "
    printf '%s\n' "$step5b_noecho" | $GREP -qF "git rev-parse 'refs/remotes/origin/<source_branch>'" \
        || bad="${bad}tip-freshness guard's lease-source command is missing outside any echo line; "
    printf '%s\n' "$step5b_noecho" | $GREP -qF 'if [ "$local_tip" != "$base_sha" ]; then' \
        || bad="${bad}tip-freshness guard's equality-comparison 'if' condition line is missing outside any echo line; "

    n_exit1=$(printf '%s\n' "$step5b_block" | $GREP -cE '^[[:space:]]*exit 1[[:space:]]*$' || true)
    [ "$n_exit1" -eq 5 ] || bad="${bad}guard block has $n_exit1 'exit 1' statement(s), want exactly 5 (the tip-freshness guard's fetch check and its equality check each stop the run) — a guard that does not exit on failure is a warning, not a guard; "

    # M4: matches Step 3a's sibling pattern (leading whitespace allowed) — the prior column-0
    # anchor let an indented second stdout print keep this count at 1.
    n_stdout_echo=$(printf '%s\n' "$step5b_block" | $GREP -E '^[[:space:]]*echo ' | $GREP -v '>&2' | $GREP -c . || true)
    if [ "$n_stdout_echo" -ne 1 ]; then
        bad="${bad}guard block prints $n_stdout_echo value(s) to stdout via echo, expected exactly 1; "
    else
        printf '%s\n' "$step5b_block" | $GREP -qE '^[[:space:]]*echo "\$base_sha"[[:space:]]*$' \
            || bad="${bad}guard block's one stdout print is not \$base_sha; "
    fi
fi
if [ -z "$step5_body" ]; then
    bad="${bad}extract-section found no '### Step 5: Fix Chain' body in fix-mr.md — extraction broken"
else
    recheck_line=$($GREP -m1 -F 're-take HEAD and compare the tree' <<< "$step5_body")
    if [ -z "$recheck_line" ]; then
        bad="${bad}no re-check sentence found; "
    else
        # H11: the selector already contains 'HEAD', making that assertion a tautology — pin
        # <base_sha>, the value actually compared, instead.
        printf '%s' "$recheck_line" | $GREP -qF '<base_sha>' || bad="${bad}re-check sentence does not name <base_sha>; "
        printf '%s' "$recheck_line" | $GREP -qF 'recorded' || bad="${bad}re-check sentence does not name the recorded path set; "
    fi
    recheck_block=$(fixmr_full_block_containing 'git diff --name-only HEAD')
    if [ -z "$recheck_block" ]; then
        bad="${bad}no fenced block found containing 'git diff --name-only HEAD' (M9); "
    else
        printf '%s\n' "$recheck_block" | $GREP -qF "!= '<base_sha>'" \
            || bad="${bad}the re-check's fenced block does not compare HEAD against '<base_sha>'; "
        printf '%s\n' "$recheck_block" | $GREP -qF 'git status --porcelain' \
            && bad="${bad}the re-check's fenced block uses git status --porcelain, which lists untracked files (M9); "
    fi
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's Step 5b guard block carries all four guard commands with their own operands, exactly one stdout print (\$base_sha), and Step 5's re-check names <base_sha>, the recorded path set, and uses git diff --name-only HEAD in its own fenced block"
else
    fail "fix-mr.md's Step 5b guard block carries all four guard commands with their own operands, exactly one stdout print (\$base_sha), and Step 5's re-check names <base_sha>, the recorded path set, and uses git diff --name-only HEAD in its own fenced block" "$bad"
fi

# 18: the two eligibility clauses whose loss makes the git leg unconditional again — the guard
# section's real+fix condition, and the git leg's own changed-tree condition.
bad=""
if [ -z "$step5_body" ]; then
    bad="extract-section found no '### Step 5: Fix Chain' body in fix-mr.md — extraction broken"
else
    $GREP -qF 'the approved set holds at least one `real` + `fix` row' <<< "$step5_body" \
        || bad="${bad}the guard section's eligibility clause (a real+fix row in the approved set) is missing; "
    $GREP -qF 'the tree differs from the tip the guards recorded' <<< "$step5_body" \
        || bad="${bad}the git leg's changed-tree eligibility clause is missing; "
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's Step 5 states both eligibility clauses — the guard section's real+fix condition and the git leg's changed-tree condition"
else
    fail "fix-mr.md's Step 5 states both eligibility clauses — the guard section's real+fix condition and the git leg's changed-tree condition" "$bad"
fi

# 19: both posting YAML templates — approval: none, and exactly one of replies:/resolve: each.
# Blocks are extracted by position, since each is a distinct, unlabelled ```yaml fence.
bad=""
if [ -z "$step6_body" ]; then
    bad="extract-section found no '### Step 6: Post' body in fix-mr.md — extraction broken"
else
    n_yaml_fences=$(printf '%s\n' "$step6_body" | $GREP -cE '^```yaml')
    if [ "$n_yaml_fences" -ne 2 ]; then
        bad="Step 6's body carries $n_yaml_fences \`\`\`yaml fence(s), want exactly 2"
    else
        block1=$(printf '%s\n' "$step6_body" | awk '/^```yaml/{n++} n==1{print} /^```$/{if(n==1)exit}' | tail -n +2)
        block2=$(printf '%s\n' "$step6_body" | awk '/^```yaml/{n++} n==2{print} /^```$/{if(n==2)exit}' | tail -n +2)
        idx=0
        for blk in "$block1" "$block2"; do
            idx=$((idx + 1))
            printf '%s\n' "$blk" | $GREP -qF 'approval: none' \
                || bad="${bad}yaml block $idx does not carry 'approval: none'; "
            has_replies=$(printf '%s\n' "$blk" | $GREP -cE '^replies:' || true)
            has_resolve=$(printf '%s\n' "$blk" | $GREP -cE '^resolve:' || true)
            if [ "$((has_replies + has_resolve))" -ne 1 ]; then
                bad="${bad}yaml block $idx does not carry exactly one of replies:/resolve: (replies=$has_replies resolve=$has_resolve); "
            fi
        done
        # The first template posted (6a) is replies:; the second (6d) is resolve: — order
        # matters, not just that one of each exists somewhere among the two blocks.
        printf '%s\n' "$block1" | $GREP -qE '^replies:' || bad="${bad}the first yaml block (6a) is not the replies: template; "
        printf '%s\n' "$block2" | $GREP -qE '^resolve:' || bad="${bad}the second yaml block (6d) is not the resolve: template; "
    fi
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's Step 6 carries two \`\`\`yaml templates, each with 'approval: none' and exactly one of replies:/resolve:, in that order"
else
    fail "fix-mr.md's Step 6 carries two \`\`\`yaml templates, each with 'approval: none' and exactly one of replies:/resolve:, in that order" "$bad"
fi

# 20: Step 6's call order — replies comment, then load, then resolve comment, then load —
# matched by line number so a reorder inside the extracted body is caught, not just presence.
# The pre-post citation scan is pinned by five conjuncts, each with its own bad= message: its
# position (the scan block starts after 6a's YAML write and before the replies post), its
# pattern still carrying the `§` alternative, its pattern derived from the planning tree rather
# than enumerated, it carrying the $replies_yaml existence guard, and it exiting 1 on a match
# rather than warning.
bad=""
if [ -z "$step6_body" ]; then
    bad="extract-section found no '### Step 6: Post' body in fix-mr.md — extraction broken"
else
    # Matched as one adjacent phrase, not two independent substrings — the intro paragraph's own
    # prose names both filenames and "projctl comment" in one sentence and would otherwise match.
    replies_comment_ln=$(printf '%s\n' "$step6_body" | $GREP -nF "projctl comment '<issue-folder>/fix-mr-MR<mr_number>-replies.yaml'" | head -1 | cut -d: -f1)
    first_load_ln=$(printf '%s\n' "$step6_body" | $GREP -nF 'projctl load mr' | head -1 | cut -d: -f1)
    resolve_comment_ln=$(printf '%s\n' "$step6_body" | $GREP -nF "projctl comment '<issue-folder>/fix-mr-MR<mr_number>-resolve.yaml'" | head -1 | cut -d: -f1)
    second_load_ln=$(printf '%s\n' "$step6_body" | $GREP -nF 'projctl load mr' | tail -1 | cut -d: -f1)
    # The citation scan's position is anchored on its own first line, the replies_yaml
    # assignment — stable under every conjunct mutation below except the one that relocates the
    # block itself. 6a's own YAML write ('approval: none') anchors the lower bound: a scan above
    # it reads last run's overwritten file, not this run's; the upper bound (replies_comment_ln,
    # above) is unchanged.
    scan_start_ln=$(printf '%s\n' "$step6_body" | $GREP -nF "replies_yaml='" | head -1 | cut -d: -f1)
    approval_none_ln=$(printf '%s\n' "$step6_body" | $GREP -nF 'approval: none' | head -1 | cut -d: -f1)
    if [ -z "$replies_comment_ln" ] || [ -z "$first_load_ln" ] || [ -z "$resolve_comment_ln" ] || [ -z "$second_load_ln" ]; then
        bad="one of the four calls was not found (replies_comment=$replies_comment_ln first_load=$first_load_ln resolve_comment=$resolve_comment_ln second_load=$second_load_ln)"
    elif [ "$first_load_ln" = "$second_load_ln" ]; then
        bad="only one 'projctl load mr' line found — Step 6 needs two distinct re-reads"
    elif ! { [ "$replies_comment_ln" -lt "$first_load_ln" ] && [ "$first_load_ln" -lt "$resolve_comment_ln" ] && [ "$resolve_comment_ln" -lt "$second_load_ln" ]; }; then
        bad="calls are out of order: replies_comment=$replies_comment_ln first_load=$first_load_ln resolve_comment=$resolve_comment_ln second_load=$second_load_ln"
    elif [ -z "$approval_none_ln" ]; then
        bad="Step 6 carries no 'approval: none' line — 6a's YAML write, the citation scan's position lower bound, is missing"
    elif [ -z "$scan_start_ln" ]; then
        bad="Step 6 carries no pre-post citation scan at all — no replies_yaml assignment found ahead of the post"
    elif [ "$scan_start_ln" -lt "$approval_none_ln" ]; then
        bad="the citation scan sits at line $scan_start_ln, before 6a's YAML write ('approval: none') at $approval_none_ln — it would scan last run's overwritten file, not this run's"
    elif [ "$scan_start_ln" -gt "$replies_comment_ln" ]; then
        bad="the citation scan sits at line $scan_start_ln, after the replies projctl comment at $replies_comment_ln — it must run before the post, not after"
    else
        scan_block=$(printf '%s\n' "$step6_body" | sed -n "${scan_start_ln},${replies_comment_ln}p")
        # The existence guard's own one-liner carries its own "exit 1", so the block-blocks
        # conjunct below counts occurrences rather than matching the guard's by coincidence —
        # two are expected (the guard's, and the match-conditional's); dropping to one means
        # whichever of the two was deleted, and the existence-guard conjunct above already pins
        # which one that is when it's the guard's.
        n_exit1=$(printf '%s\n' "$scan_block" | $GREP -c 'exit 1')
        # Anchor on the assignment, not on a bare `§|`: the block's own WHY comment explains
        # what an empty alternative does and therefore contains that literal, so a bare-literal
        # pin is satisfied by the prose while the operative line is gutted. Measured — it was.
        if ! printf '%s\n' "$scan_block" | $GREP -qF 'citation_pattern="§|'; then
            bad="the citation scan's pattern no longer carries the \`§\` alternative"
        elif ! printf '%s\n' "$scan_block" | $GREP -qF 'docs_alt'; then
            bad="the citation scan's pattern is not derived from the planning tree — no 'docs_alt' token in the scan block"
        elif ! printf '%s\n' "$scan_block" | $GREP -qF -- 'is not on disk'; then
            bad="the citation scan carries no existence guard for \$replies_yaml — grep exits 2 on an unreadable path, which an unguarded 'if grep' reads as a clean scan"
        elif [ "$n_exit1" -lt 2 ]; then
            bad="the citation scan's exit 1 on a match is missing — it would warn and still post"
        fi
    fi
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's Step 6 scans for gitignored planning-document citations before posting — positioned after 6a's YAML write and before the replies post, its pattern derived from the planning tree and still carrying \`§|\`, guarded by a \$replies_yaml existence check, and exiting 1 on a match — then issues its four calls in order: replies projctl comment, projctl load mr, resolve projctl comment, projctl load mr"
else
    fail "fix-mr.md's Step 6 scans for gitignored planning-document citations before posting — positioned after 6a's YAML write and before the replies post, its pattern derived from the planning tree and still carrying \`§|\`, guarded by a \$replies_yaml existence check, and exiting 1 on a match — then issues its four calls in order: replies projctl comment, projctl load mr, resolve projctl comment, projctl load mr" "$bad"
fi

# 21: the end-state table names all ten state tokens as first cells — omitting one leaves a
# reachable row with no report line, silently.
bad=""
if [ -z "$step6_body" ]; then
    bad="extract-section found no '### Step 6: Post' body in fix-mr.md — extraction broken"
else
    for state in 'answered' 'reply missing' 'unresolved' 'reply issued' 'fixed, not landed' 'fix not made' 'not acted on' 'rejected' 'unactionable' 'skipped'; do
        $GREP -qE "^\| \`${state}\` \|" <<< "$step6_body" \
            || bad="${bad}no table row's first cell is '$state'; "
    done
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's Step 6 end-state table names all ten state tokens as first cells"
else
    fail "fix-mr.md's Step 6 end-state table names all ten state tokens as first cells" "$bad"
fi

# 22: 5a's leg table carries all five legs the design assigns it, not three — a dropped
# reply or resolve row leaves Step 6's back-references dangling. The reply and resolve
# cells are pinned as one exact clause apiece, counted for exactly one occurrence within the
# table, rather than as independent bare-word substrings — a mutation that inverts "carries
# neither X nor Y" to "carries X or Y", or drops the resolve row's pushed-SHA condition, leaves
# every bare word intact and would otherwise still pass.
bad=""
if [ -z "$step5_body" ]; then
    bad="extract-section found no '### Step 5: Fix Chain' body in fix-mr.md — extraction broken"
else
    leg_table_body=$(printf '%s\n' "$step5_body" | awk '
      /^\| Leg \| Runs when, over what \| Where the condition fails \|$/ { f=1; next }
      f && /^\|---/ { next }
      f && /^\|/ { print; next }
      f { exit }
    ')
    n_leg_rows=$(printf '%s\n' "$leg_table_body" | $GREP -c '^|' || true)
    reply_clause="the row carries neither \`fix not made\` nor \`not acted on\`; that row"
    resolve_clause="the reply leg ran for it, \`thread_action\` is \`resolved\`, \`resolvable\` is true, a \`real\` + \`fix\` row's reply names the pushed SHA rather than 6a's no-push arm, and the re-read shows the reply present and the thread open; that row"
    if [ -z "$leg_table_body" ]; then
        bad="no '| Leg | Runs when, over what | Where the condition fails |' table found within Step 5's extracted body"
    elif [ "$n_leg_rows" -ne 5 ]; then
        bad="found $n_leg_rows leg row(s) in 5a's table, want exactly 5 (guards, edit, amend-and-push, reply, resolve)"
    else
        n_reply=$(printf '%s\n' "$leg_table_body" | $GREP -cF "$reply_clause" || true)
        n_resolve=$(printf '%s\n' "$leg_table_body" | $GREP -cF "$resolve_clause" || true)
        [ "$n_reply" -eq 1 ] || bad="${bad}the reply row's exact clause occurs $n_reply time(s) in the leg table, want exactly 1 — it may have been reworded, e.g. neither/nor inverted to either/or while both bare words survive; "
        [ "$n_resolve" -eq 1 ] || bad="${bad}the resolve row's exact clause occurs $n_resolve time(s) in the leg table, want exactly 1 — the pushed-SHA condition may be missing or reworded; "
    fi
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's 5a leg table carries all five legs, with the reply row's neither/nor clause and the resolve row's pushed-SHA clause each pinned as one exact, single-occurrence sentence"
else
    fail "fix-mr.md's 5a leg table carries all five legs, with the reply row's neither/nor clause and the resolve row's pushed-SHA clause each pinned as one exact, single-occurrence sentence" "$bad"
fi

# 23: 6d's resolve predicate is modelled in the git-contract stand-in; fix-mr.md's own
# prose must state the same five conjuncts, including the pushed-SHA condition, pinned as one
# exact sentence rather than four independent substrings — a substring-only check stays green
# on a mutation that negates the sentence around an untouched keyword (e.g. "shows" becoming
# "does not show" while "the reply present and the thread still open" survives intact). The
# absent-reply sentence is guarded the same way: the keyword phrase present, and a negation
# word ahead of the verb it modifies.
bad=""
if [ -z "$step6_body" ]; then
    bad="extract-section found no '### Step 6: Post' body in fix-mr.md — extraction broken"
else
    n_6d_lines=$(printf '%s\n' "$step6_body" | $GREP -cF '**6d. Compose and write the resolve YAML**')
    resolve_line=$($GREP -m1 -F '**6d. Compose and write the resolve YAML**' <<< "$step6_body")
    conjunct_sentence="exactly the threads 5a's resolve row admits: the reply leg ran for it, \`thread_action\` is \`resolved\`, \`resolvable\` is true, a \`real\` + \`fix\` row's reply names the pushed SHA rather than 6a's no-push arm, and 6c's read shows the reply present and the thread still open."
    no_sha_sentence="neither is a \`real\` + \`fix\` row resolved on a reply that names no pushed SHA"
    if [ "$n_6d_lines" -ne 1 ]; then
        bad="found $n_6d_lines '**6d. Compose and write the resolve YAML**' lead-in(s), want exactly 1"
    else
        n_conjunct=$(printf '%s\n' "$step6_body" | $GREP -cF "$conjunct_sentence" || true)
        [ "$n_conjunct" -eq 1 ] || bad="${bad}the five-conjunct sentence occurs $n_conjunct time(s), want exactly 1 — a conjunct may be missing or the sentence reworded around it; "

        APOS="'"
        neg_pattern_resolved="(do not|don${APOS}t|does not|doesn${APOS}t|never)[^.]*resolved"
        printf '%s' "$resolve_line" | $GREP -qF 'A thread whose reply is absent is never resolved' \
            || bad="${bad}the 'a thread whose reply is absent' sentence is missing; "
        printf '%s' "$resolve_line" | $GREP -qiE "$neg_pattern_resolved" \
            || bad="${bad}no negation sits ahead of 'resolved' in the absent-reply sentence — it may have been inverted to resolve an unanswered thread; "

        n_no_sha=$(printf '%s\n' "$step6_body" | $GREP -cF "$no_sha_sentence" || true)
        [ "$n_no_sha" -eq 1 ] || bad="${bad}the H1 no-push resolve exclusion occurs $n_no_sha time(s), want exactly 1; "
    fi
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's 6d states all five conjuncts of the resolve predicate as one exact sentence, the absent-reply sentence carries a negation ahead of 'resolved', and the no-push resolve exclusion is stated exactly once"
else
    fail "fix-mr.md's 6d states all five conjuncts of the resolve predicate as one exact sentence, the absent-reply sentence carries a negation ahead of 'resolved', and the no-push resolve exclusion is stated exactly once" "$bad"
fi

# 24: 6a needs a no-push arm for a real+fix row with no push behind it, and Step 4d's
# readback must be qualified — its SHA-naming sentence is composed later, after the push. Each
# clause is checked for a negation word ahead of its verb, the same shape as row 23's guard —
# a bare substring match is satisfied even when "posts" is preceded by "does not". Extended for
# the by-design improvability step: 6a's reply-bodies clause must drop `declined`, scoped to this
# Step 6 span — row 32 proves the textually identical 5a clause inside the Step 5 span, and
# neither conjunct may pass by matching the other section's occurrence.
bad=""
APOS="'"
if [ -z "$step6_body" ]; then
    bad="${bad}extract-section found no '### Step 6: Post' body in fix-mr.md — extraction broken; "
else
    n_nopush=$(printf '%s\n' "$step6_body" | $GREP -cF 'posts the approved first sentence alone, naming no SHA' || true)
    nopush_line=$($GREP -m1 -F 'posts the approved first sentence alone, naming no SHA' <<< "$step6_body")
    if [ "$n_nopush" -ne 1 ]; then
        bad="${bad}Step 6a's no-push-arm sentence occurs $n_nopush time(s), want exactly 1; "
    else
        printf '%s' "$nopush_line" | $GREP -qiE "(do not|don${APOS}t|does not|doesn${APOS}t|never)[^.]*posts the approved first sentence" \
            && bad="${bad}a negation sits ahead of 'posts the approved first sentence alone, naming no SHA' — the no-push arm may have been inverted; "
    fi
    n_6a_partition=$(printf '%s\n' "$step6_body" | $GREP -cF 'A `real` + `propose` row, and a `by-design` or `refuted` row, post the body' || true)
    [ "$n_6a_partition" -eq 1 ] \
        || bad="${bad}6a's reply-bodies clause occurs $n_6a_partition time(s) within Step 6's own body, want exactly 1 — 'declined' may have been restored ahead of by-design or refuted; "
fi
if [ -z "$step4_body" ]; then
    bad="${bad}extract-section found no '### Step 4: Approval Gate' body in fix-mr.md — extraction broken; "
else
    n_readback=$(printf '%s\n' "$step4_body" | $GREP -cF "except a \`real\` + \`fix\` row's reply, whose second sentence naming the pushed SHA" || true)
    readback_line=$($GREP -m1 -F "except a \`real\` + \`fix\` row's reply, whose second sentence naming the pushed SHA" <<< "$step4_body")
    if [ "$n_readback" -ne 1 ]; then
        bad="${bad}Step 4d's readback qualification occurs $n_readback time(s), want exactly 1; "
    else
        printf '%s' "$readback_line" | $GREP -qiE "(do not|don${APOS}t|does not|doesn${APOS}t|never)[^.]*except a \`real\`" \
            && bad="${bad}a negation sits ahead of the real+fix readback exception clause — it may have been inverted; "
        printf '%s' "$readback_line" | $GREP -qF "a \`real\` + \`propose\` row's \`fix_adds\` line" \
            || bad="${bad}the readback's propose arm no longer narrows to a real + propose row's fix_adds line; "
        printf '%s' "$readback_line" | $GREP -qF "a \`by-design\` + \`propose\` row's added sentence" \
            || bad="${bad}the readback does not join a by-design + propose row's added sentence from Step 4b; "
    fi
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's Step 6a states an explicit no-push arm for a real+fix row with no push behind it and drops 'declined' from its own reply-bodies clause, and Step 4d's readback sentence is qualified for the no-push arm, narrowed to a real+propose row's fix_adds line, and joined by a by-design+propose row's added sentence, none carrying a negation ahead of its verb"
else
    fail "fix-mr.md's Step 6a states an explicit no-push arm for a real+fix row with no push behind it and drops 'declined' from its own reply-bodies clause, and Step 4d's readback sentence is qualified for the no-push arm, narrowed to a real+propose row's fix_adds line, and joined by a by-design+propose row's added sentence, none carrying a negation ahead of its verb" "$bad"
fi

# 25: 5c restores by mark (checkout vs rm -f), and 5d's git add is scoped to a
# completing row's own fix paths, not every path the run created. Each clause is pinned whole
# and counted for exactly one occurrence, so a mutation that inverts a word inside it
# (excluding -> including, or dropping the decision command) no longer matches, rather than
# surviving because a shorter, invariant fragment of the same clause stayed intact.
bad=""
if [ -z "$step5_body" ]; then
    bad="extract-section found no '### Step 5: Fix Chain' body in fix-mr.md — extraction broken"
else
    restore_decision="Restore decides which command applies with \`git cat-file -e \"HEAD:<path>\"\`, not a distinction the record stores"
    gitadd_scope="scoped to a row whose edit completed, excluding a \`preconditions\` entry's scaffolding and a row that took \`fix not made\`"
    n_restore=$(printf '%s\n' "$step5_body" | $GREP -cF "$restore_decision" || true)
    n_gitadd=$(printf '%s\n' "$step5_body" | $GREP -cF "$gitadd_scope" || true)
    [ "$n_restore" -eq 1 ] || bad="${bad}5c's restore-decision clause occurs $n_restore time(s), want exactly 1; "
    # Each arm pinned to the case it serves, not merely to the presence of both commands.
    # Swapping the two commands leaves every separate literal intact, and the swapped text
    # runs `git checkout --` on a path the row created — which exits non-zero and leaves the
    # file standing, the defect the decision clause above exists to prevent.
    checkout_arm="present at the tip 5b guarded (\`git cat-file -e\` exits 0) is restored with \`git checkout -- <path>\`"
    rmf_arm="absent from that tip (\`git cat-file -e\` exits non-zero) — is restored with \`rm -f -- <path>\`"
    n_checkout_arm=$(printf '%s\n' "$step5_body" | $GREP -cF "$checkout_arm" || true)
    n_rmf_arm=$(printf '%s\n' "$step5_body" | $GREP -cF "$rmf_arm" || true)
    [ "$n_checkout_arm" -eq 1 ] \
        || bad="${bad}5c's present-at-tip arm does not map to git checkout -- (found $n_checkout_arm exact match(es)) — the two restore arms may have been swapped; "
    [ "$n_rmf_arm" -eq 1 ] \
        || bad="${bad}5c's created-path arm does not map to rm -f -- (found $n_rmf_arm exact match(es)) — the two restore arms may have been swapped; "
    [ "$n_gitadd" -eq 1 ] || bad="${bad}5d's git add scope clause occurs $n_gitadd time(s), want exactly 1 — it may have been inverted from excluding to including; "
    $GREP -qF 'each new path recorded as a completing row'"'"'s fix'"'"'s' <<< "$step5_body" \
        || bad="${bad}5d's git add line is not scoped to a completing row's fix paths; "
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's 5c restores by mark (checkout vs rm -f) via one exact decision clause, and 5d's git add is scoped to a completing row's fix paths with its excluding clause pinned whole"
else
    fail "fix-mr.md's 5c restores by mark (checkout vs rm -f) via one exact decision clause, and 5d's git add is scoped to a completing row's fix paths with its excluding clause pinned whole" "$bad"
fi

# 26: Step 6's failure-outcomes table was previously unpinned — deletable whole with both
# suites green. Keyed on its own header and each of its five Call cells.
bad=""
if [ -z "$step6_body" ]; then
    bad="extract-section found no '### Step 6: Post' body in fix-mr.md — extraction broken"
else
    failure_table_body=$(printf '%s\n' "$step6_body" | awk '
      /^\| Call or write \| On failure \|$/ { f=1; next }
      f && /^\|---/ { next }
      f && /^\|/ { print; next }
      f { exit }
    ')
    n_failure_rows=$(printf '%s\n' "$failure_table_body" | $GREP -c '^|' || true)
    if [ -z "$failure_table_body" ]; then
        bad="no '| Call or write | On failure |' table found within Step 6's extracted body"
    elif [ "$n_failure_rows" -ne 5 ]; then
        bad="found $n_failure_rows row(s) in Step 6's failure-outcomes table, want exactly 5"
    else
        for cell in \
            '`projctl comment` over the replies YAML (6b)' \
            "the first \`projctl load\` (6c)" \
            '`projctl comment` over the resolve YAML (6e)' \
            "the second \`projctl load\` (6f)" \
            "any file this half writes"; do
            printf '%s\n' "$failure_table_body" | $GREP -qF "$cell" \
                || bad="${bad}failure-outcomes table is missing the Call cell '$cell'; "
        done
    fi
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's Step 6 failure-outcomes table is present with its header and all five Call cells"
else
    fail "fix-mr.md's Step 6 failure-outcomes table is present with its header and all five Call cells" "$bad"
fi

# 27: 5a's git-leg stop list must name git add among the failing steps — the clause was
# previously unpinned and deletable with both suites green.
bad=""
if [ -z "$step5_body" ]; then
    bad="extract-section found no '### Step 5: Fix Chain' body in fix-mr.md — extraction broken"
else
    stop_list_sentence="a guard, a shared-path collision in 5c, 5d's re-check, \`git add\`, the amend, or the push"
    n_stop_list=$(printf '%s\n' "$step5_body" | $GREP -cF "$stop_list_sentence" || true)
    [ "$n_stop_list" -eq 1 ] || bad="${bad}5a's git-leg stop list occurs $n_stop_list time(s), want exactly 1, and must name \`git add\` among the failing steps; "
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's 5a names git add in its git-leg stop list, exactly once"
else
    fail "fix-mr.md's 5a names git add in its git-leg stop list, exactly once" "$bad"
fi

# 28: 5c's exit-status sentence was previously unpinned and deletable with both suites green.
bad=""
if [ -z "$step5_body" ]; then
    bad="extract-section found no '### Step 5: Fix Chain' body in fix-mr.md — extraction broken"
else
    exit_status_sentence="Each restore's own exit status is checked, and a failing one is named in the report beside the row rather than left silently standing"
    n_exit_status=$(printf '%s\n' "$step5_body" | $GREP -cF "$exit_status_sentence" || true)
    [ "$n_exit_status" -eq 1 ] || bad="${bad}5c's exit-status sentence occurs $n_exit_status time(s), want exactly 1; "
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's 5c states that each restore's own exit status is checked and a failing one is named in the report"
else
    fail "fix-mr.md's 5c states that each restore's own exit status is checked and a failing one is named in the report" "$bad"
fi

# 29: 5d's ledger-write paragraph — both Status shapes, the Test path, the Evidence field,
# the Reason clause, the replace-by-discussion_id rule, and the after-push ordering — was
# previously unpinned and deletable whole with both suites green.
bad=""
if [ -z "$step5_body" ]; then
    bad="extract-section found no '### Step 5: Fix Chain' body in fix-mr.md — extraction broken"
else
    ordering_sentence="Ledger entries are written after the push succeeds"
    replace_sentence="A run finding an entry already carrying this \`discussion_id\` replaces it"
    $GREP -qF "$ordering_sentence" <<< "$step5_body" \
        || bad="${bad}5d's ledger-write paragraph does not state it is written after the push succeeds; "
    $GREP -qF '`**Status:** covered`' <<< "$step5_body" \
        || bad="${bad}5d's ledger-write paragraph is missing the covered Status shape; "
    $GREP -qF '`**Test:**` path' <<< "$step5_body" \
        || bad="${bad}5d's ledger-write paragraph is missing the Test path; "
    $GREP -qF '`**Evidence:**`' <<< "$step5_body" \
        || bad="${bad}5d's ledger-write paragraph is missing the Evidence field; "
    $GREP -qF '`**Status:** out-of-scope`' <<< "$step5_body" \
        || bad="${bad}5d's ledger-write paragraph is missing the out-of-scope Status shape; "
    $GREP -qF '`**Reason:**` naming that clause' <<< "$step5_body" \
        || bad="${bad}5d's ledger-write paragraph is missing the Reason clause; "
    $GREP -qF "$replace_sentence" <<< "$step5_body" \
        || bad="${bad}5d's ledger-write paragraph does not state the replace-by-discussion_id rule; "
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's 5d ledger-write paragraph states both Status shapes, the Test path, the Evidence field, the Reason clause, the replace-by-discussion_id rule, and the after-push ordering"
else
    fail "fix-mr.md's 5d ledger-write paragraph states both Status shapes, the Test path, the Evidence field, the Reason clause, the replace-by-discussion_id rule, and the after-push ordering" "$bad"
fi

# 30: the Cheap to improve paragraph, its composition-sentence arm, and its unresolvable
# condition — each scoped to Step 4's own body and the lead-in count-checked to exactly one
# match, since the paragraph's own by-design and propose literals would satisfy a whole-body
# grep that was not itself scoped to the lead-in line.
bad=""
if [ -z "$step4_body" ]; then
    bad="extract-section found no '### Step 4: Approval Gate' body in fix-mr.md — extraction broken"
else
    n_cheap_lines=$(printf '%s\n' "$step4_body" | $GREP -cF '**Cheap to improve.**')
    cheap_line=$($GREP -m1 -F '**Cheap to improve.**' <<< "$step4_body")
    if [ "$n_cheap_lines" -ne 1 ]; then
        bad="found $n_cheap_lines '**Cheap to improve.**' lead-in(s) within Step 4's extracted body, want exactly 1"
    else
        printf '%s' "$cheap_line" | $GREP -qF 'the approvable `by-design`, `no claim` and `undecided` rows alone' \
            || bad="${bad}does not scope the judgment to the approvable by-design, no claim and undecided rows alone; "
        printf '%s' "$cheap_line" | $GREP -qF 'Cheap means a single-site edit that adds no new mechanism: an added row in an existing table, a widened literal, a deleted clause.' \
            || bad="${bad}does not state the cheap half of the bar; "
        printf '%s' "$cheap_line" | $GREP -qF 'Anything needing a new check, a new field, or a second site is not cheap.' \
            || bad="${bad}does not state the not-cheap half of the bar; "
        printf '%s' "$cheap_line" | $GREP -qF 'Present each such row beside this judgment' \
            || bad="${bad}does not state the presentation clause; "
        # Step 4d requires the reply to carry "the improvement Step 4b presented"; this clause is
        # the only instruction that drafts it, so its deletion strands that requirement.
        printf '%s' "$cheap_line" | $GREP -qF 'Where cheap, note the improvement in the words the reply would use.' \
            || bad="${bad}does not state the improvement-drafting clause the reply later consumes; "
    fi
    # Both conjuncts below cut to their own line rather than searching Step 4's body. The
    # Cheap-to-improve paragraph plants the same by-design and propose literals, so a body-wide
    # match is satisfied by a decoy there while the operational line no longer says it at all.
    composition_line=$($GREP -m1 -F 'reply is the `real` reply without its second sentence' <<< "$step4_body")
    composition_sentence='`by-design` + `propose` reply is the shipped `by-design` reply plus the improvement Step 4b presented, in the words it presented'
    if [ -z "$composition_line" ]; then
        bad="${bad}no Step 4d propose-reply composition line found in Step 4's body; "
    else
        printf '%s' "$composition_line" | $GREP -qF "$composition_sentence" \
            || bad="${bad}the composition line does not carry the by-design propose-reply arm — it may have reverted to fix_adds alone; "
    fi
    unresolvable_line=$($GREP -m1 -F '**An unresolvable direction stops the gate and performs nothing.**' <<< "$step4_body")
    unresolvable_condition='directing `propose` against a `by-design` row the gate did not judge cheap'
    # The enumeration reports which condition fired; the binding paragraph is where a condition is
    # established. A condition present only in the report binds cleanly in the paragraph that
    # decides, so the two adjacent paragraphs contradict on exactly the row FR-7 governs.
    binding_line=$($GREP -m1 -F '**Every direction binds to exactly one presented row and says what that row owes.**' <<< "$step4_body")
    if [ -z "$binding_line" ]; then
        bad="${bad}no direction-binding line found in Step 4's body; "
    else
        printf '%s' "$binding_line" | $GREP -qF "$unresolvable_condition" \
            || bad="${bad}the binding paragraph does not establish the not-cheap condition, so such a direction binds cleanly there while the enumeration calls it unresolvable; "
    fi
    if [ -z "$unresolvable_line" ]; then
        bad="${bad}no unresolvable-direction enumeration line found in Step 4's body; "
    else
        # -o | wc -l counts matches; grep -c counts lines, so a second copy appended to this same
        # line read as one and the enumeration could be contradicted beside itself.
        n_unresolvable=$(printf '%s' "$unresolvable_line" | $GREP -oF "$unresolvable_condition" | wc -l)
        [ "$n_unresolvable" -eq 1 ] \
            || bad="${bad}the not-cheap unresolvable condition, qualified to a by-design row, occurs $n_unresolvable time(s) on the enumeration line, want exactly 1 — dropping the qualifier would reach every real + propose direction; "
        printf '%s' "$unresolvable_line" | $GREP -qF 'which of the six conditions fired' \
            || bad="${bad}the unresolvable-condition enumeration does not count six conditions; "
    fi
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's Step 4b states the Cheap to improve judgment over the approvable by-design, no claim and undecided rows alone with its bar and presentation clause, Step 4d's by-design propose-reply composition sentence is present, and its unresolvable-condition enumeration counts six conditions including the by-design-qualified not-cheap one"
else
    fail "fix-mr.md's Step 4b states the Cheap to improve judgment over the approvable by-design, no claim and undecided rows alone with its bar and presentation clause, Step 4d's by-design propose-reply composition sentence is present, and its unresolvable-condition enumeration counts six conditions including the by-design-qualified not-cheap one" "$bad"
fi

# 31: the by-design row's Thread action cell and Reply cell, each cut to its own cell within
# the table span row 13 already bounds and counts — row 13 pins the row count, this row reads
# the cells' content instead.
bad=""
if [ -z "$verdict_table_body" ]; then
    bad="no '| Verdict | Thread action |' table found in Step 3's body"
elif [ -z "$reply_table_body" ]; then
    bad="${bad}no '| Verdict | Reply |' table found in Step 3's body; "
else
    by_design_action_row=$($GREP -m1 -E '^\| *by-design *\|' <<< "$verdict_table_body")
    by_design_action_cell=$(printf '%s' "$by_design_action_row" | awk -F'|' '{print $3}')
    printf '%s' "$by_design_action_cell" | $GREP -qF 'whatever the `disposition`' \
        || bad="${bad}the by-design row's Thread action cell does not read resolved whatever the disposition — it may have been split into fix/propose arms like the real row; "
    # The outcome, not just the qualifier: this cell is the file's sole authority for a non-real
    # row's thread action, so inverting it to "left open" while keeping the trailing qualifier
    # inverts FR-4 at the one site that states it.
    printf '%s' "$by_design_action_cell" | $GREP -qF 'resolved (if `resolvable`)' \
        || bad="${bad}the by-design row's Thread action cell no longer states the resolved outcome; "

    by_design_reply_row=$($GREP -m1 -E '^\| *by-design *\|' <<< "$reply_table_body")
    by_design_reply_cell=$(printf '%s' "$by_design_reply_row" | awk -F'|' '{print $3}')
    # "one added sentence follows this reply", never "a third sentence": the shipped reply is one
    # or two sentences, so fixing the total at three contradicts FR-5 and Step 4d's composition rule.
    printf '%s' "$by_design_reply_cell" | $GREP -qF 'one added sentence follows this reply' \
        || bad="${bad}the by-design row's Reply cell does not carry the added propose sentence; "
    printf '%s' "$by_design_reply_cell" | $GREP -qF 'a third sentence follows' \
        && bad="${bad}the by-design row's Reply cell fixes the reply at three sentences again, contradicting the one-or-two base; "
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's by-design row states its Thread action as resolved whatever the disposition, and its Reply cell carries the added propose sentence"
else
    fail "fix-mr.md's by-design row states its Thread action as resolved whatever the disposition, and its Reply cell carries the added propose sentence" "$bad"
fi

# 32: the fourth refusal's disposition vocabulary clause and 5a's execution partition, each
# scoped to Step 5's own body — a bare `propose` match is not enough for the refusal conjunct,
# since the partition's own real + propose clause would satisfy a substring-only check.
bad=""
if [ -z "$step5_body" ]; then
    bad="extract-section found no '### Step 5: Fix Chain' body in fix-mr.md — extraction broken"
else
    # Both clauses are cut to the line that states them and counted by match, not by line. Each
    # sits inside a long prose line, so a restatement appended to that same line held a line-count
    # at one while the operative clause beside it was inverted.
    refusal_line=$($GREP -m1 -F '**5a. What this half acts on.**' <<< "$step5_body")
    refusal_clause="its \`disposition\` is neither \`fix\` nor \`propose\` on a \`real\` row, neither \`propose\` nor \`null\` on a \`by-design\` row, nor \`null\` on a \`refuted\` row"
    if [ -z "$refusal_line" ]; then
        bad="${bad}no '5a. What this half acts on.' lead-in found in Step 5's body; "
    else
        printf '%s' "$refusal_line" | $GREP -qF "$refusal_clause" \
            || bad="${bad}the fourth refusal's disposition vocabulary clause is not on 5a's lead-in line — by-design may now admit fix, or refuted may no longer require null; "
        # Counting the clause cannot catch a restatement: an inverted operative clause plus a
        # verbatim copy of the original elsewhere on the line still counts one. Count the opener
        # instead — a second copy needs a second opener, and the operative one keeps its own.
        n_openers=$(printf '%s' "$refusal_line" | $GREP -oF 'its `disposition` is neither' | wc -l)
        [ "$n_openers" -eq 1 ] \
            || bad="${bad}5a's lead-in line carries $n_openers disposition-vocabulary clauses, want exactly 1 — one of them restates the refusal while another states it differently; "
    fi

    partition_line=$($GREP -m1 -F 'The approved set partitions by `verdict` and `disposition`' <<< "$step5_body")
    partition_sentence="a \`real\` + \`propose\` row, and a \`by-design\` or \`refuted\` row, buy their reply alone and, where \`resolvable\`, their resolve"
    if [ -z "$partition_line" ]; then
        bad="${bad}no execution-partition line found in Step 5's body; "
    else
        printf '%s' "$partition_line" | $GREP -qF "$partition_sentence" \
            || bad="${bad}5a's execution partition is not on its own line — 'declined' may have been restored ahead of by-design or refuted, stranding a quorum by-design + propose row with no leg; "
        # Same restatement hazard as the refusal above; same opener count.
        n_buys=$(printf '%s' "$partition_line" | $GREP -oF 'buy their reply alone' | wc -l)
        [ "$n_buys" -eq 1 ] \
            || bad="${bad}the execution-partition line carries $n_buys reply-alone grants, want exactly 1 — one of them restates the partition while another states it differently; "
    fi
fi
if [ -z "$bad" ]; then
    pass "fix-mr.md's 5a fourth refusal admits propose on a by-design row while still refusing fix there and requiring null on a refuted row, and its execution partition reaches a by-design or refuted row with no disposition, not only a declined one"
else
    fail "fix-mr.md's 5a fourth refusal admits propose on a by-design row while still refusing fix there and requiring null on a refuted row, and its execution partition reaches a by-design or refuted row with no disposition, not only a declined one" "$bad"
fi

# ---------------------------------------------------------------------------
# What these two rows do NOT catch, stated so nobody reads green as proof:
# a sentence that keeps every pinned substring and inverts its meaning around
# it — "…stop. This applies on branch 3 only", or "A Medium costs a fix, not a
# round. That framing is retired." Three probes of that shape pass this gate.
# Anti-inversion here is a keyword denylist, which loses to synonyms by
# construction, so the denylists below are a floor and not a guarantee. What is
# mechanically covered is deletion, renaming, count drift, misplacement between
# branches, and reinstatement inside a pinned line or its section body.
# ---------------------------------------------------------------------------
# The approval bar is one text invariant across nine sites. Presence greps are
# not enough: the reversal shape this corpus keeps producing keeps every pinned
# literal and inverts the meaning around it, or moves a compliant line to a
# section nobody reads. Each pin below is anchored to its own line, scoped to
# its own section, counted, or end-anchored for that reason.
# ---------------------------------------------------------------------------
echo "== Approval bar agrees across every review type =="

OUTFMT="$CLAUDE/skills/workflows/review-output-format/SKILL.md"
bad=""
canon=$(extract-section "$OUTFMT" '## Assessment Criteria' 2>/dev/null)
if [ -z "$canon" ]; then
    bad="extract-section found no '## Assessment Criteria' body in review-output-format/SKILL.md"
else
    # End-anchored: a trailing clause can otherwise reinstate the old bar inside the pinned line.
    printf '%s\n' "$canon" | $GREP -qE '^- ✅ \*\*Approve:\*\* Zero Critical and zero High findings, \*\*and every Medium fixed\*\*$' \
        || bad="${bad}canonical Approve bullet is not exactly 'Zero Critical and zero High findings, **and every Medium fixed**' with nothing after it; "
    printf '%s\n' "$canon" | $GREP -qE '^- ⚠️ \*\*Request Changes:\*\* One or more Critical or High findings' \
        || bad="${bad}canonical Request-Changes bullet does not key on Critical or High alone; "
    n_slogan=$(printf '%s\n' "$canon" | $GREP -cF 'A Medium costs a fix, not a round.' || true)
    [ "$n_slogan" -ge 1 ] || bad="${bad}Assessment Criteria drops the 'costs a fix, not a round' rule; "
    # The slogan must not be followed by a withdrawal in the same paragraph.
    printf '%s\n' "$canon" | $GREP -qiE 'costs a fix, not a round\.[^.]*(withdrawn|no longer|does not hold|exactly as a High)' \
        && bad="${bad}the 'costs a fix, not a round' rule is contradicted in the sentence after it; "
    printf '%s\n' "$canon" | $GREP -qiE 'zero Medium findings|High, or Medium findings|no Medium of any kind|never approvable' \
        && bad="${bad}the old zero-Medium bar is reinstated somewhere in Assessment Criteria; "
    printf '%s\n' "$canon" | $GREP -qE 'Two callers are out of scope' \
        || bad="${bad}the out-of-scope enumeration does not read 'Two callers'; "
    for oos in 'review-fix.md' 'review-mr.md'; do
        printf '%s\n' "$canon" | $GREP -qF "$oos" \
            || bad="${bad}out-of-scope list omits $oos; "
    done
    # bounded-correction deleted the three fix loops and /review-iterate, and with them the
    # divergence paragraph that recorded their Medium-only re-review as known-and-unlicensed —
    # neither the paragraph nor the deleted command's out-of-scope row may resurface.
    printf '%s\n' "$canon" | $GREP -qiE 'the three fix loops diverge|known and tracked, not licensed' \
        && bad="${bad}a known-and-unlicensed divergence is still recorded in Assessment Criteria; "
    printf '%s\n' "$canon" | $GREP -qF 'review-iterate.md' \
        && bad="${bad}Assessment Criteria still names the deleted /review-iterate; "
fi

# Each restating site: scoped to its own ## Assessment body, exactly one Approve bullet,
# and its Request-Changes bullet pinned too — an unpinned one restored two round-1 defects.
for rel in commands/review-code.md commands/review-design.md commands/review-spec.md commands/review-article.md; do
    body=$(extract-section "$CLAUDE/$rel" '## Assessment' 2>/dev/null)
    if [ -z "$body" ]; then
        bad="${bad}$rel: extract-section found no '## Assessment' body; "
        continue
    fi
    n_appr=$(printf '%s\n' "$body" | $GREP -c '✅ \*\*Approve:\*\*' || true)
    [ "$n_appr" -eq 1 ] \
        || bad="${bad}$rel: $n_appr Approve bullet(s) in ## Assessment, want exactly 1 — a second copy can state the opposite bar; "
    # Whole-file count too: a compliant bullet in ## Assessment plus a contradicting one elsewhere passes a scoped check.
    n_file=$($GREP -c '✅ \*\*Approve:\*\*' "$CLAUDE/$rel" || true)
    [ "$n_file" -eq 1 ] \
        || bad="${bad}$rel: $n_file Approve bullet(s) in the file, want exactly 1; "
    printf '%s\n' "$body" | $GREP -qiE '✅ \*\*Approve:\*\*.*[Zz]ero Critical and zero High' \
        || bad="${bad}$rel: Approve bullet does not carry 'zero Critical and zero High'; "
    printf '%s\n' "$body" | $GREP -qF 'every Medium fixed' \
        || bad="${bad}$rel: Approve bullet does not require every Medium fixed; "
    printf '%s\n' "$body" | $GREP -qiE 'zero Medium findings|High, or Medium findings|never approvable|no Medium of any kind' \
        && bad="${bad}$rel: the old zero-Medium bar is reinstated inside ## Assessment; "
    printf '%s\n' "$body" | $GREP -qiE '⚠️ \*\*Request Changes:\*\*.*[Oo]ne or more Critical or High' \
        || bad="${bad}$rel: Request-Changes bullet does not key on 'Critical or High'; "
    # review-article and review-spec route the Medium case through this bullet and nothing else —
    # their File Overwrite Conventions admit only two Status values, so without the clause a
    # zero-Critical/zero-High review with open Mediums matches no bullet and reaches APPROVED.
    # review-code and review-design carry the same case in their own prose paragraph instead.
    case "$rel" in
      commands/review-article.md|commands/review-spec.md)
        printf '%s\n' "$body" | $GREP -qiE '⚠️ \*\*Request Changes:\*\*.*or open Mediums' \
            || bad="${bad}$rel: Request-Changes bullet drops 'or open Mediums' — the Medium case then maps to no bullet; " ;;
    esac
done

# The checklist carries both halves in table rows, which the change rewrote and nothing pinned.
cl="$CLAUDE/skills/domains/quality-attributes/references/review-checklist.md"
$GREP -qE '^\| ✅ \*\*Approve\*\* \| Zero Critical and zero High findings, and every Medium fixed' "$cl" \
    || bad="${bad}review-checklist.md Approve row does not carry the new bar; "
$GREP -qE '^\| ⚠️ \*\*Request Changes\*\* \| One or more Critical or High findings' "$cl" \
    || bad="${bad}review-checklist.md Request-Changes row does not key on Critical or High; "
$GREP -m1 -E '^\| \*\*Medium\*\*' "$cl" | $GREP -qF 'costs a fix, not another review round' \
    || bad="${bad}review-checklist.md Medium severity row does not state 'costs a fix, not another review round'; "

if [ -z "$bad" ]; then
    pass "the approval bar reads 'zero Critical and zero High, every Medium fixed' at the canonical site and all four restating commands, each with exactly one Approve bullet, its Request-Changes bullet pinned, and no reinstatement of a zero-Medium bar"
else
    fail "the approval bar reads 'zero Critical and zero High, every Medium fixed' at the canonical site and all four restating commands, each with exactly one Approve bullet, its Request-Changes bullet pinned, and no reinstatement of a zero-Medium bar" "$bad"
fi

# This block used to also check the Medium-only branch, exit_to parameterisation, and the
# three-field approval write across review-code-fix-loop.md, review-design-fix-loop.md and
# review-article-fix-loop.md — deleted along with the three fix loops themselves.
# The four surviving Mediums-only writer paragraphs are pinned below instead, against the
# commands that now own them.
bad=""
# Clauses with no pin at all before this: the standalone writer paragraph that F6 added, and
# the design Approve bullet's scope clause that the same bullet calls load-bearing.
$GREP -qF 'Unless the resolved findings were Mediums only' "$CLAUDE/commands/review-code.md" \
    || bad="${bad}review-code.md lost the standalone Mediums-only writer paragraph; "
$GREP -qF 'Unless the resolved findings were Mediums only' "$CLAUDE/commands/review-design.md" \
    || bad="${bad}review-design.md lost the standalone Mediums-only writer paragraph; "
$GREP -qF 'After Resolving a Mediums-Only Review' "$CLAUDE/commands/review-spec.md" \
    || bad="${bad}review-spec.md lost its Mediums-only writer section; "
$GREP -qF 'Unless the resolved findings were Mediums only' "$CLAUDE/commands/review-article.md" \
    || bad="${bad}review-article.md lost the standalone Mediums-only writer paragraph; "
$GREP -m1 -F '✅ **Approve:**' "$CLAUDE/commands/review-design.md" \
    | $GREP -qF 'an unadjudicated Critical or High is reported to the user as an open question' \
    || bad="${bad}review-design.md's Approve bullet no longer routes an unadjudicated Critical or High to the user — it would pass silently; "
# The /review-design command's revision bump and header write (the content that used to sit in
# review-design-fix-loop.md's Step 1 branch 2 and Step 5) are checked by their own dedicated
# assertion below, not here.

if [ -z "$bad" ]; then
    pass "the four surviving commands keep their Mediums-only writer paragraphs, and review-design.md's Approve bullet routes unadjudicated findings to the user"
else
    fail "the four surviving commands keep their Mediums-only writer paragraphs, and review-design.md's Approve bullet routes unadjudicated findings to the user" "$bad"
fi

# ---------------------------------------------------------------------------
# Two single-fact checks, and deliberately no more.
#
# Three review rounds tried to pin this fragment's internal semantics with
# greps. Each round found the previous round's pins evadable, and the attempt
# produced worse defects than the one it guarded against: a 46-pin blackout, an
# extraction the fragment's own rule redirects, and an unbound variable that
# aborts the whole suite. What being wrong costs here is that the verdict does
# not appear and the operator asks for it — which is what happened before the
# feature existed. Mechanism stays proportional to that.
#
# So: the fragment exists, and every declared caller reads it. Both are facts a
# grep can establish. Whether the fragment still says the right thing is read by
# a person opening one file, which is what making it one file was for.
# ---------------------------------------------------------------------------
echo "== The next-round verdict: the fragment, and its callers =="

VERDICT_FRAG="$CLAUDE/skills/workflows/round-verdict/SKILL.md"
VERDICT_SITES="commands/review-code.md commands/review-design.md commands/review-spec.md commands/review-article.md"

bad=""
[ -f "$VERDICT_FRAG" ] \
    || bad="round-verdict/SKILL.md does not exist — four callers point at nothing; "
for rel in $VERDICT_SITES; do
    $GREP -qF 'Read ~/.claude/skills/workflows/round-verdict/SKILL.md' "$CLAUDE/$rel" \
        || bad="${bad}$rel: does not read round-verdict/SKILL.md; "
done
# bounded-correction deleted the three *-fix-loop callers; none may read the fragment any more.
for rel in commands/review-code-fix-loop.md commands/review-design-fix-loop.md commands/review-article-fix-loop.md; do
    [ -f "$CLAUDE/$rel" ] && bad="${bad}$rel still exists and was a declared caller; "
done
if [ -z "$bad" ]; then
    pass "round-verdict/SKILL.md exists and all four declared callers read it"
else
    fail "round-verdict/SKILL.md exists and all four declared callers read it" "$bad"
fi

# The block that used to live here checked fix-loop-round/SKILL.md's "## Caller Must Specify"
# bullet count against its own summarising sentence. Retired with the file itself.

echo "== Premise Question: section, paste instruction, report template, assessment exclusion, and single-copy scope (design.md, planning/genai-automations/premise-findings) =="

# design.md §5.1-§5.4, §6. One accumulating block, one pass/fail call, existence-and-pointer
# pins only — analysis.md's Clarifications record three prior defects from pinning a prose
# rule's MEANING with greps, each worse than the rule it guarded, so this block pins only that
# text exists and that a pointer resolves.
premise_bad=""

PREMISE_HEADING="## Premise Question (MANDATORY — pass to the three provider prompts, never the adjudicators)"
PREMISE_QUESTION_TEXT="Should this design exist in this shape?"

# Pin 1 (FR-1): the section exists with a non-empty body, extracted on the full heading —
# extract-section matches a heading exactly or on a Label: prefix, so no shortened form resolves.
premise_section=$(extract-section "$REVIEW_DESIGN_DOC" "$PREMISE_HEADING" 2>&1)
premise_rc=$?
if [ "$premise_rc" -ne 0 ] || [ -z "$premise_section" ]; then
    premise_bad="${premise_bad}extract-section on the full Premise Question heading failed or returned an empty body (rc=$premise_rc): $premise_section; "
fi

# Pin 2 (FR-1, FR-2): the section body carries the question and the PREMISE: answer label.
printf '%s' "$premise_section" | $GREP -qF "$PREMISE_QUESTION_TEXT" \
    || premise_bad="${premise_bad}Premise Question section does not carry the question text; "
printf '%s' "$premise_section" | $GREP -qF 'PREMISE:' \
    || premise_bad="${premise_bad}Premise Question section does not carry the PREMISE: answer label; "

# Pin 3 (FR-1, FR-5): Step 2's paste instruction carries the scope and the exclusion as one
# contiguous literal — the same way ADJUDICATION_ALTERNATION below is pinned byte-for-byte — rather
# than as three independent token checks. Three independent checks pass on a bullet inverted
# to say no prompt carries the section (all three words still present), on a pointer stub, and
# on the bullet relocated elsewhere in ## Actions: none of those keep the feature working, and
# a single contiguous needle is what makes the pass message's scope claim ("Step 2 pastes it to
# the three reviewers only") the thing actually being tested. Scoped to Step 2's own numbered
# item, not the whole ## Actions body — which spans all ten steps with no per-step boundary —
# extracted here (not at Pin 8 below) so both pins share one extraction.
premise_actions_body=$(extract-section "$REVIEW_DESIGN_DOC" "## Actions" 2>/dev/null)
if [ -z "$premise_actions_body" ]; then
    premise_bad="${premise_bad}extract-section found no '## Actions' body in review-design.md — extraction broken; "
else
    # Step 2's numbered item runs from its own "2. " line to the next top-level numbered
    # line; nested sub-bullets and fenced blocks are indented, so this never matches them.
    premise_step2_body=$(printf '%s\n' "$premise_actions_body" | awk '
        /^2\. / { f = 1 }
        f && /^[0-9]+\. / && !/^2\. / { exit }
        f { print }
    ')
    if [ -z "$premise_step2_body" ]; then
        premise_bad="${premise_bad}extraction found no Step 2 body inside '## Actions' — the numbered-item boundary may have moved; "
    else
        PREMISE_PASTE_NEEDLE='also carry the full "Premise Question" section below**, pasted verbatim — providers only, never the adjudicators'
        printf '%s\n' "$premise_step2_body" | $GREP -qF "$PREMISE_PASTE_NEEDLE" \
            || premise_bad="${premise_bad}Step 2's own body does not carry the paste-scope-and-exclusion literal verbatim; "
    fi
fi

# Pin 4 (FR-3): the report template carries the answers section, inside ## Output Format,
# with its no-answer-returned contract — without it, FR-3's always-three-rows rule is
# deletable while the bare heading still satisfies this pin.
outfmt_body=$(extract-section "$REVIEW_DESIGN_DOC" "## Output Format" 2>/dev/null)
if [ -z "$outfmt_body" ]; then
    premise_bad="${premise_bad}extract-section found no '## Output Format' body in review-design.md — extraction broken; "
else
    printf '%s\n' "$outfmt_body" | $GREP -qF '## Premise Answers' \
        || premise_bad="${premise_bad}## Output Format does not carry a ## Premise Answers section; "
    printf '%s\n' "$outfmt_body" | $GREP -qF 'no answer returned' \
        || premise_bad="${premise_bad}## Premise Answers does not carry the 'no answer returned' contract for an omitted PREMISE: block; "
fi

# Pin 5 (FR-4): ## Assessment carries the exclusion paragraph.
premise_assessment_body=$(extract-section "$REVIEW_DESIGN_DOC" "## Assessment" 2>/dev/null)
if [ -z "$premise_assessment_body" ]; then
    premise_bad="${premise_bad}extract-section found no '## Assessment' body in review-design.md — extraction broken; "
else
    printf '%s\n' "$premise_assessment_body" | $GREP -qF 'sits outside this bar' \
        || premise_bad="${premise_bad}## Assessment does not carry the Premise Answers exclusion paragraph; "
fi

# Pins 6-7 (FR-5, FR-6): the question resolves to exactly one file across both config roots,
# and to exactly one occurrence inside review-design.md itself — so neither a copy in another
# command nor a second copy under ## Review Scope in the same file passes. F5-style positive
# control (see T1/T7 above): confirm the scan walked a non-zero file count before trusting the
# absence half. Reuses T1_ROOTS — the only remaining cross-block dependency in this block,
# since REVIEW_DESIGN_DOC above is now a top-level constant rather than something T7 has to
# have set first.
if [ "${T1_ROOTS+set}" = set ]; then
    n_premise_scanned=$(find "${T1_ROOTS[@]}" -type f -name '*.md' 2>/dev/null | wc -l | tr -d ' ')
    if [ "$n_premise_scanned" -eq 0 ]; then
        premise_bad="${premise_bad}0 Markdown files found under the config roots — the absence-half scan ran over nothing; "
    else
        premise_files=$($GREP -rliF "$PREMISE_QUESTION_TEXT" "${T1_ROOTS[@]}" 2>/dev/null | sort -u)
        premise_n_files=$(printf '%s\n' "$premise_files" | $GREP -c . || true)
        if [ "$premise_n_files" -ne 1 ] || [ "$premise_files" != "$REVIEW_DESIGN_DOC" ]; then
            premise_bad="${premise_bad}the question resolves to $premise_n_files file(s) across both config roots (want exactly 1: ${REVIEW_DESIGN_DOC#"$ROOT"/}) — found: $(printf '%s' "$premise_files" | tr '\n' ' '); "
        fi
        premise_whole_count=$($GREP -oiF "$PREMISE_QUESTION_TEXT" "$REVIEW_DESIGN_DOC" | wc -l | tr -d ' ')
        [ "$premise_whole_count" -eq 1 ] \
            || premise_bad="${premise_bad}the question occurs $premise_whole_count time(s) inside review-design.md, want exactly 1 (a second copy under ## Review Scope, or elsewhere, would also redden this); "
    fi
else
    premise_bad="${premise_bad}T1_ROOTS is unset — this block must run after the T1 block, which declares it; "
fi

# Pin 8 (FR-2): Step 3 of the action sequence carries the lift clause — reuses premise_actions_body
# extracted for Pin 3 above.
# Scoped to Step 3's own numbered item, not the whole ## Actions body — the same carve-out
# pin 3 needed, because the clause relocated to any other step passes a body-wide grep.
premise_step3=$(printf '%s\n' "$premise_actions_body" | awk '/^3\. /{f=1} f&&/^[0-9]+\. /&&!/^3\. /{exit} f')
printf '%s\n' "$premise_step3" | $GREP -qF 'lift each PREMISE: block' \
    || premise_bad="${premise_bad}Step 3 does not carry the 'lift each PREMISE: block' clause; "

if [ -z "$premise_bad" ]; then
    pass "the Premise Question section exists with the question and PREMISE: label, Step 2 pastes it to the three reviewers only, the report template and Assessment carry the answers section and its exclusion, the question resolves to exactly one file and one occurrence, and Step 3 carries the lift clause"
else
    fail "the Premise Question section exists with the question and PREMISE: label, Step 2 pastes it to the three reviewers only, the report template and Assessment carry the answers section and its exclusion, the question resolves to exactly one file and one occurrence, and Step 3 carries the lift clause" "$premise_bad"
fi

echo "== The Adjudication not-run alternation, the codex-flow no-pipe clause, and the within-command-turn sentence =="

# Three failures that actually happened (see planning/genai-automations/premise-findings/
# observed-failures.md): the adjudication line had no honest "did not run" form at any site, `codex-flow
# review` piped into `tail` masked a rejected request as exit 0, and a step inside a command
# was announced in prose without launching. Existence-and-pointer pins only, same convention
# as the Premise Question block above.
delivb_bad=""

# B1: **Adjudication:** gains the same alternation **Providers:** already carries, at the four
# sites that report an adjudication counter line — review-design.md, review-spec.md,
# review-article.md (moved onto the standard three-provider-plus-adjudicators shape by
# planning/genai-automations/article-review-facts-only), and the shared
# review-output-format/SKILL.md fragment (serves /review-code and /review-fix, which both
# run §5 through the shared protocol). /review-mr posts a YAML instead of this Markdown
# template, so it is checked separately below (M9), against its own adjudication field.
adjudication_sites=(
    "$REVIEW_DESIGN_DOC"
    "$CLAUDE/commands/review-spec.md"
    "$CLAUDE/commands/review-article.md"
    "$CLAUDE/skills/workflows/review-output-format/SKILL.md"
)
# The full alternation, pinned as one contiguous literal rather than independent tokens —
# a line keeping the judgment-counter form but rearranging or negating the text between its
# parts would satisfy separate token checks while reversing what the line says. The counter
# form carries the classification counts, and the skip branch is a closed two-route
# alternation rather than a free-text reason that could hide either mutation.
ADJUDICATION_ALTERNATION='<J> judgment of <N> findings → <C> confirmed, <R> refuted, <S> split | ✗ not run — empty judgment set (<M> mechanical, <K> corroborated, 0 judgment) | ✗ not run — unresolved required path: <path>'
PROVIDERS_ALTERNATION='Claude ✓ ran | ✗ not run — <reason> · Codex ✓ ran | ✗ not run — <reason> · Kimi ✓ ran | ✗ not run — <reason>'
n_adj_ok=0
adjudication_lines=()
for i in "${!adjudication_sites[@]}"; do
    f="${adjudication_sites[$i]}"
    name="${f#"$ROOT"/}"
    if [ ! -s "$f" ]; then
        delivb_bad="${delivb_bad}$name: file missing or empty; "
        continue
    fi
    # A stale copy must redden this wherever it sits — count occurrences rather than using
    # `-m1` first-match (hides behind whichever copy sorts first) or `grep -c` (counts matching
    # lines, so a duplicate appended to the same line as the real one stays invisible).
    adj_count=$($GREP -oF '**Adjudication:**' "$f" | wc -l | tr -d ' ')
    if [ "$adj_count" -ne 1 ]; then
        delivb_bad="${delivb_bad}$name: '**Adjudication:**' occurs $adj_count time(s), want exactly 1; "
        continue
    fi
    # Anchored on the counter-form's own 'judgment' token, not a bare '**Adjudication:**'
    # match, so a prose bullet using the same bolded field name can never be mistaken for this
    # report-line form.
    adj_line=$($GREP -E '\*\*Adjudication:\*\*.*judgment' "$f")
    if [ -z "$adj_line" ]; then
        delivb_bad="${delivb_bad}$name: the sole '**Adjudication:**' line is not the judgment/confirmed/refuted/split counter form; "
        continue
    fi
    # Anchored on the field's exact value, not a substring match — a substring check still
    # passes when a negation is prefixed to the alternation ("never ✗ not run" inverts the
    # line's meaning while still containing every token the substring check looks for).
    [ "$adj_line" = "**Adjudication:** $ADJUDICATION_ALTERNATION" ] \
        || delivb_bad="${delivb_bad}$name: '**Adjudication:**' line does not equal the alternation verbatim; "
    adjudication_lines[i]="$adj_line"

    # L1: the '**Providers:**' line carries the same not-run shape for all three slots — one
    # field naming every provider, never one field per provider, because a per-provider field
    # reads as complete when two of three are missing.
    # Occurrences, not lines — a second '**Providers:**' appended to the real line keeps a line
    # count at 1 and stays invisible.
    prov_count=$($GREP -oF '**Providers:**' "$f" | wc -l | tr -d ' ')
    if [ "$prov_count" -ne 1 ]; then
        delivb_bad="${delivb_bad}$name: '**Providers:**' occurs $prov_count time(s), want exactly 1; "
    else
        prov_line=$($GREP -F '**Providers:**' "$f")
        printf '%s' "$prov_line" | $GREP -qF "$PROVIDERS_ALTERNATION" \
            || delivb_bad="${delivb_bad}$name: '**Providers:**' line does not carry all three slots' not-run alternation verbatim; "
    fi

    n_adj_ok=$((n_adj_ok + 1))
done
[ "$n_adj_ok" -eq 4 ] \
    || delivb_bad="${delivb_bad}only $n_adj_ok of 4 adjudication sites resolved at all — the site list or an anchor may be broken; "

# M5: the four sites' Adjudication lines must be byte-identical, the way T7 already compares its
# shared domain clause — three independent per-site checks cannot catch one copy drifting from
# the other two while each still passes on its own.
for i in "${!adjudication_sites[@]}"; do
    if [ -n "${adjudication_lines[0]:-}" ] && [ -n "${adjudication_lines[i]:-}" ] \
        && [ "${adjudication_lines[i]}" != "${adjudication_lines[0]}" ]; then
        delivb_bad="${delivb_bad}${adjudication_sites[$i]#"$ROOT"/}: '**Adjudication:**' line differs from ${adjudication_sites[0]#"$ROOT"/} — not byte-identical; "
    fi
done

# L2: the four sites order their header fields the same way — Adjudication immediately follows
# Codex, with no other **Field:** line between them, in all three templates.
for f in "${adjudication_sites[@]}"; do
    name="${f#"$ROOT"/}"
    order_pair=$($GREP -A1 -E '^\*\*Providers:\*\*' "$f" | $GREP -oE '^\*\*[A-Za-z]+:\*\*' | tr '\n' '>')
    [ "$order_pair" = "**Providers:**>**Adjudication:**>" ] \
        || delivb_bad="${delivb_bad}$name: header field order is not Providers immediately followed by Adjudication (found: $order_pair); "
done

# Cross-root absence half: the Adjudication counter-form line must resolve to exactly these four
# files under both config roots. Matched on the '**Adjudication:**' prefix plus either half of the
# alternation — 'unresolved' for a live copy, the not-run phrase for a copy edited down to only
# that half — rather than requiring 'unresolved' alone, so a fourth site carrying only the
# not-run half is no longer invisible to this scan (L4). Excludes a bare descriptive mention of
# '**Adjudication:**' with neither half, such as a prose mention of the stage,
# which names the stage without quoting its report-line form — a plain '\*\*Adjudication:\*\*' regex
# would match that prose line too and false-red every clean run. Same guard and positive control
# as T1/T7/the Premise Question block, since this suite runs `set -uo pipefail` and an unbound
# T1_ROOTS aborts the whole run with no summary.
if [ "${T1_ROOTS+set}" = set ]; then
    n_adj_scanned=$(find "${T1_ROOTS[@]}" -type f -name '*.md' 2>/dev/null | wc -l | tr -d ' ')
    if [ "$n_adj_scanned" -eq 0 ]; then
        delivb_bad="${delivb_bad}0 Markdown files found under the config roots — the adjudication absence-half scan ran over nothing; "
    else
        adj_counter_files=$($GREP -rlE '\*\*Adjudication:\*\*.*(judgment|not run)' "${T1_ROOTS[@]}" 2>/dev/null | sort -u)
        expected_adj_files=$(printf '%s\n' "${adjudication_sites[@]}" | sort -u)
        [ "$adj_counter_files" = "$expected_adj_files" ] \
            || delivb_bad="${delivb_bad}the Adjudication counter-form line resolves outside the four named sites — carry the full unresolved/not-run alternation there, or add the file to adjudication_sites above if it is a genuine fifth site — found: $(printf '%s' "$adj_counter_files" | tr '\n' ' '); "
    fi
else
    delivb_bad="${delivb_bad}T1_ROOTS is unset — this block must run after the T1 block, which declares it; "
fi

# New arm: the skip branch must enumerate exactly the two no-launch routes, carry no
# free-text placeholder, and state judgment-set counts on the empty-set route. The byte-exact comparison against
# ADJUDICATION_ALTERNATION above already catches both mutations this proves red against — the
# pre-fix free-text `<reason if skipped>` slot, and an alternation naming the two routes with
# no counts — but this arm asserts the same properties independently of that literal, so a
# reasons-only rewrite of the constant above cannot silently carry a weaker check through.
for i in "${!adjudication_sites[@]}"; do
    f="${adjudication_sites[$i]}"
    name="${f#"$ROOT"/}"
    [ -s "$f" ] || continue
    adj_full=$($GREP -E '\*\*Adjudication:\*\*.*judgment' "$f")
    if [ -z "$adj_full" ]; then
        delivb_bad="${delivb_bad}$name: no judgment-counter Adjudication line to check the skip branch on; "
        continue
    fi
    printf '%s' "$adj_full" | $GREP -qF '<reason if skipped>' \
        && delivb_bad="${delivb_bad}$name: the skip branch still carries the free-text '<reason if skipped>' placeholder; "
    printf '%s' "$adj_full" | $GREP -qF 'empty judgment set' \
        || delivb_bad="${delivb_bad}$name: the skip branch does not name the empty-judgment-set route; "
    printf '%s' "$adj_full" | $GREP -qF 'unresolved required path' \
        || delivb_bad="${delivb_bad}$name: the skip branch does not name the unresolved-required-path route; "
    printf '%s' "$adj_full" | $GREP -qE '<[A-Za-z]+> mechanical, <[A-Za-z]+> corroborated, 0 judgment' \
        || delivb_bad="${delivb_bad}$name: the empty-judgment-set route does not carry the mechanical/corroborated/0-judgment counts — a reasons-only check would pass here and leave the claim unfalsifiable; "
    n_notrun=$($GREP -oF '✗ not run' <<< "$adj_full" | wc -l | tr -d ' ')
    [ "$n_notrun" -eq 2 ] \
        || delivb_bad="${delivb_bad}$name: the skip branch carries $n_notrun '✗ not run' route(s), want exactly 2; "
done

# B2: consensus-review-protocol.md's Step A bare-invocation paragraph — the primary launch
# site, not Step E's recovery re-launch — carries the no-pipe rule; Step E now points back at
# it instead of restating it.
PROTOCOL_DOC="$CLAUDE/skills/domains/quality-attributes/references/consensus-review-protocol.md"
if [ ! -s "$PROTOCOL_DOC" ]; then
    delivb_bad="${delivb_bad}consensus-review-protocol.md missing or empty; "
else
    step_a_body=$(extract-section "$PROTOCOL_DOC" "### Gate the harness, not only the subject" 2>/dev/null)
    if [ -z "$step_a_body" ]; then
        delivb_bad="${delivb_bad}extract-section found no harness-gate body in consensus-review-protocol.md — extraction broken; "
    else
        nopipe_line=$(printf '%s\n' "$step_a_body" | $GREP -m1 -iE 'never pipe|do not pipe')
        if [ -z "$nopipe_line" ]; then
            delivb_bad="${delivb_bad}the harness-gate section has no clause against piping codex-flow into another command; "
        else
            printf '%s' "$nopipe_line" | $GREP -qiF 'codex-flow' || delivb_bad="${delivb_bad}the no-pipe clause is not attached to codex-flow; "
            printf '%s' "$nopipe_line" | $GREP -qiF 'head' || delivb_bad="${delivb_bad}the no-pipe clause does not name 'head'; "
            printf '%s' "$nopipe_line" | $GREP -qiF 'tail' || delivb_bad="${delivb_bad}the no-pipe clause does not name 'tail'; "
            printf '%s' "$nopipe_line" | $GREP -qiF 'pipefail' || delivb_bad="${delivb_bad}the no-pipe clause does not mention pipefail as the alternative; "
        fi
    fi
fi

# B3: CLAUDE.md's phase-gate bullet states the converse — a step inside a command's own
# procedure is not a phase boundary and must execute in the turn that reaches it rather than
# being announced in prose and left for a later turn, unless the step's own text requires the
# user to approve, confirm, choose, decide, or supply something. Scoped to the extracted
# ## Critical Rules body, not the whole file, so trimming the sentence or relocating the
# converse clause elsewhere in the file (e.g. into ## Definitions) cannot satisfy this on the
# bullet's behalf.
critical_rules_body=$(extract-section "$CLAUDE/CLAUDE.md" "## Critical Rules" 2>/dev/null)
if [ -z "$critical_rules_body" ]; then
    delivb_bad="${delivb_bad}extract-section found no '## Critical Rules' body in CLAUDE.md — extraction broken; "
else
    printf '%s\n' "$critical_rules_body" | $GREP -qF 'is not a phase boundary' \
        || delivb_bad="${delivb_bad}CLAUDE.md's Critical Rules does not state the within-command converse ('is not a phase boundary'); "
    # "within the same turn the command was invoked in" cannot hold for §5, which runs
    # after a background codex-flow completion notification — a later turn by construction.
    printf '%s\n' "$critical_rules_body" | $GREP -qF 'execute in the turn that reaches it' \
        || delivb_bad="${delivb_bad}CLAUDE.md's Critical Rules does not require the step to execute in the turn that reaches it ('execute in the turn that reaches it'); "
    printf '%s\n' "$critical_rules_body" | $GREP -qF 'announced in prose' \
        || delivb_bad="${delivb_bad}CLAUDE.md's Critical Rules does not forbid leaving the step announced in prose ('announced in prose'); "
    # The unqualified universal form (no carve-out at all) overrides every in-command user
    # gate it reaches — commit approval among them — and nothing previously asserted that the
    # qualifier survives. Require the full verb set, not just "approve or confirm": a narrower
    # carve-out still overrides a gate that asks the user to decide or supply something rather
    # than approve or confirm it — /verify Step 7a's own-message question is exactly that case.
    printf '%s\n' "$critical_rules_body" | $GREP -qF 'requires the user to approve, confirm, choose, decide, or supply' \
        || delivb_bad="${delivb_bad}CLAUDE.md's Critical Rules carve-out does not cover the full approve/confirm/choose/decide/supply verb set — a narrower carve-out re-licenses overriding in-command gates such as /verify Step 7a's own-message prompt; "
fi

# B4: round-verdict/SKILL.md's caller-count sentence names no numeral, and every review-*.md
# command file on disk is actually named somewhere in the fragment — as a caller or as out of
# scope — so a real eleventh command left unmentioned reds this, not just a stale numeral.
RV_FRAG="$CLAUDE/skills/workflows/round-verdict/SKILL.md"
if [ ! -s "$RV_FRAG" ]; then
    delivb_bad="${delivb_bad}round-verdict/SKILL.md missing or empty; "
else
    # Count occurrences and require exactly 1 before trusting which line is "the" sentence —
    # `grep -m1` returns the first match even when a stale second copy sits below it, so a
    # lingering count-bearing duplicate would stay invisible as long as the live sentence
    # sorts first.
    # Occurrences, not lines. This repo bans manual line wrapping, so one paragraph is one
    # line and a contradicting clause appended to the live sentence's own line is the realistic
    # edit shape — a line count reads 1 for it and stays green.
    count_text_n=$($GREP -oF 'this section classifies' "$RV_FRAG" | wc -l | tr -d ' ')
    if [ "$count_text_n" -ne 1 ]; then
        delivb_bad="${delivb_bad}round-verdict/SKILL.md's 'this section classifies' sentence occurs $count_text_n time(s), want exactly 1; "
    else
        count_line=$($GREP -F 'this section classifies' "$RV_FRAG")
        # A closed word-numeral blocklist stops being exhaustive the moment a number past its
        # highest entry is written out ("fourteen" slipped a twelve-entry list, measured). So
        # match the *shape* a written number takes instead: any digit run, the -teen/-ty
        # suffixes that spell every value above twelve, the small-number words below it, and
        # the collective nouns. The legitimate sentence says "not its position in any count"
        # and names no number, so none of these fire on it.
        printf '%s' "$count_line" \
            | $GREP -qiE '\b[0-9]|\b[a-z]+(teen|ty)\b|\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b|\b(dozen|score|hundred)\b' \
            && delivb_bad="${delivb_bad}round-verdict/SKILL.md's classification sentence still names a count, which goes stale as commands are added; "
        printf '%s' "$count_line" | $GREP -qF 'every `review-*.md` command' \
            || delivb_bad="${delivb_bad}round-verdict/SKILL.md's classification sentence does not say 'every review-*.md command'; "
    fi

    unmentioned=""
    n_review_cmds=0
    while IFS= read -r cmd; do
        [ -n "$cmd" ] || continue
        n_review_cmds=$((n_review_cmds + 1))
        base=$(basename "$cmd" .md)
        # Anchored on the backticked form the fragment actually writes (`` `/review-code` ``),
        # not a bare substring — "/review-code" is also a substring of "/review-code-fix-loop",
        # so an unanchored match lets that sibling's own mention satisfy review-code's row.
        $GREP -qF '`/'"$base"'`' "$RV_FRAG" || unmentioned="$unmentioned/$base "
    done < <(find "$CLAUDE/commands" -maxdepth 1 -name 'review-*.md' -type f | sort)
    if [ "$n_review_cmds" -eq 0 ]; then
        delivb_bad="${delivb_bad}found 0 review-*.md command files under commands/ — extraction broken; "
    elif [ -n "$unmentioned" ]; then
        delivb_bad="${delivb_bad}round-verdict/SKILL.md does not name: $unmentioned; "
    fi
fi

# M9: /review-mr posts a YAML report, not a Markdown **Adjudication:** template, so its
# adjudication reachability is reported through its own field spec rather than joining
# adjudication_sites above. Matched on the field's own "adjudication:" key rather than through an extract-section
# heading scope — the YAML Schema fence is the first block in the file to declare this key, so
# the plain first-match is unambiguous without needing a section boundary.
REVIEW_MR="$CLAUDE/commands/review-mr.md"
if [ ! -s "$REVIEW_MR" ]; then
    delivb_bad="${delivb_bad}review-mr.md missing or empty; "
else
    # Three occurrences: the field spec plus both example report blocks. FR-14 requires all
    # three, and a reviewer copying an example block is how a REQUIRED field goes missing.
    adj_n=$($GREP -cE '^adjudication:' "$REVIEW_MR" || true)
    [ "$adj_n" -eq 3 ] \
        || delivb_bad="${delivb_bad}review-mr.md carries ${adj_n} '^adjudication:' line(s), want 3 (field spec + both example blocks); "
    prov_n=$($GREP -cE '^providers:' "$REVIEW_MR" || true)
    [ "$prov_n" -eq 3 ] \
        || delivb_bad="${delivb_bad}review-mr.md carries ${prov_n} '^providers:' line(s), want 3 (field spec + both example blocks); "
    adj_field_line=$($GREP -m1 -E '^adjudication:' "$REVIEW_MR")
    if [ -z "$adj_field_line" ]; then
        delivb_bad="${delivb_bad}review-mr.md has no adjudication: field — a skipped adjudication on an MR review stays unreportable; "
    else
        printf '%s' "$adj_field_line" | $GREP -qF 'REQUIRED' \
            || delivb_bad="${delivb_bad}review-mr.md's adjudication: field is not marked REQUIRED, unlike the providers: field it mirrors; "
        printf '%s' "$adj_field_line" | $GREP -qiF 'unresolved' \
            || delivb_bad="${delivb_bad}review-mr.md's adjudication: field has no unresolved/confirmed/refuted/split counter form; "
        printf '%s' "$adj_field_line" | $GREP -qF 'not run:' \
            || delivb_bad="${delivb_bad}review-mr.md's adjudication: field has no not-run fallback, unlike the providers: field it mirrors; "
    fi
    prov_field_line=$($GREP -m1 -E '^providers:' "$REVIEW_MR")
    if [ -z "$prov_field_line" ]; then
        delivb_bad="${delivb_bad}review-mr.md has no providers: field — a two-provider round stays indistinguishable from a three-provider one; "
    else
        for slot in claude codex kimi; do
            printf '%s' "$prov_field_line" | $GREP -qF "$slot" \
                || delivb_bad="${delivb_bad}review-mr.md's providers: field does not name the $slot slot; "
        done
    fi
fi

# M10: 'via design review' keeps design.md's **Approved:** line out of doc-metrics' "by
# design" register-hit pattern, which /verify-docs lists as a hard blocker — reverting the
# site back to "by design review" re-opens that blocker on every approved design doc.
# review-design-fix-loop.md carried a second copy of this phrase before bounded-correction
# deleted it; /review-design is the one surviving site.
VIA_DESIGN_SITES=("$REVIEW_DESIGN_DOC")
for f in "${VIA_DESIGN_SITES[@]}"; do
    name="${f#"$ROOT"/}"
    if [ ! -s "$f" ]; then
        delivb_bad="${delivb_bad}$name missing or empty; "
        continue
    fi
    $GREP -qF 'via design review' "$f" \
        || delivb_bad="${delivb_bad}$name: no 'via design review' occurrence found; "
    $GREP -qF 'by design review' "$f" \
        && delivb_bad="${delivb_bad}$name: the superseded 'by design review' form has reappeared — doc-metrics counts 'by design' as a register hit, which /verify-docs blocks on; "
done

if [ -z "$delivb_bad" ]; then
    pass "The Adjudication not-run alternation is present at all 4 sites with its two-route skip branch and judgment-set counts, the counter form resolves nowhere else, review-mr.md's adjudication: and providers: fields mirror it, 'via design review' holds at review-design.md, the no-pipe clause is in consensus-review-protocol.md, and CLAUDE.md states the within-command-turn converse"
else
    fail "The Adjudication not-run alternation is present at all 4 sites with its two-route skip branch and judgment-set counts, the counter form resolves nowhere else, review-mr.md's adjudication: and providers: fields mirror it, 'via design review' holds at review-design.md, the no-pipe clause is in consensus-review-protocol.md, and CLAUDE.md states the within-command-turn converse" "$delivb_bad"
fi

echo "== FR-8: the ledger-class exemption and the entry-format block, each inside its own span (mechanism-proportionality step 5) =="

# One presence assertion covers the surviving claim: the exemption sentence names the ledger
# class (not an enumeration of filenames) at both full-statement sites, and the entry-format
# block ships at its one site, carrying all three drop-specific names — `**Dropped by:**`,
# `**Round:**`, and `No findings dropped`. The latter two matter separately because another
# assertion elsewhere pins `**Dropped by:**` alone — deleting the no-drop shape would leave
# that assertion green while the shipped block stops matching what's required.
#
# A second claim used to live here — the three fix-loop commands' byte-identical
# `## Protocol Deviations` clause (FR-4/FR-12) — and retired with the loops themselves; see the
# note just above this block's pass/fail call.
#
# Span idiom matches T7 above: paired start-and-terminator awk range, terminator-order
# guarded before extraction, per-item messages accumulated into one fail() call.
PLANNING_SKILL="$CLAUDE/skills/workflows/planning/SKILL.md"
fr8_bad=""

# Declared up front so the exemption check below (§6 → P1) and the entry-format block further
# down can both scope to this span without a second declaration.
fr8_start='### issues/<NNN-name>/'
fr8_end='## Workflow Integration'

# Claim 1, exemption class subject (§6 → P1): scoped to each site's own span, matching T7's
# paired start-and-terminator idiom — the prior shape used `$GREP -m1` over the WHOLE file,
# which stayed green when the exemption sentence was relocated to any other section, since
# `-m1` takes the first matching line regardless of span. CLAUDE.md's span is its own
# "Planning Structure" section, now in orchestration/SKILL.md; planning/SKILL.md reuses the
# issues/<NNN-name>/ span above,
# since the exemption bullet and the entry-format block live in the same subsection there.
fr8_excl_files=("$ORCHESTRATION" "$PLANNING_SKILL")
fr8_excl_starts=("## Planning Structure" "$fr8_start")
fr8_excl_ends=("## Post-Write Actions" "$fr8_end")
for i in "${!fr8_excl_files[@]}"; do
    f="${fr8_excl_files[$i]}"
    start="${fr8_excl_starts[$i]}"
    end="${fr8_excl_ends[$i]}"
    name="${f#"$ROOT"/}"
    if [ ! -s "$f" ]; then
        fr8_bad="${fr8_bad}$name: file missing or empty; "
        continue
    fi
    $GREP -qF "$start" "$f" || { fr8_bad="${fr8_bad}$name: exemption span start '$start' not found; "; continue; }
    awk -v s="$start" -v e="$end" 'index($0,s){f=1; next} f && index($0,e){found=1; exit} END{exit !found}' "$f" \
        || { fr8_bad="${fr8_bad}$name: exemption span terminator '$end' not found after '$start' — span would silently widen to EOF; "; continue; }
    excl_span=$(awk -v s="$start" -v e="$end" 'index($0,s){f=1} f && index($0,e){exit} f' "$f")
    # exemption class subject: pinned on the class marker itself ('ledger class'), not on a
    # filename, so a future rewrite toward the pure class form (no second filename restated
    # on this line at all) still passes. Absent from both sites' pre-change text (confirmed
    # via `git show HEAD`), so narrowing either site back to naming only
    # `observed-failures.md` — the single-filename form each site held before this change —
    # reddens this: that narrowing drops the class framing along with the second name.
    #
    # Case-insensitive and occurrence-counted, not `-m1` (T7's whole_count/span_count
    # discipline): `-m1` takes the first matching line in the whole span, so a second, narrowed
    # exemption statement placed below a correct one inside the same span stays invisible, and
    # the pre-change text at one site capitalizes the phrase as `Exempt` — a case-sensitive grep
    # finds no match at all for a correctly-reworded sentence in that shape and reports absence,
    # pointing the operator at the wrong defect.
    excl_count=$(printf '%s\n' "$excl_span" | $GREP -oiF 'exempt from the one-final-output convention' | wc -l | tr -d ' ')
    if [ "$excl_count" -ne 1 ]; then
        fr8_bad="${fr8_bad}$name: 'exempt from the one-final-output convention' occurs $excl_count time(s) inside the span, want exactly 1 — deleted, or a second statement coexists with the correct one; "
    else
        excl_line=$(printf '%s\n' "$excl_span" | $GREP -iF 'exempt from the one-final-output convention')
        printf '%s' "$excl_line" | $GREP -qF 'ledger class' \
            || fr8_bad="${fr8_bad}$name: exemption line does not name the 'ledger class' — narrowed back to a single-filename statement; "
    fi
done

# T2 (one arm taken; see design.md Sec6 -> Tests Not Written for the declared remainder):
# per-corpus occurrence count for the exemption line itself, mirroring T7's own absence-half
# below with the same T1_ROOTS pair. Catches a second full exemption statement appearing at
# a third site — invisible to the two per-site span checks above, which only ever look at
# the two named files. Does not cover a duplicate drop clause in a fourth file or inside a
# loop's Step 3; that half exceeds the existence-and-pointer ceiling analysis.md funded and
# is declared rather than built.
if [ "${T1_ROOTS+set}" = set ]; then
    excl_files=$($GREP -rliF 'exempt from the one-final-output convention' "${T1_ROOTS[@]}" 2>/dev/null | sort -u)
    expected_excl_files=$(printf '%s\n' "$ORCHESTRATION" "$PLANNING_SKILL" | sort -u)
    [ "$excl_files" = "$expected_excl_files" ] \
        || fr8_bad="${fr8_bad}exemption sentence resolves outside the two named sites — found: $(printf '%s' "$excl_files" | tr '\n' ' '); "
else
    fr8_bad="${fr8_bad}T1_ROOTS is unset — this block must run after the T1 block, which declares it; "
fi

# Claim 1, the entry-format block (§6 → P7): scoped to planning/SKILL.md's own
# "### issues/<NNN-name>/" span, matching T7's start-and-terminator idiom. Guarded with an
# elif chain rather than `continue` since this check sits outside a loop — same effect as
# the loop block below and T7 itself: once the span cannot be built, the literal checks are
# skipped instead of running against an empty or wrongly-widened extraction.
if [ ! -s "$PLANNING_SKILL" ]; then
    fr8_bad="${fr8_bad}planning/SKILL.md missing or empty — cannot scope the issues/<NNN-name>/ span; "
elif ! $GREP -qF "$fr8_start" "$PLANNING_SKILL"; then
    fr8_bad="${fr8_bad}planning/SKILL.md: span start '$fr8_start' not found; "
elif ! awk -v s="$fr8_start" -v e="$fr8_end" 'index($0,s){f=1; next} f && index($0,e){found=1; exit} END{exit !found}' "$PLANNING_SKILL"; then
    fr8_bad="${fr8_bad}planning/SKILL.md: span terminator '$fr8_end' not found after '$fr8_start' — span would silently widen to EOF; "
else
    skill_span=$(awk -v s="$fr8_start" -v e="$fr8_end" 'index($0,s){f=1} f && index($0,e){exit} f' "$PLANNING_SKILL")
    printf '%s' "$skill_span" | $GREP -qF '**Dropped by:**' \
        || fr8_bad="${fr8_bad}planning/SKILL.md issues/<NNN-name>/ span: missing '**Dropped by:**' field name; "
    # §6 → P7 / §5.1: `**Round:**` is the field the design calls load-bearing by name and is
    # the entire content of the no-drop entry below the heading pinned next — it was deletable
    # with both suites green before this literal was added.
    printf '%s' "$skill_span" | $GREP -qF '**Round:**' \
        || fr8_bad="${fr8_bad}planning/SKILL.md issues/<NNN-name>/ span: missing '**Round:**' field name; "
    # Pinned to the heading's own shape, not the bare phrase 'No findings dropped' — that
    # phrase also occurs in the bullet's prose description above the fenced block, so a bare
    # phrase match stays green even after the no-drop heading itself is deleted from the block.
    printf '%s' "$skill_span" | $GREP -qF '## <YYYY-MM-DD> No findings dropped' \
        || fr8_bad="${fr8_bad}planning/SKILL.md issues/<NNN-name>/ span: missing the format block's '## <YYYY-MM-DD> No findings dropped' no-drop heading; "
fi

# Claim 2 used to live here: six named phrases inside each of the three fix loops' own
# "## Protocol Deviations" span, scoped so a clause relocated out of the span (while staying
# in the file) reddened. Retired with the three loops themselves — their byte-identical
# "**Add** an entry" clause is gone, and its replacement content (the dropped-findings write
# obligation and the Setup paste step) is pinned by its own dedicated assertions below,
# against the commands that now own it.

if [ -z "$fr8_bad" ]; then
    pass "the ledger-class exemption is stated at both full-statement sites and resolves nowhere else, and the entry-format block ships its three field/heading names"
else
    fail "the ledger-class exemption is stated at both full-statement sites and resolves nowhere else, and the entry-format block ships its three field/heading names" "$fr8_bad"
fi

# === The /ticket description bound and the planning-first read path ========================
#
# Two user-reported failures, recorded in planning/reviews-orphan/main-2b1a277/
# observed-failures.md: `/ticket` generated descriptions too long to scan, and the agent's
# default for a ticket question was a tracker round-trip over a local cache that already held
# the answer. Both fixes are rule text, so the test form is this repo's mandated one — a
# presence assertion pinning the shipped wording, which fails the day that wording moves.
# Waiver category 6 names that form explicitly as not-a-restatement.
#
# D-a and D-b are split rather than merged because they fail for different reasons and a
# merged assertion would report the wrong one: D-a is about a bound stated five times, D-b
# about two sites agreeing on one routing rule. D-b is the regression guard for the defect
# the round-1 review found — Step 6b was changed to split T3 and Critical Rule 12 was not.
#
# Both check position, not just presence. The first version of this block counted each
# literal across the whole file, and a round-2 reviewer showed what that misses: deleting
# the bound from the issue template and leaving a verbatim copy at the end of the file kept
# every count at exactly 1 and the suite green at 100/0. A rule in the wrong section is not
# the rule — the ledger entries claim these sentences sit where an author and a reviewer
# read them, so that is what gets asserted.

TICKET_DOC="$CLAUDE/commands/ticket.md"

# file, section-start anchor, section-end anchor, literal → prints a reason when the literal
# is missing, duplicated, or present but outside its section; prints nothing when it is where
# it belongs. Compares line numbers rather than extracting a span: every anchor below is
# checked unique first, so the arithmetic is exact and costs three greps instead of an awk
# range. The bounds-inverted branch is T7's CM2 guard — an end anchor renamed or hoisted
# above the start would otherwise make every containment test vacuously true.
d_at() {
    local f=$1 s=$2 e=$3 lit=$4 ns ne nl ls le ll
    # `--` before each pattern: an anchor that is itself a markdown bullet (e.g. `- **Minimality:**`)
    # starts with `-`, which grep otherwise parses as an option string rather than a pattern.
    ns=$($GREP -oF -- "$s" "$f" | wc -l | tr -d ' ')
    ne=$($GREP -oF -- "$e" "$f" | wc -l | tr -d ' ')
    nl=$($GREP -oF -- "$lit" "$f" | wc -l | tr -d ' ')
    [ "$ns" -eq 1 ] || { printf "section start '%.38s…' occurs %s time(s), want 1; " "$s" "$ns"; return; }
    [ "$ne" -eq 1 ] || { printf "section end '%.38s…' occurs %s time(s), want 1; " "$e" "$ne"; return; }
    [ "$nl" -eq 1 ] || { printf "'%.44s…' occurs %s time(s), want exactly 1; " "$lit" "$nl"; return; }
    ls=$($GREP -nF -- "$s" "$f" | head -1 | cut -d: -f1)
    le=$($GREP -nF -- "$e" "$f" | head -1 | cut -d: -f1)
    ll=$($GREP -nF -- "$lit" "$f" | head -1 | cut -d: -f1)
    [ "$le" -gt "$ls" ] \
        || { printf "section bounds inverted: end '%.28s…' at line %s is not after start '%.28s…' at line %s; " "$e" "$le" "$s" "$ls"; return; }
    # `-ge` on the start, not `-gt`: this corpus bans manual line wrapping, so a one-line rule
    # carries its own section anchor — Critical Rule 12's two literals sit on the very line that
    # opens its section. The end stays exclusive, since that line opens the next section.
    [ "$ll" -ge "$ls" ] && [ "$ll" -lt "$le" ] \
        || printf "'%.44s…' sits at line %s, outside its own section (lines %s..%s) — present but relocated; " "$lit" "$ll" "$ls" "$le"
}

echo "== D-a: /ticket states the description bound as a ceiling at all five sites, each inside its own section =="

da_bad=""
if [ ! -f "$TICKET_DOC" ]; then
    da_bad="commands/ticket.md does not resolve; "
else
    # The five sites the bound is stated at, each with the section that must carry it:
    # the issue template, the epic template, the Step 5 quality-rules list an author checks a
    # draft against, criterion T3 (the only one anything ever checks), and the Step 4 YAML
    # skeleton — the text present at the moment a description is actually written, which is
    # the site round 1 found still carrying the superseded instruction.
    # Fields are `start|end|literal`; no anchor or literal contains a pipe.
    da_sites=(
        '**Issue description (required sections):**|**Epic description — OMIT|**At most three sentences. Hard limit.** State the observable gap'
        '**Epic description — OMIT|**Quality rules:**|**At most three sentences. Hard limit**, the same bound the issue description carries'
        '**Quality rules:**|### 6. Review the Draft|**Descriptions are at most three sentences, issues and epics alike**'
        '**The criteria (paste verbatim):**|The Field column is Step 5|**Nothing unnecessary** — every sentence earns its place, and a description is at most three.'
        '# ── ISSUES (required unless creating milestone/epic only)|### 5. Description Templates|<at most three sentences: the observable gap and what it blocks'
    )
    for row in "${da_sites[@]}"; do
        IFS='|' read -r da_s da_e da_lit <<< "$row"
        da_bad="${da_bad}$(d_at "$TICKET_DOC" "$da_s" "$da_e" "$da_lit")"
    done

    # The ceiling is only unambiguous while no range form survives to contradict it. Three
    # range spellings were live before the fix and each would reinstate a floor of two, which
    # is what made an author pad a finished one-sentence description to reach it.
    for range in 'two or three sentences' 'Two or three sentences' '2–3 sentences' '2-3 sentences'; do
        ! $GREP -qF "$range" "$TICKET_DOC" \
            || da_bad="${da_bad}range form '$range' survives — a floor of two reinstates the padding the ceiling removes; "
    done

    # Whole-file absence, deliberately unlike the presence checks above: the superseded
    # instruction is wrong wherever it appears, so a copy anywhere is the defect. `-F` is
    # case-sensitive and the surviving "WHY it matters" in the Quality rules is uppercase,
    # so this does not match the correct text.
    ! $GREP -qF 'why it matters now' "$TICKET_DOC" \
        || da_bad="${da_bad}the superseded description instruction ('why it matters now') is back in the file; "
fi

if [ -z "$da_bad" ]; then
    pass "/ticket states the description bound as a ceiling at all five sites, each inside its own section, and no range form or superseded instruction survives"
else
    fail "/ticket states the description bound as a ceiling at all five sites, each inside its own section, and no range form or superseded instruction survives" "$da_bad"
fi

echo "== D-b: /ticket Step 6b and Critical Rule 12 agree on T3's split routing =="

db_bad=""
if [ ! -f "$TICKET_DOC" ]; then
    db_bad="commands/ticket.md does not resolve; "
else
    # Both halves of the split, at both sites. The failure this guards is one-sided drift:
    # Step 6b was changed to route T3's sentence count directly and Critical Rule 12 kept
    # sending all of T3 to the quorum, so an agent following the rule labelled *Critical*
    # restored the default-to-refute filter the split exists to bypass — silently, since
    # both sentences read as correct in isolation.
    # Site-scoped for the same reason D-a is: relocating Rule 12's two sentences into Step 6b's
    # prose would satisfy a whole-file count while the Critical Rules list — the summary a
    # reader trusts — loses the rule entirely. `start|end|literal`, no pipes in any field.
    db_rows=(
        "**6b — Confirm what it found.**|**6c — Apply, or ask.**|T3's sentence-count half is included directly too"
        "**6b — Confirm what it found.**|**6c — Apply, or ask.**|T1, T2 and T3's redundancy half go to a quorum"
        "12. **Review the draft before showing it**|Each example shows the required output|T4, T5 and T3's sentence count are decidable by reading and are included directly"
        "12. **Review the draft before showing it**|Each example shows the required output|T1, T2 and T3's redundancy half go to §5's two-adjudicator quorum"
    )
    for row in "${db_rows[@]}"; do
        IFS='|' read -r db_s db_e db_lit <<< "$row"
        db_bad="${db_bad}$(d_at "$TICKET_DOC" "$db_s" "$db_e" "$db_lit")"
    done

    # The pre-fix wording, which is what one-sided drift looks like on re-introduction: an
    # unsplit "T1, T2 and T3" with no "redundancy half" qualifier. Matching the bare phrase
    # would hit both corrected lines, so the absence check carries the clause that follows it.
    ! $GREP -qF 'T1, T2 and T3 go to §5' "$TICKET_DOC" \
        || db_bad="${db_bad}an unsplit 'T1, T2 and T3 go to §5' statement is back — T3's count would face the quorum again; "
fi

if [ -z "$db_bad" ]; then
    pass "/ticket Step 6b and Critical Rule 12 state T3's split routing on both halves, with no unsplit statement surviving"
else
    fail "/ticket Step 6b and Critical Rule 12 state T3's split routing on both halves, with no unsplit statement surviving" "$db_bad"
fi

echo "== D-d: every example description under ## Examples stays inside the three-sentence ceiling =="

dd_bad=""
if [ ! -f "$TICKET_DOC" ]; then
    dd_bad="commands/ticket.md does not resolve; "
else
    # Step 5 asserts "No example under `## Examples` runs past three sentences; match them",
    # and the examples are the few-shot a generator actually imitates — so an example that
    # outgrows the bound reinstates the verbose form while every wording assertion above stays
    # green. That was the one fail-open arm rounds 1 and 2 left open: the wording is pinned,
    # the thing the wording describes was not.
    #
    # Counting rule, deliberately simple and stated so a reader can predict it: a sentence ends
    # at `.`, `!` or `?` followed by a space or end of line, after closing brackets and quotes
    # are stripped. A version number ("v2.0") does not end one, because a digit follows.
    #
    # Three constructs overcount, each by one per occurrence: an abbreviation ("e.g. "), an
    # ellipsis ("… "), and an inline enumeration ("1. in-process, 2. shared"). All three fail
    # in the loud direction — a false red on a file whose author is already editing it — and
    # all three are register this bound exists to keep out of a ticket description anyway.
    # Stated here because a reader who trusts the rule as written would not predict them.
    #
    # Only the region after the `## Examples` heading is scanned. Step 5's own templates state
    # the bound in prose that is itself four sentences long, so a whole-file scan would fail on
    # the rule that defines the ceiling.
    dd_out=$(awk '
        /^## Examples$/ { in_ex = 1; next }
        !in_ex { next }
        # Every description key is counted here, independently of whether the body parser below
        # recognises its form. The two counts are compared in the shell: a description written
        # in a shape this scanner does not handle — a single-quoted scalar, a folded `>` block —
        # then shows up as a key with no checked body instead of vanishing from both tallies.
        /^[[:space:]]*description:/ { keys++ }
        /^[[:space:]]*description:[[:space:]]*\|/ { want = 1; next }
        /^[[:space:]]*description:[[:space:]]*"/ {
            body = $0; sub(/^[^"]*"/, "", body); sub(/"[^"]*$/, "", body); check(body, FNR); next
        }
        # Collection starts on the line after `description: |` whether or not a `# Description`
        # heading follows. Requiring the heading made the arm skip any block scalar without one,
        # and the file already carries three descriptions in exactly that shape (the inline
        # epic and milestone ones) — so converting one to a block scalar and adding a sentence
        # landed in a blind spot. No `next` here: the current line falls through to the rules
        # below so it is either a terminator or body text.
        want { coll = 1; buf = ""; start = FNR; want = 0 }
        coll && index($0, "# Description") { next }
        coll && (index($0, "# Acceptance Criteria") || index($0, "# Additional Notes")) { check(buf, start); coll = 0; next }
        coll && /^[[:space:]]*(labels|assignee|dependencies|milestone|id|title|weight):/ { check(buf, start); coll = 0; next }
        coll && /^```/ { check(buf, start); coll = 0; next }
        coll { buf = buf " " $0; next }
        END { if (coll) check(buf, start); printf "KEYS=%d SCANNED=%d\n", keys, seen }
        function check(text, ln,   n, t) {
            t = text " "
            gsub(/^[[:space:]]+/, "", t)
            if (t ~ /^[[:space:]]*$/) return
            seen++
            # Closing punctuation is stripped before counting, so a sentence ending inside a
            # parenthetical or a quote still terminates. Without this the rule read only a
            # terminator directly followed by whitespace, and `One. Two (with a note.) Three.
            # Four.` counted 3 of 4 — an undercount, which is the fail-open direction.
            # No apostrophe in this class, and none anywhere inside this awk program: it is a
            # single-quoted shell string, so one literal apostrophe — in the regex or in a
            # comment like this one — ends the string and the file stops parsing. Both
            # mistakes were made while writing this block and both were caught by bash -n.
            # A closing single quote after a sentence terminator does not occur in these
            # examples, whose inline scalars are double-quoted.
            gsub(/[)"\]]+/, "", t)
            n = gsub(/[.!?][[:space:]]/, "", t)
            if (n > 3) printf "line %d: example description runs %d sentences, ceiling is 3; ", ln, n
        }
    ' "$TICKET_DOC")

    dd_seen=${dd_out##*SCANNED=}
    dd_keys=${dd_out##*KEYS=}; dd_keys=${dd_keys%% SCANNED=*}
    dd_bad="${dd_bad}${dd_out%KEYS=*}"

    # Every description key must have produced a checked body. This is the arm that survives a
    # new example arriving in a form the body parser does not recognise: the key is counted
    # either way, so the two tallies diverge instead of both quietly reading 8.
    case "$dd_keys" in
        ''|*[!0-9]*) dd_bad="${dd_bad}the scan reported no description-key count — the extraction itself failed; " ;;
        *) [ "$dd_keys" = "$dd_seen" ] || dd_bad="${dd_bad}$dd_keys 'description:' key(s) under ## Examples but only $dd_seen body/ies were scanned — one is written in a form this scanner does not read (single-quoted scalar, folded '>' block), so its sentence count is unchecked; " ;;
    esac

    # Positive control, F5-style: an extraction that silently matches nothing would report a
    # clean ceiling over zero descriptions. The floor is the number actually present — eight:
    # five block-scalar issue descriptions plus three inline epic/milestone ones.
    #
    # It was 5 for one round, chosen as "the block-scalar examples that matter", and that was
    # fail-open in a way a reviewer found and a mutation confirmed: converting the three inline
    # `description: "…"` scalars to single quotes stopped the scanner seeing them, the count
    # fell to exactly 5, the control passed, and the pass line read "all 5 example
    # description(s)" — claiming full coverage of a set it had silently shrunk. A floor equal
    # to what is there cannot do that.
    #
    # Exact, not a floor, matching this suite's own `EXPECTED_TESTS` discipline: an item added
    # to a counted set bumps the count, and the bump is where the author confirms the scan
    # still sees everything. A floor cannot catch an addition that arrives unscanned — nine
    # examples with one invisible to the parser still clears any floor of eight.
    case "$dd_seen" in
        ''|*[!0-9]*) dd_bad="${dd_bad}the scan reported no description count — the extraction itself failed; " ;;
        *) [ "$dd_seen" -eq 8 ] || dd_bad="${dd_bad}$dd_seen example description(s) were scanned, expected exactly 8 (5 block-scalar + 3 inline) — an example was added or removed (bump this number), or the extraction stopped matching one of the two forms (a 'description: |' block, or an inline double-quoted 'description:'); " ;;
    esac
fi

if [ -z "$dd_bad" ]; then
    pass "all $dd_seen example description(s) under ## Examples stay inside the three-sentence ceiling Step 5 claims for them"
else
    fail "all example descriptions under ## Examples stay inside the three-sentence ceiling Step 5 claims for them" "$dd_bad"
fi

echo "== D-e: /research grades acceptance criteria and project fit, and both downstream phases read it =="

de_bad=""
RESEARCH_DOC="$CLAUDE/commands/research.md"
DESIGN_DOC="$CLAUDE/commands/design.md"
RD_DOC="$CLAUDE/commands/review-design.md"

# Extracted by heading rather than by span anchors: the section's own title occurs six times
# in the file (the heading, two forward pointers, the Phase 2/3 mandate, and the example
# block), so `d_at`'s uniqueness requirement cannot bind here. A missing anchor is a content
# regression — the section renamed or deleted — and becomes this assertion's failure.
de_raw=$(extract-section "$RESEARCH_DOC" "## Acceptance Criteria Assessment" 2>&1)
de_status=$?
if [ "$de_status" -ne 0 ]; then
    de_bad="${de_bad}extract-section could not read '## Acceptance Criteria Assessment' from commands/research.md: ${de_raw}; "
else
    # The four verdicts and the three decision markers are the vocabulary every downstream
    # reader keys on. The two rules after them are the ones whose loss changes behaviour
    # rather than wording: an uncited ALREADY MET removes work on a guess, and an AI-side drop
    # narrows scope that belongs to the user.
    # The first two are anchored to their table cell (`| … |`), not to the bare term: both occur
    # again in the section's prose — `FEASIBLE` in the user-decision rule, `ALREADY MET` three
    # more times — so a rename confined to the verdict table would otherwise leave the pin green
    # and the section's vocabulary disagreeing with itself. The other two carry a `<placeholder>`,
    # which is itself the table-row anchor, so they need no bars.
    for lit in \
        '| `FEASIBLE` |' '| `ALREADY MET` |' '`INFEASIBLE: <what blocks it>`' '`DROP CANDIDATE: <why>`' \
        '`→ KEEP`' '`→ REVISED: <new wording>`' '`→ DROPPED: <reason>`' \
        'No citation, no verdict' \
        'The graded list covers every acceptance criterion the ticket text states' \
        'a prior decision corroborates it and never replaces it' \
        'Present every AC that is **not** `FEASIBLE`' \
        'on your own authority' 'never treat silence as a decision' \
        '`FITS`' '`TENSION: <what>`' '`MISFIT: <what>`' \
        'It never silently redirects the issue' \
        'MUST treat `## Acceptance Criteria Assessment` as the authoritative AC set'
    do
        printf '%s\n' "$de_raw" | $GREP -qF "$lit" \
            || de_bad="${de_bad}research.md's AC section no longer carries '${lit:0:44}…'; "
    done

    # The precondition is the guard against the worst failure this step can have: an AC the
    # agent invented, graded, and recorded in a form a later reader cannot tell from the
    # ticket's own.
    printf '%s\n' "$de_raw" | $GREP -qF 'Never reconstruct an AC from the codebase' \
        || de_bad="${de_bad}research.md's AC section no longer bars reconstructing an AC; "

    # Both graded subsections must send the reader to the `search docs` run already on the page
    # before re-reading anything. Without this the step re-derives from code what the planning
    # index already answers, and a TENSION against planned-but-unwritten work is invisible to a
    # code read — which is how the first version of this section shipped.
    printf '%s\n' "$de_raw" | $GREP -qF 'Read `## Prior Context` before re-reading anything' \
        || de_bad="${de_bad}research.md's AC section no longer points at the Action 1 search-docs run as first evidence; "
    printf '%s\n' "$de_raw" | $GREP -qF 'Start from `## Prior Context`, not from a fresh read' \
        || de_bad="${de_bad}research.md's Project Fit subsection no longer starts from the search-docs run; "

    # The three rules a review found missing on the first draft, each a silent scope change if
    # it goes: an unmarked FEASIBLE AC read as excluded rather than active (which would drop
    # the majority of every ticket's ACs), an unanswered recommendation written up as dropped,
    # and the fit verdict skipped on a pass that has no ACs to grade.
    printf '%s\n' "$de_raw" | $GREP -qF 'it is in scope exactly as the ticket states it' \
        || de_bad="${de_bad}research.md no longer states that an unmarked FEASIBLE AC is in scope as written; "
    printf '%s\n' "$de_raw" | $GREP -qF 'unresolved, not dropped' \
        || de_bad="${de_bad}research.md no longer distinguishes an unanswered recommendation from a dropped one; "
    printf '%s\n' "$de_raw" | $GREP -qF '**`## Project Fit` is unconditional.**' \
        || de_bad="${de_bad}research.md no longer runs Project Fit unconditionally — a no-ticket or no-AC pass would skip the fit judgement; "

    # The fit half needs its own decision markers for the same reason the AC half does: without
    # them a TENSION the agent raised is byte-identical to one the user approved, and both
    # consumers are told to treat an approved one as settled — so the guardrail against
    # redirecting an issue becomes a way of suppressing a real misfit. Pinned at all three
    # sites below, because a marker vocabulary that disagrees across files is this corpus's
    # dominant failure class.
    for lit in '`→ PROCEED: <reason>`' '`→ REDIRECTED: <what changes>`' \
               '**An unmarked `TENSION` or `MISFIT` is an open question, not an approved trade-off.**'
    do
        printf '%s\n' "$de_raw" | $GREP -qF "$lit" \
            || de_bad="${de_bad}research.md's Project Fit subsection no longer carries '${lit:0:40}…'; "
    done
fi

$GREP -qF 'key on its decision marker, not on the bare verdict' "$DESIGN_DOC" \
    || de_bad="${de_bad}commands/design.md no longer keys Project Fit on its decision marker — an unasked concern would read as an approved trade-off; "
$GREP -qF 'never put to the user' "$RD_DOC" \
    || de_bad="${de_bad}commands/review-design.md no longer flags a design built on an unmarked fit concern; "
$GREP -qF 'Grade the design against the redirected scope' "$RD_DOC" \
    || de_bad="${de_bad}commands/review-design.md has no → REDIRECTED branch — a design following the pre-redirect scope would pass; "

# Design-side routing, pinned at its own site: the section is only authoritative if an entry
# with no marker is read as active. The first draft said "design the entries recorded KEEP and
# REVISED", which excluded every plain FEASIBLE AC — the majority — with nothing recording it.
#
# Four pins, not two heading names. A review showed that pinning only the headings let the
# bullet be stripped to "read it first" with every operative clause gone and this assertion
# still green — while its pass message claimed /design consumed the section.
$GREP -qF '**Every entry is in scope unless it is recorded `→ DROPPED`.**' "$DESIGN_DOC" \
    || de_bad="${de_bad}commands/design.md no longer treats an unmarked AC entry as in scope; "
$GREP -qF 'is unresolved, not inactive' "$DESIGN_DOC" \
    || de_bad="${de_bad}commands/design.md no longer routes an undecided non-FEASIBLE verdict into Q&A; "
$GREP -qF 'design nothing for a `→ DROPPED` one' "$DESIGN_DOC" \
    || de_bad="${de_bad}commands/design.md no longer excludes a DROPPED AC from the design; "
$GREP -qF '§6 covers it with a regression test' "$DESIGN_DOC" \
    || de_bad="${de_bad}commands/design.md no longer turns an ALREADY MET → KEEP into a regression test — the only downstream check on a wrong citation; "

# The step's invocation, pinned upstream for the same reason the consumers are pinned
# downstream: delete Action 6 and the Output bullet and the section survives intact with every
# literal matching, while no agent is ever told to run it. The feature becomes documentation.
#
# Section-scoped, not whole-file. The first version of these three used `$GREP … "$RESEARCH_DOC"`
# while the comment above claimed they proved the sites — the same defect a review had just
# corrected two blocks up, repeated one round later. A relocated literal satisfied a whole-file
# grep with the operative instruction gone.
# Both sections are extracted once, here, before any use. The first version of this put the
# `## Actions` extraction *after* the block that reads it and guarded that read with
# `${de_act_status:-1}` — so on an unset variable the two invocation pins silently skipped
# while the pass banner still claimed them. That is the self-skipping guard this suite exists
# to catch, introduced in the fix for a finding about weak pinning.
de_act_raw=$(extract-section "$RESEARCH_DOC" "## Actions" 2>&1)
de_act_status=$?
de_out_raw=$(extract-section "$RESEARCH_DOC" "## Output" 2>&1)
de_out_status=$?
[ "$de_act_status" -eq 0 ] \
    || de_bad="${de_bad}extract-section could not read '## Actions' from commands/research.md: ${de_act_raw}; "
[ "$de_out_status" -eq 0 ] \
    || de_bad="${de_bad}extract-section could not read '## Output' from commands/research.md: ${de_out_raw}; "

if [ "$de_out_status" -eq 0 ]; then
    printf '%s\n' "$de_out_raw" | $GREP -qF 'section **when the ticket text states acceptance criteria**' \
        || de_bad="${de_bad}research.md's ## Output no longer lists the AC section conditionally; "
fi

if [ "$de_act_status" -eq 0 ]; then
    # The invocation and the agent brief, scoped to `## Actions` — the site, not the file.
    printf '%s\n' "$de_act_raw" | $GREP -qF 'Grade each acceptance criterion and the issue' \
        || de_bad="${de_bad}research.md's ## Actions no longer carries the Action that invokes the AC grading; "
    printf '%s\n' "$de_act_raw" | $GREP -qF '**Brief the agent on the AC grading before spawning it.**' \
        || de_bad="${de_bad}research.md's ## Actions no longer briefs the agent on the grading before launch — the verdicts would need a second investigation; "

    # The second query's licence and the ban on pasting it into `## Prior Context`. Split into
    # two shorter literals rather than one sentence: the original carried the ordinal "during
    # Action 6", so inserting any Action into the list reddened a pin for a renumbering that
    # changes no rule, and the scoping the ordinal appeared to supply is already supplied by
    # the extraction above.
    printf '%s\n' "$de_act_raw" | $GREP -qF 'One query is mandatory here' \
        || de_bad="${de_bad}research.md Action 1 no longer states that one query is mandatory; "
    printf '%s\n' "$de_act_raw" | $GREP -qF 'a second, narrower one is permitted' \
        || de_bad="${de_bad}research.md Action 1 no longer licenses the one permitted second query; "
    printf '%s\n' "$de_act_raw" | $GREP -qF 'never paste it into `## Prior Context`' \
        || de_bad="${de_bad}research.md Action 1 no longer bars pasting a second run into ## Prior Context; "
fi

# A section nobody reads is dead weight, so the two phases that consume it are pinned too —
# this is the wiring that makes a DROPPED entry actually stop reaching a design and a review.
$GREP -qF '## Acceptance Criteria Assessment' "$DESIGN_DOC" \
    || de_bad="${de_bad}commands/design.md no longer reads '## Acceptance Criteria Assessment'; "
$GREP -qF '## Project Fit' "$DESIGN_DOC" \
    || de_bad="${de_bad}commands/design.md no longer reads '## Project Fit'; "
$GREP -qF '**Acceptance Criteria Guardrail' "$RD_DOC" \
    || de_bad="${de_bad}commands/review-design.md no longer carries the Acceptance Criteria Guardrail; "
$GREP -qF 'do not flag a design for failing to cover it' "$RD_DOC" \
    || de_bad="${de_bad}review-design.md no longer bars flagging a design for a DROPPED AC; "

if [ -z "$de_bad" ]; then
    pass "/research's AC-assessment section carries its four verdicts, three decision markers, citation and no-self-drop rules and three fit verdicts, and /design and /review-design both consume it"
else
    fail "/research's AC-assessment section carries its four verdicts, three decision markers, citation and no-self-drop rules and three fit verdicts, and /design and /review-design both consume it" "$de_bad"
fi

echo "== D-c: orchestration/SKILL.md carries the planning-first read path with its carve-outs =="

dc_bad=""
if [ ! -f "$ORCHESTRATION" ]; then
    dc_bad="orchestration/SKILL.md does not resolve; "
else
    DC_START='## Read `planning/` first, call the tracker second'
    DC_END='**Usage Instructions:**'

    # Order probe before extraction, with the extraction's own index()-after-index()
    # semantics — T7's CM2 guard, which this block shipped without and a round-2 reviewer
    # reproduced: renaming the terminator left the range running to EOF and D-c still passed,
    # so every clause check below was satisfied from a span that was no longer the section.
    if ! awk -v s="$DC_START" -v e="$DC_END" \
        'index($0,s){f=1; next} f && index($0,e){found=1; exit} END{exit !found}' "$ORCHESTRATION"; then
        dc_bad="${dc_bad}section terminator '$DC_END' does not occur after the heading — the span would silently widen to EOF; "
    else
        dc_span=$(awk -v s="$DC_START" -v e="$DC_END" 'index($0,s){f=1} f && index($0,e){exit} f' "$ORCHESTRATION")
    fi

    if [ -n "$dc_bad" ]; then
        : # the span is untrustworthy — the clause checks below would grade the wrong text
    elif [ -z "$dc_span" ]; then
        dc_bad="the planning-first section does not resolve between its heading and '$DC_END'; "
    else
        # Five load-bearing clauses. The first three are the rule; the last two are the
        # carve-outs without which it misfires — one on live state the cache cannot know,
        # one on calls that must not be offered back to the user who just asked for them.
        dc_clauses=(
            '`planning/` is the first stop and `projctl` is the fallback'
            '`projctl search docs`, `planning status` and `planning verify` are local; `projctl load` and `projctl search issues` are not'
            'Offer the tracker call; do not make it silently, and do not silently skip it'
            '**Go to the tracker without checking the cache when the question is about live state**'
            '**Two calls are outside this rule entirely — make them, do not offer them.**'
            '**`projctl planning status` is the read path for workflow state'
        )
        for lit in "${dc_clauses[@]}"; do
            printf '%s\n' "$dc_span" | $GREP -qF "$lit" \
                || dc_bad="${dc_bad}section missing '${lit:0:50}…'; "
        done

        # The carve-out is only operative while it names where the mandated calls live. A
        # carve-out that states the principle without its sites leaves a reader to decide
        # which calls qualify, which is the judgement it exists to remove.
        for site in 'issue-folder-resolve/SKILL.md` Step 2' '/ticket` Step 2' 'Critical Rule 3'; do
            printf '%s\n' "$dc_span" | $GREP -qF "$site" \
                || dc_bad="${dc_bad}the explicit-invocation carve-out no longer names '$site'; "
        done

        # The read-path change must not have widened into a write-path change. Both Critical
        # Rules it promises to leave intact are asserted at their own sites, not inside the
        # span — the span only restates them.
        $GREP -qF 'Never bypass projctl' "$ORCHESTRATION" \
            || dc_bad="${dc_bad}the 'Never bypass projctl' rule is gone from orchestration/SKILL.md; "
        $GREP -qF 'Always use `/ticket` for any issue creation or weight mutation' "$CLAUDE_MD" \
            || dc_bad="${dc_bad}the '/ticket' issue-creation rule is gone from CLAUDE.md; "
        printf '%s\n' "$dc_span" | $GREP -qF 'Every write still goes through `projctl`' \
            || dc_bad="${dc_bad}the section no longer restates that writes are unaffected; "
    fi
fi

if [ -z "$dc_bad" ]; then
    pass "orchestration/SKILL.md's planning-first section carries all five clauses, the explicit-invocation carve-out names its three mandated-call sites, and both write-path Critical Rules are intact"
else
    fail "orchestration/SKILL.md's planning-first section carries all five clauses, the explicit-invocation carve-out names its three mandated-call sites, and both write-path Critical Rules are intact" "$dc_bad"
fi

# === The self-authored requirement and the §3-is-not-a-clearance clause (mechanism-
# proportionality step 8) =====================================================================
#
# §3 and §5 share one author, so a requirement written to fit the mechanism cleared both
# Minimality tests by construction. Two clauses close that; one pass/fail pair covers both
# sites and the contract keeping their wordings apart. No positive list-size control: a
# presence-inside-span check cannot pass on an empty extraction, and an exact size would
# redden on the next ordinary flag-rule addition.

echo "== D-f: the self-authored-requirement flag item and the §3-is-not-a-clearance clause =="

df_bad=""
DF_DESIGN_DOC="$CLAUDE/commands/review-design.md"
DF_CODE_DOC="$CLAUDE/commands/review-code.md"
DF_DESIGN_PHRASE='exists to justify the chosen mechanism rather than to constrain it'
DF_CODE_PHRASE='A §3 requirement is not a clearance'
DF_CODE_OPERATIVE_PHRASE='would deleting it force a caller to do something no compiler and no test already check'

if [ ! -f "$DF_DESIGN_DOC" ]; then
    df_bad="${df_bad}commands/review-design.md does not resolve; "
fi
if [ ! -f "$DF_CODE_DOC" ]; then
    df_bad="${df_bad}commands/review-code.md does not resolve; "
fi

if [ -n "$df_bad" ]; then
    : # a renamed or moved command file — every check below would grade the wrong (or no) text
else
    # Flag-list membership: a whole-file count cannot tell the Flag list from the Do-NOT-flag
    # list below it, so d_at compares line positions and a move between them reddens.
    df_bad="${df_bad}$(d_at "$DF_DESIGN_DOC" '**Flag (design-level concerns):**' '**Ticket Constraint Guardrail (applies to all flag rules above):**' "$DF_DESIGN_PHRASE")"

    # A line, not a span: `— flag as Medium` already occurs on the sibling §3-admission item,
    # so the design-side phrase is the anchor instead of a file-wide-unique suffix.
    df_sev_line=$($GREP -m1 -F -- "$DF_DESIGN_PHRASE" "$DF_DESIGN_DOC")
    if [ -z "$df_sev_line" ] \
       || ! printf '%s' "$df_sev_line" | $GREP -qE -- '— flag as Medium$' \
       || ! printf '%s' "$df_sev_line" | $GREP -qF -- 'rests on the item alone' \
       || ! printf '%s' "$df_sev_line" | $GREP -qF -- 'referent cites a source outside the design itself and is exempt' \
       || ! printf '%s' "$df_sev_line" | $GREP -qF -- 'exempt only if the cited Clarification chose the mechanism'; then
        df_bad="${df_bad}the design-side item ('$df_sev_line') must end '— flag as Medium', carry 'rests on the item alone', exempt the out-of-reach referents, and condition the 'decision' exemption on the Clarification choosing the shape — one of those four is missing, so the item is ungraded, regraded, reworded to a shape-only or tag-only test, or has lost a tag exemption; "
    fi

    # One extraction, not two d_at calls: a span bound was one line wide only while
    # `- **Design adherence:**` sat directly below, so inserting any bullet between them
    # silently widened it and re-admitted the sibling-bullet relocation. Both literals must be
    # on the line — the headline alone is a label with nothing to apply, the question alone
    # loses what it applies to.
    df_min_n=$($GREP -oF -- '- **Minimality:**' "$DF_CODE_DOC" | wc -l | tr -d ' ')
    df_min_line=$($GREP -m1 -F -- '- **Minimality:**' "$DF_CODE_DOC")
    if [ "$df_min_n" -ne 1 ]; then
        df_bad="${df_bad}'- **Minimality:**' occurs $df_min_n time(s) in commands/review-code.md, want exactly 1 — the extraction below cannot be trusted to grab the Minimality bullet; "
    elif ! printf '%s' "$df_min_line" | $GREP -qF -- "$DF_CODE_PHRASE"; then
        df_bad="${df_bad}the §3-is-not-a-clearance clause is not on commands/review-code.md's Minimality bullet line — deleted, or relocated into a sibling Review Scope bullet; "
    elif ! printf '%s' "$df_min_line" | $GREP -qF -- "$DF_CODE_OPERATIVE_PHRASE"; then
        df_bad="${df_bad}the earn-itself question is not on commands/review-code.md's Minimality bullet line — the headline was kept and the question trimmed, leaving a label with nothing to apply; "
    fi

    # Cross-absence, both directions: the realistic edit is a pass unifying two rules that
    # read as near-duplicates, which moves one phrase into the other file and reddens here.
    ! $GREP -qF -- "$DF_DESIGN_PHRASE" "$DF_CODE_DOC" \
        || df_bad="${df_bad}the design-side phrase has leaked into commands/review-code.md — the two clauses were unified on the design-side wording; "
    ! $GREP -qF -- "$DF_CODE_PHRASE" "$DF_DESIGN_DOC" \
        || df_bad="${df_bad}the code-side phrase has leaked into commands/review-design.md — the two clauses were unified on the code-side wording; "

    # Pre-fix adjacency absent: the step-1 bullet ran the §3/§5 sentence straight into the
    # public-API sentence. That sentence survives verbatim (NFR-2), so an absence check on it
    # alone would fail on the shipped text — what must die is the adjacency itself, which this
    # checks by matching across the join.
    ! $GREP -qF -- 'no §5 contract. This covers public API surface too' "$DF_CODE_DOC" \
        || df_bad="${df_bad}commands/review-code.md's Minimality bullet reverted to its step-1 form — the new clause is no longer between the §3/§5 sentence and the public-API sentence; "

    # Delivery mandate: FR-7 names the Review Scope section on Actions item 1's must-include
    # enumeration, by prose rather than the heading literal, so the `## Review Scope` anchor
    # the code-side presence check above relies on stays the file's only occurrence.
    #
    # Uniqueness backstop: unlike df_sev_line above — which rides on DF_DESIGN_PHRASE's own
    # file-wide d_at check — this literal has no sibling check forcing it to occur once, so a
    # second occurrence would silently feed the wrong line through -m1. Count occurrences
    # directly rather than lines: never `-cF`, since this corpus bans manual line wrapping
    # and several statements can share one line.
    # FR-7's reach to the §5 adjudicators. A code-side minimality finding is a presence claim,
    # so §4's mechanical class does not cover it and it reaches the adjudicators — where one
    # holding no criterion defaults to refute. The clause closing that is rule text in a live
    # file, so it is pinned like any other; without this it can be trimmed with nothing red.
    $GREP -qF -- 'pasted the way they reached the providers' "$DF_CODE_DOC" \
        || df_bad="${df_bad}commands/review-code.md no longer pastes the Review Scope section into the adjudicator prompts — a code-side minimality finding meets default-to-refute with no criterion in hand; "

    df_mandate_n=$($GREP -oF 'Every provider prompt must include' "$DF_CODE_DOC" | wc -l | tr -d ' ')
    if [ "$df_mandate_n" -ne 1 ]; then
        df_bad="${df_bad}'Every provider prompt must include' occurs $df_mandate_n time(s) in commands/review-code.md, want exactly 1 — the -m1 extraction below cannot be trusted to grab the delivery-mandate line; "
    fi
    df_mandate_line=$($GREP -m1 -F 'Every provider prompt must include' "$DF_CODE_DOC")
    if [ -z "$df_mandate_line" ] || ! printf '%s' "$df_mandate_line" | $GREP -qF 'Review Scope'; then
        df_bad="${df_bad}commands/review-code.md's must-include enumeration ('$df_mandate_line') no longer names the Review Scope section — FR-7's delivery mandate is trimmed, reopening the code-side delivery gap; "
    fi
    # M5 (bounded-correction code review): the enumeration said "the ledger" when ## Setup now
    # describes two — the observed-failure ledger and the dropped-findings ledger. Name both,
    # so dropping either from a provider prompt is visible here, not only in Setup's own prose.
    if [ -z "$df_mandate_line" ] || ! printf '%s' "$df_mandate_line" | $GREP -qF 'dropped-findings ledger'; then
        df_bad="${df_bad}commands/review-code.md's must-include enumeration ('$df_mandate_line') does not name the dropped-findings ledger alongside the observed-failure ledger; "
    fi
fi

if [ -z "$df_bad" ]; then
    pass "the self-authored-requirement flag item sits in the design-level Flag list at Medium with its firing condition stated, the §3-is-not-a-clearance clause and its operative earn-itself question both sit within review-code.md's Minimality bullet without reverting to its step-1 form, neither wording leaked into the other file, and FR-7's delivery mandate names it"
else
    fail "the self-authored-requirement flag item sits in the design-level Flag list at Medium with its firing condition stated, the §3-is-not-a-clearance clause and its operative earn-itself question both sit within review-code.md's Minimality bullet without reverting to its step-1 form, neither wording leaked into the other file, and FR-7's delivery mandate names it" "$df_bad"
fi

# D-g: /mr gates on a code review and a /verify run before opening an MR. The step tracks no
# state of its own, so text in one step is all there is to assert. Position is half the
# contract — a gate firing after Step 3 writes the YAML is not a gate.

echo "== D-g: /mr gates on code review and verification before opening an MR =="

dg_bad=""
DG_DOC="$CLAUDE/commands/mr.md"
DG_STEP='### 1a. Confirm the work was code-reviewed and verified'

if [ ! -f "$DG_DOC" ]; then
    dg_bad="${dg_bad}commands/mr.md does not resolve; "
else
    # Presence and position together: a step moved after Step 3 is still present file-wide.
    dg_bad="${dg_bad}$(d_at "$DG_DOC" '### 1. Analyze Current Branch' '### 2. Verify Issue Acceptance Criteria' "$DG_STEP")"

    # Span-scoped, so the tokens below cannot match elsewhere in a 300-line file.
    dg_span=$(awk '/^### 1a\./{f=1} /^### 2\./{f=0} f' "$DG_DOC")

    # Both commands: the code-review half came second and is the one a trim would drop.
    for dg_cmd in '/review-code' '/verify'; do
        printf '%s' "$dg_span" | $GREP -qF "$dg_cmd" \
            || dg_bad="${dg_bad}the step no longer names ${dg_cmd} — half the gate is gone while the heading still promises both; "
    done

    # Three states, not two: a review that ran and returned CHANGES REQUESTED must not read as
    # the gate satisfied, or open findings sit on disk unmentioned.
    printf '%s' "$dg_span" | $GREP -qF 'The review having *run* is not the gate being met' \
        || dg_bad="${dg_bad}the step no longer distinguishes a review that returned CHANGES REQUESTED or REJECTED from one that never ran; "

    # Active-section scoping — the recorded observed failure: progress.md holds other entries,
    # so a whole-file grep reports another issue's verification as this branch's. `projctl
    # planning status` reports Active entries only, which is that scoping in the tool. Pin the
    # COMMAND, not the comment: an earlier version greped the rationale prose, so reverting the
    # command while keeping the comment passed every check.
    printf '%s' "$dg_span" | $GREP -qF 'projctl planning status' \
        || dg_bad="${dg_bad}the step no longer reads planning state through projctl planning status — a whole-file grep answers with another issue's verification; "

    # Marker set derived from verify.md, not hardcoded: all three on-device: values mean the
    # run happened, including 'not asked', so naming only some reads a real run as absent. A
    # fourth value added there reddens here until this step names it.
    DG_VERIFY_DOC="$CLAUDE/commands/verify.md"
    if [ ! -f "$DG_VERIFY_DOC" ]; then
        dg_bad="${dg_bad}commands/verify.md does not resolve, so the on-device marker set cannot be derived; "
    else
        # Process substitution, not a pipe: a `while read` on the right of a pipe runs in a
        # subshell and every dg_bad append inside it would be discarded, passing silently.
        while IFS= read -r dg_marker; do
            printf '%s' "$dg_span" | $GREP -qF "$dg_marker" \
                || dg_bad="${dg_bad}Step 1a does not name the /verify marker '$dg_marker' — a run that wrote it would read as never run; "
        done < <($GREP -oE 'on-device: [a-z ()-]+' "$DG_VERIFY_DOC" | sort -u)
    fi

    # Propose-and-wait is the requested action: detect-and-say-nothing passes every other
    # predicate here, so without this the step loses its purpose with the suite green.
    printf '%s' "$dg_span" | $GREP -qF 'Open the MR without it' \
        || dg_bad="${dg_bad}Step 1a no longer offers the propose-and-wait choice — it would detect without proposing, which is the behaviour the step exists to provide; "
fi

if [ -z "$dg_bad" ]; then
    pass "/mr Step 1a sits between Steps 1 and 2, names both /review-code and /verify, separates a non-approving review from an absent one, reads planning state through projctl planning status, names every on-device marker /verify writes, and still offers the propose-and-wait choice"
else
    fail "/mr Step 1a sits between Steps 1 and 2, names both /review-code and /verify, separates a non-approving review from an absent one, reads planning state through projctl planning status, names every on-device marker /verify writes, and still offers the propose-and-wait choice" "$dg_bad"
fi

echo "== Premise-gap fix 1: the scheduled-deletion manifest =="

# planning/genai-automations/review-code-premise-gap.md, and the code review of the fix itself
# (planning/genai-automations/review-code-premise-gap/code-review.md). All three fixes are prose
# the orchestrator pastes into agent prompts, so nothing downstream errors when one goes missing —
# a review simply stops asking the question and reports APPROVED. Split into three assertions,
# one per fix, following D-a/D-b: they fail for three unrelated reasons (manifest routing, frame
# content, channel independence) and a merged assertion reports the wrong one.
PG_CODE_DOC="$CLAUDE/commands/review-code.md"
PG_REQ_DOC="$CLAUDE/skills/workflows/planning/REVIEW-REQUEST-TEMPLATE.md"
PG_PROTOCOL="$CLAUDE/skills/domains/quality-attributes/references/consensus-review-protocol.md"
PG_GATE="$CLAUDE/skills/workflows/review-hard-gate/SKILL.md"
PG_OUTFMT="$CLAUDE/skills/workflows/review-output-format/SKILL.md"
PG_NO_DELETIONS='No deletions are scheduled by this design.'
PG_FLAG_CLAUSE='presents as a live part of the model'

pg1_bad=""
for pg_f in "$PG_CODE_DOC" "$PG_REQ_DOC"; do
    [ -s "$pg_f" ] || pg1_bad="${pg1_bad}${pg_f#"$CLAUDE"/} is missing or empty — every check below would grade no text; "
done

if [ -z "$pg1_bad" ]; then
    pg_setup=$(extract-section "$PG_CODE_DOC" '## Setup' 2>&1)
    pg_setup_rc=$?
    if [ "$pg_setup_rc" -ne 0 ] || [ -z "$pg_setup" ]; then
        pg1_bad="${pg1_bad}extract-section on review-code.md '## Setup' failed or returned empty (rc=$pg_setup_rc): $pg_setup; "
    else
        # The producer half. Three clauses, each its own failure: the route to the request
        # section, the no-op literal that separates "nothing scheduled" from "never asked",
        # and the per-prompt delivery clause — without the last, the manifest reaches Codex
        # only, and Codex is not the channel that missed the defect.
        printf '%s\n' "$pg_setup" | $GREP -qF '## Scheduled Deletions' \
            || pg1_bad="${pg1_bad}review-code.md Setup does not route the deletion list into the request's ## Scheduled Deletions section; "
        printf '%s\n' "$pg_setup" | $GREP -qF "$PG_NO_DELETIONS" \
            || pg1_bad="${pg1_bad}review-code.md Setup states no no-deletions-scheduled literal, so an omitted list reads as an absent question; "
        printf '%s\n' "$pg_setup" | $GREP -qF 'in each agent prompt and in the review-request' \
            || pg1_bad="${pg1_bad}review-code.md Setup no longer routes the deletion list into each agent prompt — a manifest that reaches only the Codex request restores the gap; "
        printf '%s\n' "$pg_setup" | $GREP -qF "$PG_FLAG_CLAUSE" \
            || pg1_bad="${pg1_bad}review-code.md Setup ships the list with no flag instruction attached — an unlabelled list asks nobody to check it; "
        # No-design arm: this very fix was reviewed with no design doc and no analysis.md, so a
        # rule conditioned only on "the design schedules none" matches neither arm and the topic
        # is silently omitted.
        printf '%s\n' "$pg_setup" | $GREP -qF 'no design doc at all' \
            || pg1_bad="${pg1_bad}review-code.md Setup has no arm for a review with no design doc, so that review omits the topic rather than stating the no-op; "
    fi

    pg_req_section=$(extract-section "$PG_REQ_DOC" '## Scheduled Deletions' 2>&1)
    pg_req_rc=$?
    if [ "$pg_req_rc" -ne 0 ] || [ -z "$pg_req_section" ]; then
        pg1_bad="${pg1_bad}REVIEW-REQUEST-TEMPLATE.md carries no non-empty ## Scheduled Deletions section (rc=$pg_req_rc), so the manifest never reaches Codex; "
    else
        # Bound to the instruction sentence, not the section body: the literal also occurred
        # inside the ~~~markdown placeholder, where it asserted the no-op for an unfilled
        # section and satisfied a body-scoped grep either way.
        printf '%s\n' "$pg_req_section" | $GREP -qE "literal line \`$PG_NO_DELETIONS\`" \
            || pg1_bad="${pg1_bad}the request template's ## Scheduled Deletions instruction sentence no longer names the no-op literal; "
        printf '%s\n' "$pg_req_section" | $GREP -qF "$PG_FLAG_CLAUSE" \
            || pg1_bad="${pg1_bad}the request template's ## Scheduled Deletions section carries no flag instruction; "
        printf '%s\n' "$pg_req_section" | $GREP -qF 'external MR' \
            || pg1_bad="${pg1_bad}the request template has no escape for a review type with no design doc or ticket table, so those requests default to the placeholder; "
        # The placeholder must not assert the no-op — an unfilled fence would then read as a
        # filled answer, the shape the sibling ledger section records reaching a review twice.
        pg_fence=$(printf '%s\n' "$pg_req_section" | awk '/^~~~/{f=!f;next} f')
        if printf '%s\n' "$pg_fence" | $GREP -qF "$PG_NO_DELETIONS"; then
            pg1_bad="${pg1_bad}the request template's placeholder fence asserts the no-op literal, so an unfilled section is indistinguishable from a filled one; "
        fi
    fi
fi

if [ -z "$pg1_bad" ]; then
    pass "fix 1: the deletion manifest has a producer routing it to every agent prompt and to the request, a carrier section, a flag instruction at both sites, a no-design arm at both sites, and a placeholder that does not assert the no-op"
else
    fail "fix 1: the deletion manifest has a producer routing it to every agent prompt and to the request, a carrier section, a flag instruction at both sites, a no-design arm at both sites, and a placeholder that does not assert the no-op" "$pg1_bad"
fi

echo "== Premise-gap fix 2: the three-row artifact-to-pending-work relation table =="

# The incident's wrong answer was row 3 graded as row 2 under a binary marked/unmarked test. The
# treatment cell is the entire instruction, so each row is pinned as a WHOLE line and the two
# carriers are compared byte-for-byte — a subject-only pin admitted rewriting the treatment to
# "Finding — mark the divergence and keep the rule" with this suite green, which is the mutation
# that re-enacts the failure. Same idiom as t7_domain_clauses / adjudication_lines / fr8_add_lines.
PG_ROW_DELETES='| Describes something the pending work **deletes** | Do not teach it as part of the model — the rule is moot, not merely unmarked |'
PG_BINARY_TEST='A divergence that is marked is not a finding'

pg2_bad=""
# Rows are extracted from the section that must carry them, not file-wide: a table relocated out
# of the pasted section is not the rule, and Setup's charter says "the relation table above".
pg_rows_in() {   # $1: file  $2: section heading
    extract-section "$1" "$2" 2>/dev/null | $GREP '^| Describes '
}
pg_code_rows=$(pg_rows_in "$PG_CODE_DOC" '## Setup')
pg_req_rows=$(pg_rows_in "$PG_REQ_DOC" '## Constraints')

for pg_pair in "review-code.md:## Setup:$pg_code_rows" "REVIEW-REQUEST-TEMPLATE.md:## Constraints:$pg_req_rows"; do
    pg_name=${pg_pair%%:*}
    pg_rest=${pg_pair#*:}
    pg_sect=${pg_rest%%:*}
    pg_rows=${pg_rest#*:}
    pg_n=$(printf '%s\n' "$pg_rows" | $GREP -c . || true)
    [ "$pg_n" -eq 3 ] \
        || pg2_bad="${pg2_bad}${pg_name} carries $pg_n relation row(s) inside ${pg_sect}, want 3 — a binary marked/unmarked test is what reported the deletion case as row 2; "
    printf '%s\n' "$pg_rows" | $GREP -qxF "$PG_ROW_DELETES" \
        || pg2_bad="${pg2_bad}${pg_name}'s deletes row is not the exact expected line inside ${pg_sect} — its treatment cell carries the whole instruction, so a reworded cell is a reversed rule; "
done

# Cross-carrier identity: Claude prompts are pasted from review-code.md and Codex reads only the
# request, so a one-sided edit makes the two models grade one artifact by different rules.
if [ "$pg_code_rows" != "$pg_req_rows" ]; then
    pg2_bad="${pg2_bad}the relation table's rows differ between review-code.md and REVIEW-REQUEST-TEMPLATE.md — Claude and Codex would grade by different tables inside one review; "
fi

# Delivery: a table in config that no instruction routes into a prompt is inert documentation.
pg_actions=$(extract-section "$PG_CODE_DOC" '## Actions' 2>&1)
pg_actions_rc=$?
if [ "$pg_actions_rc" -ne 0 ] || [ -z "$pg_actions" ]; then
    pg2_bad="${pg2_bad}extract-section on review-code.md '## Actions' failed or returned empty (rc=$pg_actions_rc): $pg_actions; "
else
    printf '%s\n' "$pg_actions" | $GREP -qF 'the scheduled-deletion list, the three-row relation table' \
        || pg2_bad="${pg2_bad}review-code.md's must-include enumeration no longer names both new artifacts, so neither reaches any provider prompt; "
fi
if [ -n "$pg_setup" ]; then
    printf '%s\n' "$pg_setup" | $GREP -qF 'Paste this table into every prompt' \
        || pg2_bad="${pg2_bad}review-code.md Setup no longer mandates pasting the relation table into every prompt; "
fi

# Absence half, the shape T1/T4/T7/D-a/D-b all carry: the superseded binary rule must not come
# back alongside the table. Positive control first — an empty corpus would pass the absence half.
if [ "${T1_ROOTS+set}" = set ]; then
    pg_scanned=$(find "${T1_ROOTS[@]}" -type f -name '*.md' 2>/dev/null | wc -l | tr -d ' ')
    if [ "$pg_scanned" -eq 0 ]; then
        pg2_bad="${pg2_bad}0 Markdown files found under the config roots — the absence-half scan ran over nothing; "
    else
        pg_binary_hits=$($GREP -rlF "$PG_BINARY_TEST" "${T1_ROOTS[@]}" 2>/dev/null | sort -u)
        [ -z "$pg_binary_hits" ] \
            || pg2_bad="${pg2_bad}the superseded binary divergence test is back in the shipped config ($(printf '%s' "$pg_binary_hits" | tr '\n' ' ')) — two contradicting frames would reach every prompt; "
    fi
else
    pg2_bad="${pg2_bad}T1_ROOTS is unset — the absence half cannot run; "
fi

if [ -z "$pg2_bad" ]; then
    pass "fix 2: both carriers hold the three relation rows as exact whole lines inside their own sections, the two carriers agree byte-for-byte, both artifacts are routed into every prompt, and the superseded binary test resolves nowhere in the shipped config"
else
    fail "fix 2: both carriers hold the three relation rows as exact whole lines inside their own sections, the two carriers agree byte-for-byte, both artifacts are routed into every prompt, and the superseded binary test resolves nowhere in the shipped config" "$pg2_bad"
fi

echo "== Premise-gap fix 4: the subtraction question survives the agent cap =="

# The frame-free simplicity channel was its own agent until the three-provider cap removed the
# slot. Its question survives as a Required Check in every provider prompt, which is strictly
# weaker — a defect visible only from outside the round's frame can now be missed in all three
# slots at once. These pins keep the question itself, the record of what the weaker form costs,
# and the scheduled-deletions field the channel shared. They do NOT pin a separate agent: a
# gate requiring a fourth agent would contradict the cap, which outranks every command's count.
pg4_bad=""
for pg_f in "$PG_PROTOCOL" "$PG_GATE" "$PG_OUTFMT"; do
    [ -s "$pg_f" ] || pg4_bad="${pg4_bad}${pg_f#"$CLAUDE"/} is missing or empty; "
done

$GREP -qF '## Provider Prompt — Required Checks' "$PG_OUTFMT" \
    || pg4_bad="${pg4_bad}review-output-format/SKILL.md has no Required Checks section — the items the cap left without their own agent have nowhere to live; "
$GREP -qF '**The subtraction question**' "$PG_OUTFMT" \
    || pg4_bad="${pg4_bad}review-output-format/SKILL.md's Required Checks no longer carry the subtraction question, so no slot asks whether the subject should exist; "
# The caveat is the finding this block was written for: deleting it turns a known, accepted
# weakening into a silent one, which is exactly what the channel's removal must not become.
$GREP -qF 'weaker than what it replaces' "$PG_OUTFMT" \
    || pg4_bad="${pg4_bad}review-output-format/SKILL.md no longer records that the folded-in question is weaker than the frame-free agent it replaced — an accepted loss becomes a silent one; "
$GREP -qF '**Scheduled deletions:**' "$PG_OUTFMT" \
    || pg4_bad="${pg4_bad}review-output-format/SKILL.md has no scheduled-deletions header field, so a skipped manifest stays invisible in the output; "
# The cap is what removed the slot, so it must still be the authority that outranks a command
# reintroducing a fourth agent.
$GREP -qF 'overrides every command' "$PG_PROTOCOL" \
    || pg4_bad="${pg4_bad}consensus-review-protocol.md no longer carries the agent cap that outranks a command's own count — nothing then stops a fourth review agent returning; "
$GREP -qF 'Required Checks' "$CLAUDE/commands/review-code.md" \
    || pg4_bad="${pg4_bad}review-code.md does not route its providers at the Required Checks, so the subtraction question reaches no slot; "

PG4_MSG="fix 4: review-output-format/SKILL.md carries the Required Checks section with the subtraction question and the recorded cost of folding it in, the scheduled-deletions field is intact, review-code.md points at the section, and the agent cap still outranks any command reintroducing a fourth review agent"
if [ -z "$pg4_bad" ]; then
    pass "$PG4_MSG"
else
    fail "$PG4_MSG" "$pg4_bad"
fi

echo "== Subject tags: the rule exists and its one surviving caller reads it =="

# planning/genai-automations/status-line-tags/code-review.md, finding V5 (CONFIRMED by both
# §5 adjudicators). The first version of this block carried six prose greps over the rule's
# own wording. Mutation showed it reproduced the failure mode recorded above the next-round
# verdict block — three rounds of pinning a prose rule's MEANING with greps, each evadable:
# renaming `ceiling` to `upper bound` reddened it on a semantically identical edit, while
# appending "Both are advisory: a tag of any length is acceptable…" voided the ceiling, the
# no-new-tag clause and both kinds and left it green. It pinned text, not meaning.
#
# So: two single-fact checks, and deliberately no more — the rule exists, and its declared
# caller reads it. What being wrong costs is that a line prints unaddressed and the operator
# asks which work it belongs to, which is what already happened twice. Mechanism stays
# proportional to that.
#
# bounded-correction deleted the sweep that used to follow this block — "Subject tags: every
# printed loop-exit block carries exactly one, on its first line" graded the fix loops' and
# /review-iterate's printed exit templates, a population that no longer exists.
ST_SRC="$CLAUDE/skills/domains/communication/SKILL.md"
ST_ANCHOR='## Every Output Block Names Its Subject'
st_bad=""

st_section=$(extract-section "$ST_SRC" "$ST_ANCHOR" 2>&1)
st_rc=$?
if [ "$st_rc" -ne 0 ] || [ -z "$st_section" ]; then
    st_bad="${st_bad}extract-section on communication/SKILL.md '$ST_ANCHOR' failed or returned an empty body (rc=$st_rc): $st_section; "
fi

# Both fragments print a tagged line and are read at the point of use by commands that never
# read the owner file — verified at adjudication: no *-fix-loop.md or mr.md contains a
# Read of communication/SKILL.md, so each fragment's in-band definition is the only resolvable
# one there. That is why these are pointers AND restatements, and why the two must agree.
ST_DEF='the issue-folder leaf name where one resolves, carried verbatim and never re-derived, otherwise the subject in one to three words'
# bounded-correction deleted fix-loop-round/SKILL.md, the subject-tag rule's second declared
# caller; round-verdict/SKILL.md is the one that survives.
st_ptr="$CLAUDE/skills/workflows/round-verdict/SKILL.md"
if [ ! -s "$st_ptr" ]; then
    st_bad="${st_bad}${st_ptr#"$CLAUDE"/} is missing or empty; "
else
    # The fragment cites the heading as quoted text, so strip the ATX prefix before matching.
    $GREP -qF "${ST_ANCHOR#\#\# }" "$st_ptr" \
        || st_bad="${st_bad}${st_ptr#"$CLAUDE"/} no longer points at the subject-tag rule; "
    # Literal equality, not a prose-meaning grep: this definition is a mirror across two
    # files and it had already drifted once — both fragments carried the word bound without
    # the rest. A mirrored literal is the one thing this corpus does pin byte-for-byte.
    $GREP -qF "$ST_DEF" "$st_ptr" \
        || st_bad="${st_bad}${st_ptr#"$CLAUDE"/}'s in-band tag definition differs from the owner's — a command that reads only this fragment would resolve the tag differently; "
fi
$GREP -qF "$ST_DEF" "$ST_SRC" \
    || st_bad="${st_bad}communication/SKILL.md no longer states the tag definition the fragment mirrors; "

if [ -z "$st_bad" ]; then
    pass "the subject-tag rule exists with a non-empty body, and its declared caller points at it and mirrors its definition verbatim"
else
    fail "the subject-tag rule exists with a non-empty body, and its declared caller points at it and mirrors its definition verbatim" "$st_bad"
fi

# =============================================================================
# bounded-correction: eight new assertions for the deletion of the three fix loops,
# /review-iterate and fix-loop-round/SKILL.md, the rehoming of their surviving content,
# and the /design consistency pass.
# =============================================================================

# =============================================================================
# request-provenance: one assertion for the single owner of the request-composition rule.
# =============================================================================

# A provider grades against the document the request carries, so a fact summarised away or stated
# from inference is invisible to every slot at once — measured twice at the cost of a round each.
# The rule has one owner and five consumers; the previous form pinned two prose copies by a slogan
# and greened on the rule's own revocation, so every conjunct below is operative content and the
# body is extracted before matching, never grepped whole-file.
echo "== Request provenance: review-setup owns the rule, and every consumer points at it =="
rp_bad=""
RP_OWNER="$CLAUDE/skills/workflows/review-setup/SKILL.md"
RP_ANCHOR='## Request provenance — every composed section comes from the artifact, never from your reading of it'
RP_READERS="review-code review-design review-fix review-mr review-spec"

rp_body=$(extract-section "$RP_OWNER" "$RP_ANCHOR" 2>&1)
rp_rc=$?
if [ "$rp_rc" -ne 0 ] || [ -z "$rp_body" ]; then
    rp_bad="${rp_bad}extract-section on review-setup/SKILL.md '$RP_ANCHOR' failed or returned an empty body (rc=$rp_rc): $rp_body; "
else
    # Each literal is content the rule would lose if it were weakened, not a label restating its
    # title: the fallback chain, the per-section scope, and the named extraction command. A pin on
    # the title alone survived inversion, deletion of the fallback, and outright revocation.
    while IFS='|' read -r rp_what rp_lit; do
        [ -n "$rp_lit" ] || continue
        n=$(printf '%s\n' "$rp_body" | $GREP -coF "$rp_lit")
        [ "$n" -ge 1 ] \
            || rp_bad="${rp_bad}review-setup/SKILL.md's provenance section no longer states $rp_what; "
    done <<'RP_CONJUNCTS'
the design §3 source|§3 Functional Requirements, Non-Functional Requirements and Constraints
the ticket fallback|the ticket's Scope and Acceptance Criteria
the ledger fallback|the observed-failure ledger entry's `**Proposed resolution**` block
the no-source outcome|the request says no authoritative source exists
that the rule binds every composed section|every section of a provider request the orchestrator composes, not only one
that an asserted fact is composed material too|A fact you assert about the subject is composed material too
the named extraction command|extract-section <design> '## 3. Implementation Context'
RP_CONJUNCTS
fi

# The owner is worthless if a consumer stops reading it, and a surviving inline copy would let a
# consumer drift from the owner silently — which is the defect the hoist removed.
for cmd in $RP_READERS; do
    f="$CLAUDE/commands/$cmd.md"
    [ -s "$f" ] || { rp_bad="${rp_bad}commands/$cmd.md is missing or empty; "; continue; }
    $GREP -qF 'review-setup/SKILL.md' "$f" \
        || rp_bad="${rp_bad}$cmd.md no longer reads review-setup/SKILL.md, so the provenance rule does not reach it; "
    $GREP -qF 'never from your reading of it' "$f" \
        && rp_bad="${rp_bad}$cmd.md carries an inline copy of the provenance rule — it belongs to review-setup/SKILL.md alone; "
done

if [ -z "$rp_bad" ]; then
    pass "review-setup/SKILL.md states the request-composition rule with its full fallback chain, and all five review commands read it with no inline copy"
else
    fail "review-setup/SKILL.md states the request-composition rule with its full fallback chain, and all five review commands read it with no inline copy" "$rp_bad"
fi

echo "== bounded-correction: CLAUDE.md's Exception bullet names /fix-mr alone, and no deleted command name survives =="

bc1_bad=""
cr_body=$(extract-section "$CLAUDE/CLAUDE.md" "## Critical Rules" 2>/dev/null)
if [ -z "$cr_body" ]; then
    bc1_bad="${bc1_bad}extract-section found no '## Critical Rules' body in CLAUDE.md — extraction broken; "
else
    exc_line=$(printf '%s\n' "$cr_body" | $GREP -m1 -F '**Exception:**')
    if [ -z "$exc_line" ]; then
        bc1_bad="${bc1_bad}CLAUDE.md's Critical Rules carries no '**Exception:**' bullet; "
    else
        printf '%s' "$exc_line" | $GREP -qF '/fix-mr' \
            || bc1_bad="${bc1_bad}the Exception bullet no longer names /fix-mr; "
        for dead in '/review-code-fix-loop' '/review-design-fix-loop' '/review-article-fix-loop' '/review-iterate'; do
            printf '%s' "$exc_line" | $GREP -qF "$dead" \
                && bc1_bad="${bc1_bad}the Exception bullet still names the deleted $dead; "
        done
    fi
fi
# The deletion's own completeness gate: none of the five deleted artefacts' names may resolve
# anywhere under platforms/claude/ — scoped there and not to T1_ROOTS, since platforms/kimi/'s
# mirror of regression-test/SKILL.md keeps two of these names by design (see this suite's
# own Constraints) and would false-red a dual-root scan.
dead_hits=$($GREP -rlE 'review-code-fix-loop|review-design-fix-loop|review-article-fix-loop|review-iterate|fix-loop-round|fix.loop' --include='*.md' "$CLAUDE" 2>/dev/null | sort -u)
[ -z "$dead_hits" ] \
    || bc1_bad="${bc1_bad}a deleted artefact's name still resolves under platforms/claude/: $(printf '%s' "$dead_hits" | tr '\n' ' '); "

if [ -z "$bc1_bad" ]; then
    pass "CLAUDE.md's Exception bullet names /fix-mr alone, and no deleted command name resolves anywhere under platforms/claude/"
else
    fail "CLAUDE.md's Exception bullet names /fix-mr alone, and no deleted command name resolves anywhere under platforms/claude/" "$bc1_bad"
fi

echo "== bounded-correction: fix-pass/SKILL.md is reachable from the three surviving review commands =="

bc2_bad=""
FIXPASS="$CLAUDE/skills/workflows/fix-pass/SKILL.md"
if [ ! -s "$FIXPASS" ]; then
    bc2_bad="${bc2_bad}fix-pass/SKILL.md is missing or empty; "
else
    for cmd in review-code review-design review-article; do
        $GREP -qF "$cmd" "$FIXPASS" \
            || bc2_bad="${bc2_bad}fix-pass/SKILL.md's description does not name $cmd as a reader; "
    done
fi
# Each of the three fix-route sections carries its own Read pointer, matched under the heading
# that file actually has — review-code.md and its review-design counterpart use "## After Resolving CHANGES
# REQUESTED Findings", review-article.md uses "## After Resolving Findings". A rewrite that
# assumes one uniform heading name across all three fails rather than silently matching nothing.
for cmd in review-code review-design review-article; do
    f="$CLAUDE/commands/$cmd.md"
    case "$cmd" in
        review-article) heading='## After Resolving Findings' ;;
        *)               heading='## After Resolving CHANGES REQUESTED Findings' ;;
    esac
    section=$(extract-section "$f" "$heading" 2>/dev/null)
    if [ -z "$section" ]; then
        bc2_bad="${bc2_bad}$cmd.md: '$heading' did not extract; "
        continue
    fi
    printf '%s\n' "$section" | $GREP -qF 'Read ~/.claude/skills/workflows/fix-pass/SKILL.md' \
        || bc2_bad="${bc2_bad}$cmd.md's '$heading' section does not read fix-pass/SKILL.md; "
done
# Declared-reader-list vs actual-pointer-holder agreement: the condition that self-adjusts and
# passes silently with the skill orphaned if nothing checks it.
n_readers=$($GREP -rl 'Read ~/.claude/skills/workflows/fix-pass/SKILL.md' --include='*.md' "$CLAUDE" | wc -l | tr -d ' ')
[ "$n_readers" -eq 3 ] \
    || bc2_bad="${bc2_bad}fix-pass/SKILL.md has $n_readers Read-pointer holder(s) under platforms/claude/, want exactly 3; "

if [ -z "$bc2_bad" ]; then
    pass "fix-pass/SKILL.md's declared readers and its three actual Read-pointer holders agree, each matched under its own file's fix-route heading"
else
    fail "fix-pass/SKILL.md's declared readers and its three actual Read-pointer holders agree, each matched under its own file's fix-route heading" "$bc2_bad"
fi

echo "== bounded-correction: the dropped-findings write runs on every outcome, and review-design.md's revision-bump close path =="

bc3_bad=""
for cmd in review-code review-design; do
    f="$CLAUDE/commands/$cmd.md"

    # H3: the write obligation must sit where every outcome reaches it. The fix-route section
    # below only opens on CHANGES REQUESTED, so a write obligation living there never runs on a
    # pass that returns APPROVED despite adjudication refuting or splitting a finding in the same round —
    # that is exactly what the prior location missed.
    actions_section=$(extract-section "$f" '## Actions' 2>/dev/null)
    if [ -z "$actions_section" ]; then
        bc3_bad="${bc3_bad}$cmd.md: '## Actions' did not extract; "
    else
        printf '%s\n' "$actions_section" | $GREP -qF 'dropped-findings.md' \
            || bc3_bad="${bc3_bad}$cmd.md's ## Actions does not record what this review dropped — an APPROVED pass with a refuted or split finding would never write it; "
        printf '%s\n' "$actions_section" | $GREP -qF 'No findings dropped' \
            || bc3_bad="${bc3_bad}$cmd.md's ## Actions does not state the No-findings-dropped entry form; "
        printf '%s\n' "$actions_section" | $GREP -qiF 'on every outcome' \
            || bc3_bad="${bc3_bad}$cmd.md's ## Actions does not state that the write runs on every outcome, not only CHANGES REQUESTED; "
    fi

    section=$(extract-section "$f" '## After Resolving CHANGES REQUESTED Findings' 2>/dev/null)
    if [ -z "$section" ]; then
        bc3_bad="${bc3_bad}$cmd.md: '## After Resolving CHANGES REQUESTED Findings' did not extract; "
        continue
    fi
    # Regression guard for H3 itself: the fix-route section must not carry its own copy of the
    # write instruction — that duplicate is the unreachable-on-APPROVED location this finding
    # corrects. A pointer back to ## Actions (which still names dropped-findings.md in prose) is
    # fine; a second "Add an entry to ..." instruction is the regression.
    printf '%s\n' "$section" | $GREP -qF 'Add an entry to `<issue-folder>/dropped-findings.md`' \
        && bc3_bad="${bc3_bad}$cmd.md's fix-route section still instructs writing the dropped-findings entry itself — the write must live only in ## Actions, reached on every outcome; "
    if [ "$cmd" = review-design ]; then
        printf '%s\n' "$section" | $GREP -qiF 're-check the open-questions gate' \
            || bc3_bad="${bc3_bad}review-design.md's fix-route section does not re-check the open-questions gate before closing; "
        printf '%s\n' "$section" | $GREP -qF 'Read ~/.claude/skills/workflows/design-revision-bump/SKILL.md' \
            || bc3_bad="${bc3_bad}review-design.md's fix-route section does not read design-revision-bump/SKILL.md; "
        printf '%s\n' "$section" | $GREP -qF 'edit `**Status:**` to `Approved`' \
            || bc3_bad="${bc3_bad}review-design.md's fix-route section does not state the Status: Approved write; "
        printf '%s\n' "$section" | $GREP -qF '**Approved:**' \
            || bc3_bad="${bc3_bad}review-design.md's fix-route section does not state the Approved: date write; "
    fi
done
# review-article.md owns no dropped-findings write — only review-code.md and its review-design
# counterpart do, per the decision that split this write by command — and no deleted file may hold it either. review-article.md has
# no '## Actions' heading at all (its own fix route is '## After Resolving Findings'), so this
# is a whole-file check rather than a section-scoped one: there is no section it could have
# been correctly misplaced into, only one it should never appear in at all.
$GREP -qF 'dropped-findings.md' "$CLAUDE/commands/review-article.md" \
    && bc3_bad="${bc3_bad}review-article.md carries a dropped-findings write obligation it was not given; "

if [ -z "$bc3_bad" ]; then
    pass "the dropped-findings write sits in review-code.md's and review-design.md's Actions section, reached on every outcome, with no duplicate left in the CHANGES REQUESTED-only fix-route section, and review-design.md's close path states the revision bump, the open-questions re-check and both design.md header writes"
else
    fail "the dropped-findings write sits in review-code.md's and review-design.md's Actions section, reached on every outcome, with no duplicate left in the CHANGES REQUESTED-only fix-route section, and review-design.md's close path states the revision bump, the open-questions re-check and both design.md header writes" "$bc3_bad"
fi

echo "== bounded-correction: the dropped-findings ledger reaches every provider, not Claude alone =="

bc4_bad=""
# H1: the ledger must route to Codex and Kimi, not only the Claude reviewer prompt. Both of
# those backends read only the shared review-request document (agent_flow/prompting.py ->
# build_review_prompt() embeds its whole raw_markdown), so the template must carry a section
# for it, mirroring the Observed-Failure Ledger it already carries one for.
RRT="$CLAUDE/skills/workflows/planning/REVIEW-REQUEST-TEMPLATE.md"
rrt_df_section=$(extract-section "$RRT" '## Dropped Findings Ledger' 2>/dev/null)
if [ -z "$rrt_df_section" ]; then
    bc4_bad="${bc4_bad}REVIEW-REQUEST-TEMPLATE.md carries no '## Dropped Findings Ledger' section, so Codex and Kimi never receive it; "
else
    printf '%s\n' "$rrt_df_section" | $GREP -qF '~~~markdown' \
        || bc4_bad="${bc4_bad}REVIEW-REQUEST-TEMPLATE.md's Dropped Findings Ledger section has no ~~~markdown paste fence; "
    printf '%s\n' "$rrt_df_section" | $GREP -qF 'dropped-findings.md' \
        || bc4_bad="${bc4_bad}REVIEW-REQUEST-TEMPLATE.md's Dropped Findings Ledger section does not name dropped-findings.md; "
fi

for cmd in review-code review-design; do
    f="$CLAUDE/commands/$cmd.md"
    section=$(extract-section "$f" '## Setup' 2>/dev/null)
    if [ -z "$section" ]; then
        bc4_bad="${bc4_bad}$cmd.md: '## Setup' did not extract; "
        continue
    fi
    # M1/M2: scope every check to the dropped-findings paragraph itself, not the whole Setup
    # section. ~~~markdown and the ledger filename both recur in review-code.md's sibling
    # Observed-Failure paragraph and its own "Ledger for Codex" bullet, so a section-wide grep
    # for either stays green with the dropped-findings paragraph deleted outright.
    df_para=$(printf '%s\n' "$section" | awk '/\*\*The dropped-findings ledger\*\*/,/^$/')
    if [ -z "$df_para" ]; then
        bc4_bad="${bc4_bad}$cmd.md's Setup carries no dropped-findings-ledger paragraph; "
    else
        printf '%s\n' "$df_para" | $GREP -qF 'dropped-findings.md' \
            || bc4_bad="${bc4_bad}$cmd.md's Setup dropped-findings paragraph does not name dropped-findings.md; "
        printf '%s\n' "$df_para" | $GREP -qF '~~~markdown' \
            || bc4_bad="${bc4_bad}$cmd.md's Setup does not paste the dropped-findings ledger into a ~~~markdown fence; "
        printf '%s\n' "$df_para" | $GREP -qiF 'every provider prompt' \
            || bc4_bad="${bc4_bad}$cmd.md's Setup dropped-findings paragraph still delivers to Claude's prompt alone, not every provider prompt; "
        printf '%s\n' "$df_para" | $GREP -qiF 'never read by an agent' \
            || bc4_bad="${bc4_bad}$cmd.md's Setup does not state the never-Read-by-an-agent prohibition; "
        printf '%s\n' "$df_para" | $GREP -qiF 'stating its absence explicitly' \
            || bc4_bad="${bc4_bad}$cmd.md's Setup does not state the absence statement; "
        printf '%s\n' "$df_para" | $GREP -qiF 'not raised again unless this pass holds new evidence' \
            || bc4_bad="${bc4_bad}$cmd.md's Setup does not state the no-reraise sentence; "
    fi
    # H1: the Codex/Kimi routing bullet, scoped the same way — this is what gets the ledger
    # from the Claude-only paste above into the shared request document the other two read.
    # Anchored on "Ledger for Codex" alone, not "...and Kimi" — an anchor that itself contains
    # the word the inner check tests for would make that check unreachable dead code: renaming
    # the bullet's title to drop "and Kimi" breaks the anchor before the inner grep ever runs,
    # instead of landing on the "does not name Kimi" message it should produce.
    df_codex_para=$(printf '%s\n' "$section" | awk '/\*\*Ledger for Codex/,/^$/')
    if [ -z "$df_codex_para" ]; then
        bc4_bad="${bc4_bad}$cmd.md's Setup has no Codex/Kimi routing bullet for the dropped-findings ledger; "
    else
        printf '%s\n' "$df_codex_para" | $GREP -qF '## Dropped Findings Ledger' \
            || bc4_bad="${bc4_bad}$cmd.md's Codex/Kimi routing bullet does not populate the request's Dropped Findings Ledger section; "
        printf '%s\n' "$df_codex_para" | $GREP -qF 'Kimi' \
            || bc4_bad="${bc4_bad}$cmd.md's Codex/Kimi routing bullet does not name Kimi; "
    fi
done
$GREP -qF "written by \`/review-code\`'s and \`/review-design\`'s \`## Actions\`" "$PLANNING_SKILL" \
    || bc4_bad="${bc4_bad}planning/SKILL.md's dropped-findings.md row does not name the new writer location; "
$GREP -qiF 'pasted whole into every provider prompt' "$CLAUDE/skills/workflows/planning/SKILL.md" \
    || bc4_bad="${bc4_bad}planning/SKILL.md's dropped-findings.md row still restricts delivery to Claude reviewers rather than every provider prompt; "

if [ -z "$bc4_bad" ]; then
    pass "the dropped-findings ledger reaches every provider prompt: review-code.md's and review-design.md's Setup sections paste it for Claude and route it to Codex and Kimi via the shared request document, the template carries the section, and planning/SKILL.md names the same reach"
else
    fail "the dropped-findings ledger reaches every provider prompt: review-code.md's and review-design.md's Setup sections paste it for Claude and route it to Codex and Kimi via the shared request document, the template carries the section, and planning/SKILL.md names the same reach" "$bc4_bad"
fi

echo "== bounded-correction: the /design consistency pass between Step 3 and Step 4 =="

bc5_bad=""
DESIGN_CMD2="$CLAUDE/commands/design.md"
step3b_section=$(extract-section "$DESIGN_CMD2" '### Step 3b: Reconcile the brief against the record (blocking gate)' 2>&1)
step3b_rc=$?
if [ "$step3b_rc" -ne 0 ] || [ -z "$step3b_section" ]; then
    bc5_bad="${bc5_bad}design.md's Step 3b did not extract or is empty (rc=$step3b_rc); "
else
    BC5_LIT='Reconcile the three inputs in the turn that reaches this step, and end the turn on the question below'
    n_lit=$(printf '%s\n' "$step3b_section" | $GREP -oF "$BC5_LIT" | wc -l | tr -d ' ')
    [ "$n_lit" -eq 1 ] \
        || bc5_bad="${bc5_bad}Step 3b's reconciliation-and-turn-binding literal occurs $n_lit time(s) in its own section, want exactly 1; "
    printf '%s\n' "$step3b_section" | $GREP -qF 'Proceed on this brief?' \
        || bc5_bad="${bc5_bad}Step 3b does not print the no-disagreement question ('Proceed on this brief?'); "
    printf '%s\n' "$step3b_section" | $GREP -qiF 'ask the user which reading governs' \
        || bc5_bad="${bc5_bad}Step 3b does not ask the user which reading governs on a disagreement; "
fi
# Order: Step 3b must sit between Step 3 and Step 4, not before Step 3 or after Step 4.
ln3=$($GREP -n '^### Step 3:' "$DESIGN_CMD2" | head -1 | cut -d: -f1)
ln3b=$($GREP -n '^### Step 3b:' "$DESIGN_CMD2" | head -1 | cut -d: -f1)
ln4=$($GREP -n '^### Step 4:' "$DESIGN_CMD2" | head -1 | cut -d: -f1)
if [ -z "$ln3" ] || [ -z "$ln3b" ] || [ -z "$ln4" ]; then
    bc5_bad="${bc5_bad}one of Step 3 / Step 3b / Step 4 headings is missing from design.md; "
elif ! { [ "$ln3" -lt "$ln3b" ] && [ "$ln3b" -lt "$ln4" ]; }; then
    bc5_bad="${bc5_bad}design.md's steps are not ordered 3 < 3b < 4 (found lines $ln3, $ln3b, $ln4); "
fi
# Absence half: the literal resolves to the /design command's own file and nowhere else under platforms/claude/.
bc5_files=$($GREP -rlF "Reconcile the three inputs in the turn that reaches this step" --include='*.md' "$CLAUDE" 2>/dev/null | sort -u)
[ "$bc5_files" = "$DESIGN_CMD2" ] \
    || bc5_bad="${bc5_bad}the reconciliation literal resolves outside design.md: $(printf '%s' "$bc5_files" | tr '\n' ' '); "

if [ -z "$bc5_bad" ]; then
    pass "design.md's Step 3b reconciles the Q&A decision, the on-disk Clarifications record and the design consequence, binds itself to the turn that reaches it, and ends on a user-answered question"
else
    fail "design.md's Step 3b reconciles the Q&A decision, the on-disk Clarifications record and the design consequence, binds itself to the turn that reaches it, and ends on a user-answered question" "$bc5_bad"
fi

echo "== bounded-correction: design-revision-bump/SKILL.md is reachable, and gates on no condition its caller cannot set =="

bc6_bad=""
DRB="$CLAUDE/skills/workflows/design-revision-bump/SKILL.md"
if [ ! -s "$DRB" ]; then
    bc6_bad="${bc6_bad}design-revision-bump/SKILL.md is missing or empty; "
else
    desc_line=$($GREP -m1 -E '^description:' "$DRB")
    printf '%s' "$desc_line" | $GREP -qF 'review-design.md' \
        || bc6_bad="${bc6_bad}design-revision-bump/SKILL.md's description does not name review-design.md as its caller; "
    # H2: the skill used to gate on design_modified, a variable only the deleted loops ever
    # set. The one live caller never sets it, so the skill must carry no such condition — this
    # reads the body too, not only the description the prior check stopped at.
    $GREP -qF 'design_modified' "$DRB" \
        && bc6_bad="${bc6_bad}design-revision-bump/SKILL.md still gates on design_modified, which review-design.md never sets; "
fi
n_drb_readers=$($GREP -rl 'Read ~/.claude/skills/workflows/design-revision-bump/SKILL.md' --include='*.md' "$CLAUDE" | wc -l | tr -d ' ')
[ "$n_drb_readers" -gt 0 ] \
    || bc6_bad="${bc6_bad}no file under platforms/claude/ holds a Read pointer at design-revision-bump/SKILL.md — it is orphaned; "

# The caller must establish whatever condition the skill states. The skill no longer evaluates
# a flag of its own, so the condition is structural: the Read pointer must sit inside the
# Mediums-only close path ("Where the gate passes ... close it without another review pass"),
# never at the fix-route section's top level where it would run unconditionally on every
# CHANGES REQUESTED pass, fixed or not.
RD="$CLAUDE/commands/review-design.md"
ln_close=$($GREP -nF 'Where the gate passes, and the review carried zero Critical and zero High' "$RD" | head -1 | cut -d: -f1)
ln_critrule=$($GREP -nF '## Critical Rule' "$RD" | head -1 | cut -d: -f1)
if [ -z "$ln_close" ] || [ -z "$ln_critrule" ]; then
    bc6_bad="${bc6_bad}review-design.md's Mediums-only close path or its '## Critical Rule' terminator did not resolve; "
else
    rd_close=$(sed -n "${ln_close},${ln_critrule}p" "$RD")
    printf '%s\n' "$rd_close" | $GREP -qF 'Read ~/.claude/skills/workflows/design-revision-bump/SKILL.md' \
        || bc6_bad="${bc6_bad}review-design.md reads design-revision-bump/SKILL.md outside the Mediums-only close path that is its only live condition; "
    # H2's other half: the **Approved:** write must read the bumped revision, not the pre-fix
    # one — the exact hole this finding names; the prior bc6 read the description line and the
    # reader count and never reached this sentence.
    printf '%s\n' "$rd_close" | $GREP -qF 'reading the bumped revision rather than the pre-fix one' \
        || bc6_bad="${bc6_bad}review-design.md's **Approved:** write in the close path does not state that it reads the bumped revision rather than the pre-fix one; "
    ln_bump=$(printf '%s\n' "$rd_close" | $GREP -nF 'Read ~/.claude/skills/workflows/design-revision-bump/SKILL.md' | head -1 | cut -d: -f1)
    ln_approved=$(printf '%s\n' "$rd_close" | $GREP -nF 'reading the bumped revision rather than the pre-fix one' | head -1 | cut -d: -f1)
    if [ -n "$ln_bump" ] && [ -n "$ln_approved" ] && [ "$ln_bump" -ge "$ln_approved" ]; then
        bc6_bad="${bc6_bad}review-design.md's **Approved:** write precedes the revision bump in the close path — it would read the pre-fix revision; "
    fi
fi

if [ -z "$bc6_bad" ]; then
    pass "design-revision-bump/SKILL.md's description names a caller that exists, states no condition the caller cannot set, at least one file reads it, and review-design.md's Mediums-only close path invokes it before writing a header that reads the bumped revision"
else
    fail "design-revision-bump/SKILL.md's description names a caller that exists, states no condition the caller cannot set, at least one file reads it, and review-design.md's Mediums-only close path invokes it before writing a header that reads the bumped revision" "$bc6_bad"
fi

echo "== bounded-correction: the two-provider floor binds selection, not only return =="

bc7_bad=""
PROTO2="$CLAUDE/skills/domains/quality-attributes/references/consensus-review-protocol.md"
wpdnr_body=$(extract-section "$PROTO2" '### When a provider does not return' 2>/dev/null)
if [ -z "$wpdnr_body" ]; then
    bc7_bad="${bc7_bad}extract-section found no '### When a provider does not return' body; "
else
    printf '%s\n' "$wpdnr_body" | $GREP -qiF 'launches at least two' \
        || bc7_bad="${bc7_bad}### When a provider does not return does not state a launch minimum naming selection (expected 'launches at least two'); "
    printf '%s\n' "$wpdnr_body" | $GREP -qF 'Fewer than two slots returned' \
        || bc7_bad="${bc7_bad}### When a provider does not return lost its 'Fewer than two slots returned' row — the launched-but-failed case needs its own rule too; "
fi
wvtc_body=$(extract-section "$PROTO2" '### What verifies the correction' 2>/dev/null)
if [ -z "$wvtc_body" ]; then
    bc7_bad="${bc7_bad}extract-section found no '### What verifies the correction' body; "
else
    printf '%s\n' "$wvtc_body" | $GREP -qiF 'two providers' \
        || bc7_bad="${bc7_bad}### What verifies the correction does not state the two-provider minimum on its targeted non-author route; "
    printf '%s\n' "$wvtc_body" | $GREP -qiF 'never a single slot' \
        || bc7_bad="${bc7_bad}### What verifies the correction does not rule out a single-slot targeted review; "
fi

if [ -z "$bc7_bad" ]; then
    pass "the two-provider floor binds slot selection in both the return-failure section and the verification-route table, not return alone"
else
    fail "the two-provider floor binds slot selection in both the return-failure section and the verification-route table, not return alone" "$bc7_bad"
fi

echo "== bounded-correction: round-verdict's reason table binds each row's evidence to its own Signal cell =="

# The reason table must not admit a row
# satisfied solely by the fix response's own narration of what it did — that is the
# per-finding fix report, which a fix pass authors itself and can manufacture. Round 0's bc8
# greped the whole table for each required phrase and counted rows separately, so the gate,
# doc-metrics and severity-report phrases could be redistributed among rows while another row
# carried nothing but the per-finding fix report, and the block still passed. Match each row by
# its own Signal cell first, then assert that same line's Reads cell — a phrase moved onto a
# sibling row no longer satisfies the row it was moved off of.
bc8_bad=""
RV="$CLAUDE/skills/workflows/round-verdict/SKILL.md"
rv_table=$(extract-section "$RV" '## What the reason rests on' 2>/dev/null)
if [ -z "$rv_table" ]; then
    bc8_bad="${bc8_bad}round-verdict/SKILL.md: '## What the reason rests on' did not extract; "
else
    n_rows=$(printf '%s\n' "$rv_table" | $GREP -c '^| ')
    # header + 3 data rows = 4 lines starting '| ' (the separator '|---|---|' has no space
    # after its leading pipe, so it never matches this pattern).
    [ "$n_rows" -eq 4 ] \
        || bc8_bad="${bc8_bad}the reason table carries $n_rows '| '-prefixed line(s), want 4 (header, 3 rows) — a row was added or removed with nothing checking what it reads from; "

    rv_row1=$(printf '%s\n' "$rv_table" | $GREP -F '| Every fix proven by execution |')
    if [ -z "$rv_row1" ]; then
        bc8_bad="${bc8_bad}row 1's Signal cell ('every fix proven by execution') was not found; "
    else
        printf '%s' "$rv_row1" | $GREP -qF 'Not a claim in the fix response' \
            || bc8_bad="${bc8_bad}row 1's own Reads cell no longer excludes the fix response as its own evidence; "
        printf '%s' "$rv_row1" | $GREP -qF 'a gate that exists and ran' \
            || bc8_bad="${bc8_bad}row 1's own Reads cell no longer names an executed gate as its evidence; "
    fi

    rv_row2=$(printf '%s\n' "$rv_table" | $GREP -F '| The fix added mechanism rather than subtracting it |')
    if [ -z "$rv_row2" ]; then
        bc8_bad="${bc8_bad}row 2's Signal cell ('the fix added mechanism rather than subtracting it') was not found; "
    else
        printf '%s' "$rv_row2" | $GREP -qF 'doc-metrics' \
            || bc8_bad="${bc8_bad}row 2's own Reads cell no longer names doc-metrics as its evidence; "
    fi

    rv_row3=$(printf '%s\n' "$rv_table" | $GREP -F '| What remains is Low or advisory |')
    if [ -z "$rv_row3" ]; then
        bc8_bad="${bc8_bad}row 3's Signal cell ('what remains is Low or advisory') was not found; "
    else
        printf '%s' "$rv_row3" | $GREP -qF "the report's own severity sections" \
            || bc8_bad="${bc8_bad}row 3's own Reads cell no longer names the review report's own severity sections as its evidence; "
    fi
fi

if [ -z "$bc8_bad" ]; then
    pass "round-verdict/SKILL.md's reason table ships 3 rows, each row's own Reads cell naming executable or review-report evidence rather than the per-finding fix report as its only source"
else
    fail "round-verdict/SKILL.md's reason table ships 3 rows, each row's own Reads cell naming executable or review-report evidence rather than the per-finding fix report as its only source" "$bc8_bad"
fi

echo "== Agent roster: four declared rosters and three counts against the files on disk =="

# The `writer` agent was deleted in bff07bb; three rosters still named it, and README.md's
# advertised it with its model and role for a further commit. Nothing read any roster, so
# the only direction that catches a deleted agent — a roster naming a file that is gone —
# had no check at all. Both directions are asserted here, over every roster in the repo.
disk_agents=$(cd "$CLAUDE/agents" && ls *.md | sed 's/\.md$//' | sort)
n_disk_agents=$(printf '%s\n' "$disk_agents" | $GREP -c .)
n_disk_cmds=$(cd "$CLAUDE/commands" && ls *.md | wc -l | tr -d ' ')
roster_bad=""

# Site 1 — platforms/claude/CLAUDE.md `# Agents`: lines `- **<name>** (<model>): ...`
s1=$(sed -n '/^# Agents$/,/^## Agent Output Register$/p' "$CLAUDE/CLAUDE.md" \
     | sed -n 's/^- \*\*\([a-z-]*\)\*\* (.*/\1/p' | sort)
# Site 2 — root CLAUDE.md: the parenthesised list on the `agents/*.md` row
s2=$(sed -n 's/^  - `agents\/\*\.md` - Agent definitions (\(.*\))$/\1/p' "$ROOT/CLAUDE.md" \
     | tr ',' '\n' | sed 's/^ *//;s/ *$//' | $GREP . | sort)
# Site 3 — README.md `**Agents:**` table: rows `| `<name>` | <Model> | ... |`
s3=$(sed -n '/^\*\*Agents:\*\*$/,/^\*\*Skills:\*\*$/p' "$ROOT/README.md" \
     | sed -n 's/^| `\([a-z-]*\)` | [A-Z][a-z]* |.*/\1/p' | sort)
# Site 4 — platforms/claude/README.md `## Agents`: lines `- **<name>** (<model>): ...`
s4=$(sed -n '/^## Agents$/,/^## References$/p' "$CLAUDE/README.md" \
     | sed -n 's/^- \*\*\([a-z-]*\)\*\* (.*/\1/p' | sort)

site=0
for got in "$s1" "$s2" "$s3" "$s4"; do
    site=$((site + 1))
    if [ "$got" != "$disk_agents" ]; then
        roster_bad="${roster_bad}roster site $site disagrees with $CLAUDE/agents (got '$(printf '%s' "$got" | tr '\n' ' ')'); "
    fi
done

# The declared counts, each at its own site.
$GREP -qF "Agent definitions (" "$ROOT/CLAUDE.md" \
    || roster_bad="${roster_bad}root CLAUDE.md lost its agent roster row; "
$GREP -qF "| \`agents/\` | $n_disk_agents agent definitions (" "$ROOT/README.md" \
    || roster_bad="${roster_bad}README.md's agents row does not declare $n_disk_agents; "
$GREP -qF -e "- \`commands/*.md\` - $n_disk_cmds slash command definitions" "$ROOT/CLAUDE.md" \
    || roster_bad="${roster_bad}root CLAUDE.md does not declare $n_disk_cmds commands; "
$GREP -qF "| \`commands/\` | $n_disk_cmds slash commands" "$ROOT/README.md" \
    || roster_bad="${roster_bad}README.md does not declare $n_disk_cmds commands; "
$GREP -qF "# Executable workflow commands ($n_disk_cmds files)" "$CLAUDE/README.md" \
    || roster_bad="${roster_bad}platforms/claude/README.md's tree does not declare $n_disk_cmds command files; "

if [ -z "$roster_bad" ]; then
    pass "all four agent rosters name exactly the $n_disk_agents agent files on disk, and every declared agent and command count matches"
else
    fail "all four agent rosters name exactly the agent files on disk, and every declared agent and command count matches" "$roster_bad"
fi

echo "== Every fix routes to a Claude agent by file type, on Opus by frontmatter =="

# 2026-12-18: a Sonnet main session applied three fixes itself via Bash-run scripts, past the Write/Edit-only rule.
# Compensating control for the category-5 waiver, in Waiver category 6's form: each conjunct proved red by mutation.
fx_bad=""
fx_rule=$(sed -n '/^# Agents$/,/^## Agent Output Register$/p' "$CLAUDE/CLAUDE.md" | $GREP -m1 -F '> **Rule:**')
if [ -z "$fx_rule" ]; then
    fx_bad="platforms/claude/CLAUDE.md's # Agents section holds no '> **Rule:**' line; "
else
    while IFS='|' read -r fx_what fx_lit; do
        $GREP -qF -- "$fx_lit" <<< "$fx_rule" || fx_bad="${fx_bad}the # Agents rule lost $fx_what ('$fx_lit'); "
    done <<'FX_CONJUNCTS'
the actor|main session applies no fix
the review clause|a review
the check clause|a check
the outside-any-command clause|outside any command
the command-step clause|a command step
the Bash-run script tool|Bash-run script
coder's file types|`coder` for code
devops-engineer's file types|`devops-engineer` for CI
architecture-research-planner's file types|`architecture-research-planner` for documents
the catch-all|any other file
the precedence clause|first agent listed
the records clause|writes the records
the subject input|subject, every path
the findings input|findings, verbatim
the decisions input|decisions, the user's
the constraints input|constraints, the records
the gate input|gate, the check
the applied state|`applied`
the declined state|`declined`
the unfixable state|`unfixable`
the unfixable relay|relays every `unfixable` finding
FX_CONJUNCTS
    $GREP -qF 'Write/Edit tools' <<< "$fx_rule" \
        && fx_bad="${fx_bad}the # Agents rule still limits its prohibition to the Write/Edit tools; "
fi

for fx_agent in coder devops-engineer architecture-research-planner; do
    fx_front=$(awk 'NR==1 && /^---$/ {f=1; next} f && /^---$/ {exit} f' "$CLAUDE/agents/$fx_agent.md")
    $GREP -qx 'model: opus' <<< "$fx_front" \
        || fx_bad="${fx_bad}agents/$fx_agent.md's frontmatter does not set model: opus; "
done

fx_census=$($GREP -rniE '(coder|devops-engineer)[^a-z].*sonnet' "$CLAUDE" "$ROOT/README.md" "$ROOT/CLAUDE.md" \
    --include='*.md' --exclude-dir=memory)
[ -z "$fx_census" ] || fx_bad="${fx_bad}a roster still pairs coder or devops-engineer with Sonnet: $fx_census; "

FX_FIXPASS="$CLAUDE/skills/workflows/fix-pass/SKILL.md"
fx_fp_desc=$($GREP -m1 '^description:' "$FX_FIXPASS")
fx_fp_body=$(awk 'NR==1 && /^---$/ {f=1; next} f && /^---$/ {f=0; b=1; next} b' "$FX_FIXPASS")
for fx_part in description body; do
    if [ "$fx_part" = description ]; then fx_text=$fx_fp_desc; else fx_text=$fx_fp_body; fi
    # shellcheck disable=SC2016 # the backticks are the literal Markdown code span, not a substitution
    $GREP -qF '`# Agents`' <<< "$fx_text" \
        || fx_bad="${fx_bad}fix-pass/SKILL.md's $fx_part does not take the fixing agent from # Agents; "
    $GREP -qiE 'supplies the findings list and the agent|which findings and which agent' <<< "$fx_text" \
        && fx_bad="${fx_bad}fix-pass/SKILL.md's $fx_part still gives the caller the agent; "
done

for fx_heading in '## Agents' '### Step 5: Fix Chain'; do
    fx_section=$(extract-section "$CLAUDE/commands/fix-mr.md" "$fx_heading" 2>&1)
    fx_rc=$?
    if [ "$fx_rc" -ne 0 ] || [ -z "$fx_section" ]; then
        fx_bad="${fx_bad}extract-section on fix-mr.md '$fx_heading' failed or was empty (rc=$fx_rc); "
        continue
    fi
    $GREP -qE '[Dd]ispatch(es)? one agent per file type' <<< "$fx_section" \
        || fx_bad="${fx_bad}fix-mr.md '$fx_heading' does not declare a dispatch of one agent per file type; "
    $GREP -qiF 'no agent is dispatched' <<< "$fx_section" \
        && fx_bad="${fx_bad}fix-mr.md '$fx_heading' still says no agent is dispatched; "
    if [ "$fx_heading" = '### Step 5: Fix Chain' ]; then
        $GREP -qF "replace the rule's report states and follow-ups" <<< "$fx_section" \
            || fx_bad="${fx_bad}fix-mr.md '$fx_heading' does not say its report and stops replace the rule's report states and follow-ups; "
        $GREP -qF 'unfixable' <<< "$fx_section" \
            && fx_bad="${fx_bad}fix-mr.md '$fx_heading' still names a bare unfixable arm; "
    fi
done

if [ -z "$fx_bad" ]; then
    pass "the # Agents rule routes every fix to a file-type agent with its dispatch contract, the three agents run Opus by frontmatter, no roster says Sonnet, and fix-pass and fix-mr take their fixer from the rule"
else
    fail "the # Agents rule routes every fix to a file-type agent with its dispatch contract, the three agents run Opus by frontmatter, no roster says Sonnet, and fix-pass and fix-mr take their fixer from the rule" "$fx_bad"
fi

echo "== PostCompact hook and its CLAUDE.md rule state one post-compaction instruction, not two =="

# The hook's systemMessage and the Critical Rule are a declared mirror with no behavioural
# model behind it: if one drifts, every compaction hands the session two contradictory
# instructions and nothing reports it.
mirror_bad=""
hook_msg=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["hooks"]["PostCompact"][0]["hooks"][0]["command"])' \
           "$CLAUDE/settings.json" 2>/dev/null)
rule_line=$($GREP -m1 -F 'After every compaction (auto or manual)' "$CLAUDE/CLAUDE.md")

[ -n "$hook_msg" ] || mirror_bad="${mirror_bad}settings.json has no PostCompact command to read; "
[ -n "$rule_line" ] || mirror_bad="${mirror_bad}CLAUDE.md lost its post-compaction Critical Rule; "

for pair in "hook:$hook_msg" "rule:$rule_line"; do
    which=${pair%%:*}; text=${pair#*:}
    [ -n "$text" ] || continue
    printf '%s' "$text" | $GREP -qF 'orchestration/SKILL.md' \
        || mirror_bad="${mirror_bad}the $which does not name orchestration/SKILL.md; "
    # Either site telling the session to run /refresh unconditionally re-creates the cost
    # this narrowing removed, so each must qualify every /refresh it mentions.
    if printf '%s' "$text" | $GREP -qF '/refresh'; then
        printf '%s' "$text" | $GREP -qiE 'only (if|when)|when drift has another cause' \
            || mirror_bad="${mirror_bad}the $which mentions /refresh without qualifying it; "
    fi
done

if [ -z "$mirror_bad" ]; then
    pass "the PostCompact hook and CLAUDE.md's post-compaction rule both name orchestration/SKILL.md, and neither mandates an unconditional /refresh"
else
    fail "the PostCompact hook and CLAUDE.md's post-compaction rule both name orchestration/SKILL.md, and neither mandates an unconditional /refresh" "$mirror_bad"
fi

echo "== Planning records: the Active-entry form and the projctl checker that reads it =="

# Pins the Active-entry form and each write site's `projctl planning record` call; nothing else reddens a revert.
pr_bad=""
PR_SKILL="$CLAUDE/skills/workflows/planning/SKILL.md"

if [ ! -f "$PR_SKILL" ]; then
    pr_bad="planning/SKILL.md does not resolve under platforms/claude/; "
else
    # The form itself, stated where every phase command already reads it.
    for lit in \
        'The Active section is machine-read' \
        'projctl planning verify' \
        'Every entry is `` - `planning/<path>` `` followed by text' \
        'never new top-level bullets'
    do
        $GREP -qF "$lit" "$PR_SKILL" \
            || pr_bad="${pr_bad}planning/SKILL.md no longer states '${lit:0:40}…'; "
    done
fi

# Pinned through the folder argument, so a fragment's `record-status <issue_folder>` call cannot
# stand in for its `record` call.
for pr_pair in \
    "skills/workflows/planning-checkpoint/SKILL.md:projctl planning record <issue_folder>" \
    "skills/workflows/review-planning-update/SKILL.md:projctl planning record <issue_folder>" \
    "commands/verify.md:projctl planning record <folder> on-device" \
    "commands/verify.md:projctl planning record <folder> verification" \
    "commands/review-mr.md:projctl planning record <folder> mr-review" \
    "commands/mr.md:projctl planning record <folder> mr"
do
    pr_file="$CLAUDE/${pr_pair%%:*}"
    pr_lit="${pr_pair#*:}"
    if [ ! -f "$pr_file" ]; then
        pr_bad="${pr_bad}${pr_pair%%:*} does not resolve; "
    else
        $GREP -qF "$pr_lit" "$pr_file" \
            || pr_bad="${pr_bad}${pr_pair%%:*} no longer writes its Active-entry line through '$pr_lit'; "
    fi
done

if [ -z "$pr_bad" ]; then
    pass "planning/SKILL.md states the Active-entry form and names projctl planning verify, and all six Active-entry record calls across five write sites are spelled through projctl planning record"
else
    fail "planning/SKILL.md states the Active-entry form and names projctl planning verify, and all six Active-entry record calls across five write sites are spelled through projctl planning record" "$pr_bad"
fi

echo "== Planning records: no command or skill names a hand edit of a tracking record =="

# A hand edit lands unvalidated, while a writer validates the whole tree first. The trim of the
# finished list has no writer, so /complete's one trim line is carved out by file and wording.
# hand_edit_hits <dir> — prints each hit under <dir>/commands and <dir>/skills as path:line: text.
hand_edit_hits() {
    (cd "$1" && find commands skills -name '*.md' -print0 | sort -z | xargs -0 perl -ne '
        BEGIN {
            $verb   = qr/(?:create|update|edit|append|replace|add|remove|set|mark|note|record|trim)s?\b/i;
            $rec    = qr/progress\.md|status\.md|## Active|Active (?:entry|section)|## Recently merged|\*\*Last Updated:\*\*|(?:Phase|Notes|MR) column/;
            $writer = qr/projctl planning (?:record-status|record-overview|record|complete)\b/;
            $open   = qr/(?:^[\s>]*(?:(?:[-*+]|\d+\.|#+)\s+)*|(?:[.:;,]|\xe2\x86\x92)\s+)(?:\*\*)?$/;
        }
        while (/$verb/g) {
            my $p = $-[0];
            next unless substr($_, 0, $p) =~ $open;
            my $rest = substr($_, $p);
            (my $sentence = $rest) =~ s/\.(?:\*\*)?(?:\s.*)?$//s;
            (my $clause = $rest) =~ s/(?:[.:;,]|\xe2\x86\x92)(?:\*\*)?(?:\s.*)?$//s;
            next if $sentence !~ $rec || $clause =~ $writer;
            next if $ARGV eq "commands/complete.md" && /^\d+\. \*\*Trim `## Recently merged`/;
            print "$ARGV:$.: $_";
            last;
        }
        close ARGV if eof;
    ')
}

# An empty scan passes, so the scanner must first prove it can report: a scratch root holding one
# known hit has to print it, and a non-zero exit from find or perl fails the assertion.
he_probe_hits="" he_probe_rc=1
if he_probe=$(mktemp -d) && mkdir -p "$he_probe/commands" "$he_probe/skills"; then
    printf -- '- Update `**Last Updated:**` to today'"'"'s date.\n' >"$he_probe/commands/x.md"
    he_probe_hits="$(hand_edit_hits "$he_probe")"
    he_probe_rc=$?
    rm -rf "$he_probe"
fi
he_hits="$(hand_edit_hits "$CLAUDE")"
he_rc=$?
if [ "$he_probe_rc" -ne 0 ] || [ "$he_rc" -ne 0 ] || [ -z "$he_probe_hits" ]; then
    fail "no command or skill names a hand edit of progress.md or a status.md, the /complete finished-list trim excepted" \
        "scanner unproven: probe exit $he_probe_rc with $([ -n "$he_probe_hits" ] && echo output || echo 'no output'), repo scan exit $he_rc"
elif [ -z "$he_hits" ]; then
    pass "no command or skill names a hand edit of progress.md or a status.md, the /complete finished-list trim excepted"
else
    fail "no command or skill names a hand edit of progress.md or a status.md, the /complete finished-list trim excepted" "$(printf '%s' "$he_hits" | cut -c1-200)"
fi

echo
total=$((PASS + FAIL))
[ "$total" -eq "$EXPECTED_TESTS" ] \
    && pass "all $EXPECTED_TESTS assertions ran" \
    || fail "all $EXPECTED_TESTS assertions ran" "ran $total — a block skipped itself or EXPECTED_TESTS is stale"

echo
echo "passed: $PASS   failed: $FAIL"
[ "$FAIL" -eq 0 ]
