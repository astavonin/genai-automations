---
name: review-code
description: Review code after implementation using reviewer agent
---

# Code Review Command

**MANDATORY CHECKPOINT:** Review implementation after code is written.

## Agents

**3 provider slots, one agent each**, per the protocol's Agent cap. Test quality and the subtraction question are items in every slot's prompt, not additional agents.

**1 × reviewer (opus)** — the Claude slot
**1 × codex-flow** — the Codex slot, background Bash call (no approval prompt with `codex-flow` in allow list)
**1 × kimi-flow** — the Kimi slot, background Bash call
**2 adjudicators** — one call each over the whole unresolved set, per §5. Never two per finding.

## Setup

```
Read ~/.claude/skills/workflows/review-setup/SKILL.md
```

**Then pack ALL implementation files into one bundle** — in the main conversation, before launching any reviewer agent: `bash ~/.claude/scripts/review-pack.sh "<scratchpad>/review-bundle.txt" <file>…`. That one name is the round's bundle: every agent in the round reads the same file, and the next round's pack replaces it. Pass the bundle *path* and the packer's printed `lines` count in every agent prompt.

**Read it to the end.** Instruct each agent to read the bundle from its first line to the reported line count, in successive `offset`/`limit` calls where one call returns less, before grading anything. The Read tool returns 2,000 lines by default and a bundle routinely runs past that, so an agent that stops at the first return grades a fraction and reports findings as complete. A call that errors with a token-limit message (`exceeds maximum allowed tokens`) is not a short return — it means the window is still too large: halve the `limit` and retry from the same `offset`, halving again on each further token-limit error, until a call returns content. Decline only once the bundle is still unreachable after repeatedly halving the window. An agent that cannot reach the reported line count says so in its output instead of returning findings.

**What an agent may Read as evidence:** the bundle path, and nothing else — no repository file is read as evidence. Every other repository path costs an approval prompt, which is why everything else reaches agents through the prompt. Exempt: the loads `agents/reviewer.md` mandates on every review regardless of subject — the review checklist and the reviewer's memory directory — since neither is evidence and neither costs an approval prompt.

**How the bundle is framed:** each member is preceded by a line reading `===== review-pack: <path> =====` at column 0, and every line after such a header belongs to that file until the next one. The packer refuses any input carrying that marker at column 0, so a header inside the bundle is always one the packer wrote.

If the packer exits non-zero, fix the input list and re-run. Pasting contents inline as a fallback puts back the payload this removes.

Typical files to pack:
- All source files changed on the branch (`.h`, `.cc`, `.cpp`, `.py`, `.go`, `.rs`, `.sh`, etc.) — use `git diff origin/master...HEAD --name-only` to enumerate them
- **Interface files not in the diff:** for each changed `.cc`/`.cpp`/`.c` file, also pack its `.h`/`.hpp` if it exists and is not already in the diff; for Go, pack the interface definition files the changed package implements
- **Full design doc** (`planning/<goal>/milestone-XX/issues/<NNN-name>/design.md`) if one exists — pack the entire file, not just the acceptance criteria section

**`analysis.md`** if one exists — quote `## Change Class` and the design header's `**Class:**` into every prompt: the orchestrator transcribes the first into the Codex review-request anyway, and agents corroborate the two quoted values against each other. Quote `## On-Device Scope` too — Review Scope below has every agent raise a Critical finding where on-device scope is YES or YES-UNKNOWN and the design's On-Device Verification section is absent, and a check whose input never arrives still reports APPROVED.

**On-device entry-point existence check (orchestrator, not agents):** When `## On-Device Scope` is YES or YES-UNKNOWN and the design doc's On-Device Verification section names a concrete `**Entry point:**` (not a template placeholder), the orchestrator — not any agent — checks in the main conversation's shell whether that script or Makefile target exists on disk, and quotes the result (`entry point exists on disk` / `entry point does not exist on disk` / `entry point field is a template placeholder — not checked`) into every prompt alongside the `## On-Device Scope` block. This is the one disk fact the review needs that is not evidence content, so it is resolved once upstream instead of by each agent separately.

**The observed-failure ledger** (`<issue-folder>/observed-failures.md`, resolved per `~/.claude/skills/workflows/issue-folder-resolve/SKILL.md`) if one exists — mandatory when present, stays orchestrator-read and is pasted whole into every prompt's fence. Agents are instructed to validate its entries and waivers but may not Read it themselves; without it inline they will report a valid, user-approved waiver as a missing test, producing a finding no coder can fix. If it does not exist, say so explicitly in the prompt rather than omitting the topic.

