# Analysis — Usage and token accounting per task

**Status:** Dropped 2026-12-16 by user decision — retained as the measurement and the reasoning, not as live work. `## Project Fit` was never marked; the stream closed before the decision was taken. One exception: `## Usage tracking log` was opened 2026-12-18 by user decision and is live.

## Overview

The question was whether each subagent's purpose can be matched to its token consumption. It can, from data already on disk, with no instrumentation added. Claude Code writes a per-subagent transcript and a per-subagent metadata file for every `Agent` call, and the metadata carries the agent type. The table below is a measurement, not a projection: it aggregates all 1,578 subagent transcripts across all 36 project directories under `~/.claude/projects/`.

| agentType | agents | weighted | share | mean/agent |
|---|---:|---:|---:|---:|
| `reviewer` | 1016 | 1128.3M | 43.5% | 1.11M |
| `architecture-research-planner` | 217 | 648.5M | 25.0% | 2.99M |
| `coder` | 68 | 610.8M | 23.6% | 8.98M |
| `Explore` | 215 | 86.0M | 3.3% | 0.40M |
| `devops-engineer` | 15 | 70.6M | 2.7% | 4.71M |
| `general-purpose` | 35 | 24.8M | 1.0% | 0.71M |
| `writer` | 4 | 8.3M | 0.3% | 2.07M |
| `fork` | 1 | 7.3M | 0.3% | 7.32M |
| `debugger` | 4 | 5.8M | 0.2% | 1.45M |
| `claude-code-guide` | 2 | 1.3M | 0.1% | 0.67M |
| `web-fetch` | 1 | 0.3M | 0.0% | 0.33M |

Weighted units are input-token equivalents at cache-read 0.1x, cache-write 1.25x, output 5x — ratios chosen to make 15 billion cache reads comparable to 60 million output tokens, not prices. Raw components for the same population: 59,847,782 output, 637,160,275 cache-write, 14,946,006,294 cache-read, across 82,936 subagent turns. Zero of the 1,578 agents lack usage data.

**The subagent gap does not exist.** `~/.claude/projects/<slug>/<session-id>/subagents/agent-<id>.jsonl` carries `message.usage` and `message.model` per turn, and its paired `agent-<id>.meta.json` carries `agentType`, `description`, `toolUseId` and `spawnDepth` on all 1,578 files. The absence of `isSidechain` and the absence of token fields on the `Agent` tool result are both true and both irrelevant — neither is where the data lives. Claude Code's own documentation names this store: the `SubagentStop` hook receives `agent_transcript_path`, described as "the subagent's own transcript stored in a nested `subagents/` folder" (`https://code.claude.com/docs/en/hooks.md`).

## Codebase analysis

### In-session subagent usage

Four fields are present on every one of the 1,578 metadata files: `agentType`, `description`, `toolUseId`, `spawnDepth`. `model` is present on 639 of 1,578 (40.5%), and the gap closes from the transcript itself — `message.model` was present on 200 of 200 sampled subagent transcripts, resolving to `claude-opus-5` (180), `claude-sonnet-5` (17), `claude-sonnet-5-5` (2), `claude-haiku-5-5` (1).

`toolUseId` is the join key back to the main session transcript. Tested against the current session: 64 `Agent` tool_use calls in `<session-id>.jsonl`, 73 metadata files, 64 of 64 calls matched, zero calls without a metadata file. The 9 unmatched metadata files are all `spawnDepth: 2` and all carry `parentAgentId`, so their parent is another agent rather than the main session. Across all project directories, `spawnDepth` is 1 on 1,536 files and 2 on 42, and `parentAgentId` is present on exactly 42 — the parent link exists wherever the depth requires it.

The correlation is written by Claude Code, not reconstructed by the reader. `subagents/*.meta.json` keyed by `toolUseId` needs no log discovery, no cursor arithmetic and no containment validation — the three steps a provider-log route requires, and the three that `planning/genai-automations/kimi-orchestration/design-rejected-r15.md` → §5.6 specifies for subagent discovery over "all contained `agents/*/wire.jsonl` logs".

The stage handle the orchestrator measured is sticky, and the metadata repairs it. One joined record in the current session reads stage `refresh` against `agentType: reviewer`, `description: "Claude slot — request provenance review"`. The stage pointer is wrong and the description is right.

Purpose resolves at two granularities with different reliability. `agentType` is a fixed enumeration and exact. Sub-role within an agent type is free prose: 1,016 `reviewer` agents carry 936 distinct `description` strings, and keyword bucketing for adjudication leaves 350 of 1,016 unclassified. The user's four categories therefore map unevenly — research, implementation and review separate cleanly by `agentType`, while adjudication runs as `agentType: reviewer` and separates only by the joined command or by heuristics over prose.

Main-session and subagent cost split 3070.0M to 2591.3M weighted across all 36 project directories (107 main transcripts, 1,578 subagent transcripts), making subagents 45.8% of measured cost. For the current session alone the split is 303.7M to 149.2M, or 32.9%.

## Where usage data exists and where it is lost

```mermaid
flowchart TB
    subgraph InSession["In-session subagent usage"]
        direction TB
        Main["Main session turn<br/>stage handle: invokedSkill / commandRun"]
        AgentCall["Agent tool_use<br/>id = toolu_...<br/>subagent_type"]
        AgentRun["Subagent turns<br/>opus / sonnet / haiku"]
        MainT[("projects/SLUG/SESSION.jsonl<br/>message.usage per turn<br/>RECORDED")]
        SubT[("SESSION/subagents/agent-ID.jsonl<br/>message.usage + message.model per turn<br/>RECORDED — 1578 files, 0 without usage")]
        Meta[("SESSION/subagents/agent-ID.meta.json<br/>agentType, description, toolUseId, spawnDepth<br/>RECORDED — 1578 of 1578")]
        Hook["PostToolUse matcher Agent<br/>tool_response.usage = final request only<br/>LOST for background launches"]
        Otel["claude_code.token.usage<br/>query_source=subagent<br/>agent.name=custom for user-defined agents<br/>PURPOSE LOST"]
        Sweep["cleanupPeriodDays default 30<br/>deletes SESSION.jsonl and subagents/<br/>LOSS ON A TIMER"]
    end

    Main --> AgentCall --> AgentRun
    Main -.writes.-> MainT
    AgentRun -.writes.-> SubT
    AgentCall -.writes.-> Meta
    Meta -. toolUseId joins .-> MainT
    Meta -. filename joins .-> SubT
    AgentCall --> Hook
    AgentRun --> Otel
    MainT --> Sweep
    SubT --> Sweep

    classDef kept fill:#1b5e20,stroke:#a5d6a7,color:#ffffff
    classDef lost fill:#7f1d1d,stroke:#fca5a5,color:#ffffff
    classDef partial fill:#78350f,stroke:#fcd34d,color:#ffffff
    class MainT,SubT,Meta kept
    class Otel lost
    class Hook,Sweep partial
```

