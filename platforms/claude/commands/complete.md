---
name: complete
description: Mark work complete and update progress tracking
---

# Completion Command

Mark work as complete and update progress tracking files.

## Setup

Read planning skill before starting:
```
Read ~/.claude/skills/workflows/planning/SKILL.md
```

## Prerequisites

Before running this command:
- ✅ Code review approved
- ✅ All verification checks passed
- ✅ On-device verification settled — an `on-device:` line in the Active entry, head or indented, written by `/verify` Step 7a, reading `run`, `declined by user`, or `not asked (no interactive user)`. On `run`, verification passed locally or passing CI/HIL device evidence is recorded (`/verify` Step 7e). A missing line means `/verify` never asked: send it back rather than assuming the answer
- ✅ Observed-failure regression coverage: every entry in the issue folder's `observed-failures.md` (path per `~/.claude/skills/workflows/issue-folder-resolve/SKILL.md`) is resolved — covered, waived with user approval, or justified as out-of-scope (from `/verify` Steps 6a–6d, or from `/review-fix`'s provider-prompt regression gate for hotfixes that never entered Phase 6)
- ✅ User confirms issue is complete
- ✅ User handled git commits (Phase 7)

## Actions

1. **Refresh tracked ticket and MR statuses:**
   - Run `projctl planning status` — the Active entries, each with its phase and review markers. Exit 1 means a record is malformed: fix each finding and re-run before going on
   - For every issue marked active/in-progress, run `projctl load issue N`
   - For every MR marked open/in-review, run `projctl load mr N`
   - Flag any that are now merged, closed, or have changed labels
   - Check whether `/verify` Step 7e left an on-device verification pending for the active issue — read the `on-device:` line in the Active entry first, head or indented, then look for "On-device verification pending" in the issue folder. If found, surface it explicitly: "On-device verification is still pending for this issue — run `<entry-point>` on a device or record passing CI/HIL evidence before closing." Stop before step 2 until that evidence exists.
   - Incorporate the live states into the planning update proposed in step 2

2. **Propose the completion call and the trim:**
   - Name the call's values: the folder, which is this work's Active entry path from step 1; the finished line, one line of at most 25 words per `planning/SKILL.md` → `### Separate Tracking from Design`; `--phase "merged ✅"`; `--notes` with the merge commit step 3 resolves after landing, or the already-merged commit where no landing runs; and `--overview` with the item's one-line title followed by `, merged ✅`
   - Where step 1 found this work's MR open, name its landing, `projctl merge <N>`, with `--squash` only where the user asks for it
   - Name the trim of step 4
   - Wait for user confirmation
   - DO NOT run any of them automatically

3. **Land, then complete the work item** (after confirmation): the landing runs first, and a non-zero exit stops the command there, relaying projctl's `✗` or `ERROR` line; after exit 0, run `git fetch origin`, and the tip of `origin/<target>`, the target branch the `✓ Merged` line names, is the `--notes` commit. A failing `git fetch origin` stops the command before `planning complete` and reports that the MR landed with completion pending. With no MR open, no landing runs. Then `projctl planning complete <folder> "<text>" --phase "merged ✅" --notes "<notes>" --overview "<title>, merged ✅"`

   The call writes the status record, then the overview record, then the progress record, in any folder shape: it removes the Active entry and the folder's keyed `## Next` bullets and puts the finished line at the top of `## Recently merged`. Handle it per `planning/SKILL.md` → `### Writer Calls`; steps 4–6 run only after exit 0. Issue folders are permanent records — do not move or delete them.

4. **Trim `## Recently merged` to its three newest finished entries**, per `planning/SKILL.md` → `### Separate Tracking from Design`, deleting the rest of the section, then run `projctl planning verify`: exit 0, or correct the trim and re-run, since `complete` validated the rest of the tree.

5. **Clean up internal plan files:**
   ```bash
   rm -f ~/.claude/plans/*.md
   ```
   Leftover plan files in `~/.claude/plans/` cause Claude Code to re-enter plan mode
   automatically at the next session start, which blocks the normal workflow.

6. **Sync planning state to backup:**
   ```bash
   projctl sync push
   ```
   Pushes updated planning files to Google Drive backup, making them available on all machines.

## Critical Rules

- ⚠️ **NEVER update planning files automatically**
- ⚠️ **ALWAYS propose explicitly and wait for user confirmation**
- ⚠️ **Assume work is complete ONLY after user confirms**
- ⚠️ **Inter-issue stop:** After this command completes, do not start Phase 1 for the next issue listed in `progress.md`. Wait for the user to explicitly invoke `/research`. Conversational acknowledgements (see Definitions in CLAUDE.md) are NOT authorization — see CLAUDE.md Critical Rules for the two-part test.

## Usage Pattern

```
"The implementation is complete and all checks have passed.
I propose landing MR <N> with `projctl merge <N>`, then completing [task] with these values: <folder, finished line, phase, notes, overview>,
then trimming the finished list to its three newest entries.
Should I proceed?"
```

With no MR open, the proposal names no landing:

```
"The implementation is complete and all checks have passed.
I propose completing [task] with these values: <folder, finished line, phase, notes, overview>,
then trimming the finished list to its three newest entries.
Should I proceed?"
```

Wait for user response before updating any files.