**The dropped-findings ledger** (`<issue-folder>/dropped-findings.md`, resolved per `~/.claude/skills/workflows/issue-folder-resolve/SKILL.md`) if one exists — mandatory when present, stays orchestrator-read and is pasted whole into every provider prompt inside a `~~~markdown` fence, stating its absence explicitly when there is none. Never Read by an agent itself. A finding already recorded there is not raised again unless this pass holds new evidence the entry does not answer.

**Ledger for Codex and Kimi (dropped findings):** Populate the review-request's `## Dropped Findings Ledger` section with the contents of `<issue-folder>/dropped-findings.md` **inside the template's `~~~markdown` fence** — or the literal `No dropped findings exist for this work.` Codex and Kimi both read only this document, through the same `raw_markdown` path the Observed-Failure Ledger above already uses — omitting the section drops the ledger from two of the three provider prompts, which is the gap this bullet exists to close.

**Prior review:** If `planning/<goal>/milestone-XX/issues/<NNN-name>/code-review.md` exists from a previous review cycle, read it. Include it in every agent prompt with the instruction: "A prior review exists. For each finding previously marked CHANGES REQUESTED or REJECTED, verify whether it has been addressed in the current implementation. Re-raise unaddressed findings at their original severity; note addressed ones explicitly."

**Evidence for Codex:** Before writing the provider review-request document, run the project's build and test commands and capture their output (exit codes + last 40 lines). Populate the Evidence section with this data. If the build or tests fail, note this prominently — Codex must factor it into its assessment.

**Ledger for Codex:** Populate the review-request's `## Observed-Failure Ledger` section with the contents of `<issue-folder>/observed-failures.md` **inside the template's `~~~markdown` fence** — a pasted ledger's own `## <date>` entry headings would otherwise end the section and read as empty — or the literal `No ledger exists for this work.` Codex sees only this document — omitting the section makes it flag user-approved waivers as missing tests.

**Bundle for Codex.** The Codex review-request is a separate channel — `codex_flow/prompting.py` → `build_review_prompt()` forwards the request document and nothing else — so the bundle reaches Codex only if the request names it. The request's `## Context` section gains a `**Review bundle:**` line beside the template's existing `**Design doc:**` line, in the template's backtick-quoted shape: `` **Review bundle:** `<abs-path-to-bundle>` · **lines: `<N>`** ``, `<N>` being the count `review-pack.sh` prints. The bundle sits in the scratchpad, outside the repository, where the resolver accepts a backticked absolute path, and the request instructs Codex to read it to that count as the reviewed text. `--sandbox read-only` restricts writes, not reads, and `--cd` sets the working directory, so a review run reaches a bundle in the session scratchpad.

**Class for Codex — two parts.** Populate the review-request's `## Constraints` → `**Class:**` line with the **higher** of the design doc header's `**Class:**` value and `analysis.md` → `## Change Class` (either alone where only one is set), matching the higher-of-two rule the Claude agents grade by. Then **paste the Change Class Calibration table beneath that section's bullet list**, fresh from `~/.claude/skills/domains/quality-attributes/references/review-checklist.md`. Codex runs with `--ignore-user-config --ignore-rules` and reads only this document plus the bundled `codex_flow/resources/skills/reviewer/SKILL.md`, which carries a pointer to the table plus the two carve-outs, never the table itself — so a request with a class but no table falls back to `PRODUCT-NEW` with compatibility at `PRODUCT-SHIPPED`, and one with neither leaves Codex grading at that same fallback while the Claude agents in the same review grade at the declared class.

**Scheduled deletions — enumerate them, never leave them to be inferred.** When the design schedules removals (a ticket table carrying deletion tickets, a migration that drops entities), the orchestrator lists every scheduled-for-deletion entity by name — enum entries, config keys, files, symbols — in each agent prompt and in the review-request's `## Scheduled Deletions` section, with the instruction: flag any that the reviewed artifact presents as a live part of the model. Paste it inside the prompt's fence, the way the ledger is pasted, so an entity name carrying a `## ` heading cannot terminate a prompt section. Where the design schedules none — or where there is no design doc at all — write the literal `No deletions are scheduled by this design.` with the reason on the same line after a ` — ` suffix, rather than omitting the topic. Any channel can then check the list by grep, which is what turns a cross-reference nobody was asked to make into a list anyone can verify.

**The artifact's relation to pending work has three cases, not two.** Paste this table into every prompt and into the review-request's `## Constraints`, rather than authoring the rule freehand each round — a binary marked/unmarked test cannot express the third row, so a channel given one reports the third case as the second:

| Relation | Correct treatment |
|---|---|
| Describes the target state, tree differs, divergence marked where it applies | Not a finding |
| Describes the target state, tree differs, divergence unmarked | Finding |
| Describes something the pending work **deletes** | Do not teach it as part of the model — the rule is moot, not merely unmarked |

