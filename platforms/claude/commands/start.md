---
name: start
description: Load current work context from planning files
---

# Start Work Command

Load context from planning files to understand current work status.

## Actions

### 0-pre. Auto-compact (first step, unconditional — §7.2)

`/start` is a context reset. Always compact first, before any other action.

- Log to gate-decision log: append one line to `planning/.workflow-safety.log` (create the file if it does not exist):
  ```
  <ISO-8601 timestamp> /start start FIRED
  ```
- Trigger compaction (automatic, no prompt per §7.8).
- After successful compaction, emit:
  ```
  ✓ Compacted at start (N messages summarized)
  ```
- **If compaction fails:** log `<ISO-8601 timestamp> /start start SKIPPED compact-failed`, surface `⚠️  workflow-safety: compaction failed at start — proceeding with /start normally`, and continue with the remaining steps. Do not block.

### 0. Sync planning state from backup (drift-check flow — §5)

Do NOT blindly run `projctl sync pull`. First check drift state.

#### 0a. Detect pre-feature projctl

```bash
projctl sync status --help 2>&1 | grep -q 'invalid choice\|unknown command\|No such command' && echo "pre-feature" || echo "ok"
```

If `projctl sync status` exits with error code 2 or stderr contains "invalid choice" / "unknown command" / "No such command", the installed projctl pre-dates the `sync status` feature. Fall back to blind pull:

```bash
projctl sync pull
```

Then proceed to step 0b. No warning needed for pre-feature fallback.

#### 0b. Run drift check (with 30-second timeout)

```bash
timeout 30 projctl sync status
```

Parse the **first line** of output:

**`STATUS: in-sync`** → No pull needed. Proceed to step 0c.

**`STATUS: remote-ahead`** → Run pull, then proceed to step 0c:
```bash
projctl sync pull
```

**`STATUS: local-ahead`** → **HALT.** Display the local-only files listed in the `projctl sync status` output. Surface:
```
⚠️  workflow-safety: local planning changes not pushed to backup
    reason: projctl sync status reports local-ahead — pulling would overwrite local-only files
    recovery: run `projctl sync push` first, then re-run /start
```
Do not proceed. Wait for user to either push or explicitly override.

**`STATUS: diverged`** → **HALT.** Display both-side change lists from the status output. Surface:
```
⚠️  workflow-safety: planning state has diverged between local and backup
    reason: both local and remote have changes the other does not have
    recovery: reconcile manually — inspect local-only and remote-only files, push or discard as appropriate, then re-run /start
```
Do not proceed. Require manual reconciliation.

**Timeout (no output within 30 seconds):** Fall back to blind pull with caveat:
```bash
projctl sync pull
```
Then surface:
```
⚠️  workflow-safety: drift detection timed out (30s)
    reason: projctl sync status did not complete in time
    recovery: check `projctl sync status` manually if you suspect unpushed local work — a blind pull was run
```

**Non-zero exit, no recognized STATUS line, not a timeout, not a pre-feature error:** Fall back to blind pull, then surface:
```bash
projctl sync pull
```
Then surface:
```
⚠️  workflow-safety: drift detection failed
    reason: projctl sync status failed (exit=<code>)
    recovery: verify projctl installation and backup availability; proceeding with blind pull
```
This branch applies when `projctl sync status` exits non-zero AND stderr does not match the pre-feature pattern (`invalid choice` / `unknown command` / `No such command`) AND stdout contains no `STATUS:` line. Parallel structure to the timeout branch: run blind pull, warn, proceed to step 0c.

### 0c. Read workflow and planning skills

```
Read ~/.claude/skills/workflows/complete-workflow/SKILL.md
Read ~/.claude/skills/workflows/planning/SKILL.md
Read ~/.claude/skills/workflows/orchestration/SKILL.md
```

The third file holds the four concerns only the main session acts on, including the rule that `planning/` is read before the tracker is called — which this command's own drift check and stale-ticket sweep depend on. They left `CLAUDE.md` because it is injected into every subagent.

### ⚠️ Pre-flight: Check for Stale Plan Files

Before anything else, check for leftover internal plan files:

```bash
ls ~/.claude/plans/*.md 2>/dev/null
```

If any files exist, **immediately warn the user before proceeding:**

> ⚠️ **Plan mode conflict detected**
> A leftover plan file exists at `~/.claude/plans/<filename>`. Claude Code will
> automatically re-enter plan mode, which restricts all file writes to that file
> and **prevents the normal workflow** (designs cannot be written to `planning/`).
>
> To proceed with the normal workflow, delete the stale file first:
> ```bash
> rm ~/.claude/plans/<filename>
> ```
> Then re-run `/start`.

Do NOT continue with context loading until the user resolves this.

### ⚠️ Pre-flight: Detect Old Planning Folder Format

Check for milestone folders still using the old flat `design/` or `reviews/` layout instead of per-issue `issues/<NNN-name>/`:

```bash
find planning/ -type d \( -name "design" -o -name "reviews" \) -path "*/milestone-*/*" 2>/dev/null
```

If any are found, **stop and propose a migration before continuing.** Do not load context from stale paths.

**Migration plan to propose (confirm before executing):**

For each old `milestone-XX/design/` found, list its files and determine the target issue folder from the filename prefix. Convention: `<feature>-design.md` → `issues/<NNN-feature>/design.md`. If the issue number is not embedded in the filename, check the ticket system (`projctl load issue`) or ask the user.

Mapping rules:
- `<feature>-analysis.md` → `issues/<NNN-feature>/analysis.md`
- `<feature>-design.md` → `issues/<NNN-feature>/design.md`
- `<feature>-design-review.md` → `issues/<NNN-feature>/design-review.md`
- `<feature>-code-review.md` → `issues/<NNN-feature>/code-review.md`

