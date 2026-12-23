---
name: review-spec
description: Review a spec before it becomes code or prose — grades whether its evidence establishes the claims it makes.
---

# Spec Review Command

Grades whether a spec's evidence establishes its claims. It runs between `/spec` and the
article being written, where nothing else reads the document: `spec-verify` re-executes §5 and
checks the tokens each Conclusion turns on, and its own `COVERS:` line names what it leaves —
over-reach on genuine evidence.

Standalone and user-invoked. Not wired into `/spec`, not a precondition of writing the article,
and it advances no milestone phase.

## Usage

```
/review-spec <issue-folder> [<companion-repo-path>]
```

`<issue-folder>` is mandatory, passed explicitly — there is no derivation fallback.

If `<issue-folder>/spec.md` is absent, report the missing file and stop — launch no agents.

`<companion-repo-path>` is read only when the spec has one in scope (its header's
`**Companion repo:**` field names one). Resolve it through the "Companion repo resolution"
rule in:

```
Read ~/.claude/commands/review-article.md
```

That rule owns the precondition, the argument fallback, and the ambiguity handling. Do not
restate it here. It never reads `SPEC-TEMPLATE.md`'s own `**Companion repo:**` header field, so
pass the path as an argument wherever the two would disagree.

## Agents

**3 provider slots, one agent each** — Claude (`reviewer` (opus) Agent call), Codex (`codex-flow`), Kimi (`kimi-flow`), launched in one message over identical frozen evidence.
**2 adjudicators** — one call each over the whole unresolved set, per §5. Never two per finding.

## Setup

```
Read ~/.claude/skills/workflows/review-setup/SKILL.md
```

## Status Marker Convention

```
Read ~/.claude/skills/workflows/status-marker-verify/SKILL.md
```

## Paths

| Protocol placeholder | Value |
|---|---|
| `<review-request-path>` | `<issue-folder>/codex-review-request.md` |
| `<codex-output-path>` | `<issue-folder>/codex-review.md` |
| report | `<issue-folder>/spec-review.md` |

Delete the review-request and the Codex raw output once `spec-review.md` is published.

## Actions

### Step 0: Pre-flight

**1. Run the spec's mechanical checks first.**

```bash
spec-verify "<issue-folder>"
```

Exit `1` is a blocker everywhere this tool runs: report the `BLOCKER:` message and stop — launch no agents. Exit `0` means the scan ran, or had nothing to scan; read its summary counters, but **no counter and no `FAIL` row is a verdict on this review** — they are attention direction for the reviewers, since a `FAIL` is as often a stale corpus as a wrong spec. Exit `127` means the package is not installed (`pip install -e ./tools/docgate`); rerun after installing.

Every spec scans — `spec-verify` reads §2 and §5 regardless of whether a companion repo is in
scope. What reaches each reviewer:

| Field | What a reviewer does with it |
|---|---|
| Per-row `PASS` / `FAIL` / `SKIP` | A `PASS` row is where over-reach hides — the mechanical check already said yes, so only judgment is left. A `FAIL` directs attention without settling anything. |
| `GRAPH:` and the six-field check | These discharge SR8 and SR7. No agent re-derives them; both are already blocking checks at `/spec` Step 4 and in `/verify-docs`. |
| `TOKENS:` and `COVERS:` | An all-skip run means SR6 established nothing and every claim is judgment-only. `COVERS:` names the residue this command exists for. |

**2. Write the provider review request** to `<review-request-path>` per §1 of the protocol, from `~/.claude/skills/workflows/planning/REVIEW-REQUEST-TEMPLATE.md`. Paste the criteria set below into its `## Requirements` section.

A spec review takes the silent `PRODUCT-NEW` default per `~/.claude/skills/domains/quality-attributes/references/review-checklist.md` → Change Class Calibration: write `**Class:** PRODUCT-NEW (defaulted)` and paste that section's table beneath the `## Constraints` bullet list, fresh. Codex runs with `--ignore-user-config --ignore-rules` and the bundled reviewer skill carries only a pointer to the table, so leaving it out has Codex grading on a different scale from the other two slots in the same review.

A spec review has no diff, so the ledger section carries the reason on the same line rather than the template's bare placeholder: `No ledger exists for this work — spec review, no diff to regress.` Codex reads only this document, and its bundled reviewer skill runs the observed-failure regression pass unconditionally, so a bare absence reads as an unresolved gap and returns a High that no spec edit can clear. The template's own rule says it — an absence is defensible only when the reason travels with it.