**The subtraction question** — whether the whole approach could be smaller, and whether the subject matter should exist at all — is item 2 of `review-output-format/SKILL.md` → Provider Prompt — Required Checks, carried by all three slots. It was once its own frame-free agent; the cap removed that slot, and the fragment records what the weaker form costs.

## Status Marker Convention

```
Read ~/.claude/skills/workflows/status-marker-verify/SKILL.md
```

## File Overwrite Convention

This skill always writes a **single** file `code-review.md` inside the issue folder, **overwriting** any prior content. No versioning suffixes (`-v1`, `-v2`). No appending. Each run replaces.

## Actions

1. Run the **Review Protocol** (`~/.claude/skills/domains/quality-attributes/references/consensus-review-protocol.md`) §1–§6 against the implementation

   ```
   Read ~/.claude/skills/workflows/review-hard-gate/SKILL.md
   ```
   - **§2's gate for code** — the project's tests, lint, type checks and existing verification suites. Record what ran and what did not.
   - **Every provider prompt must include** the bundle path and its `lines` count, the two quoted `analysis.md` sections (plus the orchestrator-supplied entry-point existence result when on-device scope applies), the observed-failure ledger, the dropped-findings ledger, the Review Scope section, the scheduled-deletion list, the three-row relation table, and the review checklist — the checklist carries Test Quality Pass Step 3 and its severity table, so no separate paste is needed. See the Observed-Failure Regression Requirement section below, and the three Required Checks in `review-output-format/SKILL.md`.
   - **Before launching the adjudicators:** reuse the `Repository:` value from the provider request document if one was written; otherwise run `pwd` in the main conversation's shell. Supply it as the `Repository:` field in each adjudicator prompt, alongside the Review Scope section, the scheduled-deletion list and the relation table, pasted the way they reached the providers. Without the path, a finding's relative locations cannot be resolved and every finding is silently refuted and discarded — the report then reads as though the findings were wrong rather than unadjudicated, which is indistinguishable in the output.
2. Format consolidated findings as a markdown review report:
   ```
   Read ~/.claude/skills/workflows/review-output-format/SKILL.md
   ```
   (`review_type = Code Review`, `fix_review_extras = no`)
3. **Write the report to `planning/<goal>/milestone-XX/issues/<NNN-name>/code-review.md`** (overwriting any prior version)

4. **Verify the status marker** (`review_file = planning/<goal>/milestone-XX/issues/<NNN-name>/code-review.md`):
   ```
   Read ~/.claude/skills/workflows/status-marker-verify/SKILL.md
   ```

4a. **Record what this review dropped — on every outcome, not only CHANGES REQUESTED.** Add an entry to `<issue-folder>/dropped-findings.md` for every finding this pass dropped — refuted by §5, or discarded for any other stated reason — naming the pass, what dropped it, and why; or one dated `No findings dropped` entry naming the pass when it dropped none. Run this step whether the report lands APPROVED, CHANGES REQUESTED or REJECTED: §5 can refute or split a finding in a pass that still closes zero Critical, zero High and every Medium fixed, and that pass still needs its drop recorded — an APPROVED pass is not an exemption.

5. After writing, ask the user if they want to `open <path>` the review file

5b. **Report the outcome in the conversation:** the status marker, finding counts by severity, and the single most severe finding as one line. Nothing else — the report file holds the detail. This is a ceiling, not a template: a review aggregates three providers plus two adjudicators, and without it the aggregate lands in the conversation instead of the file.

```
Read ~/.claude/skills/workflows/round-verdict/SKILL.md
```

State its line, unprompted: **`Another round: yes|no — <reason>`**. The fragment carries the signals the reason rests on; do not restate them here.

6. **Update planning state** (`approved_phase = code review ✅`, `review_label = code review`, `approved_next = ready for MR`, `escalation = elevated`, `caller = /review-code`):
   ```
   Read ~/.claude/skills/workflows/review-planning-update/SKILL.md
   ```

7. **Phase gate (MANDATORY):** Do not auto-invoke `/verify`. Wait for the user to explicitly invoke `/verify` or an equivalent explicit directive. Reviewer `APPROVED` is NOT authorization — it is a precondition for asking the user. Conversational acknowledgements (see Definitions in CLAUDE.md) are NOT authorization. See CLAUDE.md Critical Rules for the two-part test.

## Review Scope

Agents use differentiated focus areas — see the consensus protocol for per-agent assignments. All agents still report Critical/High issues outside their primary focus.

- **Agent 1:** Safety, Security, Performance
- **Agent 2:** Testability, Correctness, Code standards (library reuse, promotion)
- **Agent 3:** Observability, Maintainability, Extendability, Supportability