For each old `milestone-XX/reviews/` or top-level `planning/reviews/` found:
- MR YAML files (`MR*-review.yaml`) → `planning/<epic-slug>/reviews/` (resolve epic via `projctl load mr <N>` → linked issue → epic)
- MR-scoped intermediates (`MR<N>-review-request.md`, `MR<N>-codex-review.md`) → delete only if the corresponding final YAML (`MR<N>-review.yaml`) already exists and has non-zero size in the target `<epic-slug>/reviews/` folder. If the YAML is absent, preserve the intermediate for inspection.
- Issue-scoped codex reviews (`<NNN>-<feature>-codex-review.md`, `<NNN>-<feature>-codex-impl-review.md`) → these are canonical published files, NOT intermediates. Move them to `issues/<NNN-name>/codex-review.md` — do NOT delete.
- Per-issue design/code/codex review reports (prefix `<NNN>-`) → their `issues/<NNN-name>/` folder as `design-review.md` / `code-review.md` / `codex-review.md`
- Retry variants (`-r2`, `-r3`, `-final`) → keep only the highest-N variant, rename to the canonical name above
- Top-level codex-review files with no `<NNN>-` or `MR<N>-` prefix → prompt the user for target epic/issue folder, or preserve in `planning/reviews-orphan/` unchanged
- `planning/reviews-orphan/` → preserve as-is; no migration needed or performed

Migration commands (using plain `mv` — `planning/` is not git-tracked):
```bash
mkdir -p planning/<epic-slug>/milestone-XX/issues/<NNN-name>/
mv planning/<epic-slug>/milestone-XX/design/<feature>-design.md \
   planning/<epic-slug>/milestone-XX/issues/<NNN-name>/design.md
# ... repeat for each file
rmdir planning/<epic-slug>/milestone-XX/design/   # only after all files moved
```

Present the complete proposed move list and wait for explicit user confirmation before running any `mv` commands. After migration, continue to step 1.

### 1. Read the planning tree in one call

```bash
projctl planning status --all
```

Offline and read-only. It validates the tree, then reports every issue folder with its note, its phase from the nearest `status.md`, the `**Status:**` of its `design.md` / `design-review.md` / `code-review.md`, and its count of still-`open` `observed-failures.md` entries — which is steps 1, 3, 4 and 4b of the old sequence in one read. Drop `--all` for the Active entries alone.

**On exit 1 the report did not run** — a record is malformed and every finding is printed with the fix to make. Fix each (they are form errors in `progress.md` or a missing `**Status:**` line, not work), re-run `projctl planning verify` to confirm exit 0, then continue. Do not hand-read `progress.md` past a finding: the findings are the reason its entries cannot be resolved.

**On exit 2** it could not read — no `planning/` directory, or not a git work tree. Say which, and continue without planning state rather than inventing it.

### 2. Verify active issue states

Take the issue number from each Active entry's folder name (`issues/<NNN-name>/` or `<N>-<slug>/`, as step 1 reported it) and fetch current state for each. Where a 2-layer shape carries no number in the folder name, read it from that goal's `status.md`:

```bash
projctl load issue N
```

For each issue:
- If state is **closed** or status is **Done** — it is stale
- If state is **open** — include normally

If any stale issues are found, propose the exact edits to `progress.md` (move them from Active to a completed/done section, update their status line) and wait for explicit user confirmation before writing.

### 2b. Verify open MR states

Extract every `!N` reference from `progress.md` and `status.md` for items marked as in-review or MR open, then fetch current state for each:

```bash
projctl load mr N
```

For each MR:
- If state is **merged** — move the corresponding issue to Recently Merged in `progress.md` and to the Closed section in `status.md`
- If state is **closed** (not merged) — flag for user decision
- If state is **open** — include normally; note if it has moved from draft to ready or vice versa

If any stale MR entries are found, propose the exact edits and wait for explicit user confirmation before writing.

### 3-4. Milestone phase and issue set

Already in step 1's report — the `phase` field per folder, and one item per issue folder under `--all`. Open a `status.md` only for its dependency diagram, which the report does not carry.

### 4b. Surface unresolved observed failures

Step 1's report carries `open_failures` per folder. **Any folder with a non-zero count is a failure that was diagnosed and never covered by a test** — list each under Blockers in the summary. Between `/diagnose` writing an entry and `/verify` reading it, nothing else surfaces them, and work can otherwise reach `/mr` with the gate never having run.

The count is not the gate. It says an entry reads `open`; it does not check that a `covered` entry has a `**Test:**` field or a `waived` one its four. Run the full gate snippet from `~/.claude/skills/workflows/regression-test/SKILL.md` → Hard Gate against a folder whose entries you are about to accept as resolved — `/verify` Steps 6a–6d do exactly that. Here the count is the sweep: cheap, tree-wide, and enough to name the blocker.

### 5. Display summary:
   - Current active milestone/epic
   - Tasks in progress (with verified states)
   - Blockers — including any unresolved observed-failure ledger entries from step 4b
   - Next steps

**Next step:** Do not auto-invoke `/research`. Wait for the user to type `/research` or an equivalent explicit directive. Conversational acknowledgements (see Definitions in CLAUDE.md) are NOT authorization — see CLAUDE.md Critical Rules for the two-part test.

## Output

One line per item, four lines maximum. Omit a line entirely when it is empty — never write "none" placeholders for all four.

- What's currently active
- What needs attention
- Any blocking issues
- Next immediate actions
