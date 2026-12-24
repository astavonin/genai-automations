---
name: design
description: Create design proposal for implementation
---

# Design Command

Create detailed design proposal based on requirements and research findings.

## Agent

**architecture-research-planner (opus)** — all design doc work, including initial creation and applying review fixes, must be delegated to this agent. Never write or edit design files inline with Write/Edit tools in the main conversation.

## Skills Required

- domains/architecture (architecture patterns)
- domains/quality-attributes (quality considerations)

## Actions

### Step 0: Read context

```
Read ~/.claude/skills/workflows/complete-workflow/SKILL.md
Read ~/.claude/skills/workflows/planning/DESIGN-TEMPLATE.md
Read ~/.claude/skills/domains/architecture/SKILL.md
Read ~/.claude/skills/domains/quality-attributes/SKILL.md
```

Also read:
- `planning/<goal>/milestone-XX/issues/<NNN-name>/analysis.md` (if it exists)
- The linked issue via `projctl load issue <N>` (if a ticket number is known)

### Step 1: Classify the change and detect on-device scope

Two determinations, both made before Q&A and both stated in conversation before it starts.

#### 1a. Change class

Read `~/.claude/skills/domains/architecture/SKILL.md` → Change Class and pick exactly one of `CI` | `TEST` | `PRODUCT-NEW` | `PRODUCT-SHIPPED`. It sets how much rigor the rest of the design owes — how far failure modes are enumerated, how many tests §6 asks for, and what severity a reviewer assigns to a gap. Getting it wrong in either direction is expensive: a CI script designed to `PRODUCT-SHIPPED` standards carries mechanism nobody needs, and a shipped library designed to `CI` standards ships the defect.

Signals to read, in order: which paths the change touches (`ci/`, `.github/`, `Makefile` and dev scripts → `CI`; `tests/`, fixtures, harnesses → `TEST`; everything else → production), then, for production, whether anything outside this repo already depends on the surface being changed — a released version, another team's consumer, data already persisted in the field. The ticket, `README.md`, and release tags are where that evidence lives. Take the **highest** class the change touches; where the evidence is genuinely ambiguous, ask the user during Q&A rather than picking.

Write the outcome to `planning/<goal>/milestone-XX/issues/<NNN-name>/analysis.md` under a `## Change Class` heading — the machine-readable label alone on the first line, then the evidence that chose it. `PRODUCT-SHIPPED` additionally names the compatibility surface it must preserve: public API, wire format, persisted data, config and CLI flags. If that file does not yet exist, create it with just this section.

#### 1b. On-device scope

Determine whether the feature is device-verifiable. A feature is device-verifiable when the task, acceptance criteria, changed code path, CI/HIL job, verifier script, or project guidance makes target hardware or device/HIL validation relevant.

- Read the analysis doc and ticket description for signals: deployment targets, hardware references, CI-on-device, boot/init behavior, sensor or network interface access, OTA, embedded runtimes.
- If on-device execution or HIL/device validation is relevant to implementation or acceptance, check whether the project documents how to reach the device — look in the project's `CLAUDE.md`, `README.md`, and any existing planning docs.
- Also determine whether verification requires a special test package (OTA image, firmware bundle, test APK, signed archive, etc.) that must be built before deploying. Look for packaging scripts, build targets, or CI jobs in the project that produce such artifacts.
- Also check for an existing verification entry point: search for `scripts/verify-device.sh`, Makefile targets (`verify-device`, `test-device`), or a `dev.sh` subcommand that wraps build + deploy + verify. Note whether an entry point already exists or must be created as a deliverable of this feature.

Record the outcome as one of:
- **On-device: YES** — feature is device-verifiable, project has documented procedures → On-Device Verification section is **MANDATORY** in the design doc
  - If a special test package is required: **Build test package step is MANDATORY** within that section
  - If a standard build suffices: omit the build-package step with a one-line note
  - **Entry point:** name it if it already exists; if it doesn't exist, flag it as a deliverable of this feature