This settles the pass for *this review*, not for the spec's subject matter. A failure that actually happened to the document under review still belongs in a ledger somewhere; what it does not belong to is a review with nothing to regress against.

`Repository:` stays the planning repo the template pins it to, so the paths the criteria are graded against travel in `## Context` as a `Review bundle` locator. `agent_flow/evidence.py` → `prepare_review_evidence()` refuses a `## Context` naming `Article` or `Companion code repo` as a field, whatever the value — the same refusal `article-review/CODEX-REQUEST-TEMPLATE.md` works around. Concatenate `spec.md` and, when one is in scope, the companion repo's cited source excerpts into `<issue-folder>/spec-review-bundle.md`, and reference that one file:

```
**Review bundle:** `<issue-folder>/spec-review-bundle.md` · **lines: `<N>`**
```

`<N>` is the bundle's line count; the path stays backtick-quoted, the shape `REVIEW-REQUEST-TEMPLATE.md` → `## Context` prescribes.

Codex is the only one of the three provider slots whose instructions are a document rather than a prompt, so the path the other two receive at launch reaches it only through this bundle.

### Step 1: Run the review

Run the **Review Protocol** (`~/.claude/skills/domains/quality-attributes/references/consensus-review-protocol.md`) §1–§6 against `<issue-folder>/spec.md`. No stage is skipped: a spec has no tests, so §2's gate is `spec-verify` plus the citation scan and §3's providers grade the document.

```
Read ~/.claude/skills/workflows/review-hard-gate/SKILL.md
```

What this command supplies that the protocol cannot:

- **§2's gate for a spec** — `spec-verify`, which re-runs the spec's §5 verification rows and checks its §2↔§5 claim graph, plus the citation scan. Record the executed counters.
- **Every provider prompt carries the criteria set below pasted whole**, plus the `spec-verify` counters. Never paste a subset.
- **The criteria set replaces the eight quality attributes `~/.claude/agents/reviewer.md` mandates**, and each slot returns a raw findings list rather than its own `# Review Summary` document. A provider that keeps the attribute mandate grades a document those attributes were not written for, and every such finding then lands in a report no criterion defines.
- **Resolve absolute paths before launching** — `spec.md`, and, when one is in scope, the companion repo — and carry both in every provider prompt, in the same form the adjudicators require. SP-7 and SP-8 are graded against that tree and nothing else; a provider holding no path grades mechanism claims from recall, which is the failure this command exists to remove.
- **Every provider fetches the sources its assigned claims cite, using its own tools.** Reading a claim's source is what separates this review from grading it from recall — no source text is stored anywhere, and no fetched document, on-device output or intermediate file survives the run.
- **Before launching the adjudicators**, resolve absolute paths for `spec.md`, its sibling `analysis.md` (pass `none` only if the file genuinely does not exist), the repository root, and, when one is in scope, the companion repo. Relative paths do not resolve in an adjudicator agent and the failure is silent: both fail their reads, both return REFUTED, and every finding is discarded with no warning. If any path cannot be resolved, do not launch; report `✗ not run` and send the unresolved set to `## Unadjudicated`.
- **Each adjudicator prompt carries the same criteria set below *and* the two questions from "Adjudicator Variant" below, both pasted whole.** An adjudicator without the criteria block grades by different rules than the provider whose finding it is settling. One without the two questions has no criterion for an entailment judgment and refutes it for having nothing measurable to survive with, which discards the class this command exists to produce.

### Step 2: Write and gate the report

1. Format the consolidated findings per Output Format below and write them to `<issue-folder>/spec-review.md`. One final published output, overwritten in place on every re-run — no `-r<N>` or `-final` suffix.

2. **Verify the status marker** (`review_file = <issue-folder>/spec-review.md`):
   ```
   Read ~/.claude/skills/workflows/status-marker-verify/SKILL.md
   ```

