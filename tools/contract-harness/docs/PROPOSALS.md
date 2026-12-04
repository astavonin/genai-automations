# Contract Harness — What the Tool Must Do

**Status:** Draft for decision
**Date:** 2026-12-03

A command's design is mostly prose. A reviewer reads it and judges whether it is internally consistent, which is expensive and unreliable — prose has no compiler. This tool makes the mechanical half executable: the contract becomes data, named cases discriminate it, and a checker reports which cases actually ran.

The tool is generic. Each command supplies its own contract and its own semantics; the tool supplies everything that does not vary between them.

---

## R0. Scope: the tool verifies, it does not execute

Two readings are possible and they are not the same product.

| | **Verifier** — this tool | **Executor** — not this tool |
|---|---|---|
| What it does | tests that a declared contract is self-consistent | runs the command from the declaration |
| Cuts per-invocation reading | no | yes |
| Buys | mechanical defects found before any reviewer, and coverage you can see | a smaller command file |
| Generality | the checking machinery is uniform across domains | control flow is not — it is where the concrete case always differs |

**This tool is the verifier.** Reducing what a command reads per invocation is a separate problem, solved by rewriting that command, not by declaring it.

The distinction is load-bearing because the two have opposite economics: a verifier adds a contract beside the prose and makes it checkable; an executor replaces the prose. Building one while expecting the other wastes the per-command work, which is the larger half.

### What the tool is pointed at

The criterion is not the subject matter. It is whether the normative artifact can already be executed.

| Normative artifact | Already testable by | Pack value |
|---|---|---|
| Code | compiler, types, linter, ordinary unit tests | none — a contract beside code is a third copy of a truth you can already run. Test the code. |
| A command or protocol written in prose | nothing | the only way to obtain a test at all |

A design document for code is a waystation: the code becomes the truth and the document stops being normative. A command file written in prose never stops being the truth — it is read as the specification on every invocation, and a defect in it is a defect in the behaviour with no second source to cross-check. That asymmetry is what decides whether a pack earns its cost.

### What the tool does not constrain

| | |
|---|---|
| Finds contradictions in a declared contract before any reviewer reads it | yes, mechanically |
| Makes the subject's execution deterministic | no — the pack verifies text and runs nothing |
| Constrains behaviour at runtime | no — a different layer entirely |
| Cannot be bypassed | only where it is invoked from a behaviour suite or a hook; never from prose |

The last row is the one that gets assumed. The checking is a program with an exit code, so there is nothing in it to disregard; the *instruction to run it* is only as strong as where that instruction lives. Inside a command's own Markdown it is a convention.

---

## R1. Interpreter — generic, written once

**Measured on the first implementation, the generic half was ~233 lines against ~1,785 of domain logic: roughly 12:88.** Most of the work is per command.

The interpreter owns only what does not vary by domain:

- Loading `rules.json` and `cases.json`.
- The case-ID registry, executed-ID accounting, and the coverage gate.
- The explicit `unchecked` list.
- JSON-schema subset validation.
- Transition evaluation — a transition table is a transition table in any domain.

Requirements:

- **It knows no domain noun.** No `slot`, `thread`, `verdict`, `provider`. A domain noun appearing in the interpreter means the seam has leaked and the next command will not fit.
- **It reports, it never approves.** Output must carry the executed count, the unexecuted registered IDs, and the `unchecked` list. Those three are what stop a green run being read as approval.
- **Registry defects fail the run,** not just case failures. A missing, duplicate, unknown, or unexecuted registered case is a failure — this is the check that catches a case referencing something the rules never declared.
- **It ships as a console script,** `contract-check`, alongside `doc-metrics`, `spec-verify`, and `extract-section`. A bare script invoked by path breaks the moment the directory moves.
- **It versions independently of any assembler.** An assembler declares which interpreter contract it targets.

---

## R2. Assembler — one per command

The larger half, and the real cost. An assembler supplies exactly three things and nothing else:

1. **`rules.json`** — the command's mechanical claims as data: states, transitions, vocabularies, orderings, limits, refusals.
2. **`cases.json`** — named fixtures, positive **and** negative, per rule.
3. **Evaluators** — functions for the command's own nouns, which the interpreter calls per case.

Requirements:

