---
name: implement
description: Implement approved design using coder or devops-engineer agent
---

# Implementation Command

Implement the approved design following the chosen agent's expertise.

## Agent Selection

- **coder** (opus): Application code (C++, Go, Python)
- **devops-engineer** (opus): CI/CD, Docker, infrastructure

## Skills Required

- languages/* (language-specific guidelines)
- domains/code-quality (code quality standards)
- domains/testing (testing strategies)
- workflows/regression-test (when the work fixes an observed failure)

## File Overwrite Convention

`/review-code` always writes a **single** file `code-review.md` inside the issue folder, overwriting any prior content. No versioning suffixes.

## Actions

### 0. Read skills for phase context:
   ```
   Read ~/.claude/skills/workflows/complete-workflow/SKILL.md
   Read ~/.claude/skills/domains/code-quality/SKILL.md
   Read ~/.claude/skills/domains/testing/SKILL.md
   ```
   If using devops-engineer agent, also read:
   ```
   Read ~/.claude/skills/domains/devops/SKILL.md
   ```

1. Select appropriate agent based on task type
2. Write code following approved design
2a. **Check for on-device entry point deliverable:** First read `analysis.md ## On-Device Scope`. If scope is YES or YES-UNKNOWN, verify the design doc contains an `**Entry point:**` line — if it does not, abort with a workflow-safety warning: "On-device scope is YES or YES-UNKNOWN but design doc is missing the On-Device Verification section; resolve before implementing." If the section is present, check whether the named script or Makefile target exists on disk:
   ```bash
   # Example (non-exhaustive — adapt to the entry point form named in the design doc):
   test -f scripts/verify-device.sh \
     || grep -q 'verify-device' Makefile \
     || grep -qE 'test-device|verify-device' dev.sh
   ```
   If it does not exist on disk, creating that entry point is a **mandatory deliverable** of this implementation. Pass the On-Device Verification excerpt from the design doc to the coder agent with explicit instruction to implement the entry point covering the documented build/deploy/verify steps. Do not skip or defer this — omitting it will be caught as High in `/review-code`.
3. Include comprehensive unit tests (mandatory):
   - Cover all public API paths
   - Cover edge cases: empty input, null/None, boundary values, error paths
   - **Cover behavioral correctness scenarios** — any path where incorrect runtime behavior is possible (wrong output, silent invalid-input acceptance, liveness violations, security bypass) requires an explicit test. See `~/.claude/skills/domains/testing/SKILL.md` → Behavioral Correctness.
3a. **Regression test for observed failures (mandatory deliverable):**

   ```
   Read ~/.claude/skills/workflows/regression-test/SKILL.md
   ```

   Check the fragment's **What Counts as an Observed Failure** list against this work — do not work from memory of it. If any trigger matches, the fix and its regression test are **one deliverable**:

   - Pass the debugger's **Regression Test** specification verbatim into the coder or devops-engineer agent prompt, with explicit instruction that it is a required deliverable and not a follow-up
   - Write the test **before** the fix, run it red, apply the fix, run it green
   - **Record the outcome in the ledger.** Use the issue-folder path handed over by `/diagnose` or `/ci-debug` if one was given; otherwise resolve it with `~/.claude/skills/workflows/issue-folder-resolve/SKILL.md` — the same path `planning/<goal>/milestone-XX/issues/<NNN-name>/` refers to elsewhere in this file. In `<issue-folder>/observed-failures.md`, **replace** the entry's `**Status:** open` line with `**Status:** covered` (edit in place — a second Status line makes the entry malformed) and fill `**Test:**` and `**Evidence:**`. Create the entry if none exists. The ledger is what `/verify` and the review commands read; an unrecorded fix fails the gate no matter how good the test is.
   - Do not report implementation complete with the fix landed and the test or ledger entry deferred
   - If the failure is genuinely untestable, stop and surface the waiver category to the user for explicit approval — never self-waive and never silently skip

4. Verify build passes after each change
5. Follow language-specific style guides:
   - C++: C++ Core Guidelines
   - Python: PEP 8, Google Python Style Guide
   - Go: Effective Go, Code Review Comments
6. Apply code formatting (clang-format, black, gofmt, etc.)

## Output

Implementation complete with:
- Production code
- Comprehensive unit tests
- Regression test with recorded red/green evidence, when the work fixed an observed failure
- Passing build
- Applied formatting

## Planning State Update (last step before handing off)

After implementation is complete and build passes, update planning state:

**Planning checkpoint** (`issue_folder` = the issue folder of the implemented design, `new_phase = code review ⏳`, `progress_key = implementation`, `progress_line = complete — ready for /review-code`, `escalation = standard`):
```
Read ~/.claude/skills/workflows/planning-checkpoint/SKILL.md
```

## Next Step

**Next step:** Do not auto-invoke `/review-code`. Wait for the user to type `/review-code` or an equivalent explicit directive. Conversational acknowledgements (see Definitions in CLAUDE.md) are NOT authorization — see CLAUDE.md Critical Rules for the two-part test.
