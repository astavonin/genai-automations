---
name: review-planning-update
description: Shared fragment — 3-way review outcome planning update + push. Called by review-design, review-code, review-fix, review-article after the status marker is verified. Caller specifies approved_phase, review_label, approved_next, escalation, caller, and issue_folder. Steps 1-2 auto-skip when caller is /review-article; Step 3 (push) always runs.
allowed-tools: Bash
compatibility: claude-code
metadata:
  version: 1.0.0
  category: workflows
  tags: [workflow, planning, review, sync, push]
---

# Review Planning Update — Shared Fragment

Three-way planning state update (APPROVED / CHANGES REQUESTED / REJECTED) followed by push to backup. Called by any review skill after the status marker has been verified. Push fires **before** any blocking approval step.

## Caller Must Specify (at the Read call site)

- **`approved_phase`** — canonical phase label to set when APPROVED (e.g., `implementing 🔨`, `code review ✅`)
- **`review_label`** — short human label for the review type (e.g., `design review`, `code review`, `fix review`)
- **`approved_next`** — what comes next after approval (e.g., `ready for implementation`, `ready for MR`)
- **`escalation`** — `standard` or `elevated` (`elevated` for `/review-code` adds the "check before /complete" line)
- **`caller`** — the name of the command invoking this fragment (e.g. `/review-design`, `/review-article`). Required so Steps 1-2 can test the caller directly instead of re-deriving an issue-folder shape.
- **`issue_folder`** — the resolved issue-folder path already established in the calling command's context (e.g., `planning/<goal>/milestone-XX/status.md`'s sibling `planning/<goal>/milestone-XX/issues/<NNN-name>/`, or, for `/review-article`, the explicit argument it was given).

**Convention:** code-review callers use `escalation = elevated`; design-review and fix-review callers use `escalation = standard`.

Every writer call below follows `planning/SKILL.md` → `### Writer Calls`: exit 0 continues and relays each `absent:` line, exit 1 or 2 stops the step and reports the output.

## Steps

### 1. Status record (canonical phase vocabulary)

**Skip condition.** If `caller` is `/review-article`, skip this step and Step 2, and go directly to Step 3 (push). An article's review-gate record is the `**Status:**` marker `/review-article` already writes into `article-review.md`.

Otherwise, `projctl planning record-status <issue_folder> --phase "<phase>"`, the phase per verdict:

- `APPROVED` → `approved_phase`
- `CHANGES REQUESTED` → `changes requested 🔄`
- `REJECTED` → `rejected ❌`

### 2. Active entry

**Skipped together with Step 1** when `caller` is `/review-article` — see the skip condition there.

Otherwise, `projctl planning record <issue_folder> "<review_label>" "<verdict text>"`, the text per verdict:

- `APPROVED` → `✅ APPROVED — <approved_next>`
- `CHANGES REQUESTED` → `⚠️ CHANGES REQUESTED — <N> findings to fix`
- `REJECTED` → `❌ REJECTED — redesign required`

### 3. Push to backup immediately (before blocking)

```bash
projctl sync push
```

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