Additional cross-cutting checks applied by all agents:
- **Change class calibration (applies to every finding, assign severity only after reading it):** `~/.claude/skills/domains/quality-attributes/references/review-checklist.md` → Change Class Calibration — the checklist already reaches every agent's prompt, so this is a pointer, not a restatement
- **Minimality:** The implementation is no larger than the approved design requires — flag an added indirection, abstraction, generalisation, or configuration knob that serves no §3 requirement and no §5 contract. **A §3 requirement is not a clearance.** The design and the implementation share an author, so §3 naming an indirection establishes that the author wanted it and nothing more. Ask the second question too: does the indirection earn itself in the code — would deleting it force a caller to do something no compiler and no test already check? Where the answer is no, flag it at the severity its maintenance cost warrants, even though §3 names it. This covers public API surface too: flag multiple methods that share the same underlying resource, preconditions, and side effects where a single call with a discriminated return type would eliminate the risk of a caller silently skipping an action type
- **Design adherence:** Matches approved design
- **Standards compliance:** Coding standards and static analysis per language guidelines
- **On-Device Verification entry point:** Use the `## On-Device Scope` block and the orchestrator-supplied entry-point existence result, both quoted in the prompt — do not check the filesystem yourself; the orchestrator resolves that disk fact once, upstream, per Setup. If on-device scope is YES or YES-UNKNOWN and the design doc's On-Device Verification section is absent, flag that absence as a Critical finding for design adherence, regardless of the existence result. If the quoted result is `entry point field is a template placeholder — not checked`, flag as High immediately. If the quoted result is `entry point does not exist on disk`, flag as High. If the entry-point was listed as a deliverable, verify it is implemented and covers the documented build/deploy/verify steps, and that it reflects the expected outcomes and failure indicators from the design doc. Flag as High if the entry-point is missing or incomplete; flag as Critical if the design doc section is absent despite confirmed on-device scope.

## Behavioral Bug Test Requirement

```
Read ~/.claude/skills/workflows/behavioral-bug-test/SKILL.md
```

## Observed-Failure Regression Requirement

If any part of the diff fixes a failure that actually happened, a test reproducing it must be in the diff and recorded in the issue folder's ledger.

```
Read ~/.claude/skills/workflows/regression-test/SKILL.md
```

Applicability and the trigger list live in that fragment — do not work from a paraphrase. Instruct **all three provider slots** to run the checklist's Test Quality Pass Step 3, which carries the criteria and the severity table inline. An absent ledger is not an exemption: when the diff shows evidence of an observed failure, a missing entry is itself a High finding.

## Assessment

- ✅ **Approve:** Zero Critical and zero High findings, and every Medium fixed → proceed to `/verify`
- ⚠️ **Request Changes:** One or more Critical or High findings → fix and re-review
- ❌ **Reject:** One or more Critical findings → redesign needed

**A Medium costs a fix, not a round.** This command only reports; it fixes nothing. Where it finds zero Critical and zero High with Mediums open, write `CHANGES REQUESTED` so the next actor has an obligation on disk — then the fix pass clears the Mediums and the approval follows without a second review, per `## After Resolving CHANGES REQUESTED Findings` below. It is the user's call whether to fix now or defer, and the report is where that decision is read from.

## After Resolving CHANGES REQUESTED Findings

**What this review dropped is already recorded** — `## Actions` step 4a writes it on every outcome, not only here, so a pass that resolves with Mediums fixed and no re-review still has its drop on disk.

**Fixing the findings:**

```
Read ~/.claude/skills/workflows/fix-pass/SKILL.md
```

Pass both of its instructions to whoever fixes the findings, verbatim.

When a review returns CHANGES REQUESTED and fixes touch `docs/` or `planning/**/issues/*/` files:

1. Run `/verify-docs`, passing the resolved `<issue-folder>` (per `~/.claude/skills/workflows/issue-folder-resolve/SKILL.md`). The folder argument is required — the command enumerates planning docs from it and from nothing else, so omitting it makes both scans report `Clean` over an empty file list.
2. Fix any blockers reported by `/verify-docs`.
3. Only then re-run `/review-code`.

**Unless the resolved findings were Mediums only.** A Medium costs a fix, not a round, so re-running `/review-code` would spend the round this bar exists to save. Where the review carried zero Critical and zero High, and the Mediums are now fixed with the build and test suites passing, close it without another review pass: overwrite `code-review.md`'s `**Status:**` to `APPROVED`, its `**Assessment:**` to `✅ Approve`, and its `## Recommendation` to name the closed findings; add a `## Mediums Fixed Without Re-Review` heading listing them; then run `~/.claude/skills/workflows/review-planning-update/SKILL.md` with `caller = /review-code` so the phase leaves `changes requested 🔄`. Without this step the work parks there indefinitely, because no other command writes that approval.

## Next Step

After the user explicitly invokes `/verify`, run tests and static analysis (Phase 6). Do not suggest or auto-invoke `/verify` — the phase gate above applies.