- **Every rule carries both polarities.** A rule with only passing cases does not discriminate and must not count toward coverage.
- **The assembler declares its own `unchecked` list.** What it knowingly does not test is part of its output, not a gap to be discovered later.
- **No prose duplication.** Where a rule is declared in `rules.json`, the command's Markdown explains intent and does not restate the rule. Prose restates intent, never a second normative rule set. **This is the requirement that decides whether the tool is worth its cost** — a contract sitting beside an unchanged prose table costs the assembler and saves nothing.
- **One case file serves design and implementation.** The same cases must run against the declared contract and later against the code, or the two drift and the harness only ever checked the design.

---

## R3. Which commands qualify

A command earns an assembler when it declares a **cross-product** in prose: states × commands, verdicts × guards × dispositions, schemas × fields. Enumeration is what prose structurally hides. A table of six rows followed by "anything else is refused" reads as complete and is not — until all fourteen combinations are generated and each one is required to land somewhere definite.

A command that is mostly judgment charters and guidance has no cross-product. There is nothing to discriminate, and the assembler would be cost with no cases to show for it. Those get the lighter gate — document metrics, template-field validation, citation resolution — and no pack.

**The test is structure, not size.** A short command declaring a state machine qualifies; a long command that is all guidance does not. Surveying one real set of 29 commands for declared mechanical structure:

| Command | Table rows | Qualifies |
|---|---|---|
| `fix-mr` | 79 | yes — verdict vocabulary, terminal-state set, irreversible-step ordering |
| `ticket` | 31 | likely |
| `review-spec` | 24 | likely |
| `review-mr` | 17 | borderline |
| the remaining 25 | 15 or fewer, mostly guidance | no |

Three or four of twenty-nine. R5's economics are not pessimism about the tool; they are the measured shape of the population it applies to.

**A third condition, independent of structure: the subject must change more slowly than its pack can follow.** A command whose prose is edited weekly carries a pack certifying a contract the command no longer states, and that failure is silent — the pack goes on passing. A stale green is worse than no pack. R2's no-duplication rule is the only real mitigation, because it leaves one copy to edit instead of two.

---

## R4. Adopting the tool for a new command

1. **Green the existing pack first, if one is being refactored.** Extracting shared code out of a failing harness makes a refactor break indistinguishable from a pre-existing failure.
2. **Extract or reuse the interpreter**, with one assembler as its client. The refactor's own gate: the same cases pass before and after, with the same executed-ID set.
3. **Write the second assembler as the seam test.** One client proves nothing about generality; the second is what reveals a domain noun left in the interpreter.
4. **Write an assembler against the shape a command is going to have,** not a shape about to be rewritten.
5. **Wire the invocation where it cannot be skipped, and wire it last.** A `**Contract pack:**` field in the design template declares which pack applies, absent meaning the lighter gate. That field plus prose instructing a refusal on non-zero exit is a convention, not a gate — per R0, prose is advisory to whatever reads it. The invocation belongs in the behaviour suite or a hook, where a non-zero exit stops the run without anyone's cooperation. Last, because a mandatory gate with one assembler behind it is a gate with no evidence behind it.

---

## R5. Risks

**The economics favour few commands.** At 12:88 generic-to-domain, each command costs roughly its own full assembler. Four commands is several thousand lines. That is justified only where R2's no-duplication rule actually holds, and that rule is the first thing to erode.

**The tax is maintenance, not authoring.** Writing a pack is a bounded cost paid once. Keeping it true costs something on every edit to the subject, forever, and the failure mode is silence rather than a red run. Only R2's no-duplication rule removes the tax, by leaving a single copy to edit — which is why R3 treats edit rate as a qualifying condition and not a detail.

**Green bounds internal consistency and nothing else.** A contract can be perfectly self-consistent and describe a mechanism that should not exist. The tool cannot see that, and a reviewer must still ask it.

**Scope is reversible only at the start.** Assemblers written to verify are not assemblers that execute. Choosing R0 late means paying the per-command work twice.

---

## Worked example — `/fix-mr`

A real command, mostly mechanical, with declared vocabularies and orderings.

### Today — prose