3. **Set the spec's `**Status:**` field from the review outcome.** Read the field's current value in `<issue-folder>/spec.md` first, then apply the matching row with the Edit tool — an Edit whose `old_string` is absent errors out, so the starting value is read, never assumed.

   The first four rows key on the field's **exact** value. `SPEC-TEMPLATE.md` ships the literal `Draft | Approved`, which contains each of them and would otherwise match two rows prescribing opposite actions; a value present but neither exactly `Draft` nor exactly `Approved` takes the last row instead, and an absent field takes the row above it.

   | Field currently reads | Review status | Action |
   |---|---|---|
   | `Draft` | `APPROVED` | edit to `Approved` |
   | `Approved` | `APPROVED` | none — already correct |
   | `Approved` | `CHANGES REQUESTED` or `REJECTED` | edit to `Draft` |
   | `Draft` | `CHANGES REQUESTED` or `REJECTED` | none |
   | no `**Status:**` field | any | none — do not add the field |
   | any other value, the template's `Draft \| Approved` included | any | edit to `Approved` on `APPROVED`, to `Draft` otherwise |

   This command is the only writer of `Approved`; `/spec` writes `Draft`, and a spec already reading `Approved` before this command existed is re-run through it rather than grandfathered. A review that fails such a spec clears the field it did not earn.

4. Delete `<review-request-path>` and `<codex-output-path>`.

5. **No planning-state update runs.** A spec review advances no milestone phase.

6. Ask the user if they want to `open <path>` the review file.

7. **Report the outcome in the conversation:** the status marker, finding counts by severity, and the single most severe finding as one line. Nothing else — the report file holds the detail.

```
Read ~/.claude/skills/workflows/round-verdict/SKILL.md
```

State its line, unprompted: **`Another round: yes|no — <reason>`**. The fragment carries the signals the reason rests on; do not restate them here.

8. **Phase gate (MANDATORY):** do not auto-invoke `/spec` or any other command. Wait for the user. Reviewer `APPROVED` is NOT authorization — it is a precondition for asking. Conversational acknowledgements (see Definitions in CLAUDE.md) are NOT authorization.

## Criteria (MANDATORY — paste whole into every provider and every adjudicator prompt)

Nine criteria, numbering skips SP-3; SP-7 and SP-8 apply only when the spec's
`**Companion repo:**` names one. Each of SP-1, SP-2, SP-4, SP-5 and SP-6 grades one verified §2
claim against the §5 rows that claim's `Verified by` names, and no other row. Where the missing
support sits in an unnamed row, the finding is that `Verified by` needs extending, never that
the claim needs weakening. SP-9 grades the document's structure and no claim.

No criterion names a claim, a row, or a string from any spec. A reviewer handed this block has not been handed the answers.

- **SP-1 — Entailment (High).** The claim holds as written — quantifier and subject included — and its predicate stays inside the surface the row's command observed. A claim that no member of a set exposes something, graded against an enumeration of that whole set, is inside it; a claim about which component performs a function, graded against one component's output, is not. The test covers the row's choice of command too: whether it can settle the claim, not merely that it ran.
- **SP-2 — Untested sufficiency (High).** A claim that an operation succeeds, is permitted, or is sufficient is established only by a row that attempted it. A permission-model claim read off an ownership listing is the recurring form.
- **SP-4 — SR3 and SR4, citation precision (High for a vendor claim, Medium for a specification claim).** A datasheet or TRM claim names its section; a specification claim names the numbered clause.
- **SP-5 — SR5, presence before naming (Medium).** A device or peripheral is named only after its presence is confirmed, and absence is recorded as absence rather than omitted.
- **SP-6 — SR1, source attribution honest (High).** The `Source` column names what was consulted. A row claiming on-device measurement alone, for a claim that rests on an implementation nobody opened, fails it.
- **SP-7 — Existing-entity assertions (High, when a companion repo is in scope).** Every entity §6–§9 say already exists resolves in the companion repo. The discriminator is the assertion, not the name: a phrase asserting prior existence is falsifiable, a bare `` `X` `` naming what the spec is about to create is not. Do not widen this to "every named entity must resolve" — that fires on roughly a third of a spec against zero real defects.
- **SP-8 — Repository-mechanism assertions (High, when a companion repo is in scope).** A claim about how the repo enforces or configures something today names the mechanism actually in use. The failure is the right property asserted at the wrong mechanism, which reads as true.
- **SP-9 — Structural completeness (blocker).** The sections `~/.claude/skills/workflows/planning/SPEC-TEMPLATE.md` requires are present: §1 Scope, §2 Claims, §3 Source Requirements, §4 Terminology Contract, §5 Verification Procedure always; §6 Functional Requirements, §7 Non-Functional Requirements, §8 Public API Contract, §9 Test Requirements when a companion repo is in scope. Several absent sections yield **one** blocker naming them all, not a finding per absent section. This criterion is structural only: it grades whether a section is there, never what the section says — a spec with no §2 has no claims for the other criteria to grade, and without this one the whole set returns nothing. A §2 present but holding no verified claim row leaves exactly that nothing, and joins the same blocker; a row count is structure, not content.

