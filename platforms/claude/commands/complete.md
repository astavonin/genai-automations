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
- ✅ On-device verification settled — the `progress.md` Active entry carries an indented `on-device:` line written by `/verify` Step 7a, reading `run`, `declined by user`, or `not asked (no interactive user)`. On `run`, verification passed locally or passing CI/HIL device evidence is recorded (`/verify` Step 7e). A missing line means `/verify` never asked: send it back rather than assuming the answer
- ✅ Observed-failure regression coverage: every entry in the issue folder's `observed-failures.md` (path per `~/.claude/skills/workflows/issue-folder-resolve/SKILL.md`) is resolved — covered, waived with user approval, or justified as out-of-scope (from `/verify` Steps 6a–6d, or from `/review-fix`'s provider-prompt regression gate for hotfixes that never entered Phase 6)
- ✅ User confirms issue is complete
- ✅ User handled git commits (Phase 7)

## Actions

1. **Refresh tracked ticket and MR statuses:**
   - Run `projctl planning status` — the Active entries, each with its phase and review markers. Exit 1 means a record is malformed: fix each finding and re-run before going on
   - For every issue marked active/in-progress, run `projctl load issue N`
   - For every MR marked open/in-review, run `projctl load mr N`
   - Flag any that are now merged, closed, or have changed labels
   - Check whether `/verify` Step 7e left an on-device verification pending for the active issue — read the `on-device:` line indented beneath the `progress.md` Active entry first, then look for "On-device verification pending" in the issue folder. If found, surface it explicitly: "On-device verification is still pending for this issue — run `<entry-point>` on a device or record passing CI/HIL evidence before closing." Stop before step 2 until that evidence exists.
   - Incorporate the live states into the planning update proposed in step 2

2. **Propose update to progress.md:**
   - Explicitly state intention to update
   - Wait for user confirmation
   - DO NOT update automatically

3. **Update progress.md** (after confirmation):
   - Mark completed tasks
   - Remove the finished entry from `## Active` — the section holds in-flight entries and nothing else, and an empty section is valid
   - Add timestamp
   - Run `projctl planning verify`; exit 0, or fix each finding and re-run before step 4

4. **Update milestone status.md:**
   - Set Phase to `merged ✅` for every issue completed in this work item (use canonical phase vocabulary from `planning/SKILL.md`)
   - Update blockers if resolved

5. **Update overview.md** (if milestone complete):
   - Mark the milestone as complete in `overview.md`
   - Issue folders under `issues/` are permanent records — do not move or delete them

6. **Clean up internal plan files:**
   ```bash
   rm -f ~/.claude/plans/*.md
   ```
   Leftover plan files in `~/.claude/plans/` cause Claude Code to re-enter plan mode
   automatically at the next session start, which blocks the normal workflow.

7. **Sync planning state to backup:**
   ```bash
   projctl sync push
   ```
   Pushes updated planning files to Google Drive backup, making them available on all machines.
   Record whether this push succeeded (needed for the compaction gate below).

8. **Gated auto-compact (last step, §7.5)**

   Evaluate three disk-checkable conditions. All three must pass for compaction to fire.

   **Condition 1 — git clean outside planning:**
   ```bash
   git status --porcelain | grep -v '^??' | grep -v '^.. planning/' # check for uncommitted tracked changes outside planning/
   ```
   More precisely: `git status --porcelain` must report no uncommitted changes in tracked files outside of `planning/`. (`planning/` edits from this `/complete` invocation are OK.)

   **Condition 2 — sync push succeeded:**
   The `projctl sync push` in step 6 of this invocation must have returned exit code 0.

   **Condition 3 — post-push status is in-sync:**
   ```bash
   projctl sync status
   ```
   Parse the first line. Must be `STATUS: in-sync`.

   **If all three conditions pass:**
   - Log to gate-decision log: append one line to `planning/.workflow-safety.log`:
     ```
     <ISO-8601 timestamp> /complete complete-end FIRED
     ```
   - Trigger compaction (automatic, no prompt per §7.8).
   - After successful compaction, emit:
     ```
     ✓ Compacted at complete-end (N messages summarized)
     ```

   **If any condition fails:**
   - Log to gate-decision log: append one line to `planning/.workflow-safety.log`:
     ```
     <ISO-8601 timestamp> /complete complete-end SKIPPED <failing-condition>
     ```
     Where `<failing-condition>` is one of: `precondition-1-failed:uncommitted-changes`, `precondition-2-failed:push-failed`, `precondition-3-failed:STATUS=<value>`.
   - Surface warning:
     ```
     ⚠️  workflow-safety: compaction skipped at /complete
         reason: <specific failing condition>
         recovery: resolve the condition and run /complete again, or compact manually
     ```
   - Do NOT compact. Return success (incomplete compaction is not a workflow failure).

   **If all conditions pass but compaction itself fails:**
   - Log: `<ISO-8601 timestamp> /complete complete-end SKIPPED compact-failed`
   - Surface: `⚠️  workflow-safety: compaction failed at complete-end — session left uncompacted (all artifacts are durable)`
   - Return success. The session is fully durable; an uncompacted session is functionally equivalent to pre-design behavior.

## Critical Rules

- ⚠️ **NEVER update planning files automatically**
- ⚠️ **ALWAYS propose explicitly and wait for user confirmation**
- ⚠️ **Assume work is complete ONLY after user confirms**
- ⚠️ **Inter-issue stop:** After this command completes (including gated auto-compact), do not start Phase 0 for the next issue listed in `progress.md`. Wait for the user to explicitly invoke `/start`. Conversational acknowledgements (see Definitions in CLAUDE.md) are NOT authorization — see CLAUDE.md Critical Rules for the two-part test.

## Usage Pattern

```
"The implementation is complete and all checks have passed.
I propose updating planning/progress.md to mark [task] as complete.
Should I proceed?"
```

Wait for user response before updating any files.