Green is recorded and readable today. Red is recorded without the attribute that answers the question. Amber degrades under a condition stated on the node.

The join that answers the user's question, with the figures each step was tested against:

```mermaid
sequenceDiagram
    autonumber
    participant Agg as Aggregator (does not exist yet)
    participant MainT as SESSION.jsonl
    participant Meta as subagents/agent-ID.meta.json
    participant SubT as subagents/agent-ID.jsonl

    Agg->>MainT: scan records for Agent tool_use blocks
    MainT-->>Agg: tool_use id plus sticky stage handle
    Note over MainT: stage handle is sticky, so a follow-on turn<br/>is charged to whatever command ran last
    Agg->>Meta: read every meta in this session
    Meta-->>Agg: agentType, description, toolUseId, spawnDepth
    Note over Meta: description repairs the sticky stage<br/>Claude slot code review under stage refresh
    Agg->>Agg: join on toolUseId, 64 of 64 matched in this session
    Agg->>Meta: for spawnDepth 2, read parentAgentId
    Meta-->>Agg: parent agent id, 42 of 42 depth-2 agents carry it
    Agg->>SubT: open the paired transcript by filename
    SubT-->>Agg: message.usage and message.model per turn
    Agg->>Agg: sum per agentType, 1578 agents, 0 missing usage
```

## Integration points

### Transcript store

`~/.claude/projects/` holds 36 project directories, 1,674 JSONL files and 1.6 GB. Cross-session aggregation over all of it is one directory walk and needs no index. Two constraints apply.

Retention deletes it. Claude Code's documentation gives the setting as `cleanupPeriodDays`, default 30 days, minimum 1, covering `projects/<project>/<session>.jsonl` and `projects/<project>/<session>/subagents/`, which is removed with its parent transcript (`https://code.claude.com/docs/en/claude-directory.md`). The setting is absent from both `platforms/claude/settings.json` and `~/.claude/settings.json`, so the default governs. The measured tree disagrees with the default: the oldest surviving subagent transcript has an mtime of 2026-09-18, 89 days before this analysis. Whichever explanation holds, retention is a correctness hazard for any accounting that reads history rather than capturing it.

The format is documented as unstable. "The entry format is internal to Claude Code and changes between versions, so scripts that parse these files directly can break on any release. To build on session data, use `/export` or the script interfaces instead." (`https://code.claude.com/docs/en/sessions.md`). Every number in this analysis was produced by parsing these files directly, so the measurement is sound and a tool built the same way carries release risk.

### Hooks

Both `platforms/claude/settings.json` and `~/.claude/settings.json` configure exactly two hook events: `PostToolUse` with `matcher: "Bash"` guarded by `if: "Bash(projctl create*)"`, and `PostCompact`. Neither file has an `env` block, so no telemetry variable is set. A `PostToolUse` entry with `matcher: "Agent"` is an additive edit to a block that already exists.

What such a hook receives is documented and insufficient here. `tool_response` for an `Agent` call carries `totalTokens` and a `usage` object with `input_tokens`, `output_tokens`, `cache_creation_input_tokens` and `cache_read_input_tokens` — scoped to the subagent's final API request, described as "not a total across the whole run". For background launches the tool returns when the task moves to the background, and "`tool_response` carries no usage fields" (`https://code.claude.com/docs/en/hooks.md`). This repo launches agents in the background: the sampled metadata records `"requestShape":"background"`. A `PostToolUse` hook on `Agent` would therefore record the handoff and no usage at all for the launches that matter.

`SubagentStop` fires when a subagent finishes and receives `agent_id`, `agent_type`, `agent_transcript_path` and `last_assistant_message` beyond the common fields. No usage fields are documented on it. Its value is the pointer: it names the transcript at the moment the agent ends, before any sweep.

### OpenTelemetry

Export is gated behind `CLAUDE_CODE_ENABLE_TELEMETRY=1` with `OTEL_METRICS_EXPORTER` accepting `otlp`, `prometheus`, `console` or `none`. The counter is `claude_code.token.usage`, with attributes including `type` (`input`, `output`, `cacheRead`, `cacheCreation`), `model`, `speed`, `effort`, `agent.name`, `skill.name`, and `query_source`, whose values are `main`, `subagent`, `auxiliary`, `plugin_model_complete` and `plugin_model_classify` (`https://code.claude.com/docs/en/monitoring-usage.md`).

`query_source` separates subagent from main. `agent.name` does not separate purpose for this repo: "Built-in agent names and agents from official-marketplace plugins appear verbatim. Other user-defined agent names are replaced with `"custom"`." Every agent this repo defines — `reviewer`, `architecture-research-planner`, `coder`, `devops-engineer`, `debugger`, `writer` — is user-defined, so all six collapse to one label and the 43.5%/25.0%/23.6% split in the Overview becomes a single undifferentiated bucket. `agent_id` and `parent_agent_id` are "never attached to metrics because they would cause unbounded cardinality", so the join key is absent from the metric too.

