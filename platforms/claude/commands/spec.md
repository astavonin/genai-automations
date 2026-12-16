---
name: spec
description: Produce a specification for an article — claims, their verified sources, and (when a companion repo exists) the coding contract. Phase 1 of the article authoring workflow.
---

# Spec Command

Produce a specification for the current article issue — the **contract** `/review-article`
checks the article against. Every spec is a fact contract: it records every claim the article
will make and the authoritative source behind it. When the article has a companion
implementation, the spec additionally constrains the code.

## Usage

```
/spec <issue-folder-path>
```

The path argument is **mandatory** — `planning/progress.md` → `## Active` names no
issue-folder path, so there is no derivation to fall back to.

## Agent

**architecture-research-planner (opus)** — spec writing must be delegated to this agent. Never
write or edit spec files inline with Write/Edit tools.

## Actions

### Step 0: Read context

```
Read ~/.claude/skills/workflows/planning/SPEC-TEMPLATE.md
Read CLAUDE.local.md                         # companion repos table + technical familiarity
cat planning/progress.md                     # context only — the issue folder is the mandatory argument, not derived from here
```

Also read `<issue-folder>/analysis.md` if it exists. It is pre-existing research, **not**
verified fact. Every claim carried from `analysis.md` into §2 must be re-verified against an
authoritative source and recorded in §5 with the command or document lookup that established
it. Carrying a claim across on the strength of it already being written down is exactly the
failure this contract exists to stop.

### Step 1: Locate evidence sources

**Companion repo, optional.** Read the `CLAUDE.local.md` companion repos table for context — it
is keyed by repo name, not by article identity, so it does not by itself tell this command
which row the article needs. Resolve the repo the issue notes name, confirm the directory
exists, and ask the user if it is ambiguous or the path does not exist. An article with no
companion implementation (LLM behaviour, process, economics topics) carries `none` in the
spec's `**Companion repo:**` header field — that is a normal case, never a stop condition and
never a WARN.

Enumerate every other source reachable in this session, because §5 can only cite sources that
were actually available:

- **Target hardware**, where the article makes hardware claims. Check reachability
  (`CLAUDE.local.md` names the device and access method). If reachable, on-device measurement
  is available and every hardware claim in §2 must use it. If not reachable, say so explicitly
  — hardware claims then carry `[UNVERIFIED: no device access]`.
- **Kernel and driver documentation**, for any claimed subsystem.
- **Vendor documentation** — datasheets, TRMs, errata — for any SoC, sensor, or peripheral claim.
- **Specifications** — RFCs, ITU-T, ISO, OASIS — for any protocol or format claim.
- **The companion repo**, where one was resolved above — source for claims about what the code
  does, and the authority for the implementation contract in §6–§9.

Do not stop when a source is unavailable. Record the gap and let §2 carry the claim as
unverified — a spec that halts produces nothing, and a spec that silently drops the claim is
how the fabrication got in.

### Step 2: Q&A (short — only for genuine ambiguity)

Read the article notes for this issue. If the scope and claims are clear enough to write the
spec without clarification, skip directly to Step 3 and say "No questions — proceeding to
spec."

If clarification is needed, ask at most 2–3 questions, one at a time. Ask only when:
- The in/out of scope boundary is genuinely ambiguous from the article notes
- Whether a claim is verifiable without hardware is unclear (on-device vs. documentation lookup)
- Whether a type is new or modifies an existing contract is unclear (when a companion repo is
  in scope)
- **NOT** when the question is about article shape rather than the claims or the code — target
  length, reader arc, section outline. If a question surfaces here that is shape-related rather
  than fact- or code-shaped, do not ask it; skip it and proceed. Do not record it as a spec
  deferral either — record it nowhere.

### Step 3: Spawn architecture-research-planner

Pass to the agent:
- The article notes for this issue
- The `analysis.md` content (if it exists), labelled **unverified prior research**
- The Step 1 evidence-source inventory, including device reachability and (when resolved) the
  companion repo's local path
- The full `SPEC-TEMPLATE.md` structure — §1–§5 always, §6–§9 when a companion repo is in scope
- Any Q&A answers from Step 2

**Agent instructions:**

1. Enumerate every claim the article will make, from the issue notes and the depth the article
   needs. Claims come before sources: decide what must be true, then go find out whether it is.
2. For each claim, establish it against an authoritative source, and **run the check rather
   than recalling the answer**. A hardware claim is verified by querying the device, not by
   reasoning about the SoC. A specification claim cites document and section. A kernel-behaviour
   claim cites the documentation path or the source file. A claim about the companion repo's
   behaviour is verified by reading the source.
3. Record every check in §5 as a reproducible command or lookup with its actual captured
   output. §5 is the deliverable that justifies §2 — a claim in §2 with no §5 row is unverified
   regardless of how confident it reads.
