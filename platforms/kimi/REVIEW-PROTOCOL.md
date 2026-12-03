# Two-Stage Contract-Gated Review Protocol

This is the selected review algorithm for Kimi-led design and code work. It supersedes earlier prose-only and automatic two-full-round loops. Its purpose is verified behavior with bounded provider cost, not repeated document revision.

## Algorithm

```text
Freeze the exact subject and supporting-evidence snapshot
        ↓
Run the local executable gate
        ↓
Initial fresh Kimi + Codex + Claude review
        ↓
Aggregate by root cause and run findings quorum
        ↓
One minimal correction pass with discriminating regression cases
        ↓
Run the complete local executable gate again
        ↓
Choose one: no verification | targeted non-author review | full three-provider verification
        ↓
Stop all providers → local analysis → explicit user decision
```

The same algorithm applies to design and code. Design evidence includes contracts, schemas and executable examples; code evidence includes source, tests and verification output.

## 1. Preserve attempts and evidence

Each attempt receives an increasing number and an entry in `DESIGN-ATTEMPTS.md`. Preserve its design, contracts, local-check evidence, requests and provider results under unique attempt/round/run/provider paths. Never overwrite a review or reconstruct missing evidence from memory.

A dropped design may supply accepted architecture and lessons, but is not an implementation authority. A new attempt requires explicit user authorization.

## 2. Run a real local gate

Before the initial review and after corrections, execute every mechanical rule locally.

For designs, this includes command/state transitions, request/response schemas, approval rules, artifact ownership, fingerprints and loop bounds. For code, this includes focused tests, lint, type checks and existing verification suites.

A green result is valid only when:

- Every rule has stable positive and negative case IDs.
- The report records the case IDs that actually executed.
- Decisions derive from real inputs and artifacts, not precomputed booleans such as `approval_eligible=true` or `analysis_complete=false`.
- Every unexecuted rule is explicitly listed as unchecked.
- Contract data and production behavior execute the same cases; prose is not a second normative source.
- Provider-free claims are tested with provider imports, executables and configuration unavailable, or explicitly remain unchecked.

Green means **all registered discriminating cases passed**. It does not independently mean approved.

## 3. Run one initial full review

Run fresh Kimi, Codex and Claude reviewers over the identical frozen snapshot and local evidence. The author's provider participates; a fresh context is independent context, not independent model provenance.

All three review the architecture, contracts/implementation and checker/test validity. An author-written harness is not independent evidence for the author's assumptions.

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

Run the complete local gate afterward and preserve before/after identities and outputs. If the correction introduces a core contradiction, false-approval path, unbounded path or new mechanism, stop and analyze the process instead of immediately launching another review.

## 6. Choose at most one verification route

- **No verification review:** every correction is mechanical, all changed rules have passing positive/negative executable cases, no core rule remains unchecked, and no judgment finding is unresolved. Request user approval based on the corrected artifact and local evidence; do not implement automatically.
- **Targeted non-author review:** localized judgment or provider-specific behavior needs scrutiny. Select a capable provider that did not author the disputed decision. Kimi-only review cannot dismiss Kimi-authored judgment; the same rule applies to every provider. Use reproducible mechanical evidence instead when available.
- **Full three-provider verification:** architecture, security boundaries, provider roles or shared contracts materially changed, or unresolved judgment requires broader independent context.

Authorization to run the loop includes this single conditional verification. It does not include additional rounds, implementation or a new attempt.

## 7. Stop, analyze and request a user decision

After verification—or directly after correction when no verification is justified—stop every provider and perform local analysis:

- Identify risks closed by executable evidence and those still based on judgment.
- Report correction-introduced regressions and checker/test blind spots.
- Assess architecture/scope stability rather than relying on finding counts.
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
