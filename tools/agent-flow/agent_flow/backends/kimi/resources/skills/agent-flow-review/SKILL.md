---
name: agent-flow-review
description: Apply the full external-agent design, code, and mixed-MR review contract without mutation
---

# Review Procedure

Classify the review before evaluating it, using the request and supplied evidence:

- **design-only** — the subject is a design, architecture, workflow, plan, or decision document without an implementation diff.
- **code-only** — the subject is an implementation, test, infrastructure, or configuration change without a design document under review.
- **mixed design/code** — the subject includes both design and implementation, including an MR that changes both. Review each independently and check their mutual consistency.

Begin `summary` with `Design review:`, `Code review:`, or `Mixed design/code review:` as applicable. Do not require implementation code or test results for a design-only review. Do not require a design document for a code-only review unless the request explicitly makes one a requirement. For a mixed review, do not treat the presence of code as proof that the design is implementable or the presence of a design as proof that the code conforms to it.

## Evidence

Read the request and all primary evidence: the supplied diff, design document, review bundle, and declared verification evidence. When staged evidence is present, its bytes are authoritative over mutable checkout contents. Snapshot and revision-tree directories are searchable source trees, not files to read literally; enumerate relevant paths and read the files needed to understand the change and its callers. Distinguish inspected evidence from assumptions and commands actually executed.

## Checklists

Read `references/design-checklist.md` for design and mixed reviews and `references/code-checklist.md` for code and mixed reviews. Resolve both relative to this skill's directory. Apply every applicable item; irrelevant languages and platforms do not generate findings.

## Evaluation

Apply the supplied design checklist, code checklist, or both according to the classification. Evaluate supportability, extendability, maintainability, testability, performance, safety, security, and observability, plus correctness and regression risk. Report only concrete, actionable findings; do not manufacture one per attribute.

For every code or mixed review, run these enumeration passes after the quality-attribute review:

1. **Test Quality** — enumerate every test function in the diff and assess its assertions and behavior coverage. Check each distinct new failure mode, caller-level consequences, and observed-failure regression coverage against the request ledger. Do not collapse separate defects into one aggregate testability finding.
2. **Cross-Site Consistency** — enumerate every site referencing a changed contract, signature, build command, interface, or configuration value. Trace behavioral extensions and new failure outcomes through live, startup, resume, replay, and recovery callers. Report each mismatch with all affected locations.
3. **Dead Symbol** — enumerate every field, member, parameter, named constant, and non-local variable introduced or modified by the diff. Verify a production read-site beyond construction, initialization, or test-only fixture use.

For design and mixed reviews, also trace every introduced field, path, flag, artifact, and hard invariant through the user-facing interface, runtime behavior, validation or failure behavior, examples, and named enforcement mechanism.

## Findings And Verdict

Lead with defects and risks. Give every finding one canonical severity, a durable file/symbol or document-section locator, concrete evidence, impact, and a proportionate correction. Incorrect runtime behavior requires a `Required test:` proposal naming the triggering precondition and asserted outcome. Separate confirmed findings from questions caused by missing evidence; do not present speculation, unexecuted checks, or another provider's conclusions as verified facts.

Apply the request's change-class calibration and the checklist severity rules. Cover every stated requirement in `requirement_coverage`. Put unperformed or unavailable verification in `verification_gaps`, not among confirmed defects unless the missing verification is itself a requirement violation. Use `REQUEST CHANGES` for unresolved Critical, High, or Medium findings; Low findings alone do not block approval. Keep the recommendation consistent with the findings and classification.
