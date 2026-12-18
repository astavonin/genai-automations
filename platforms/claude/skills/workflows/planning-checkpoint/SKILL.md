---
name: planning-checkpoint
description: Shared fragment — single-outcome planning state update + push. Called by research, design, and implement after recording a phase transition. Caller specifies new_phase, progress_line, and escalation level.
allowed-tools: Bash
compatibility: claude-code
metadata:
  version: 1.0.0
  category: workflows
  tags: [workflow, planning, sync, push]
---

# Planning Checkpoint — Shared Fragment

Single-outcome planning state update followed by a push to backup. Called by any skill that records one definite phase transition (not a 3-way review outcome — use `review-planning-update` for that).

## Caller Must Specify (immediately before or after the Read call)

- **`new_phase`** — canonical phase label to set in the Phase column of `status.md` (from `planning/SKILL.md` vocabulary)
- **`progress_line`** — line to append or replace *beneath* the Active entry of `progress.md`, indented two spaces under it
- **`escalation`** — `standard` (default) or `elevated` (`elevated` adds the "check before /complete" recovery line; use only for `/review-code`)

## Steps

### 1. Update `planning/<goal>/milestone-XX/status.md`

Set the Phase column for the active issue(s) to `new_phase`.

### 2. Update `planning/progress.md`

In the **Active** section, find the entry for the active issue(s) — the line `` - `planning/<path>` — <state> ``. Replace or append `progress_line` **as an indented line beneath that entry**, two spaces in. An unindented `- ` line is a new entry, and one that is not a backticked `planning/` path is a malformed record. Update `**Last Updated:**` to today's date.

### 2b. Verify the record

```bash
projctl planning verify
```

Exit 0 or the file has stopped being readable by `projctl planning status`, which `/active` and `/start` both depend on. On exit 1, fix each finding printed — they name the line and the fix — and re-run before step 3. Do not push a malformed tree to backup.

### 3. Push to backup immediately

Push must fire **before** any blocking step (approval wait, user confirmation):

```bash
projctl sync push
```

**On success:** continue normally.

**On failure (standard escalation):**
```
⚠️  workflow-safety: planning push failed after <skill-name>
    reason: projctl sync push returned non-zero (backup may be unavailable)
    recovery: run `projctl sync push` manually when backup is available
```

**On failure (elevated escalation — /review-code only):**
```
⚠️  workflow-safety: planning push failed after /review-code
    reason: projctl sync push returned non-zero (backup may be unavailable)
    recovery: run `projctl sync push` manually; also run `projctl sync status`
              before /complete to verify no drift has accumulated across machines
```

Do not fail the calling skill — return success after surfacing the warning.
