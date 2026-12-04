# Two-Stage Contract-Gated Review Protocol

This is the selected review algorithm for Kimi-led design and code work. It supersedes earlier prose-only and automatic two-full-round loops. Its purpose is verified behavior with bounded provider cost, not repeated document revision.

## Algorithm

```text
Classify the subject; select a proportionate new-feature contract when applicable
        ↓
Declare the subject and required-evidence manifest
        ↓
Run the local gate; capture every stream and exit status on first execution
        ↓
Freeze the exact snapshot; preflight required paths and digests
        ↓
Initial fresh Kimi + Codex + Claude review
        ↓
Aggregate by root cause and run findings quorum
        ↓
Reproduce each finding; inspect existing contracts; preserve a pre-fix red case
        ↓
One minimal correction pass with post-fix green and compatibility cases
        ↓
Run and capture the complete local executable gate again
        ↓
Choose one: no verification | targeted non-author review | full three-provider verification
        ↓
Stop all providers → local analysis → explicit user decision
```

The same algorithm applies to design and code. Design evidence includes contracts, schemas and executable examples; code evidence includes source, tests and verification output.

## 1. Preserve attempts and evidence

Each attempt receives an increasing number and an entry in `DESIGN-ATTEMPTS.md`. Preserve its design, contracts, local-check evidence, requests and provider results under unique attempt/round/run/provider paths. Never overwrite a review or reconstruct missing evidence from memory.

A dropped design may supply accepted architecture and lessons, but is not an implementation authority. A new attempt requires explicit user authorization.

Before the first gate, declare a manifest containing the exact subject, every required supporting artifact, every gate output, the request and the expected provider output slots with their required identities. Derive the freeze copy set from this manifest rather than a separate hand-maintained list. Record a relative path and SHA-256 digest for every frozen file; record exact arguments, working directory, environment overrides, stdout, stderr and exit status for every gate on its first execution. A repeated run is labeled as repeated and is not counted as independent verification.

Use one scripted evidence operation to execute the declared gates, capture their streams and exit codes, copy the declared inputs and generate the manifest. The operation must preflight the completed inventory and fail if any required file, digest or successful gate result is missing. Manual transcription of command lines, hashes or copy lists is not valid freeze evidence.

Preflight the completed freeze before launching any provider. Missing or unreadable required pre-launch files, non-regular files, digest mismatches and unrecorded gate failures block the round. Declared provider outputs are expected slots, not pre-launch files; after the run, every required slot must have valid matching evidence before aggregation can treat it as completed. Do not repair an incomplete frozen set after review and present it as reviewed. Preserve later material separately as explicitly unreviewed supplemental evidence.

Record the maturity and intended consumer of executable evidence. A design-stage reference checker remains a test oracle unless production promotion is separately approved; passing its cases does not make its structure production implementation.

## 2. Run a real local gate

Before the initial review and after corrections, execute every mechanical rule locally.

For designs, this includes command/state transitions, request/response schemas, approval rules, artifact ownership, fingerprints and loop bounds. For code, this includes focused tests, lint, type checks and existing verification suites.

### New-feature contract selection

Classify a new feature before building its gate. An executable contract is required when the feature introduces state or lifecycle transitions, filesystem writes or destructive operations, security boundaries, concurrent providers or processes, persistence/recovery/migration/compatibility behavior, external APIs or structured request/response contracts, or a false-completion/approval risk. Simpler additive behavior uses ordinary design examples and project-native tests unless one of those risks applies.

Use the lightest executable form that exercises the behavior:

1. The existing project test framework with acceptance cases.
2. Schemas plus table-driven validation examples.
3. CLI or API input/output golden cases.
4. A small reference model only when the preceding forms cannot execute the proposed behavior before implementation.

Record the selected form and why it is proportionate. Prefer data and existing runners over a new framework. If a reference model approaches the proposed implementation's complexity or needs substantial tooling of its own, stop and simplify the design rather than expand the harness.

For a qualifying feature, map every requirement to stable positive and negative case IDs in the initial review package and identify behavior that remains unchecked. Make the mapping executable: reject unknown case IDs, missing requirements and unstated unchecked behavior. Reviewers examine the mapping and case validity, not only the green report. During implementation, execute the same cases against production behavior: directly through ordinary contract tests, or through an independent production adapter when a separate reference model was necessary. The author's model never approves itself.