SR6, SR7 and SR8 are not re-graded here — `spec-verify` executes all three and both its call sites block on a non-zero `FAIL:`. No `FAIL` row is cited as a finding on its own either: a `FAIL` is as often a stale corpus as a wrong spec, so it directs attention without settling anything.

## Agent Focus Split

One prompt contract: every reviewer and every verifier receives the full criteria set above and nothing else. The table assigns emphasis inside that set. The protocol's rule that a Critical or High outside an agent's focus is still reported applies unchanged.

| Agent | Emphasis |
|---|---|
| 1 | SP-1 and SP-2 over the verified claims; SP-7 over §6 and §7 when a companion repo is in scope |
| 2 | SP-4 to SP-6; fetches each cited datasheet, kernel document and specification section; SP-8 over §6 and §7 when a companion repo is in scope |
| 3 | SP-9, then §4's Terminology Contract graded by SP-1's discriminator against the claim IDs each entry cites; a definition that outruns its evidence is the same over-reach one section on. An entry citing no claim is ungraded |

**Criteria maintenance.** A change to the criteria block is re-checked by hand, by whoever edits the block: dry runs over a spec with known defects, over one whose equivalent construct is correct, and over each stop condition, with each outcome recorded. No command schedules them and no shell assertion detects a criterion that starts firing where it should not — the dry runs are the only falsifier the block has, and skipping them leaves an over-firing criterion undetectable.

## Adjudicator Variant — Spec Review

The standard adjudicator asks whether a finding survives an attempt to refute it, which resolves against an entailment finding every time — an entailment judgment has nothing measurable behind it to survive with. Two questions replace it, selected per finding:

**Entailment findings — SP-1, SP-2, SP-7, SP-8.** `Location:` names the §2 claim ID plus every §5 row its `Verified by` names for SP-1/SP-2, or the §6/§7 requirement identifier the assertion sits in (a distinctive quoted token where the spec numbers nothing) for SP-7/SP-8.

| Criterion | The adjudicator reads |
|---|---|
| SP-1, SP-2 | the claim and its named §5 rows side by side, asking whether the recorded output plus the cited documents establish the claim **as stated** |
| SP-7, SP-8 | that requirement against the **companion repository as it stands now**, at the absolute path Step 1 resolved |

`VERDICT: CONFIRMED` means the evidence falls short. An SP-7/SP-8 finding on a spec with no companion repo cannot arise — those criteria do not apply there.

**Own-criterion findings — SP-4, SP-5, SP-6, SP-9.** The question is the criterion itself, checked against the text the finding cites. `VERDICT: CONFIRMED` means the criterion is breached. Under the entailment question a true finding here would be refuted for having no entailment to judge, and vanish into a permitted approval.

**Any other finding** — one the criteria set does not cover, which the focus-split rule still requires reported — keeps the standard survives-refutation question.

**`analysis.md` is context, never evidence.** The protocol supplies it so an adjudicator can see what the spec means and what was already asked. It never establishes that a claim holds: `~/.claude/skills/workflows/planning/SPEC-TEMPLATE.md` → `## Rules` puts it plainly — prior research predates the spec it sits beside, and anything carried across is re-verified rather than inherited. An adjudicator that refutes an entailment finding because `analysis.md` restates the same over-reaching assertion has located where the defect came from, not a reason to discard it.

**Classification split.** SP-4, SP-5, SP-6 and SP-9 are decidable by reading the text the finding cites, so a finding on one of them is `mechanical` under §4 — settled locally, never sent to §5. SP-1, SP-2, SP-7 and SP-8 are entailment judgments: `corroborated` where two providers agree, `judgment` otherwise, and only the judgment class reaches the adjudicators.

Everything else is inherited from §5, which states it: both confirm to include, both refute to drop with the reason recorded, a split to `## Unadjudicated` — and the batched form, **one adjudicator pair for the whole set**, emitting one `VERDICT: <ID> CONFIRMED|REFUTED` line per finding.

## Output Format