The events stream is richer. `subagent_completed` carries `agent_type`, `is_built_in`, `is_async`, `total_tokens`, `total_tool_uses`, `duration_ms`, `model` and `final_model`, and its `total_tokens` is again "the token footprint of the subagent's final API request… Not a sum across the run", with the documentation directing rollups to "the token counter and cost counter filtered to `query_source` `"subagent"`" — the counter whose `agent.name` is `custom`. `api_request` events carry `agent.name`, `query_source`, `agent_id` and `parent_agent_id` together, so full-fidelity per-agent attribution exists on the log stream and not on the metric stream.

No file exporter is documented; `console` is the only local sink named. A settings constraint also applies: "A telemetry export variable in an `env` block doesn't take effect from project or local settings either, apart from a few off values." (`https://code.claude.com/docs/en/settings.md`).

These facts come from fetched documentation pages rather than from a local run. The repo has never had telemetry enabled, so none of it is verified against this machine.

## Dependency analysis

| Consumer | Depends on | Breaks when |
|---|---|---|
| purpose-to-token aggregation | `subagents/*.meta.json` field names, `message.usage` field names | Claude Code changes an internal format, per its own documentation |
| cross-session history | `~/.claude/projects/` retention | `cleanupPeriodDays` sweeps, default 30 days |
| stage-level attribution | `invokedSkill` / `commandRun` / `attributionSkill` | the sticky pointer mis-attributes follow-on turns; `description` and the `toolUseId` join are the repair |
| nested agent attribution | `spawnDepth`, `parentAgentId` | present on 42 of 42 depth-2 agents today; untested beyond depth 2 |
| model-level cost | `message.model` in the transcript | `meta.json` `model` is absent on 59.5% of files, so the transcript is the authority |
| OTel per-purpose rollup | `agent.name` on `claude_code.token.usage` | already broken for this repo: user-defined agents collapse to `custom` |

Nothing in this repo currently depends on any usage data, so there is no existing consumer to keep compatible.

## What each path would cost

| Path | What it buys | What it costs | What it cannot do |
|---|---|---|---|
| Read-only aggregator over `~/.claude/projects/` | exact purpose-to-token attribution across all history on disk, retroactively, including the tables in this document | one reader module plus a console script; no config change, no hook | breaks on an internal format change; bounded by retention |
| `SubagentStop` hook archiving `agent_transcript_path` | durability past the retention sweep; a capture rather than a scrape | one hook entry in an existing `PostToolUse`-shaped block, one script, and a store to write into | still a transcript parser; adds a per-agent process launch |
| `PostToolUse` hook on `Agent` | records the handoff: purpose, prompt size, model | one hook entry | no usage for background launches, which is how this repo launches agents; final-request-only otherwise |
| OTel metrics export | provider-maintained pipeline, no parsing | one `env` block plus a collector to run | `agent.name` is `custom` for every agent this repo defines, so purpose is lost at the exact granularity asked for |
| OTel logs export | `api_request` carries `agent.name`, `query_source`, `agent_id` and `parent_agent_id` together | a collector, a log sink, and a consumer for the event stream | unverified on this machine; `agent.name` collapse applies to the event attribute as well |

## The `review-cost-reduction` claim

`planning/genai-automations/review-cost-reduction/status.md` was dropped by user decision 2026-12-11, retained "as the measurement and the reasoning, not as live work". Its hinge sentence is "The agent-count half of the goal is met; the token-weight half is not." Its benefit claims rest on agent counts (17–25 Opus agents per `/review-code`, 50–75 per fix loop) and config word counts (29,447 words of transitive config per `/review-mr`), with "Measurement says the fan-out is ~95% of it."

Per-task accounting converts those assertions into measurements, and the first conversion already disagrees. `reviewer` agents are 43.5% of subagent weighted cost and 19.9% of all measured cost once the 3070.0M main-session total is included. Against a claim that the review fan-out is ~95% of what remains on the Claude plan, 19.9% of measured weighted cost is a different number, and the gap is the main session, which no agent count captures. The per-agent means price the fan-out directly: a `reviewer` agent averages 1.11M weighted, so 17–25 of them cost 18.9M to 27.8M, against a `coder` agent at 8.98M and an `architecture-research-planner` agent at 2.99M. An agent count treats those as equal units and they differ by 8x.

`planning/genai-automations/kimi-orchestration/DESIGN-TREND.md` states the same gap from the other side: "**Cost:** full review routes and successful provider calls. This is a count, not token cost; comparable historical token measurements are unavailable." That claim was true when written and is false against the store this analysis read — the Attempt 1–7 sessions fall inside `~/.claude/projects/` if they survive retention, and the subagent transcripts they produced carry per-turn usage.

What the verification is worth now is a separate question from whether it is possible. The stream is dropped, the loop deletion already shipped in `86bc8d5`, and the three v2 commands that would have delivered the token-weight half were never started. Measurement would grade a shipped change and reprice a dropped plan. It would not resurrect the plan.

## Where such a tool would live

`tools/docgate` publishes three console scripts, all of which read Markdown in the repo and emit metrics about it. `tools/agent-flow` publishes four, all of which invoke providers and manage workflow state.

The candidate work fits neither tool cleanly. It reads Anthropic's private session store, which `docgate` does not do and `agent-flow` does not do. Against `docgate` the shape matches — a read-only measurement tool emitting counts, which is what all three of its scripts are — and the subject does not, since `docgate` reads repository Markdown and this reads `~/.claude/projects/`. Against `agent-flow` the subject is closer, since `agent_flow` already resolves a state home and already knows about Claude sessions, and the shape is wrong, since every `agent_flow` entry point invokes a provider and this one invokes nothing.

The repo's own `CLAUDE.md` describes itself as "Config backup repo for Claude, Codex, and Kimi platforms" plus tools that support the workflow. A reader over the Claude session store supports the workflow and backs up nothing. A fourth tool is the honest home on shape grounds and the expensive one on count grounds, since it adds a package, a test suite and an install step to a repo that already carries three.

## Open questions

