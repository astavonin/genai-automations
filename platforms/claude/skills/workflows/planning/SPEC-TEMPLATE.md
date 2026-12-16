# Spec — <Article Title>

**Article:** <NNN-slug>
**Companion repo:** <repo-name> | none
**Issue:** [#N](URL)
**Status:** Draft | Approved

---

## 1. Scope

### In Scope

- ...

### Out of Scope

- ...

---

## 2. Claims

Every assertion the article will make, each with the authoritative source behind it. Numbers, alignments, device names, register widths, format layouts, and behavioural guarantees are all claims. Prose that asserts nothing checkable does not belong here.

Each row's **Verified by** is a §5 row ID. A claim with no §5 row is unverified no matter how confident it reads.

| ID | Claim | Source | Verified by |
|----|-------|--------|-------------|
| C1 | ... | <doc + section, source path, or "on-device measurement"> | V1 |

**Unverified claims.** Carry them; never drop them and never soften them into something that sounds checked. The draft must mark each with the `[UNVERIFIED: <what is missing>]` token — see `## Rules` below.

| ID | Claim | What is missing |
|----|-------|-----------------|
| C7 | ... | `[UNVERIFIED: no device access]` |

---

## 3. Source Requirements

Pass/fail rules for this article. Phrased so a reviewer can fail a row, not aspire to it.

- **SR1:** No claim from memory. Every row in the **verified** §2 claims table cites a document section, a source path, or a §5 measurement. Does not apply to the unverified claims table above — its `What is missing` cell is the reason the row is unverified, not a gap this rule requires filling.
- **SR2:** Hardware claims are verified against the target device, where one is in scope. A claim about what a SoC block does is not established by reasoning about the SoC.
- **SR3:** Vendor claims cite datasheet or TRM plus section number. "The datasheet says" without a section is not a citation.
- **SR4:** Specification claims cite the numbered section (RFC §N, ITU-T §N, ISO clause N).
- **SR5:** A device or peripheral is named only after its presence is confirmed. Absence of evidence is recorded as absence, not omitted.
- **SR6:** The claimed value or token appears literally in the §5 captured output, or the Conclusion names the line that rules the claim in or out.
- **SR7:** Every §5 row carries all six fields — `Establishes`, `Method`, `Ran on`, `Run date`, `Side effects`, `Conclusion` — each with a real value rather than a placeholder.
- **SR8:** Every claim ID appears in exactly one §2 table, and every `Verified by` names a §5 row whose `Establishes` lists that ID.

---

## 4. Terminology Contract

Terms this article defines that it then uses consistently. A later edit that changes a definition changes every place that relies on it.

### `<term>`

**Definition:** ...
**Invariants:**
- ...

---

## 5. Verification Procedure

The command or lookup that established each §2 claim, with its **actual captured output**.

Indent captured output four spaces rather than fencing it, so a stray fence in the output cannot swallow the rest of the section.

### V1 — <what this establishes>

**Establishes:** C1, C2
**Method:** on-device | kernel source | documentation lookup | specification | companion-repo source
**Ran on:** <target device and how reached, companion repo path, or the document consulted>
**Run date:** <YYYY-MM-DD>
**Side effects:** none | mutating — <what changes>

```bash
<exact command>
```

Output — mandatory for every method. For a documentation lookup, quote the passage and give its section or anchor; a bare file path establishes nothing.

    <captured output, indented four spaces>

**Conclusion:** <what the output rules in or out — name the line it turns on>

---

## 6. Functional Requirements

*(This section and §7–§9 apply when a companion repository is in scope — see `**Companion repo:**` above. Omit all four, with a one-line note why, when there is none.)*

Observable behaviours the implementation must provide. No implementation detail.

- **FR1:** ...
- **FR2:** ...

---

## 7. Non-Functional Requirements

Constraints the implementation must satisfy.

- **NFR1:** ...
- **NFR2:** ...

---

## 8. Public API Contract

Types and their invariants. No method signatures, no implementation detail, no crate choices.

### `TypeName`

Invariants:
- ...

---

## 9. Test Requirements

### Unit Tests

Must run in CI without hardware, without network. Use mocks or fakes where needed.

| Test | Behaviour under test | Mock / fake needed |
|------|---------------------|-------------------|
| `test_name` | ... | ... |

### Integration Tests

Run against real infrastructure available in standard CI (e.g., vivid virtual device).

| Test | Behaviour under test | Requires |
|------|---------------------|---------|
| `test_name` | ... | vivid / ... |

### Hardware Tests

*(Deferred to article N — requires <dependency>)*
— or —
*(N/A — article does not require on-device validation)*

---

## Rules

- **Claims before sources.** Decide what the article must establish, then find out whether it is true. Writing down what the sources happen to say produces a spec that is accurate and useless.
- **Run the check; do not recall the answer.** The failure this contract exists to stop is a confident, plausible, fabricated fact — a device that does not exist, an alignment that was never measured. Recall reproduces those perfectly.
- **A negative result is a result.** "No such device is present" is a claim worth recording, with the command that showed it. Absence found once and not written down gets re-fabricated later.
- **Declare what a row changes.** A row that reconfigures the board, clears a buffer, or starts a capture says so in `Side effects:`, and a verifier never re-runs it.
- **Prior research is not evidence.** An `analysis.md` in the same folder predates this contract. Re-verify anything carried across rather than inheriting it on the strength of it already being written down.
- **Post-spec measurements stage in a sibling `evidence.md`.** The file sits in the spec's own folder, and `spec-verify` merges it with `spec.md`. Only §5 rows cross — the evidence file's own §2 is discarded, so a stray claims table there cannot widen the graph — and the graph check spans both files, so a row landing there still names a claim ID `spec.md`'s §2 carries.
- **Numbered sections are load-bearing.** `/review-article` reads §2 and §5 as the verified fact set and §4 as binding definitions. Do not rename or renumber them.
- **`[UNVERIFIED: <what is missing>]` travels verbatim.** It leaves §2's unverified table inside the claim string and must reach the draft unchanged, hedged or absent — never softened into something that reads as established. `/review-article` checks for this exact token.
- **The companion repository is optional.** §6–§9 apply only when one is in scope; its absence is never a finding, and an article with no code carries only §1–§5.
- **`Draft` is what authoring produces; `/review-spec` is the only writer of `Approved`.** `/spec` leaves the header at `Draft` however finished the spec reads, and an `APPROVED` `/review-spec` flips it; a review returning `CHANGES REQUESTED` or `REJECTED` clears an `Approved` it finds back to `Draft`. The field records a review rather than the author's own judgment that the work is done. A spec still reading `Approved` from before this rule is re-run through `/review-spec`, not grandfathered. The two values remain distinct from the review-gate marker `CLAUDE.md` §4 defines (`APPROVED | CHANGES REQUESTED | REJECTED`) — that marker lives in `spec-review.md`, and this field never carries one of its values. `tests/verify-workflow-safety.sh` scopes its gate to review files by explicit path rather than by scanning every `**Status:**` occurrence, so the two do not collide.
