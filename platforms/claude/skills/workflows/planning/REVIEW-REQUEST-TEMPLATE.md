# Review Request — <Feature / Fix Name>

**Repository:** `/absolute/path/to/repo`
**Branch:** `feature/<branch-name>`
**Review Scope:** `HEAD~1..HEAD`
**Output File:** `planning/<epic-slug>/reviews/<name>-codex-review.md`  *(MR-scoped)*  or  `planning/<epic-slug>/milestone-XX-<name>/issues/<NNN-name>/codex-review.md`  *(issue-scoped)*
**Date:** YYYY-MM-DD

`Output File` is resolved against `Repository` and must land inside it — `codex_flow/contracts.py` → `output_path` rejects anything that escapes the repo root, including an absolute path elsewhere or a `../` prefix. When the review targets a companion repo, `Repository` is still the repo whose `planning/` receives the output, never the code repo being read.

---

## Context

Brief description of what was changed and why.

**Design doc:** `planning/<epic-slug>/milestone-XX-<name>/issues/<NNN-name>/design.md`

**Required unless `Review Scope` is `working-tree` or a Git revision/range** — those two produce a diff, and this field is the only other evidence source. A repo-relative path to a readable regular file, backtick-quoted; write `none` where the review genuinely has no design document.

**Pasting the document inline into `## Context` does not satisfy it.** The field is resolved as a path: `agent_flow/evidence.py` → `prepare_review_evidence` stages the file, and a request with no diff-producing scope and no readable path raises *"Review requires working-tree, a validated Git revision/range, a readable Review bundle, or a readable Design doc."* That is a **launch rejection, not a failed review** — the slot exits non-zero before reading anything.

**The providers do not fail the same way, which is why this is easy to miss.** Codex reads this document directly and never resolves evidence, so a request that is fine for Codex loses the Claude and Kimi slots at launch. §3's three-provider floor is two; a request that silently drops two slots voids the round.

**Review bundle:** `<repo-relative path>` · **lines: `<N>`** *(alternative evidence source; the line count is required when the field is present)*

---

## Requirements

What the code was supposed to implement:
- ...

---

## Constraints

What must not change:
- ...
- **Class:** `CI` | `TEST` | `PRODUCT-NEW` | `PRODUCT-SHIPPED` — the **higher** of the design doc header's `**Class:**` value and `analysis.md` → `## Change Class` (either alone where only one is set; `PRODUCT-NEW` where neither is), with the calibration table pasted beneath this section.
- Name the **file and symbol** for every finding (`src/pipeline/pipeline.cc` → `process_frame()`), or a quoted distinctive token where no symbol exists. A `file:line` may accompany the symbol but must never be the only locator, and no finding may reference a planning document by line — use `§N.M` and finding IDs.
- This review runs with `--ignore-user-config --ignore-rules`, so the rule reaches it only through this line and the bundled `codex_flow/resources/skills/reviewer/SKILL.md`; editing `platforms/codex/` does not reach a review run.
- The artifact's relation to pending work has three cases, not two — grade by this table, not by a marked/unmarked binary:

| Relation | Correct treatment |
|---|---|
| Describes the target state, tree differs, divergence marked where it applies | Not a finding |
| Describes the target state, tree differs, divergence unmarked | Finding |
| Describes something the pending work **deletes** | Do not teach it as part of the model — the rule is moot, not merely unmarked |

**Fill the `**Class:**` bullet above from `~/.claude/skills/domains/quality-attributes/references/review-checklist.md` → Change Class Calibration, never from this template's placeholder.** Paste the table fresh rather than reusing an old copy — this review runs with `--ignore-user-config --ignore-rules`, so this pasted copy is the only calibration Codex ever reads. Leaving the alternation unresolved (the literal `CI | TEST | PRODUCT-NEW | PRODUCT-SHIPPED`) is read as undeclared, not as a declared `CI` — the bundled reviewer skill says so, and the fallback line below repeats it. Resolve it anyway: an undeclared class grades every compatibility finding at `PRODUCT-SHIPPED`.