- Is the verification of `review-cost-reduction`'s token-weight claim wanted now that the stream is dropped, or is the measurement only interesting for future decisions?
- Which retention posture is intended — accept the 30-day default and measure only recent history, set `cleanupPeriodDays` higher, or archive transcripts out from under the sweep via `SubagentStop`?
- The measured tree contradicts the documented 30-day default, with transcripts surviving 89 days under an unset setting. Resolving that changes which retention posture is needed.
- Does "scripts that parse these files directly can break on any release" disqualify a transcript reader, given every figure in this document came from doing exactly that?
- The purpose axis is `agentType`, which puts code review, design review, MR review and `/fix-mr` adjudication in one `reviewer` bucket. Is command-level separation via the joined stage handle sufficient, given the sticky-pointer defect, or is a per-call purpose tag wanted?

## Prior Context

token usage consumption per task subagent attribution telemetry
--related: not passed
40 of 6640 shown

| score | tier | repo | path | heading |
|---|---|---|---|---|
| 9.23 | failure | genai-automations | planning/genai-automations/kimi-orchestration/reviews/005/local-acceptance/observed-failures.md | Observed Failures — Kimi Orchestration Design › 2026-12-02 Headless Kimi review launched with an incomplete dedicated home |
| 9.23 | failure | genai-automations | planning/genai-automations/kimi-orchestration/reviews/005/implementation-r4/correction/snapshot/observed-failures.md | Observed Failures — Kimi Orchestration Design › 2026-12-02 Headless Kimi review launched with an incomplete dedicated home |
| 9.23 | failure | genai-automations | planning/genai-automations/kimi-orchestration/reviews/005/implementation-r4/snapshot/observed-failures.md | Observed Failures — Kimi Orchestration Design › 2026-12-02 Headless Kimi review launched with an incomplete dedicated home |
| 9.23 | failure | genai-automations | planning/genai-automations/kimi-orchestration/reviews/006/correction/snapshot/observed-failures.md | Observed Failures — Kimi Orchestration Design › 2026-12-02 Headless Kimi review launched with an incomplete dedicated home |
| 9.23 | failure | genai-automations | planning/genai-automations/kimi-orchestration/reviews/006/initial/snapshot/observed-failures.md | Observed Failures — Kimi Orchestration Design › 2026-12-02 Headless Kimi review launched with an incomplete dedicated home |
| 9.23 | failure | genai-automations | planning/genai-automations/kimi-orchestration/reviews/007/correction/snapshot/observed-failures.md | Observed Failures — Kimi Orchestration Design › 2026-12-02 Headless Kimi review launched with an incomplete dedicated home |
| 9.23 | failure | genai-automations | planning/genai-automations/kimi-orchestration/reviews/007/initial/snapshot/observed-failures.md | Observed Failures — Kimi Orchestration Design › 2026-12-02 Headless Kimi review launched with an incomplete dedicated home |
| 9.23 | failure | genai-automations | planning/genai-automations/kimi-orchestration/reviews/007/preflight-rehearsal/snapshot/observed-failures.md | Observed Failures — Kimi Orchestration Design › 2026-12-02 Headless Kimi review launched with an incomplete dedicated home |
| 25.7 | untyped | genai-automations | planning/genai-automations/kimi-command-wrappers/round-reviews/run-40fa35dd-754f-4d05-8bce-221dd087a915/evidence/working-tree/platforms/claude/commands/complete.md | Completion Command › Usage Pattern |
| 25.7 | untyped | genai-automations | planning/genai-automations/kimi-command-wrappers/round-reviews/run-87aa3578-df91-48e1-a14e-bce2d73c394e/evidence/working-tree/platforms/claude/commands/complete.md | Completion Command › Usage Pattern |
| 25.7 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/round-reviews/run-058143c1-6d04-4c95-bc91-0cd1a660f728/evidence/working-tree/platforms/claude/commands/complete.md | Completion Command › Usage Pattern |
| 25.7 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/round-reviews/run-12edfe47-b27b-4913-a9e0-0b57c56b2971/evidence/working-tree/platforms/claude/commands/complete.md | Completion Command › Usage Pattern |
| 25.7 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/round-reviews/run-4ffb99d8-3dfc-4767-b0c5-18d6aa1dae5a/evidence/working-tree/platforms/claude/commands/complete.md | Completion Command › Usage Pattern |
| 25.7 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/round-reviews/run-eaba19cd-72b5-4c10-96ad-fa6873dc2547/evidence/working-tree/platforms/claude/commands/complete.md | Completion Command › Usage Pattern |
| 25.7 | untyped | genai-automations | planning/genai-automations/kimi-research-design-commands/reviews/001/complete-run/evidence/working-tree/platforms/claude/commands/complete.md | Completion Command › Usage Pattern |
| 25.7 | untyped | genai-automations | planning/genai-automations/kimi-research-design-commands/reviews/001/verification-run/evidence/working-tree/platforms/claude/commands/complete.md | Completion Command › Usage Pattern |
| 25.7 | untyped | genai-automations | planning/genai-automations/kimi-research-design-commands/round-reviews/run-9705e438-3595-47bf-b7e4-8b919ac2c812/evidence/working-tree/platforms/claude/commands/complete.md | Completion Command › Usage Pattern |
| 24.9 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/design-rejected-r15.md | Design — Kimi Orchestration and Adaptive Review › 5. Detailed Design › 5.6 Usage measurement |
| 23.4 | untyped | genai-automations | planning/drafts/llm-development-process.md | LLM-Assisted Development Process: A Practical Approach › 11. Critical Rules and Why They Exist › Rule 5: Always Declare Agent Usage |
| 19.2 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/attempts/003-immutable-snapshots/reviews/round-1/claude.md | Review Output › Findings By Severity › Medium: Snapshot mutation attribution is undefined for a snapshot shared by three slots |
| 18.6 | alternative | genai-automations | planning/genai-automations/spec-verify/design.md | Design — Mechanical verification of an appendix spec's fact contract › 7. Trade-offs and Alternatives › Token source › Option C — every recorded output line must appear in the fresh output |
| 18 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/attempts/003-immutable-snapshots/reviews/round-2/claude.md | Review Output › Findings By Severity › Medium: Run identity in the create-once path is unspecified, so a repeated run token turns the workflow's own artifact into a permanent blocker |
| 17.4 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/attempts/002-minimal-contracts/claude-round-2.md | Review Output › Findings By Severity › Medium: Hard failure on "any repository snapshot diff" has no attribution across three parallel slots |
| 17.2 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/reviews/005/implementation-r4/correction/snapshot/owner-verification.md | Kimi Owner Verification › Sources |
| 17.2 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/reviews/005/implementation-r4/snapshot/owner-verification.md | Kimi Owner Verification › Sources |
| 17.2 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/reviews/006/correction/snapshot/owner-verification.md | Kimi Owner Verification › Sources |
| 17.2 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/reviews/006/initial/snapshot/owner-verification.md | Kimi Owner Verification › Sources |
| 17.2 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/reviews/007/correction/snapshot/owner-verification.md | Kimi Owner Verification › Sources |
| 17.2 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/reviews/007/initial/snapshot/owner-verification.md | Kimi Owner Verification › Sources |
| 17.2 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/reviews/007/preflight-rehearsal/snapshot/owner-verification.md | Kimi Owner Verification › Sources |
| 16.7 | untyped | genai-automations | planning/genai-automations/kimi-command-wrappers/round-reviews/run-40fa35dd-754f-4d05-8bce-221dd087a915/evidence/working-tree/platforms/claude/skills/domains/code-quality/references/comments.md | Comment Philosophy › What NOT to Comment › Usage Examples |
| 16.7 | untyped | genai-automations | planning/genai-automations/kimi-command-wrappers/round-reviews/run-87aa3578-df91-48e1-a14e-bce2d73c394e/evidence/working-tree/platforms/claude/skills/domains/code-quality/references/comments.md | Comment Philosophy › What NOT to Comment › Usage Examples |
| 16.7 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/round-reviews/run-058143c1-6d04-4c95-bc91-0cd1a660f728/evidence/working-tree/platforms/claude/skills/domains/code-quality/references/comments.md | Comment Philosophy › What NOT to Comment › Usage Examples |
| 16.7 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/round-reviews/run-12edfe47-b27b-4913-a9e0-0b57c56b2971/evidence/working-tree/platforms/claude/skills/domains/code-quality/references/comments.md | Comment Philosophy › What NOT to Comment › Usage Examples |
| 16.7 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/round-reviews/run-4ffb99d8-3dfc-4767-b0c5-18d6aa1dae5a/evidence/working-tree/platforms/claude/skills/domains/code-quality/references/comments.md | Comment Philosophy › What NOT to Comment › Usage Examples |
| 16.7 | untyped | genai-automations | planning/genai-automations/kimi-orchestration/round-reviews/run-eaba19cd-72b5-4c10-96ad-fa6873dc2547/evidence/working-tree/platforms/claude/skills/domains/code-quality/references/comments.md | Comment Philosophy › What NOT to Comment › Usage Examples |
| 16.7 | untyped | genai-automations | planning/genai-automations/kimi-research-design-commands/reviews/001/complete-run/evidence/working-tree/platforms/claude/skills/domains/code-quality/references/comments.md | Comment Philosophy › What NOT to Comment › Usage Examples |
| 16.7 | untyped | genai-automations | planning/genai-automations/kimi-research-design-commands/reviews/001/verification-run/evidence/working-tree/platforms/claude/skills/domains/code-quality/references/comments.md | Comment Philosophy › What NOT to Comment › Usage Examples |
| 16.7 | untyped | genai-automations | planning/genai-automations/kimi-research-design-commands/round-reviews/run-9705e438-3595-47bf-b7e4-8b919ac2c812/evidence/working-tree/platforms/claude/skills/domains/code-quality/references/comments.md | Comment Philosophy › What NOT to Comment › Usage Examples |
| 15.4 | untyped | genai-automations | planning/genai-automations/kimi-command-wrappers/round-reviews/run-de38f80e-7716-4216-9ac1-fd3e932a69db/review.md | Three-Provider Review › Claude › Medium: F4 — §3's background task has no defined completion signal, risking a missed report or unbounded polling |