4. Any claim that could not be established gets `[UNVERIFIED: <what is missing>]` in §2 and no
   §5 row. Never drop it silently and never soften it into something that sounds checked.
5. When a companion repo is in scope, read all relevant source files first and write §6–§9
   (Functional Requirements, Non-Functional Requirements, Public API Contract, Test
   Requirements) against it, following the section rules below. When none is in scope, omit
   §6–§9 with a one-line note why.
6. Write `<issue-folder>/spec.md` following `SPEC-TEMPLATE.md` exactly.

**Section rules to enforce:**

- **Scope (§1):** Both lists must be explicit. In Scope / Out of Scope describe what the
  article (and, when a companion repo is in scope, its code) covers and does not. Do not use
  Out of Scope to describe article-shape decisions (theory deferrals, prose scope) — those are
  not spec-time content.
- **Claims (§2):** one row per assertion, each with its authoritative source. Numbers,
  alignments, device names, register widths, format layouts, and behavioural guarantees are all
  claims. Prose that asserts nothing checkable does not belong here.
- **Source Requirements (§3):** pass/fail rules — SR1 no claim from memory (verified §2 table
  only; the unverified table is exempt by construction), SR2 hardware claims verified on-device
  where hardware is in scope, SR3 vendor claims cite a document section, SR4 specification
  claims cite a numbered section, SR5 a device is named only after its presence is confirmed
  and absence is recorded as absence, SR6 the claimed token appears literally in the §5 output,
  SR7 every §5 row records where and when it ran, SR8 every claim ID appears in exactly one §2
  table and every `Verified by` names a §5 row whose `Establishes` lists that ID. Read
  `SPEC-TEMPLATE.md` §3 in full for the exact rule text — this list is a summary, not a
  replacement.
- **Terminology Contract (§4):** terms the article defines and then uses consistently. These
  bind: a later edit that changes one changes the other.
- **Verification Procedure (§5):** the command or lookup per claim, with captured output. This
  is the section only this session can produce.
- **Functional Requirements (§6, when a companion repo is in scope):** Observable outputs and
  side effects only. No implementation choices, no crate names, no "use X pattern." Each FR must
  be independently verifiable.
- **Non-Functional Requirements (§7):** Hard constraints — safety flags, performance bounds,
  compile targets, dependency rules, runtime restrictions. Phrased as pass/fail, not
  aspirations.
- **Public API Contract (§8):** Types and their invariants. No method signatures, no crate
  choices. State what the type guarantees, not how it does it.
- **Test Requirements (§9):**
  - Unit tests: runnable in CI without hardware and without network; mocks/fakes allowed; one
    row per test case
  - Integration tests: require real-but-accessible infrastructure (vivid virtual device, local
    socket, etc.); one row per test case
  - Hardware tests: always deferred unless the article is explicitly about on-device testing;
    state which article they belong to and what dependency blocks them

### Step 4: Post-write

1. Confirm the header reads `**Status:** Draft`. `/spec` leaves it there however finished the
   spec looks — `/review-spec` is the only writer of `Approved`, and the field is meant to
   record a review rather than the author's decision to stop editing. `SPEC-TEMPLATE.md` →
   `## Rules` states the rule.
2. Run the spec's own evidence. The board is reachable here by construction — the spec was just
   written against it.

   ```bash
   spec-verify "<issue-folder>"
   ```

   `0` means the scan ran or had nothing to scan; any non-zero exit is a blocker, and exit `127`
   means the package is not installed (`pip install -e ./tools/docgate`). A non-zero `FAIL:`
   count stops this command: report the failing rows and the token each lost, and hand them
   back for re-running on the board, since a `FAIL` is discharged by re-capturing §5 and never
   by editing the `Conclusion:` until it matches. A non-zero `SKIP:` count reports and does not
   stop.

   A measurement taken after this step stages in `<issue-folder>/evidence.md`, the spec's
   sibling — `spec-verify` merges its §5 rows. Do not re-run `/spec` for it: that rewrites
   `spec.md` at `**Status:** Draft` and clears an `Approved`.
3. Ask the user if they want to `open <path>` the spec file.
4. Push planning to backup:
   ```
   Read ~/.claude/skills/workflows/push-planning/SKILL.md
   ```

## Output

**File:** `<issue-folder>/spec.md`

- Header (article, companion repo, issue, status)
- §1 Scope — in / out of scope (explicit lists)
- §2 Claims — every assertion with its authoritative source
- §3 Source Requirements — pass/fail sourcing rules
- §4 Terminology Contract — definitions the article binds to
- §5 Verification Procedure — command or lookup per claim, with captured output
- §6–§9 — Functional Requirements, Non-Functional Requirements, Public API Contract, Test
  Requirements — present only when a companion repo is in scope

## Next Step

After the spec is correct: when a companion repo is in scope, the user implements it (Phase
2); either way, the article is then written against the spec's verified claims in the Claude
web client, and `/review-article` verifies the result.
