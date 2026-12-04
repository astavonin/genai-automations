---
name: review-output-format
description: Shared fragment — markdown output format template for code review and fix review reports. Carries the report header fields, the findings structure ranked by workflow effect, Unadjudicated, the Gate section, the Approval Checklist, Library Reuse, Assessment and ID conventions. Every finding reaches the ranked list regardless of which provider raised it; §5 splits land in Unadjudicated. Not used for design reviews (different structure).
allowed-tools: Bash
compatibility: claude-code
metadata:
  version: 2.0.0
  category: workflows
  tags: [workflow, review, output, format, template]
---

# Review Output Format — Shared Fragment

Markdown report template for **code reviews** and **fix reviews**. Design and spec reviews use their own templates (see `review-design.md` and `review-spec.md`).

Shape is owned by `~/.claude/skills/domains/quality-attributes/references/consensus-review-protocol.md` → §Report shape, which requires four sections: confirmed findings ranked by workflow effect, `## Unadjudicated`, the gate's executed and unchecked case IDs, and the approval checklist with each item marked.

**`## Assessment Criteria` below is the exception — it is the canonical approval bar for every review type**, including the design, spec and article reviews whose report templates live elsewhere. Those commands restate it; this is the copy to edit.

## Caller Must Specify

- **`review_type`** — `Code Review` or `Fix Review` (used as the H1 title)
- **`fix_review_extras`** — `yes` for fix review (adds `**Fix:**` and `**Problem:**` header fields); `no` for code review

## Report Template

```markdown
# <review_type>

**Status:** APPROVED  (or CHANGES REQUESTED / REJECTED)

**Subject:** <feature / PR title>
<!-- Fix review only: -->
**Fix:** <one-line description of what was fixed>
**Problem:** <what was broken>
<!-- End fix review only -->
**Assessment:** ✅ Approve | ⚠️ Request Changes | ❌ Reject
**Fingerprint:** <digest recorded at §1, before any provider launched>
**Providers:** Claude ✓ ran | ✗ not run — <reason> · Codex ✓ ran | ✗ not run — <reason> · Kimi ✓ ran | ✗ not run — <reason>
**Adjudication:** <N> unresolved → <C> confirmed, <R> refuted, <S> split | ✗ not run — <reason if skipped>
**Scheduled deletions:** <N> listed | none scheduled — <reason> | ✗ not supplied
**Class:** <value> (declared | defaulted)

## Findings (<N> — ranked by §4 workflow effect)

Severity sets the approval bar; §4's ranking sets the reading order. Every finding carries its class and the providers that raised it.

### Critical
- **C1** [attribute] [mechanical | corroborated | judgment] [Claude, Codex] Description...
  **Trigger:** <the concrete input or state that produces it>
  **Correction:** <the minimal change>
  **Regression case:** <the discriminating case that fails before and passes after>

### High
- **H1** [attribute] [class] [providers] Description...
  **Trigger:** / **Correction:** / **Regression case:**

### Medium
- **M1** [attribute] [class] [providers] Description...

### Low
- **L1** [attribute] [class] [providers] Description...

**`Regression case:` is the `Required test:` obligation** that `behavioral-bug-test/SKILL.md`, `review-checklist.md` → Testability, and the fix loops' discharge rule all name. One obligation, one field — a finding does not carry both.

**A finding that cannot name all three of trigger, correction and regression case is not included here** — it goes to `## Unadjudicated` with what it does have. That rule is §4's, and it is what stops a correction pass becoming an append.

## Unadjudicated

§5 splits, and judgment findings whose only confirming adjudicator shares the author's provider. Include even if 0 — write "None."

- **U1** [severity] [split | author-provider] <verdict A> / <verdict B> — Description...

These are **not** findings of this review. They carry no settled verdict and do not count toward the totals in `## Findings` — an unadjudicated Medium is not an open Medium under `## Assessment Criteria`, which reads settled findings only. **They are not thereby harmless:** §6's condition 5 forbids recommending approval while judgment dissent stands unresolved, so an unadjudicated Critical or High is reported to the user as an open question rather than silently passed.

A fix loop copies this section into `<issue-folder>/dropped-findings.md` under its existing Protocol Deviation. Standalone reviews leave it in the report, which is its only home.

## Gate

**Executed:** <case IDs, suite names, or commands that actually ran, with results>
**Unchecked:** <every rule or property not executed, named individually>
**Refuted:** <findings both adjudicators refuted, each with the reason>

An empty `Unchecked` is a claim that every mechanical rule ran. Write it only when that is true.

**A Required Check not carried into a provider prompt is named here too.** `Unchecked` already demands every unexecuted rule be named individually, and the three checks have no agent of their own to go missing — so without this, a run that never asked produces a report identical to one that asked and found nothing.

## Library Reuse Findings

<!-- Omit this section and the next for fix reviews -->

Findings where new code duplicates functionality from the project's own common/utility modules or from available ecosystem libraries:

- **Project-internal duplication** — new functions/classes that replicate logic already present in the project's shared utilities, base classes, or helper modules. `High` if the duplicated code handles correctness-critical logic (parsing, serialization, crypto, error propagation).
- **Ecosystem library substitution** — custom implementations of functionality covered by standard or widely-adopted libraries. `Medium` unless security-sensitive, then `High`.
- **Vendored or pinned library ignored** — the project already vendors or pins a library that covers the use case but the new code does not use it.