## Project Fit

**TENSION: the measurement's only recorded consumer is a stream the user dropped, and the data source sits outside the repo's stated subject.**

Three pieces of evidence support the fit. `tools/docgate` already publishes read-only measurement tools over the repo's own artifacts, so a tool that measures workflow cost is the same shape the repo already accepts. The data needed for the user's actual question is complete on disk today, so the work costs a reader rather than a mechanism. And `review-cost-reduction` explicitly names the unmet half — "The agent-count half of the goal is met; the token-weight half is not" — which is a recorded gap rather than an invented one.

Two pieces of evidence resist it.

The first is the drop. `review-cost-reduction/status.md` records "**Dropped by user decision 2026-12-11.** The three v2 commands were never started", with everything retained "as the measurement and the reasoning, not as live work". The loop deletion shipped in `86bc8d5` without token measurement, and `planning/progress.md` carries one Active item, `by-design` improvability in `/fix-mr`, which this is not. Per-task accounting would grade a shipped change and reprice a dropped plan.

The second is the subject boundary. `CLAUDE.md` describes the repo as a config backup for three platforms plus tools supporting the workflow. The data source is `~/.claude/projects/`, Anthropic's private session store, whose format its own documentation calls internal and liable to break "on any release". Every figure in this document was produced by parsing it directly. A tool doing the same inherits that risk and belongs to neither existing package — `docgate` reads repository Markdown, `agent-flow` invokes providers.

The fit question is whether a read-only reader over an unstable external store earns a home in a config-backup repo, given it answers the question asked with no instrumentation and no config change.

## Usage tracking log

Opened 2026-12-18 at user request, to track usage for a while after the `/clear` habit change. This section is live; the rest of the document remains dropped. Each entry carries two sources: the `/usage` panel's last-24h contributor shares, and `ccusage` for token and cost detail.

`ccusage` is not installed — it runs through `npx`, from the repository root:

```bash
npx -y ccusage@latest daily   --since 20261201 --json
npx -y ccusage@latest session --since 20261214 --json
```

Three things limit what its numbers mean.