- **On-device: YES-UNKNOWN** — feature is device-verifiable, but no device procedures found in project docs → include an On-Device Verification stub block in Section 3 with every field explicitly marked TBD, and add an open question in Section 8 requiring resolution before implementation. Do not invent steps.
- **On-device: NO** — feature is software-only → omit the section with a one-line note

State the outcome explicitly in conversation before starting Q&A. Also write it to `planning/<goal>/milestone-XX/issues/<NNN-name>/analysis.md` under a `## On-Device Scope` heading using the canonical machine-readable label — exactly one of: `YES` | `YES-UNKNOWN` | `NO` — followed by the source evidence (file name and relevant excerpt). Always use the machine-readable form in analysis.md so downstream regex checks are reliable. 1a runs first and creates `analysis.md` if it did not already exist, so add this section to a file that already exists rather than creating it fresh. This heading is the authoritative scope signal for the downstream commands that consume it (review-design, review-code, review-fix, and `/implement`'s step 2a) — they must read it rather than inferring scope from design doc section presence. **`/verify` is not among them:** its Step 7 asks the user directly and is barred from reading this field, because an inferred answer failed silently in both directions — a field nothing had written meant the step never ran, and a `NO` sat beside a folder holding a full bench-run record.

### Step 2: Q&A Phase (main conversation — back-and-forth dialog)

- **Constraint check (before Q&A):** If `analysis.md` contains a `## Ticket Constraints` section, read it first and treat only ACCEPTED and REVISED entries as active restrictions during Q&A — do not question the user about DROPPED restrictions or ticket restrictions not listed there.
- **Acceptance criteria check (before Q&A):** If `analysis.md` contains an `## Acceptance Criteria Assessment` section, it is the authoritative AC set — the ticket's own list is context only. **Every entry is in scope unless it is recorded `→ DROPPED`.** A `FEASIBLE` entry carries no decision marker by design, because none was needed; absence of a marker means active as stated, never excluded. Take a `→ REVISED` entry at its recorded wording, and design nothing for a `→ DROPPED` one — but do not re-open either decision. An entry marked `ALREADY MET → KEEP` is existing behaviour to preserve, so §6 covers it with a regression test rather than §5 building it again. **An entry carrying a non-`FEASIBLE` verdict and no decision marker is unresolved, not inactive:** put it to the user as the first Q&A question, since a recommendation nobody answered must not silently narrow scope. Read `## Project Fit` in the same pass, and **key on its decision marker, not on the bare verdict**: a `TENSION` or `MISFIT` carrying `→ PROCEED` is a settled trade-off §7 should name rather than a question to ask twice; one carrying `→ REDIRECTED` means the scope on record already changed, so design to the redirected scope; and one carrying **no marker was never put to the user** — put it before anything else in Q&A, because a concern the research agent raised on its own is not an approved trade-off.

Before spawning the agent, run a clarifying dialog in the main conversation.

**How to drive it:**
- Read the analysis and ticket first; ask only questions that are genuinely ambiguous — not things that can be inferred from context
- Ask **one question at a time**
- For each question: state what you found in the research, then offer 2–3 concrete options with a one-line trade-off per option
- Wait for the user's answer before asking the next question
- Follow up if an answer opens a new ambiguity
- Signal completion explicitly: "No further questions — ready to proceed"
- If the user answers "skip" or "your call": pick a reasonable default, note it as an assumption

**Standing question before finalizing any API surface:** ask whether multiple methods that share the same resource, preconditions, and side effects should collapse into a single call with a discriminated return type. Separate methods risk callers silently skipping a variant; a unified call enforces exhaustive handling at the type level. State the trade-off and let the user decide.

**Example question format:**
> I checked the vendor tree — Boost is available. For the state machine, three directions:
> 1. **Boost.MSM** — full-featured, already in project, but heavy compile times
> 2. **SML** (header-only, C++17) — lightweight, no new dependency, less documentation
> 3. **Hand-rolled** — zero dependency, full control, maintenance burden
>
> Which direction?

**Assumption vs. open question:** If the user answers "skip" or "your call", pick a reasonable default and log it as an assumption in `analysis.md` — this is NOT an open question and does not block the design. Reserve open questions for things that cannot be resolved with a reasonable assumption (e.g., requires external information or a stakeholder decision not yet made). The design is INCOMPLETE until all open questions are resolved.

### Step 3: Write clarifications to analysis doc

After the dialog, append a `## Clarifications` section to `planning/<goal>/milestone-XX/issues/<NNN-name>/analysis.md`. If that file does not exist, create it with just this section.

**Date every entry as you write it, with today's date.** A §3 requirement tagged `From: decision <date>` resolves against its Clarifications entry and against nothing else — `planning/` is untracked, so no commit carries the date, and once the session ends it cannot be recovered. An undated entry leaves a later reader choosing between inventing a date and retagging the requirement `analysis`, and that tag class is what decides which option §7 may select.

```markdown
## Clarifications

**Q: <question topic>**
Options considered: <option A>, <option B>, <option C>.
**Decision:** <chosen option>, <YYYY-MM-DD> — <one-line reason>.

**Q: <question topic>**
**Decision:** assumption, <YYYY-MM-DD> — <X> (user deferred; proceeding with this default).
```

### Step 3b: Reconcile the brief against the record (blocking gate)

**Reconcile the three inputs in the turn that reaches this step, and end the turn on the question below — Step 4 spawns the writing agent only on the user's answer, in a later turn.** Step 2's "No further questions — ready to proceed" signals the dialog ended and replays nothing, so this is the only point that re-reads the record before the brief going to Step 4 is built. Skipping this step and spawning anyway is the failure it exists to prevent.

Reconcile:

| Input | Where it comes from |
|---|---|
| What the Q&A decided | the dialog just run |
| What `## Clarifications` now says | read from `analysis.md` **on disk**, never from memory |
| The design consequence each decision carries | what Step 4's brief would build, delete, or price in §7 |

**No disagreement found:** print the three-column reconciliation and the question "Proceed on this brief?" Wait for the user's confirmation before moving to Step 4.

**One or more disagreements found:** print each disagreement with the three readings side by side, and ask the user which reading governs, per disagreement. Append each answer to `## Clarifications` (same format as Step 3) before moving to Step 4.

### Step 4: Spawn architecture-research-planner

Pass to the agent:
- The enriched analysis doc (including clarifications)
- The DESIGN-TEMPLATE.md structure
- The goal, milestone, feature context
- **The change class from step 1a**, named explicitly, with the instruction to write it into the design doc header as `**Class:** <value>` and to design to that class's demands as `~/.claude/skills/domains/architecture/SKILL.md` → Change Class states them. Two consequences the agent must apply rather than infer, detailed there under **What each class demands**: §6 asks for exactly the test volume that class warrants, and only `PRODUCT-SHIPPED` carries mandatory compatibility, migration, or deprecation content
- The on-device determination from step 1b — explicitly state one of:
  - "On-device verification is MANDATORY — include the On-Device Verification block in Section 3 using procedures from [source file]; build-test-package step is MANDATORY / not required (standard build suffices); entry point is [existing: `<script>` | new deliverable: must be created as part of this feature]; include 'Expected outcome on device' and 'Failure indicators' fields populated from project documentation"
  - "On-device scope detected but device procedures are unknown — include an On-Device Verification stub block in Section 3 with every field (entry point, build test package, deploy, verify, expected outcome, failure indicators) explicitly marked TBD; add an open question in Section 8 requiring resolution before implementation"
  - "No on-device scope — omit On-Device Verification with a one-line note"
- For post-review fixes: the review report and the enumerated findings to address
- The citation form stated under `## Output` below — file + symbol for code being designed, bare repo-relative paths in `**Context Files:**`, and no line reference into any planning doc
- The writing rules from `DESIGN-TEMPLATE.md` → Writing Rules: one statement per fact with duplicates deleted rather than relocated, no self-history, no defensive register, the per-section word targets, and that a fact a repository query can derive is named as the query, not the result. This bullet is the delivery path that last rule exists to reach the writing agent through. `tests/verify-config-consistency.sh` keeps the phrase `the query, not the result` pinned here and inside `DESIGN-TEMPLATE.md`'s rule, and separately pins this bullet's own operative clause by occurrence, both bound to this step. Reword freely around the phrase, but keep it, keep the clause intact, and re-run the suite afterward. Instruct the agent to run `doc-metrics` on the finished doc and report the register total, the CEILING count, and the per-section verdicts in its response — a register total above 0 and a CEILING count above 0 are both `/verify-docs` blockers at step 1 of **After writing** below, so the agent clearing them before returning saves a round trip. Report `TESTNAMES` and `NOROW`, printed between `CEILING:` and `UNSLOTTED:`, alongside them — neither has a legacy population, so either above 0 blocks unconditionally. Report the design-field counters printed after `UNSLOTTED:` too — `/verify-docs` classifies which of them block versus warn (see its Step 2 table), so clearing every blocker before returning saves a round trip. **Exit contract:** `0` means it ran — read the numbers. Any non-zero exit is a blocker, not a clean result; exit `127` means the package is not installed — `pip install -e ./tools/docgate`. Exit status never signals "over ceiling" or "register hits found", so do not wire `&&` to it
- **Cost and provenance fields:** every `### Option` block in §7 declares `**Cost:**` and `**Misses:**` in the exact form `DESIGN-TEMPLATE.md` §7 shows. The cheapest option wins by default; when nothing in §3 separates the options and the trade is still live, escalate to the user rather than picking a costlier one. Every Functional Requirement, Non-Functional Requirement, and Constraint bullet in §3 ends with an inline `From:` tag, written as bold Markdown and placed at the end of the bullet — never as a bold label opening its own line, which breaks `codex-flow`'s requirement parser silently. The accepted tag values are `DESIGN-TEMPLATE.md` §3's own guidance, which `doc-metrics` enforces. A `decision <date>` tag must carry a date some `## Clarifications` entry states; where the entry is undated the agent tags `analysis` instead of supplying a date the record does not have, since `doc-metrics` checks the tag's form and never whether the decision it names exists

The agent produces `planning/<goal>/milestone-XX/issues/<NNN-name>/design.md` following the template (all 8 sections required; sections 7–8 may be omitted only when there are genuinely no alternatives or open questions, with a one-line note explaining why). The On-Device Verification block follows the same rule: MANDATORY when on-device scope is confirmed, otherwise omitted with a one-line note containing `on-device scope: NO`.

**Section 8 format rules (mandatory):**
- The section heading must be exactly `## 8. Open Questions`.
- Use ONLY unchecked `- [ ] <question>` checkboxes for genuine open questions — those requiring external information or a stakeholder decision not yet made.
- Items recorded in `analysis.md ## Clarifications` as `**Decision:** assumption — ...` are resolved defaults, NOT open questions. Do not copy them into `## 8. Open Questions`.
- If there are no open questions, write exactly: `*(None — omit this section or list specific open questions as \`- [ ] <question>\` items)*` and do not include any `- [ ]` checkbox.

### Step 5: Resolve open questions (blocking gate)

After the agent writes the design doc, read Section 8 (Open Questions) of `design.md`.

Apply the detection criteria from `~/.claude/skills/workflows/design-open-questions-gate/SKILL.md` Steps 2–3 to determine whether the Open Questions section is clean. That fragment is the authoritative definition — do not restate or re-derive the criteria here.

**If the gate criteria report no unresolved items:** the design is complete — proceed to the Output section.

**If the gate criteria report unresolved items:** the design is INCOMPLETE. Do not proceed to `/review-design`. Instead:

Increment the pass counter (starts at 0).

1. For each open question in turn: present it (same dialog format as Step 2 — state the context, offer concrete options), wait for the user's answer (including "accepted as known-unknown"), then immediately append that answer to `analysis.md` under `## Clarifications` (same format as Step 3) before moving to the next question.
2. Re-invoke the architecture-research-planner agent with the updated `analysis.md` (including new clarifications) and the instruction to update `design.md`: remove from `## 8. Open Questions` ALL items — both those answered with a decision AND those accepted as known-unknown. Accepted-as-known-unknown questions are tracked in `analysis.md ## Clarifications` only; they must not remain in `design.md` Section 8. Incorporate answered decisions into the relevant design sections. After this pass, `## 8. Open Questions` must contain only the template's "none" note or be absent. Follow the Section 8 format rules above. Overwrite `design.md`.
3. Run `/verify-docs` on the modified `design.md`, passing `planning/<goal>/milestone-XX/issues/<NNN-name>/` as the issue folder — without it both of its scans run over an empty file list and report `Clean`. If blockers are reported: invoke architecture-research-planner again scoped to fixing those blockers, then re-run `/verify-docs`. Cap at 2 consecutive blocker-fix cycles; if blockers persist, surface: "Doc consistency blockers remain — manual intervention needed." Pause and wait for user.
4. Return to the top of Step 5 and check Section 8 again using the gate criteria. Repeat until the gate passes.

**Iteration cap:** If the pass counter reaches 5 without the gate passing, stop and surface: "Design open questions unresolved after 5 passes — manual intervention needed." Pause and wait for user.

## Output

**File:** `planning/<goal>/milestone-XX/issues/<NNN-name>/design.md`

**Contains:**
- Header metadata (goal, milestone + GL/GH ref, feature ref, branch, status, revision)
- Problem statement
- Goals and non-goals
- Implementation context (repo, functional requirements, non-functional requirements, constraints, verification commands, context files)
- Architecture overview with Mermaid diagram
- Detailed design (component boundaries and interfaces — not implementation details or method signatures)
- Test requirements (unit, integration, E2E — instruct the agent to populate §6 with concrete test cases per level, not bare placeholders)
- Trade-offs and alternatives
- Open questions

**Citation form:** every code reference is **file + symbol**, or a quoted distinctive token where no symbol exists. Code *being designed* has no commit yet, so it can only be named by file and symbol. Pre-existing code the design points at in §5 prose is usually already pushed and may use the pinned `<short-hash>:path:line` form. `**Context Files:**` is the exception: those bullets are machine-consumed and take bare repo-relative paths only — a symbol or a pinned locator there yields zero context files with no warning. See `DESIGN-TEMPLATE.md`. Never reference `analysis.md` or any other planning doc by line; use `§N.M` and finding IDs. State this in the agent prompt at Step 4.

**After writing (only after Step 5 gate passes — all open questions resolved):**
1. **Run `/verify-docs` unconditionally, passing `planning/<goal>/milestone-XX/issues/<NNN-name>/` as the issue folder.** Step 5 runs it only on the branch where open questions were found, so a design that is clean on the first pass would otherwise never be checked — and this command is the one that instructs the agent on citation form and writing rules, so it must also be the one that verifies them. The folder argument is required: `/verify-docs` enumerates planning docs from it and from nothing else, so omitting it yields a `Clean` report over an empty file list. Fix any blockers, then re-run. Cap at 2 consecutive blocker-fix cycles; if blockers persist, surface them and pause for the user.
2. Print a short summary in the conversation — 3–6 bullet points, **one line each**: chosen approach, key architectural decisions as `<what> — <why>`, significant trade-offs accepted. This is conversational output only; do not write it to any file.
3. Ask the user if they want to `open <path>` the design file.

**Planning checkpoint** (`issue_folder` = the issue folder this design was written in, `new_phase = design 📝`, `progress_key = design`, `progress_line = complete — design.md written, awaiting review`, `escalation = standard`):
```
Read ~/.claude/skills/workflows/planning-checkpoint/SKILL.md
```

## Key Principle

Design files describe **HOW** the system is structured (architecture, component contracts, trade-offs), not **WHAT** to do (that's in status.md) and not **HOW EXACTLY** to implement (that emerges during coding).

## Next Step

**Next step:** Do not auto-invoke `/review-design`. Wait for the user to type `/review-design` or an equivalent explicit directive. Conversational acknowledgements (see Definitions in CLAUDE.md) are NOT authorization — see CLAUDE.md Critical Rules for the two-part test.
