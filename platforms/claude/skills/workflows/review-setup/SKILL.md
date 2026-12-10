---
name: review-setup
description: Shared fragment — reads the quality-attributes skills needed before running any review (design, code, fix, MR, spec), and owns the provenance rule for every orchestrator-composed section of a provider request. Always the first step of every review command. Read by review-code, review-design, review-fix, review-mr, review-spec.
allowed-tools: Bash
compatibility: claude-code
metadata:
  version: 1.0.0
  category: workflows
  tags: [workflow, review, setup, skills]
---

# Review Setup — Shared Fragment

Read the quality-attributes skills before starting any review. This is the first step of every review command (`/review-design`, `/review-code`, `/review-fix`, `/review-mr`, `/review-spec`).

## Steps

```
Read ~/.claude/skills/domains/quality-attributes/SKILL.md
Read ~/.claude/skills/domains/quality-attributes/references/review-checklist.md
Read ~/.claude/skills/domains/quality-attributes/references/consensus-review-protocol.md
```

All three must be read before launching any reviewer agent. The review checklist and consensus protocol are passed inline to every agent prompt.

## Request provenance — every composed section comes from the artifact, never from your reading of it

**This applies to every section of a provider request the orchestrator composes, not only one.** A provider grades against the document it is given, so a fact summarised away or stated from inference is invisible to every slot at once, and the omission is indistinguishable in the output from a fact nothing violated.

Each section's source, in order. Take the first that exists, verbatim:

| Section | Source |
|---|---|
| `## Requirements` | the design's §3 Functional Requirements, Non-Functional Requirements and Constraints → the ticket's Scope and Acceptance Criteria → the observed-failure ledger entry's `**Proposed resolution**` block → the request says no authoritative source exists |
| `## Constraints` | the declared `**Class:**`, the calibration table pasted fresh, and facts read out of the file they describe |
| `## Scheduled Deletions` | the design's ticket table |
| both ledger sections | the ledger files |

**Name the query, then run it.** `extract-section <design> '## 3. Implementation Context'` prints §3's body; select the three requirement subsections from its output, since the anchor returns more than them. §3's bullets each carry an inline `From:` tag that `doc-metrics` validates, so the section is extractable rather than retyped. `extract-section` anchors on an ATX heading only and exits 1 on a missing anchor, so a renamed heading fails loudly instead of yielding an empty section.

**A fact you assert about the subject is composed material too.** Read it out of the file before writing it into `## Constraints`. Both failure modes this rule exists for were the same act: a requirement dropped while retyping the list by hand, and a claim about which tree an assertion reads, written from inference against a one-line variable assignment that said otherwise.

Measured, so the fallback order is not hypothetical: 21 of 39 folders under this repository's `planning/genai-automations/` carry no `design.md`, which makes the ledger branch the common case rather than the edge.
