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

## Steps

### 1. Update the status file (canonical phase vocabulary)

**Skip condition.** If `caller` is `/review-article`, skip this step and Step 2, and go directly to Step 3 (push). An article's issue folder is a flat `planning/<goal>/<slug>/` shape with no `milestone-XX` component to parse and no `status.md`; its review-gate record is the `**Status:**` marker `/review-article` already writes into `article-review.md`.

Otherwise, parse `<goal>` and `milestone-XX` from `issue_folder` itself and derive `planning/<goal>/milestone-XX/status.md` — not from `planning/progress.md`, which cannot resolve an article's issue-folder path, so it is not a fallback path source here:

Note: `milestone-XX` is a pattern — substitute the actual folder name, including any name suffix (e.g., `milestone-01-foundations`).

- `APPROVED` → set Phase to `approved_phase`
- `CHANGES REQUESTED` → set Phase to `changes requested 🔄`
- `REJECTED` → set Phase to `rejected ❌`

### 2. Update `planning/progress.md`

**Skipped together with Step 1** when `caller` is `/review-article` — see the skip condition there.

Otherwise, in the **Active** section, find the entry for the reviewed issue(s) — the line `` - `planning/<path>` — <state> `` — and replace or append **one indented line beneath it**, two spaces in:

- `APPROVED` → `  - <review_label> ✅ APPROVED — <approved_next>`
- `CHANGES REQUESTED` → `  - <review_label> ⚠️ CHANGES REQUESTED — <N> findings to fix`
- `REJECTED` → `  - <review_label> ❌ REJECTED — redesign required`

The indentation is load-bearing: an unindented `- ` line inside `## Active` is read as a new entry, and one that is not a backticked `planning/` path is a malformed record that costs `projctl planning status` its whole report.

Update `**Last Updated:**` to today's date.

### 2b. Verify the record

```bash
projctl planning verify
```

Exit 0, or fix each finding printed and re-run before step 3. A malformed tree is not pushed to backup.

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
