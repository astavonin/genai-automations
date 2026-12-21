---
name: fix-pass
description: Shared fragment — the subtraction mandate and deletion report imposed on whoever fixes review findings. Read in the fix-route section of review-code, review-design, review-article. Caller supplies the findings list, and `CLAUDE.md` → `# Agents` names the fixing agent; the net-size target is the caller's, the measurement is mandated here.
---

# Fix Pass — Subtraction Mandate

Pass both instructions below to the fixing agent verbatim. They govern *how* a finding may be resolved; the caller's own Step 2 governs which findings, and `CLAUDE.md` → `# Agents` governs which agent and the dispatch.

## Instruction — resolve by subtraction where subtraction is the honest fix

Rewriting or deleting is a valid way to resolve a finding, not a lesser one. Reach for it first when the finding reports that something already present is wrong, redundant, or unsupported — the cause is usually material that should not be there, and layering a clarification on top leaves the defect in place with a caveat attached. Add when the finding reports a genuine gap; remove or rewrite when it reports that what exists is wrong, unreachable, or duplicated.

Reach-first cases by subject:

| Subject | Reach for deletion when the finding reports |
|---|---|
| Code | duplicated logic, an abstraction with one caller, a flag or branch with one live setting, a redundant check, dead code, a comment contradicting the code below it |
| Design doc | ambiguity, contradiction, redundancy, an unsupported claim |
| Article prose | a claim the companion repo does not support, a repeated explanation, a digression the section's thesis does not need |

Before deleting a symbol, section, or heading, check for inbound callers and cross-references and update them in the same pass — an orphaned reference trips the caller's next verification step.

**This is not licence to skip a finding.** Every selected finding must still be resolved or explicitly flagged unaddressable. It changes *how* you may resolve it, not *whether*. Without it every confirmed finding becomes an append, and the subject only ever grows.

## Instruction — report every deletion not attributable to a finding

List what you removed and which finding asked for it; if nothing asked, say so. The failure this catches is deleting load-bearing material to offset an addition — the re-review grades the findings and the caller's gate grades form or compilation, and neither knows what the subject used to say or do.

**Report the net size of the pass, measured, not estimated.** One line: `doc-metrics` `TOTAL` before and after for prose, or `git diff --numstat` for code, over the files you touched. A *target* is still the caller's to set and differs per subject — the **measurement** is not optional, because `round-verdict/SKILL.md` makes "the fix added mechanism rather than subtracting it" one of the three signals the next-round verdict must rest on, and nothing else in the pass produces that number. Measured twice on this corpus: an incremental cost-reduction attempt returned net **+1,027** against a goal of shrinking, after its author twice predicted a deletion; a later fix pass added **+806** words across nine files while closing nine findings, and the verdict was stated without the figure because no step had computed it.
