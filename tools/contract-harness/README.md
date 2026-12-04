# Contract Harness

## Purpose

This directory is a **self-authored executable specification of the proposed single-round `agent-flow` design**. It is design-stage evidence and a future test oracle, not production code and not an executable implementation of the review protocol.

The design is `planning/genai-automations/kimi-orchestration/design.md`. The current review procedure is `platforms/kimi/REVIEW-PROTOCOL.md`.

## How the harness was produced

The sequence was:

```text
Kimi wrote design.md
        ↓
Kimi translated selected mechanical rules into:
- rules.json
- cases.json
- request.schema.json
- response.schema.json
        ↓
Kimi wrote check.py as a reference model executing those cases
        ↓
A separate pytest suite checked the reference model's behavior
```

The translation was manual. The harness was not generated from the design, and it is not an independent implementation. Shared authorship means a misunderstanding or omitted case can affect both the design and the harness, so a green harness alone is not approval evidence.

## Relationship to the review protocol

`REVIEW-PROTOCOL.md` is an operative text procedure. It contains no call to this harness, and this harness neither reads nor enforces that protocol.

The actual relationship is:

```text
REVIEW-PROTOCOL.md
    tells Kimi when a local gate is required
                    ↓
An issue-specific review request
    specifies which local commands to run
                    ↓
contract-harness
    checks the proposed agent-flow design
                    ↓
JSON and test output become frozen review evidence
                    ↓
Kimi, Codex and Claude review the design and evidence
```

The protocol is generic across designs and repositories. For another subject, the local gate may instead be project-native tests, compilation, linting or type checking. The command mapping belongs in the issue-specific review request, not in the global protocol.

## Attempt 5 review sequence

1. Kimi wrote the proposed `agent-flow review` and `agent-flow status` design.
2. Kimi created the executable rules, cases, schemas and reference checker.
3. Kimi manually ran the harness and its tests as the design's local gate.
4. The outputs were frozen with the design as review evidence.
5. Kimi, Codex and Claude examined both the design claims and checker validity, including whether negative cases failed for the stated reason.
6. Findings led to one bounded correction of the design and harness, followed by another local gate and the authorized verification route.
7. The protocol's hard bound stopped the process. The harness did not enforce that bound.

## What the harness does

`check.py` loads `cases.json` and `rules.json`, executes reference checks and reports case outcomes. The cases make selected design claims concrete—for example, duplicate provider records must not produce a completed review, and unsafe artifact paths must be refused.

The pytest suite separately exercises checker behavior, including real filesystem boundaries in tests tagged `integration`.

## What the harness does not do

The harness does not:

- Read or validate `REVIEW-PROTOCOL.md`.
- Launch Kimi, Codex or Claude reviews.
- Run the proposed neutral `agent-flow review` command.
- Execute production `agent_flow` behavior.
- Aggregate findings or perform quorum.
- Enforce review-round limits.
- Approve a design or implementation.

The proposed neutral review command is not implemented by this harness.

## Run locally

From the repository root:

```bash
.venv/bin/python tools/contract-harness/check.py
.venv/bin/pytest -q -p no:cacheprovider tools/contract-harness/tests -m 'not integration'
.venv/bin/pytest -q -p no:cacheprovider tools/contract-harness/tests -m integration
.venv/bin/black --check tools/contract-harness/check.py tools/contract-harness/tests/test_check.py
```

Green output means the registered checks passed. It does not establish that every design rule was translated, that the cases are discriminating, or that the design is approved.

## Intended implementation role

After explicit design approval, preserve the corrected harness as the frozen test oracle during implementation:

```text
Frozen cases ──→ reference harness
             └─→ independently written production adapter
                      ↓
             compare case IDs and outcomes
```

Production behavior belongs in normal `agent_flow` modules. The production adapter must execute the same cases without importing or copying the checker's reference algorithms, and packaged JSON must match the frozen bytes.

Refactoring or reducing the harness is a separately reviewed cleanup after production conformance passes. Protocol enforcement would require separate tooling; this harness is not that tooling.