- **R1** [severity] Description...

## Common Library Promotion Candidates

<!-- Omit this section for fix reviews. Only include when a genuine candidate is found — do NOT add as a placeholder or write "None." -->

A candidate qualifies when ALL are true: domain-neutral, self-contained, stable interface, broadly applicable (≥2 other subprojects). For each genuine candidate:

```
**Candidate:** <function or class name>
**Location:** <file → symbol; a line range only pinned as `<short-hash>:path:line`>
**Rationale:** <one sentence — what generic problem it solves>
**Reuse signal:** <list the subprojects or contexts that would benefit>
**Suggested home:** <proposed module/package path in the common library>
```

## Approval Checklist

§6's six conditions, each marked `✓` or `✗`. A `✗` anywhere forbids recommending approval.

## Recommendation

<rationale and required actions if not approved; reference findings by ID e.g. "Fix C1, H2 before proceeding">
```

**The Adjudication report line's alternation is shared verbatim across three sites** — this template, `review-design.md`, and `review-spec.md` — and pinned byte-for-byte. A file introducing that line must carry the full `<N> unresolved → <C> confirmed, <R> refuted, <S> split | ✗ not run — <reason if skipped>` alternation and be added to `adjudication_sites` in `tests/verify-config-consistency.sh`; a copy carrying only one half of the alternation is treated as an uncontrolled fourth site by that scan. A bare field with no alternation text at all, reading only `✓ ran` with no unresolved/confirmed/refuted/split counts, resolves to neither half and is invisible to it — catching that is a review responsibility, not this guard's.

**The Providers line is one field naming all three slots, never one field per provider.** A per-provider field reads as complete when two of three are missing, which is the exact condition §6's approval condition 1 exists to catch.

## Provider Prompt — Required Checks

Not report sections. Items every §3 provider prompt carries, because the cap leaves no separate agent to carry them. All three providers answer all three.

1. **Test quality and the regression gate** — the review checklist's Test Quality Pass Step 3, which carries its own criteria and severity table inline. Every observed-failure regression is `High`. An absent `observed-failures.md` ledger is not an exemption: where the diff shows evidence of a failure that occurred, a missing entry is itself a `High`.
2. **The subtraction question** — could the whole approach be smaller, and should the subject matter exist at all. Answer it against the subject, not against the scope frame this prompt also carries.
3. **The §2 gate's own validity** — an unexecuted rule, a non-discriminating case, a presence-grep standing in for a gate.

**Item 2 is weaker than what it replaces, and the loss is real.** It was previously a separate agent receiving no orchestrator-authored scope frame, because a frame that cannot express a defect suppresses that defect in every prompt carrying it. The cap leaves no slot for it, so a defect visible only from outside the frame can now be missed in all three slots at once.

## ID Conventions

IDs are prefixed by severity: `C` = Critical, `H` = High, `M` = Medium, `L` = Low; `U` for `## Unadjudicated`, `R` for Library Reuse. Number sequentially within each prefix (`C1`, `C2`, `H1`, …). IDs are stable within a review session and used when discussing or resolving findings.

## Assessment Criteria

- ✅ **Approve:** Zero Critical and zero High findings, **and every Medium fixed**
- ⚠️ **Request Changes:** One or more Critical or High findings — fix and re-review
- ❌ **Reject:** One or more Critical findings — redesign needed

**A Medium costs a fix, not a round.** Only a Critical or a High sends the work back through another review. Where a review returns zero Critical and zero High with Mediums open, those Mediums are fixed and the approval follows — no re-review of the Medium fixes. This is what the change buys: the fix work is unchanged, the extra review round is not spent.

**Name every Medium fixed on that path** in the conversational report, since no review pass ever graded those fixes. An approval reached this way rests on the fixes being small and mechanically verified — the build and test suites still run — not on a reviewer having read them.

**Scope of this criterion:** the **initial** review pass of code, design, spec and article reviews, and of the three `*-fix-loop` commands that wrap them. Three callers are out of scope and stay out:

- **Fix reviews keep their own bar** (`review-fix.md` → Assessment) — zero Critical and zero High, **Mediums uncounted**, with every observed-failure regression severity raised to High in compensation. That is a looser bar on Mediums and a stricter one on regressions, not this criterion.
- **`/review-mr` reviews merge requests we do not own** (`review-mr.md` → Step 6) — zero Critical and zero High, **Mediums uncounted**. There is no issue folder, no ledger and no fix loop, so a Medium gate would have no mechanism to satisfy.
- **`/review-iterate` runs one unconditional final sweep** (`review-iterate.md` → Key Constraints). A Medium sends work back through a review there, which this criterion does not permit — that divergence is known and tracked, not licensed.

**After the initial pass, the three fix loops diverge the same way.** Their three-branch routing sits at Step 1 only; a Step 3 re-review returning zero Critical and zero High with Mediums open matches the fragment's below-cap row and takes another full round. Known and tracked, not licensed — the same status as `/review-iterate`.