~~~markdown
# (paste the Change Class Calibration table here)
~~~

An absent or unresolved `**Class:**` value means the review is uncalibrated: grade as `PRODUCT-NEW`, with the pasted table's `PRODUCT-NEW` row applying its defaulted-class clause.

---

## Scheduled Deletions

Every entity the design schedules for removal — enum entries, config keys, files, symbols — one per line, or the literal line `No deletions are scheduled by this design.` when it schedules none. Codex receives only this document, so an omitted section reads as "nothing is being deleted" and the third row of the Constraints relation table above becomes unreachable.

**Fill this from the design's ticket table, never from this template's placeholder.** A deletion ticket is one that removes rather than adds; read the table for them rather than assuming the design only adds. Where there is no design doc, no ticket table, or no deletions — and for an external MR, where none of the three exists — write the no-op line with the reason on the same line after a ` — ` suffix (`No deletions are scheduled by this design. — external MR, no design doc`). The absence is only defensible when the reason travels with it, the same rule the ledger section below states.

~~~markdown
# (paste the list here, or the no-op line stated above — do not leave this fence as-is)
~~~

Flag any listed entity that the reviewed artifact presents as a live part of the model.

---

## Observed-Failure Ledger

Contents of `<issue-folder>/observed-failures.md`, pasted verbatim — or the literal line `No ledger exists for this work.` when there is none, or `No ledger exists for this work — external MR.` for an MR we do not own. Codex receives only this document, so without this section it cannot distinguish an unguarded fix from a correctly waived one, and will flag a user-approved waiver as a missing test.

**Fill this from the issue folder, never from this template's placeholder.** Run `ls <issue-folder>/observed-failures.md` before writing the section — the no-ledger line copied out of the boilerplate has twice reached a review whose subject carried recorded failures, and both times the reviewer raised it as High. When the folder genuinely has no ledger but a sibling folder does, or a known defect is out of scope, say so on the same line after the ` — ` suffix: the absence is only defensible when the reason travels with it.

~~~markdown
# (paste ledger here, or: No ledger exists for this work.)
~~~

An entry whose `**Status:**` is `covered`, `waived`, or `out-of-scope` is resolved. `open` is not. A recorded, user-approved waiver is a valid resolution — do not report it as a missing test. The outer fence uses `~~~` so a pasted ledger containing its own ``` blocks does not terminate it early.

---

## Dropped Findings Ledger

Contents of `<issue-folder>/dropped-findings.md`, pasted verbatim — or the literal line `No dropped findings exist for this work.` when there is none. Codex and Kimi both read only this document — `agent_flow/prompting.py` → `build_review_prompt()` embeds the whole `raw_markdown` for each — so without this section neither can see that a finding was already refuted or discarded in an earlier round, and will raise it again with no record of why it left.

**Fill this from the issue folder, never from this template's placeholder.** Run `ls <issue-folder>/dropped-findings.md` before writing the section.

~~~markdown
# (paste ledger here, or: No dropped findings exist for this work.)
~~~

An entry carries no `**Status:**` field, no finding ID, and no severity — see `planning/SKILL.md`'s entry-format block. The outer fence uses `~~~` so a pasted entry's own `## <date>` heading does not terminate this section early.

---

## Evidence

Verification run before this review. **This section MUST contain a non-empty fenced code block — codex-flow will reject the request otherwise.** For design-only reviews with no commands to run, use the placeholder below as-is.

```bash
# commands + exit codes
# (design-only review: no implementation to verify)
```

---

## Review Focus

Priority quality attributes (used to steer agent focus among the 8 attributes):
- correctness
- regression risk

> **Note:** Test Quality Pass and Cross-Site Consistency Pass are mandatory for all code reviews and run regardless of what is listed here. Review Focus does not opt out of either pass.

---

## Exclusions

- `path/to/file` — reason

*(Remove if nothing to exclude)*
