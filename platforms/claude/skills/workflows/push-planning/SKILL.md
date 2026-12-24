---
name: push-planning
description: Shared push-with-graceful-failure fragment. Reference this skill at the end of /design, /review-design, and /review-code to push planning files to backup after each durable artifact is written.
allowed-tools: Bash
compatibility: claude-code
metadata:
  version: 1.0.0
  category: workflows
  tags: [workflow, sync, push, backup, planning]
---

# Push Planning — Shared Fragment

Push planning state to Google Drive backup after a durable artifact has been written. This is a best-effort checkpoint: push failure MUST NOT fail the calling skill.

## When to Use

> **Superseded for most commands.** Use `planning-checkpoint` (single-outcome phase transitions) or `review-planning-update` (3-way review outcomes) instead — both include the push logic. This fragment is retained for commands whose writer calls don't fit the standard pattern (currently: `/verify` — `record` plus a notes-only `record-status`; `/mr` — `record` plus a phase-only `record-status`).

Include this fragment when a command writes a durable artifact or records a state transition that does NOT fit `planning-checkpoint` or `review-planning-update`. Push must fire **before** any blocking step.

Current callers (commands whose writer calls don't fit the standard pattern):
- `/mr` — after its `projctl planning record` (`mr`) and `record-status --phase` calls
- `/verify` — after verification passes and its `projctl planning record` (`verification`) and `record-status --notes` calls (no Phase change)
- `/review-mr` — after MR review YAML written and its `projctl planning record` (`mr-review`) call
- `/diagnose` — after the observed-failure ledger entry is written (no Phase change; the ledger must survive a machine switch to anchor the gate later)
- `/ci-debug` — same, after Phase 5 writes the ledger
- `/fix-mr` — after the last approved `real` + `fix` thread's ledger entry lands; a run whose approved rows are all `propose`, `by-design` or `refuted` dispatches no fix chain, writes no ledger entry, and calls this fragment not at all (no Phase change; the ledger must survive a machine switch to anchor the gate later)

## Steps

### 1. Push planning state

Note: When reading or writing `planning/<goal>/milestone-XX/` paths referenced by calling skills, substitute the actual folder name including any name suffix (e.g., `milestone-01-foundations`).

```bash
projctl sync push
```

### 2. On success

Continue normally. No confirmation line needed (this is a background checkpoint, not a phase boundary).

### 3. On failure (non-zero exit code or any error)

**MUST NOT fail the skill.** The primary work (writing the artifact) succeeded. Push is a best-effort checkpoint.

Surface the following warning in the §8.2 visual block format:

```
⚠️  workflow-safety: planning push failed after <skill-name>
    reason: projctl sync push returned non-zero (backup may be unavailable)
    recovery: run `projctl sync push` manually when backup is available
```

Then return success from the skill.

## Elevated Warning for /review-code

When this fragment is invoked from `/review-code`, an additional line MUST be appended to the warning on failure (because this is the last checkpoint before `/complete`, making a silent failure here higher-impact):

```
⚠️  workflow-safety: planning push failed after /review-code
    reason: projctl sync push returned non-zero (backup may be unavailable)
    recovery: run `projctl sync push` manually; also run `projctl sync status`
              before /complete to verify no drift has accumulated across machines
```

## Design Reference

- §6.2 — Failure handling (general): push failures must not fail the skill
- §6.3 — Elevated failure handling for `/review-code`
- §6.4 — Shared push fragment rationale
- §8.2 — Warning surface convention (three-line visual block format)