> **Verdict = whichever of `real` / `by-design` / `refuted` / `no claim` two lenses return.** No value reaching two is `undecided`.
>
> | Verdict | Thread action |
> |---|---|
> | real | `fix`: resolved (if `resolvable`) after the fix chain completes; `propose`: left open |
> | by-design | resolved (if `resolvable`) |
> | refuted | resolved (if `resolvable`) |
> | no claim | left open — the thread asserts no defect |
> | undecided | left open, with the three lens answers recorded in the batch |
>
> A general MR note (`resolvable: false`) never takes a resolve regardless of verdict.

Correct, and unverifiable by reading. Nothing confirms that every lens-answer combination maps to a verdict, that every verdict maps to an action, or that the `resolvable` guard is honoured on every branch.

### Layer 1 — `rules.json`

```json
{
  "claim_values": ["real", "by-design", "refuted", "no claim"],
  "quorum": { "required": 2, "no_majority": "undecided" },
  "thread_action": {
    "real":      { "fix": "resolved", "propose": "left open" },
    "by-design": "resolved",
    "refuted":   "resolved",
    "no claim":  "left open",
    "undecided": "left open"
  },
  "resolve_guard": { "field": "resolvable", "when_false": "left open" },
  "end_state": ["skipped", "resolved", "left open", "fix failed",
                "push failed", "post failed", "declined"]
}
```

### Layer 2 — `cases.json`

```json
{ "quorum": [
    { "id": "q.majority-real",   "given": ["real","real","refuted"],      "expect": "real" },
    { "id": "q.no-majority",     "given": ["real","by-design","refuted"], "expect": "undecided" },
    { "id": "q.all-distinct",    "given": ["real","refuted","no claim"],  "expect": "undecided" },
    { "id": "q.missing-answer",  "given": ["real","real",null],           "expect": "real" }
  ],
  "action": [
    { "id": "a.real-fix",        "given": {"verdict":"real","disposition":"fix","resolvable":true},
                                 "expect": "resolved" },
    { "id": "a.real-propose",    "given": {"verdict":"real","disposition":"propose","resolvable":true},
                                 "expect": "left open" },
    { "id": "a.guard-general",   "given": {"verdict":"by-design","resolvable":false},
                                 "expect": "left open" },
    { "id": "a.undecided-open",  "given": {"verdict":"undecided","resolvable":true},
                                 "expect": "left open" }
  ] }
```

`q.missing-answer` exists because a lens adjudicating many items in one pass may answer only some: a missing answer is `undecided` for that lens, not a failed dispatch. In prose that is one sentence nobody can test.

### Layer 3 — the assembler's evaluators

```python
def tally(answers, rules):               # lens answers -> verdict
def thread_action(verdict, row, rules):  # verdict + resolvable + disposition -> action
def end_state(row, outcome, rules):      # which terminal state
def gate_ordering(rows, rules):          # amend -> force-push -> post, never reordered
```

Each is called by the interpreter per case. None knows about loading, coverage, or reporting.

### What a run prints

```json
{
  "status": "failed",
  "executed_case_count": 8,
  "unexecuted_registered_cases": ["a.real-fix-unresolvable"],
  "groups": { "quorum": "passed", "action": "failed" },
  "unchecked": ["real thread fetch", "force-push against a live remote",
                "operator free-form gate message parsing"]
}
```

Two things prose could not have told you:

- **`a.real-fix-unresolvable` never ran.** The combination `real` + `fix` + `resolvable: false` is registered and untested — and the two rules covering it disagree: the `real`+`fix` row says `resolved` after the fix chain, the guard says `resolvable: false` is always `left open`. A general MR note judged a real defect hits both. **The contradiction was split across two sentences in different sections, which is why reading never found it.**
- **`unchecked` names the force-push.** The irreversible step is explicitly uncovered, so green cannot be read as "safe to run."

### What this example does and does not buy

| | Effect |
|---|---|
| Finds the contradiction above, mechanically, before any reviewer | **yes** |
| Shrinks the command's prose | **only if** the prose tables are deleted in favour of `rules.json` |
| Replaces the command's execution | **no** — R0 |
| Covers the lens charters and reply drafting | **no** — judgment, stays prose |

---

## Open questions

1. Is the goal mechanical defect-finding, or reduced per-invocation reading? R0 answers the first; the second needs a different change.
2. Does the interpreter live in `docgate` or its own package?
3. What is the minimum case count at which a contract pack is worth authoring?