Supply byte-level inputs verbatim at the boundary under test. Do not synthesize raw responses from already-normalized records when response/record divergence is a risk. Exercise composed flows through response validation, run records, finalization, publication, status and interruption rather than relying only on unit-level cases.

A green result is valid only when:

- Every rule has stable positive and negative case IDs.
- The report records each case ID, expected outcome and observed outcome, including cases not executed.
- Negative cases assert the expected diagnostic and validation stage. An unrelated exception, earlier guard or nonzero exit is not a passing substitute.
- Positive controls prove that mutated input reaches the rule under test rather than being rejected by an unrelated path.
- Decisions derive from real inputs and artifacts, not precomputed booleans such as `approval_eligible=true` or `analysis_complete=false`.
- Every unexecuted rule is explicitly listed as unchecked.
- Contract data and production behavior execute the same cases and compare per-case outcomes; prose is not a second normative source.
- Provider-free claims are tested with provider imports, executables and configuration unavailable, or explicitly remain unchecked.

Green means **all registered discriminating cases passed**. It does not independently mean approved. Case and test totals are informational; convergence is judged by reproduced root causes closed without compatibility or false-green regressions.

## 3. Run one initial full review

Run fresh Kimi, Codex and Claude reviewers over the identical frozen snapshot and local evidence. The author's provider participates; a fresh context is independent context, not independent model provenance.

All three review the architecture, contracts/implementation and checker/test validity. An author-written harness is not independent evidence for the author's assumptions.

### Provider launch preflight

Use the existing scripted backend rather than hand-assembled provider arguments. Before launching, validate the request, executable/configuration prerequisites, output destinations and all provider deadlines. Preserve the exact provider arguments and environment assumptions with the run evidence.

Use each backend's activity semantics and defaults. Do not add an idle timeout where output arrives only at process completion; Claude review therefore uses its total timeout with no idle override. Where an idle signal exists, it must measure actual provider activity rather than an unrelated file.

When an outer supervisor wraps a provider, require:

```text
outer timeout > provider total timeout + shutdown grace + reporting margin
```

Record all four values. Equal or smaller outer deadlines are configuration errors because they can erase the provider's diagnostic and cleanup. Investigate every failed slot before acting. Permit only the hard-bounded exact-fingerprint resume after correcting the launch cause; never blindly rerun or silently substitute a different subject.

Run reviewers against immutable staged evidence and direct their outputs outside the reviewed live checkout, using an isolated worktree or snapshot when the backend requires a repository working directory. If provider isolation requires rewriting a repository or output path in the request, generate every variant before launch and give each variant its own manifest containing the base-manifest digest and the exact rewritten-request digest. Preflight every provider variant after all byte transformations; the base request digest alone does not authenticate a rewritten request. If the current backend cannot provide that isolation, complete all orchestrator evidence writes before launch and defer further writes until every provider stops. Record concurrent user or external changes as context; do not attribute them to a reviewer.

## 4. Aggregate and run quorum before editing

Group findings by root cause rather than counting reports. Rank them by workflow effect:

1. Impossible happy path or unreachable required command.
2. Damage or incompatibility with existing workflows.
3. False completion or approval.
4. Unbounded or provider-wasting behavior.
5. Edge cases, maintenance and editorial improvements.

For every finding, distinguish:

- **Mechanical:** verify with a concrete local input and expected result.
- **Corroborated:** multiple providers agree; this confirms shared concern, not automatic truth.
- **Judgment:** preserve dissent and do not dismiss through severity voting, finding-count reduction or targeted absence.

Known open observed-failure incidents remain visible implementation blockers but are not repeatedly reported as new findings.

Each accepted finding requires a concrete trigger, minimal correction and discriminating regression case. Reject or defer changes that lack those elements.

## 5. Apply one correction pass

Change only the confirmed root causes and their directly affected contracts/tests. Use minimal diffs; do not broadly rewrite unrelated sections or combine editorial work with core corrections.