**No dollar figure in this log is a charge.** Claude, Codex and Kimi are all used on subscriptions, so nothing here is billed per token. The constraint actually being tracked is the token quota each subscription grants, and the dollar figure is only the index that makes a Claude token, a Kimi token and a Codex token comparable per unit of work. Read every cost in this section as equivalent-work, never as spend.

**Kimi has to be priced by hand.** `ccusage` prices models from LiteLLM, which carries no entry for `k3.1-pro`, so it emits `WARN Missing pricing for k3.1-pro; cost excludes this model` and reports all Kimi usage as $0 — a silent omission in every provider total it prints. The rates below are from Moonshot's published price list and must be applied separately; `## Kimi pricing` gives the method.

**Sessions bucket by last activity.** A session spanning several days lands entirely on its final day, so the session tables show where long sessions *ended*, not where their cost accrued.

### Kimi pricing

| Model | Input | Output | Cached input | 5m writes | 1h writes |
|---|---:|---:|---:|---:|---:|
| `kimi-k3.1-pro` | $2.00 | $10.00 | $0.20 | $2.00 | $4.00 |
| `kimi-k3.1-pro-highspeed` | $4.00 | $20.00 | $0.20 | $4.00 | $8.00 |
| `kimi-k3` | $3.00 | $15.00 | $0.30 | $3.00 | $6.00 |

All rates per MTok. Cost is `(input x input_rate + output x output_rate + cache_read x cached_rate + cache_write x write_rate) / 1e6`, taken from each day's `modelBreakdowns` entry whose `modelName` matches.

One data gap does not change the result. `ccusage` reports **zero** cache-creation tokens for Kimi on every day observed, against 1.57 billion cache reads — either Kimi's API does not report cache writes as a separate field, or `ccusage` does not map it. It is harmless because the 5m write rate equals the input rate for all three models, so any writes folded into `inputTokens` are already priced correctly. Only a 1h write would be mispriced, at $4.00 against $2.00.

### Entry 2026-12-18

`/usage` contributor shares, against the 2026-12-16 reading recorded in `planning/genai-automations/agent-roster-restructure/analysis.md` § Open questions. Both panels are marked "approximate · shares overlap" over a rolling 24h, so the two readings cover different workloads and are not a controlled before/after.

| Contributor hint | 2026-12-16 | 2026-12-18 |
|---|---:|---:|
| Start fresh when you switch tasks · run `/clear` | 78% | 69% |
| Review sessions active over many hours | 75% | absent |
| Check which model research subagents use | 34% | 36% |
| Save max effort for hard tasks | — | 55% |
| Run fewer sessions at once · up to 5 at once | — | 11% |
| Trim `~/projects/projctl/CLAUDE.md` · 9k tokens per request | — | 11% |

The long-session hint left the list rather than shrinking, which is the stronger of the two signals. The `projctl` hint is independently checkable: that file is 4,746 words (~8.7k tokens), larger than the 3,127-word global `~/.claude/CLAUDE.md`, and it loads on every request in that repository.

Same-day subagent shares from the panel: `research` 36%, `architecture-research-planner` 12%, `spec` 7%, `reviewer` 6%, `review-spec` 2%, `implement` 2%, `ticket` 1%, `review-mr` 1%. Against the 90-day table in `## Overview`, where `reviewer` is 43.5% of subagent weighted cost, this is a composition difference and not a trend — 2026-12-18 was research- and spec-heavy with almost no review.

Daily totals, Claude models only. `cread/out` is cache-read tokens per output token, the context re-read tax, and it is the one column that normalizes for how much work the day contained.

| Day | Output | Cache-write | Cache-read | Cost | cread/out |
|---|---:|---:|---:|---:|---:|
| 12-01 | 3.55M | 18.2M | 781M | $631.43 | 220 |
| 12-02 | 2.17M | 14.7M | 615M | $470.90 | 284 |
| 12-03 | 1.45M | 6.4M | 394M | $287.42 | 271 |
| 12-04 | 1.84M | 6.8M | 494M | $346.14 | 269 |
| 12-07 | 1.14M | 4.4M | 306M | $217.18 | 270 |
| 12-08 | 1.17M | 6.1M | 416M | $287.78 | 356 |
| 12-09 | 1.66M | 7.4M | 532M | $332.05 | 320 |
| 12-10 | 1.91M | 11.5M | 490M | $361.91 | 256 |
| 12-11 | 2.37M | 11.4M | 787M | $513.25 | 333 |
| 12-14 | 1.85M | 9.7M | 578M | $388.40 | 313 |
| 12-15 | 2.58M | 11.7M | 788M | $529.63 | 306 |
| 12-16 | 4.20M | 21.4M | 661M | $386.24 | 157 |
| 12-17 | 2.03M | 8.9M | 298M | $145.48 | 146 |
| 12-18 (partial) | 0.91M | 5.3M | 155M | $72.49 | 171 |

2026-12-05, 12-06, 12-12 and 12-13 have no data.

Session concentration over the days `ccusage session` covers:

| Day | Sessions | Total | Largest single session |
|---|---:|---:|---:|
| 12-14 | 3 | $51 | $23 |
| 12-15 | 3 | $388 | $320 |
| 12-16 | 38 | $855 | $360 |
| 12-17 | 15 | $127 | $31 |
| 12-18 | 13 | $103 | $26 |

The mean for 2026-12-01 to 12-16 is $396.03 per day on 2.156M output tokens, or $183.70 per million output tokens. 2026-12-17 produced 2.03M output tokens — within 6% of that mean — for $145.48, or $71.59 per million. The work volume held and the unit cost fell 61%, so this is a cheaper day of the same size rather than a lighter day.

The session table gives the mechanism. The two most expensive sessions in the window cost $360 and $320 on their own, at `cread/out` ratios of 275 and 401; afterwards the most expensive session of the day is near $30 across 13 to 15 sessions. No session accumulates a context large enough to dominate its own re-reads. 2026-12-16 is the transition day and not a regression — its $855 includes those two legacy sessions finishing, while its own ratio had already halved to 157.

Kimi, priced by hand over the same 2026-12-01 to 12-18 window, comes to **$428.88** against the $0 `ccusage` reports. Cache reads are 73% of it — $313.90 of $428.88 — because there are 1.57 billion of them even at the 10x-discounted rate.

