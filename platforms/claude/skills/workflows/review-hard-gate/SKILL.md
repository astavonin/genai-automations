---
name: review-hard-gate
description: Shared fragment — HARD GATE block that must appear before launching the three §3 provider slots. All three go out in one message; the gate exists because a partial launch reads as a complete round. No caller parameters.
allowed-tools: Bash
compatibility: claude-code
metadata:
  version: 2.0.0
  category: workflows
  tags: [workflow, review, gate, agents]
---

# Review Hard Gate — Shared Fragment

Mandatory gate block that prevents sending the launch message until all three §3 provider slots are present in it. The failure it exists to stop: launching the Claude slot before the Codex and Kimi invocations are ready, which produces a one-provider round that §4 cannot classify and §6 condition 1 catches only at the end, after the survivor has been paid for.

No caller parameters. Every `/review*` command passes the same three slots, because the agent cap fixes the review stage at three differentiated by provider. Test quality, the subtraction question, and the gate's own validity are items *inside* each provider prompt — see `~/.claude/skills/workflows/review-output-format/SKILL.md` → Provider Prompt — Required Checks — never additional agents.

## Before the launch message

Run the protocol's §2 "Gate the harness, not only the subject" — dry-validate each invocation, clear every stale per-provider result and exit-code file. Both rules and the per-provider constraint table live there; do not restate them here.

```bash
codex-flow review --help 2>&1 | grep -qE '^\s+--output\b' && echo "UNEXPECTED: codex-flow grew --output" || echo "codex-flow: no --output, as pinned"
command -v kimi-flow >/dev/null || echo "BLOCKER: kimi-flow not on PATH"
```

**Parse the request before either path-resolving slot sees it, and chain the check to the launch with `&&` rather than running it as a separate step.** The parser surfaces one violation per run, so an unchained check costs a round-trip per rule; chained, a malformed request cannot reach a provider at all and the habit needs no discipline to hold. The Codex and Kimi slots read one request document, so one parse covers both:

```bash
python3 -c "
import sys; sys.path.insert(0,'$HOME/projects/genai-automations/tools/agent-flow')
from pathlib import Path
from agent_flow.markdown_parser import parse_review_request
r = parse_review_request(Path('<abs-path-to-request>'))
print(f'PASS requirements={len(r.requirements)} constraints={len(r.constraints)} focus={len(r.review_focus)}')
" && <the provider invocation>
```

**Read the printed counts, not just `PASS`.** A rejected request is the loud failure; an under-collected one is the quiet one — a section can parse to fewer items than it visibly contains, and the providers then grade against a requirement list shorter than the one you wrote. Compare each count against the document before launching.

**A slot that fails to launch is a defect in the request or the invocation — fix it and relaunch that slot in the same turn.** It is not a `✗ not run` row for the report: §3's launch-rejected row says "fix and relaunch that slot; the other slots' results stand", and completed siblings are reused rather than re-run, so a repaired slot rejoins the round under the same fingerprint. Reserve `not run` for a provider that is genuinely unavailable — no auth, no binary, a permanent provider-side refusal — never for a document you can edit.

## Gate Block to Include (verbatim, before the launch step)

> **🚫 HARD GATE — do not send this message until ALL THREE conditions are met:**
> 1. The Claude slot's Agent call is present in this message.
> 2. The `codex-flow` Bash call (`run_in_background: true`) is present in this message.
> 3. The `kimi-flow` Bash call (`run_in_background: true`) is present in this message.
>
> **No justification overrides this gate.** If any provider cannot launch, do not send the others — surface the blocker first and fix that slot. Two providers are the floor; below that the round is void, so a slot you know will fail is a blocker now, not a `not run` annotation later.

**Where the Kimi review lands.** All three slots read one request document with one `Output File`, but they do not collide: `agent_flow/backends/kimi/runner.py` → `default_review_output()` rewrites `codex`→`kimi` in that path's stem, or appends `.kimi` where the name carries no `codex`. So a request writing `codex-review.md` yields `kimi-review.md` beside it. Read the Kimi slot's findings there, and add that derived name to the command's intermediate-deletion `rm -f` list — no `--output` override is needed, though `kimi-flow review` accepts one and `codex-flow review` does not.

**One tracked background task per provider, never one call spawning subshells** — §2's rule, and what makes a missing slot visible instead of silent.

A launch is not a run. The completion notification's exit code is the authority for every slot; §3's Codex-failure handler covers the rest.