```markdown
# Spec Review

**Status:** APPROVED  (or CHANGES REQUESTED / REJECTED)

**Subject:** <spec title>
**Companion repo:** <path, or "none">
**Assessment:** ✅ Approve | ⚠️ Request Changes | ❌ Reject
**Fingerprint:** <digest recorded at §1, before any provider launched>
**Providers:** Claude ✓ ran | ✗ not run — <reason> · Codex ✓ ran | ✗ not run — <reason> · Kimi ✓ ran | ✗ not run — <reason>
**Adjudication:** <J> judgment of <N> findings → <C> confirmed, <R> refuted, <S> split | ✗ not run — empty judgment set (<M> mechanical, <K> corroborated, 0 judgment) | ✗ not run — unresolved required path: <path>
**spec-verify:** <PASS/FAIL/SKIP counts>

## Findings (<N> — ranked by §4 workflow effect)

### Blocker
- **B1** [SP-9] The sections named here are absent from the spec: <list>   (omit this subsection when there is no blocker)

### Critical
- **C1** [criterion] What falls short, located by the claim and the §5 row its `Verified by` names, or by the §6/§7 requirement and the mechanism actually in use

### High
- **H1** [criterion] Description...

### Medium
- **M1** [criterion] Description...

### Low
- **L1** [criterion] Description...

## Unadjudicated

§5 splits, and judgment findings whose only confirming adjudicator shares the spec's authoring provider. Include even if 0 — write "None."

- **U1** [severity] [split | author-provider] <verdict A> / <verdict B> — Description...

## Gate

**Executed:** <spec-verify counters, citation scan>
**Unchecked:** <every property not executed>
**Refuted:** <findings both adjudicators refuted, each with the reason>

## Approval Checklist

§6's six conditions, each marked `✓` or `✗`. A `✗` anywhere forbids recommending approval.

## Recommendation
<required actions — each naming the claim and its row, or the requirement identifier, that falls short>
```

IDs are prefixed by severity in `## Findings` (B = Blocker, C = Critical, H = High, M = Medium, L = Low) and by `U` in `## Unadjudicated`. Number sequentially within each section. IDs are stable within a review session.

**The Adjudication report line above has its alternation pinned byte-for-byte against the other two sites** — see `~/.claude/skills/workflows/review-output-format/SKILL.md`'s shared-alternation paragraph for the rule and the fourth-site guard it describes. (`tests/verify-config-consistency.sh` reads this line.)

**A confirmed SP-9 blocker is filed under `## Findings` → `### Blocker` whatever its provenance** — corroborated, settled locally as mechanical, or adjudicated. Never as a `U` entry in `## Unadjudicated`: a blocker carries no severity in the ladder, so a bar reading Critical, High and Medium counts it as zero of each and returns `APPROVED` for the spec it was raised against.

## Assessment

- ✅ **Approve:** zero Critical and zero High in `## Findings`, and every Medium fixed. `## Unadjudicated` entries carry no settled verdict and do not block, but an unadjudicated Critical or High is reported to the user as an open question rather than silently passed. Sets the spec's `**Status:**` field per Step 2 item 3.
- ⚠️ **Request Changes:** one or more Critical or High findings, or open Mediums. **Critical or High → fix and re-run.** Mediums only → fix them and close it without a second review, per the paragraph below; a Medium costs a fix, not a round.
- ❌ **Reject:** one or more Critical findings → the spec is re-authored.

**An SP-9 blocker forces at least `CHANGES REQUESTED` whatever those counts are, and heads `## Findings`.** It sets a floor, not a ceiling: a Critical finding alongside it still escalates the same review to `REJECTED`. The structural outcome is a blocker rather than a finding, so a bar that counts only Critical/High/Medium findings would report `APPROVED` for a spec with no numbered sections at all.

## After Resolving a Mediums-Only Review

Where the review carried zero Critical and zero High and the only findings were Mediums, fixing them earns the approval without a second review pass. This command is the writer: after the fixes land, overwrite `spec-review.md`'s `**Status:**` to `APPROVED`, its `**Assessment:**` to `✅ Approve`, and its `## Recommendation` to name the closed findings; add a `## Mediums Fixed Without Re-Review` heading listing them; then set `spec.md`'s `**Status:**` to `Approved` per Step 2 item 3's table. No other actor may write that field — see the Critical Rule below — so without this path a Mediums-only spec parks at `Draft` and the approval never lands.

## Critical Rule

**A spec reaches `Approved` only through this command** — including through the Mediums-only path above, which is this command closing its own review rather than a third party overwriting the field. The field records a review, not the author's decision that the document was done.