| Model | Input | Output | Cache read | Equivalent |
|---|---:|---:|---:|---:|
| `k3.1-pro` | 31.53M | 5.14M | 1,569M | $428.22 |
| `k3.1-pro-highspeed` | 0.09M | 0.01M | 0.5M | $0.66 |
| Total | 31.62M | 5.15M | 1,570M | $428.88 |

Kimi front-loads the window — $114.89 on 12-02, $65.97 on 12-03, $63.85 on 12-04, $46.47 on 12-10 — then falls to $5–12 per day from 12-11 onward, tracking the end of the `kimi-orchestration` work rather than any efficiency change. Highspeed appears on 12-01 only.

With Kimi priced, the three-provider split for the window is:

| Provider | Equivalent | Share |
|---|---:|---:|
| Claude | $4,970.29 | 89.5% |
| Kimi | $428.88 | 7.7% |
| Codex | $151.50 | 2.7% |
| Total | $5,550.67 | |

The evidence is one complete post-change day, 2026-12-17, with 12-18 partial and corroborating. Confirming the shift needs the ratio to hold near 150 across a full week of mixed work, including a review-heavy day, since review fan-out is where the 90-day table puts most subagent weight.

### Entry 2026-12-21

`/usage` contributor shares, against the 2026-12-18 reading above. Both panels are marked "approximate · shares overlap" over a rolling 24h, so the two readings cover different workloads and are not a controlled before/after.

| Contributor hint | 2026-12-18 | 2026-12-21 |
|---|---:|---:|
| Start fresh when you switch tasks · run `/clear` | 69% | 71% |
| Save max effort for hard tasks | 55% | 64% |
| Check which model `architecture-research-planner` subagents use | 36% (research subagents) | 37% |
| Run fewer sessions at once · up to 5 at once | 11% | 22% |
| Trim `~/projects/projctl/CLAUDE.md` · 9k tokens per request | 11% | absent |

Same-day subagent shares from the panel: `architecture-research-planner` 37%, `research` 23%, `reviewer` 8%, `implement` 5%, `review-design` 2%, `review-code` 2%, `verify-docs` 2%, `ticket` 2%. Skills: `/review-design` 2%, `/review-code` 1%, `/ticket` 1%, `/research` 1%, `/verify` 1%. The hint wording changed from "research subagents" to the named `architecture-research-planner`, so that row is a relabel and not a new contributor.

Claude models, this window. `cread/out` is cache-read tokens per output token — the context re-read tax, and the column that normalizes for how much work a day held.

| Day | Output | Cache-write | Cache-read | Equivalent | cread/out |
|---|---:|---:|---:|---:|---:|
| 12-19 | 0.17M | 1.2M | 14M | $10.98 | 83 |
| 12-21 | 2.84M | 14.4M | 418M | $189.16 | 147 |

Full `cread/out` trend since 2026-12-01: 12-01 220, 12-02 284, 12-03 271, 12-04 269, 12-07 270, 12-08 356, 12-09 320, 12-10 256, 12-11 333, 12-14 313, 12-15 306, 12-16 157, 12-17 146, 12-18 140, 12-19 83, 12-21 147.

Kimi, priced by hand over this window: **$3.93** against the $0 `ccusage` reports.

| Day | Input | Output | Cache read | Equivalent |
|---|---:|---:|---:|---:|
| 12-19 | 0.08M | 0.01M | 0M | $0.27 |
| 12-21 | 0.96M | 0.11M | 3M | $3.66 |

Provider split, this window:

| Provider | Equivalent | Share |
|---|---:|---:|
| Claude | $200.13 | 95.0% |
| Codex | $6.63 | 3.1% |
| Kimi | $3.93 | 1.9% |
| Total | $210.69 | |

Session concentration, bucketed by last activity:

| Day | Sessions | Total | Largest single session | Median cread/out |
|---|---:|---:|---:|---:|
| 12-21 | 24 | $200 | $42 | 132 |

_Reading:_ 2026-12-21 is a full-size day, not a light one: 2.84M output tokens against the 2.156M pre-change mean, with `cread/out` at 147 — level with 12-17 (146) and 12-18 (140), and roughly half the 220–356 band before the change. The day's equivalent work is $189.16 at $66.60 per million output tokens, in line with 12-17's $71.59, and the largest of 24 sessions is $42, so no single session dominates its own re-reads. That is the second full day at the new ratio and the first at full volume, which supports the shift holding. 12-19 (83) is a 0.17M-token day and says little. The panel is research-heavy (`architecture-research-planner` plus `research` are 60% of subagent shares) with `reviewer` at 8%, so the review-heavy day the previous entry asked for has still not occurred. The `projctl` CLAUDE.md hint dropping off the panel is unexplained by this data. Confirmation still needs a full week near 150 that includes a review-heavy day.

### Entry 2026-12-24

`/usage` contributor shares, against the 2026-12-21 reading above. Both panels are marked "approximate · shares overlap" over a rolling 24h, so the two readings cover different workloads and are not a controlled before/after.

| Contributor hint | 2026-12-21 | 2026-12-24 |
|---|---:|---:|
| Start fresh when you switch tasks · run `/clear` | 71% | 51% |
| Run fewer sessions at once · up to 6 at once | 22% | 47% |
| Save max effort for hard tasks | 64% | 36% |
| Review sessions active over many hours · 8 or more separate hours | — | 32% |
| Check which model `architecture-research-planner` subagents use | 37% | 20% |

Same-day subagent shares from the panel: `architecture-research-planner` 20%, `reviewer` 17%, `research` 15%, `coder` 13%, `implement` 4%, `review-code` 3%, `review-mr` 1%, `general-purpose` 1%. Skills: `/review-mr` 2%, `/review-code` 2%. The panel covers 27 sessions and 2,827 requests.

Claude models, this window. `cread/out` is cache-read tokens per output token — the context re-read tax, and the column that normalizes for how much work a day held.

