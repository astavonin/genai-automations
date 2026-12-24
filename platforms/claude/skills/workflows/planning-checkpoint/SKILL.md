---
name: planning-checkpoint
description: Shared fragment — single-outcome planning state update + push. Called by research, design, and implement after recording a phase transition. Caller specifies issue_folder, new_phase, progress_key, progress_line, and escalation level.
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

- **`issue_folder`** — the resolved issue-folder path already established in the calling command's context, as in `review-planning-update`
- **`new_phase`** — canonical phase label for the status record (from `planning/SKILL.md` vocabulary)
- **`progress_key`** — the key of the Active-entry line: `research`, `design` or `implementation`
- **`progress_line`** — the text written after `<progress_key>: ` in the Active entry
- **`escalation`** — `standard` (default) or `elevated` (`elevated` adds the "check before /complete" recovery line; use only for `/review-code`)

Every writer call below follows `planning/SKILL.md` → `### Writer Calls`: exit 0 continues and relays each `absent:` line, exit 1 or 2 stops the step and reports the output.

## Steps

### 1. Status record

`projctl planning record-status <issue_folder> --phase "<new_phase>"`

### 2. Active entry

`projctl planning record <issue_folder> <progress_key> "<progress_line>"`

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
