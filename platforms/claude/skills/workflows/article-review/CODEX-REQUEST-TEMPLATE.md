---
name: article-review-codex-request
description: Codex/Kimi review-request template for /review-article — code and factual accuracy cross-check.
allowed-tools: Bash
compatibility: claude-code
---

# Article Review — Codex/Kimi Review-Request Template

Write this document to `<issue-folder>/article-codex-review-request.md` before launching agents.
`<issue-folder>` is the path `/review-article` took as its explicit argument. The `Output File`
field controls where codex-flow writes its findings; the aggregation step reads from
`article-codex-review.md` (Codex output) and its Kimi-derived sibling at the same issue path —
not this request file.

**Naming distinction:** `article-codex-review-request.md` is the input both Codex and Kimi read;
`article-codex-review.md` is Codex's output, and its Kimi-derived sibling
(`review-hard-gate/SKILL.md` → "Where the Kimi review lands") is Kimi's. Write this template as
the request; the aggregation step reads both outputs.

**Repository field:** use the **article project root** (the repo containing `planning/`),
NOT the companion code repo. This ensures `Output File` resolves under the repository.

**Review bundle:** `agent_flow/evidence.py` → `prepare_review_evidence` refuses any request whose
Context carries `Article` or `Companion code repo` as a field name. Concatenate `spec.md`,
the resolved article, and (when one exists) the companion repo's cited source excerpts into one file —
`<issue-folder>/article-review-bundle.md` — before writing this document, and reference that one
file as `**Review bundle:**`. This is the only transport that reaches all three provider slots.

~~~markdown
# Review Request — <Article Title> — Code and Factual Accuracy

**Repository:** <absolute path to article project root — the repo containing planning/>
**Branch:** main
**Review Scope:** article factual claims against spec.md and (when one exists) the companion repo source files cited by annotation
**Output File:** <issue-folder>/article-codex-review.md
**Date:** <today>

---

## Context

Code and factual accuracy review for article: <article title>.

**Review bundle:** `<issue-folder>/article-review-bundle.md`

The bundle carries spec.md's verified claims, the draft, and any companion-repo source the
draft cites by GitHub permalink (`blob/<hash>/<path>#LN-LM`) or by the legacy
`<!-- file: path:L10-L25 -->` comment. The draft also makes factual claims about external
libraries, APIs, language semantics, hardware/OS/protocol behaviour, and specifications, and may
carry new claims the spec does not cover. Verify only the items in Review Focus.
Do NOT assess prose quality, structure, audience calibration, or completeness.

*(If prior AC-prefixed findings exist in article-review.md, list each below with its
original Location and Evidence. Append: "This was a Codex-only finding in a prior review.
Re-raise if still present." Omit entirely if no prior AC findings exist.)*

---

## Requirements

Copy the bullet lines verbatim from the `## Codex Review-Request Requirements` section of
~/.claude/skills/workflows/article-review/SCOPES.md. Each line must start with `- `.
Do not use numbered lists or prose — codex-flow requires bullet format.

---

## Constraints

- For factual claims: cite the authoritative source (URL, spec section, RFC, version). A finding without a cited source is invalid.
- Do not flag prose style, structure, audience calibration, or completeness.
- Scope 1.1 (annotation present) is a mechanical check handled by the Claude slot — skip it.
- Cite companion-repo code as `<short-hash>:path:line` using the article-wide commit hash from the draft's metadata block, or as file + symbol. A bare `path:line` is not a durable locator. Reference the article itself by section, never by line. This review runs with `--ignore-user-config --ignore-rules`, so this line is the only channel carrying the rule into it.
- For every new claim the bundle's spec does not cover: return `correct`, `wrong`, or `unknown` in `requirement_coverage[]`, with the reason in `notes`. A `wrong` verdict is also an ordinary finding under the criterion it violates.

---

## Observed-Failure Ledger

No ledger exists for this work — article review.

<!-- Required by codex-flow's review-request parser. An article review has no code diff and
     therefore no observed-failure ledger; state that explicitly rather than omitting the
     section, which the parser rejects. -->

---

## Evidence

```bash
# no build to run — article accuracy review
```

---

## Review Focus

- external-api-accuracy (2.1): library API claims correct per official docs
- language-semantics-accuracy (2.2): language behaviour claims correct per spec
- hardware-os-accuracy (2.3): hardware/OS/syscall claims correct per documentation
- protocol-accuracy (2.4): protocol/wire format claims correct per RFC/spec
- performance-claims (2.5): performance characteristics correct per official sources
- unverified-marker (2.6): every spec `[UNVERIFIED:]` claim is absent from the draft or hedged
- terminology-binding (2.7): article terminology matches spec.md §4 definitions
- new-claim-verification (2.8): every claim not traced to spec.md §2 is verified, with a verdict
- numbers-consistent (5.1): the same value is cited the same way throughout
- terminology-consistent (5.2): the same concept uses the same name throughout
- decision-consistency (5.3): the same design decision reads the same in introduction, deep-dive, and conclusion
- code-prose-consistency (5.4): code examples illustrate what the prose claims
- cross-section-consistency (5.5): no section contradicts another
- snippet-accuracy (1.2, when a companion repo is in scope): snippet matches cited lines in companion repo
- numbers-match-code (1.3, when a companion repo is in scope): numeric values in prose match implementation
- diagram-accuracy (1.4, when a companion repo is in scope): diagrams accurate at their abstraction level

---

## Exclusions

- Annotation presence check (Scope 1.1) — handled by the Claude slot
- Prose quality, completeness — out of scope entirely
- Code-accuracy criteria (1.2, 1.3, 1.4) when no companion repo is in scope — its absence is never a finding
~~~