| Day | Output | Cache-write | Cache-read | Equivalent | cread/out |
|---|---:|---:|---:|---:|---:|
| 12-22 | 3.59M | 15.9M | 474M | $224.47 | 132 |
| 12-23 | 2.84M | 14.5M | 459M | $201.06 | 162 |
| 12-24 | 3.07M | 14.5M | 408M | $184.37 | 133 |

Full `cread/out` trend since 2026-12-01: 12-01 220, 12-02 284, 12-03 271, 12-04 269, 12-07 270, 12-08 356, 12-09 320, 12-10 256, 12-11 333, 12-14 313, 12-15 306, 12-16 157, 12-17 146, 12-18 140, 12-19 83, 12-21 148, 12-22 132, 12-23 162, 12-24 133.

Kimi, priced by hand over this window: **$24.54** against the $0 `ccusage` reports.

| Day | Input | Output | Cache read | Equivalent |
|---|---:|---:|---:|---:|
| 12-22 | 0.97M | 0.11M | 5M | $4.05 |
| 12-23 | 2.22M | 0.18M | 22M | $10.68 |
| 12-24 | 2.43M | 0.23M | 13M | $9.81 |

Provider split, this window:

| Provider | Equivalent | Share |
|---|---:|---:|
| Claude | $609.89 | 92.0% |
| Codex | $28.23 | 4.3% |
| Kimi | $24.54 | 3.7% |
| Total | $662.66 | |

Session concentration, bucketed by last activity:

| Day | Sessions | Total | Largest single session | Median cread/out |
|---|---:|---:|---:|---:|
| 12-22 | 19 | $201 | $38 | 160 |
| 12-23 | 17 | $187 | $39 | 149 |
| 12-24 | 25 | $222 | $69 | 198 |

_Reading:_ The new ratio held for a fourth full-size day: `cread/out` was 132, 162 and 133 on 12-22 to 12-24, against 220–356 before the change and 146–148 on 12-17 to 12-21. Output ran 2.84M–3.59M tokens a day, so these are not light days, and the equivalent work of $184–$224 a day tracks that volume rather than a cheaper workload. The largest single session rose to $69 on 12-24 (from $42), with that day's median `cread/out` at 198, so one long session is pulling the re-read tax up on the day the ratio looks flat. The panel now shows the review-heavy composition the previous entry asked for: `reviewer` is 17% of subagent shares (8% before), `review-code` and `review-mr` appear, and the new "review sessions active over many hours" hint is at 32%. The `/clear` hint falling from 71% to 51% and the max-effort hint from 64% to 36% point the same way, but the panels cover different workloads. A review-heavy week at about 140 `cread/out` with no session above $40 would confirm the shift; the $69 session is the one to watch.

### Entry 2026-12-25

`/usage` contributor shares, against the 2026-12-24 reading above. Both panels are marked "approximate · shares overlap" over a rolling 24h, so the two readings cover different workloads and are not a controlled before/after.

| Contributor hint | 2026-12-24 | 2026-12-25 |
|---|---:|---:|
| Start fresh when you switch tasks · run `/clear` | 51% | 54% |
| Save max effort for hard tasks | 36% | 54% |
| Check which model `architecture-research-planner` subagents use | 20% | 48% |
| Run fewer sessions at once · up to 5 at once | 47% | 23% |
| Review sessions active over many hours · 8 or more separate hours | 32% | absent |
| Trim a project CLAUDE.md · 7k tokens per request | — | 12% |

Same-day subagent shares from the panel: `architecture-research-planner` 48%, `reviewer` 6%, `coder` 4%, `research` 4%, `review-design` 3%, `verify-docs` 2%, `fix-mr` 2%, `implement` 2%. Skills: `/review-design` 2%, `/fix-mr` 2%, `/review-code` 1%, `/verify-docs` 1%. The panel covers 23 sessions and 1,475 requests.

Claude models, this window. `cread/out` is cache-read tokens per output token — the context re-read tax, and the column that normalizes for how much work a day held.

| Day | Output | Cache-write | Cache-read | Equivalent | cread/out |
|---|---:|---:|---:|---:|---:|
| 12-25 | 1.01M | 7.0M | 134M | $66.98 | 133 |

Full `cread/out` trend since 2026-12-01: 12-01 220, 12-02 284, 12-03 271, 12-04 269, 12-07 270, 12-08 356, 12-09 320, 12-10 256, 12-11 333, 12-14 313, 12-15 306, 12-16 157, 12-17 146, 12-18 140, 12-19 83, 12-21 148, 12-22 132, 12-23 162, 12-24 130, 12-25 133.

Kimi, priced by hand over this window: **$2.52** against the $0 `ccusage` reports.

| Day | Input | Output | Cache read | Equivalent |
|---|---:|---:|---:|---:|
| 12-25 | 0.66M | 0.06M | 3M | $2.52 |

Provider split, this window:

| Provider | Equivalent | Share |
|---|---:|---:|
| Claude | $66.98 | 92.2% |
| Codex | $3.17 | 4.4% |
| Kimi | $2.52 | 3.5% |
| Total | $72.66 | |

Session concentration, bucketed by last activity:

| Day | Sessions | Total | Largest single session | Median cread/out |
|---|---:|---:|---:|---:|
| 12-25 | 17 | $67 | $13 | 164 |

_Reading:_ `cread/out` was 133 on 12-25, level with 12-22 to 12-24 (132, 162, 133) and well under the 220–356 band before the change, so the shift held for a fifth day. Output was 1.01M tokens against 2.84M–3.59M on the prior three days, so this is a lighter day: the $66.98 of equivalent work reflects less work, not a cheaper workload, and the day may be incomplete. The largest of 17 sessions is $13, down from $69 on 12-24, so the long-session pull on the re-read tax is gone, though the median `cread/out` of 164 is above the 133 aggregate. The panel is composition-shifted rather than review-heavy: `architecture-research-planner` is 48% of subagent shares (20% before) and `reviewer` 6% (17% before), which is why the "review sessions active over many hours" hint left the list and the model-choice and max-effort hints rose. Those two are workload signals, not a ratio regression. Confirmation still needs a full-volume, review-heavy day near 140 with no session above $40.
