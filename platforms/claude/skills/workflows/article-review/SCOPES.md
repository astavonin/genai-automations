---
name: article-review-scopes
description: Verification scopes for /review-article — criteria, confirmation methods, severities, and Codex label mapping.
allowed-tools: Bash
compatibility: claude-code
---

# Article Review — Verification Scopes

Three scopes across three provider slots. Each criterion specifies what to check, how to confirm
it, and what to include as evidence in the finding.

## Scope 1 — Code Accuracy

Applies only where a companion repo is in scope (`spec.md`'s `**Companion repo:**` names one).
An article with no companion repo carries no Scope 1 findings — its absence is never a finding.
Every criterion is confirmed by direct inspection of the companion repo.

**Article-wide commit hash:** the resolved article MUST declare the companion-repo commit in its own metadata block, and every permalink hash in the resolved article is compared against that declaration. There is no brief to mirror — the article is written outside this repository, so the check is self-consistency across the draft rather than agreement with a local artifact.

1. **Annotation present** — every code snippet has an accepted annotation. Two formats accepted:
   - **(a) GitHub permalink line** immediately preceding the code block, in the form
     ``[`src/file.rs:N-M`](https://github.com/<owner>/<repo>/blob/<commit-hash>/src/file.rs#LN-LM)``.
     **REQUIRED** for all new articles. Legacy pre-Q3-2026 articles retain (b) as an option.
   - **(b) `<!-- file: path:L10-L25 -->` HTML comment** — accepted for backward compatibility
     with articles published before the format change, but should be updated when the
     article is revised.

   Confirm: mechanical check — one of (a) or (b) present on every snippet in the article.
   If (a) is used, verify the commit hash matches the article-wide commit hash (see
   Scope 5.1) and record the URL for Scope 1.2 confirmation.
   Severity: **High** if neither format is present (accuracy cannot be verified).

2. **Snippet accurate** — snippet content matches the exact lines at the cited path and
   line range in the companion repo.
   Confirm: read the file at `path:L10-L25`; compare character by character; quote any
   divergence.
   For **permalink-annotated snippets**, extract the file path and line range from the URL — accept both `#LN-LM` (range) and `#LN` (single line); reject `#LN..LM` (double-dot form is not GitHub's canonical format). Parse `blob/<hash>/<path>#LN-LM` or `blob/<hash>/<path>#LN`; then read the file in the companion repo at the given path and range; comparison is unchanged. If the URL's commit hash differs from the article-wide commit hash, that is a Scope 5.1 (numbers consistent) finding as well.
   Severity: **High** (reader following wrong code is a direct harm).

3. **Numbers match implementation** — every numeric constant, threshold, or measured value
   cited in prose matches the companion repo.
   Confirm: grep for the value in the companion repo; cite `<short-hash>:path:line` using the article-wide commit hash.
   Severity: **High**.

4. **Diagrams accurate** — diagrams must not contradict the companion repo or the spec.
   Accuracy requirement depends on diagram abstraction level:
   - *Code-level diagrams* (show structs, call flows, memory layout, or execution paths
     with code-level constructs): confirm by tracing the code path; cite `<short-hash>:path:line`;
     describe the actual structure and where the diagram diverges. Severity: **High** if
     contradicts code; **Low** if omits detail.
   - *Higher-level diagrams* (system architecture, conceptual model, protocol overview at
     design level): confirm they do not contradict any fact in the companion repo or spec;
     no 1:1 code mapping required. Severity: **High** if factually wrong; no finding if
     merely simplified.
   Confirm the abstraction level first, then apply the appropriate check.

---

## Scope 2 — Facts Accuracy

Review runs in one direction: `article → evidence`. A verified spec fact the article does not
use is expected, never a finding. Every finding must cite the authoritative source consulted
(URL, spec section, version, RFC number). Findings without a cited source are invalid.

1. **External library API claims** — description of a library's API, return values, error
   conditions, or semantics.
   Confirm: check the library's official documentation or source code.
   Cite: URL, or a pinned `<short-hash>:path:line` in the library source; note the library version.
   Severity: **High**.

2. **Language semantics claims** — claims about language behaviour: ownership, memory
   layout, scheduling, undefined behaviour, exception guarantees, etc.
   Confirm: check the language specification or authoritative reference (Rust Reference,
   C++ Standard, Go spec, Java Language Specification, POSIX, etc.).
   Cite: document name and section number.
   Severity: **High**.

3. **Hardware and OS interface claims** — claims about hardware registers, CPU behaviour,
   kernel interfaces, system calls, memory-mapped I/O.
   Confirm: check the datasheet, kernel documentation (`kernel.org/doc`, man pages), or
   POSIX spec.
   Cite: document name, section, or URL.
   Severity: **High**.

4. **Protocol and wire format claims** — claims about protocol behaviour, packet formats,
   field semantics, or timing.
   Confirm: check the RFC or protocol specification.
   Cite: RFC number and section.
   Severity: **High**.

5. **Performance characteristic claims about external systems** — latency, throughput,
   resource usage attributed to an external library, OS, or hardware component.
   Confirm: check official benchmarks, documentation, or published papers.
   Cite: source URL or paper reference.
   Severity: **Medium** unless presented as a hard guarantee, in which case **High**.

6. **Unverified claims hedged** — every claim marked `[UNVERIFIED: ...]` in `spec.md` §2 is
   absent from the draft or explicitly hedged with the same token. Presenting either as
   established fact is the fabrication case this contract exists to catch.
   Confirm: for each spec `[UNVERIFIED:]` row, check whether the same claim appears in the
   draft unhedged.
   Severity: **High**.

7. **Terminology Contract definitions bind** — a term the article uses that `spec.md` §4
   defines matches that definition.
   Confirm: quote the article's use and the §4 definition; cite both locations.
   Severity: **Medium**.

8. **New-claim verification.** Every article claim resolves to one of three states against
   the supplied evidence (spec.md, and the companion repo where one exists): it traces to a
   verified §2 claim (no finding); it is new but checkable against the companion code (verify
   it — a mismatch is a finding under the relevant criterion above); or it is new and not
   checkable from the supplied evidence. For the third state, do not just surface it — verify
   it against your own knowledge and return a verdict.

   An uncovered claim travels in `requirement_coverage[]`: `requirement` names the claim,
   `status` carries the verdict, `notes` carries the reason. Each slot returns `correct`,
   `wrong`, or `unknown` where it cannot judge, and a verdict a slot omits counts as
   `unknown`. A slot marking a claim `wrong` also files it as an ordinary factual finding,
   because `requirement_coverage[]` renders separately from findings and only findings reach
   the approval decision. A majority `correct` stays coverage; anything else is a split that
   routes to the two adjudicators with every slot's reason, then to `## Unadjudicated` if
   still split.

---

## Scope 5 — Internal Consistency

Every finding must cite all locations where the contradiction appears, with quoted text.

1. **Numbers consistent** — the same constant, threshold, or measured value is cited the
   same way throughout.
   Confirm: cite all locations; quote the divergent values.
   Severity: **High**.

2. **Terminology consistent** — the same concept is referred to by the same name throughout.
   Confirm: list all names used; cite all locations.
   Severity: **Medium**.

3. **Design decision descriptions consistent** — the same decision is described the same
   way in introduction, deep-dive, and conclusion.
   Confirm: quote the divergent descriptions and cite their locations.
   Severity: **High** if contradictory; **Medium** if only emphasis differs.

4. **Code examples consistent with prose** — when prose describes a behaviour, code
   examples illustrate the same behaviour.
   Confirm: quote the prose claim; cite the code example that contradicts it.
   Severity: **High**.

5. **No cross-section contradictions** — claims in one section do not contradict another.
   Confirm: quote both contradicting statements with their section locations.
   Severity: **High** if a reader would be directly misled.

---

## Codex Review-Request Requirements

Copy these bullet lines verbatim into the `## Requirements` section of the article
review-request document. `codex-flow` requires `- ` bullet format; do not use numbered
lists or free text in that section.

- **Snippet accurate (1.2, when a companion repo is in scope):** snippet content matches the exact lines at the cited `path:L10-L25` in the companion repo; compare character by character and quote any divergence. Severity: High.
- **Numbers match implementation (1.3, when a companion repo is in scope):** every numeric constant, threshold, or measured value cited in prose matches the companion repo; grep for the value and cite `<short-hash>:path:line`. Severity: High.
- **Diagrams accurate (1.4, when a companion repo is in scope):** code-level diagrams must match actual runtime structure/flow (trace code path, cite `<short-hash>:path:line`); higher-level diagrams must not contradict any fact in the companion repo or spec. Severity: High if factually wrong, Low if merely simplified.
- **External library API claims (2.1):** check the library's official documentation or source code; cite URL or a pinned `<short-hash>:path:line`, plus library version. Severity: High.
- **Language semantics claims (2.2):** check the language specification or authoritative reference (Rust Reference, C++ Standard, Go spec, POSIX, etc.); cite document name and section number. Severity: High.
- **Hardware and OS interface claims (2.3):** check the datasheet, kernel documentation (kernel.org/doc, man pages), or POSIX spec; cite document name, section, or URL. Severity: High.
- **Protocol and wire format claims (2.4):** check the RFC or protocol specification; cite RFC number and section. Severity: High.
- **Performance characteristic claims about external systems (2.5):** check official benchmarks, documentation, or published papers; cite source URL or paper reference. Severity: Medium unless presented as a hard guarantee, in which case High.
- **Unverified claims hedged (2.6):** every claim marked `[UNVERIFIED: ...]` in spec.md §2 is absent from the draft or explicitly hedged with the same token. Severity: High.
- **Terminology Contract binding (2.7):** a term the article uses that spec.md §4 defines matches that definition. Severity: Medium.
- **New-claim verification (2.8):** every article claim not traced to a verified §2 claim is either checked against the companion repo or verified from your own knowledge, returning `correct`, `wrong`, or `unknown` per claim in `requirement_coverage[]`, with the reason in `notes`. A `wrong` verdict is also filed as a finding under the criterion it violates.
- **Numbers consistent (5.1):** the same constant, threshold, or measured value is cited the same way throughout; cite all locations and quote the divergent values. Severity: High.
- **Terminology consistent (5.2):** the same concept is referred to by the same name throughout; list all names used and cite all locations. Severity: Medium.
- **Design decision descriptions consistent (5.3):** the same decision is described the same way in introduction, deep-dive, and conclusion; quote the divergent descriptions and cite their locations. Severity: High if contradictory, Medium if only emphasis differs.
- **Code examples consistent with prose (5.4):** when prose describes a behaviour, code examples illustrate the same behaviour; quote the prose claim and cite the contradicting example. Severity: High.
- **No cross-section contradictions (5.5):** claims in one section do not contradict another; quote both contradicting statements with their section locations. Severity: High if a reader would be directly misled.

---

## Codex Label → Scope Criterion Mapping

Used during aggregation to deduplicate Codex findings against Claude and Kimi findings.

| Codex label | Scope criterion |
|-------------|----------------|
| `snippet-accuracy` | Scope 1.2 — Snippet accurate |
| `numbers-match-code` | Scope 1.3 — Numbers match implementation |
| `diagram-accuracy` | Scope 1.4 — Diagrams accurate |
| `external-api-accuracy` | Scope 2.1 — External library API claims |
| `language-semantics-accuracy` | Scope 2.2 — Language semantics claims |
| `hardware-os-accuracy` | Scope 2.3 — Hardware and OS interface claims |
| `protocol-accuracy` | Scope 2.4 — Protocol and wire format claims |
| `performance-claims` | Scope 2.5 — Performance characteristic claims |
| `unverified-marker` | Scope 2.6 — Unverified claims hedged |
| `terminology-binding` | Scope 2.7 — Terminology Contract binding |
| `new-claim-verification` | Scope 2.8 — New-claim verification |
| `numbers-consistent` | Scope 5.1 — Numbers consistent |
| `terminology-consistent` | Scope 5.2 — Terminology consistent |
| `decision-consistency` | Scope 5.3 — Design decision descriptions consistent |
| `code-prose-consistency` | Scope 5.4 — Code examples consistent with prose |
| `cross-section-consistency` | Scope 5.5 — No cross-section contradictions |