For every accepted root cause, in order:

1. Preserve a real pre-fix input and observed failure. If it cannot be reproduced, stop and resolve the finding's factual basis before editing.
2. Read the existing grammar, schema, artifact writers and compatibility examples that own the behavior. Reuse the established contract instead of inventing a parallel validator or sentinel.
3. Add a discriminating regression case that fails for the stated reason and asserts the expected branch or diagnostic. Merely registering a case ID is not evidence.
4. Apply the minimal correction and demonstrate that the same case now passes for the stated reason.
5. Replay the complete local gate, including valid existing inputs and compatibility cases, and preserve before/after identities and per-case outcomes.

A correction that cannot satisfy this sequence is incomplete. If it introduces a core contradiction, false-approval path, unbounded path or new mechanism, stop and analyze the process instead of immediately launching another review.

After the correction gate, reassess contract proportionality. If the reference model or supporting tooling grew substantially, added a second implementation, or exceeded the complexity needed to discriminate the corrected rules, simplify before choosing a verification route. Do not treat a green but overgrown correction as ready for review.

## 6. Choose at most one verification route

- **No verification review:** every correction is mechanical, all changed rules have passing positive/negative executable cases, no core rule was changed or remains unchecked, and no judgment finding is unresolved. Request user approval based on the corrected artifact and local evidence; do not implement automatically.
- **Targeted non-author review:** required for a localized correction to a core rule, even when the author-written gate is green. Core rules include path/containment safety, provider identity/completion, state/resume, validation compatibility, evidence/fingerprint integrity and loop bounds. Also use this route for localized judgment or provider-specific behavior. Select a capable provider that did not author the disputed decision. Kimi-only review cannot dismiss Kimi-authored judgment; the same rule applies to every provider. For judgment findings, prefer reproducible mechanical evidence when available; it supplements but does not replace independent review of a changed core rule.
- **Full three-provider verification:** architecture, security boundaries, provider roles or shared contracts materially changed, multiple core areas require broader scrutiny, or unresolved judgment requires broader independent context.

Authorization to run the loop includes this single conditional verification. It does not include additional rounds, implementation or a new attempt. The verification examines the correction deltas and their directly affected contracts; a full route additionally checks integration with the whole subject. Neither route is an opportunity to reopen deferred scope without new evidence.

## 7. Stop, analyze and request a user decision

After verification—or directly after correction when no verification is justified—stop every provider and perform local analysis:

- Identify risks closed by executable evidence and those still based on judgment.
- Report correction-introduced regressions and checker/test blind spots.
- Confirm that every corrected root cause has pre-fix red and post-fix green evidence, expected diagnostics, compatibility coverage and per-case outcomes.
- Confirm that the base manifest preflight passed, every provider consumed the same frozen subject identity, and every transformed provider request passed its own post-transformation digest preflight.
- Assess architecture/scope stability and workflow impact rather than relying on finding or test counts.
- Run final findings quorum, preserving unresolved dissent and implementation blockers.
- Recommend approval, a specifically justified user-authorized exception, or drop/rework.

Approval requires all of the following:

1. Every required provider slot has valid completed evidence with matching identity.
2. No current Critical, High or Medium finding remains; Low findings are non-blocking.
3. Every earlier Critical/High/Medium is resolved through authenticated evidence. Recurring, unresolved, omitted or relabeled findings block approval regardless of a later Low severity.
4. Current subject and supporting evidence exactly match the reviewed fingerprint.
5. No unresolved judgment dissent or targeted self-clearing remains.
6. No correction-introduced core regression or unexecuted core rule remains.

Approval is recorded only after explicit user approval. It never starts implementation or advances a phase automatically.

## Hard bounds

Each attempt permits:

- One initial full three-provider review.
- One correction pass.
- At most one conditional verification review.
- One exact-fingerprint resume per failed provider slot within its current round.

There is no automatic third review, background retry, new attempt, implementation or phase advancement. Any exception requires explicit user authorization and a recorded reason; repeated core regressions normally mean simplify or replace the approach rather than continue the loop.

Every final response ends with issue identity, attempt, phase, review route, provider states, local-gate result, blockers, next action and authorization requirement.
