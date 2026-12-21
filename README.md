# GenAI Automations

Config backup repo for Claude Code, Codex, and Kimi platform configurations.

Claude is the primary workflow orchestrator — research, investigation, design, planning, and checkpoint coordination. Codex and Kimi are implementation and independent review partners through `agent-flow`.

---

## Workflow

All implementation tasks follow a structured 8-phase cycle. Each phase is entered only when the user explicitly invokes its command — no automatic phase advancement.

```mermaid
flowchart LR
    B["/research<br/>→ analysis.md"]
    C["/design<br/>→ design.md"]
    D{"/review-design<br/>CHECKPOINT 1"}
    E["/implement<br/>code + tests"]
    F{"/review-code<br/>CHECKPOINT 2"}
    G["/verify<br/>linters · tests · static analysis"]
    H["/complete<br/>Update progress · sync backup"]

    B --> C --> D
    D -->|approved| E
    D -->|rejected| C
    E --> F
    F -->|approved| G
    F -->|rejected| E
    G --> H
```

**1. Think before doing** — research and design are mandatory phases that produce written artifacts before any code is written. Two review checkpoints then gate the transitions into implementation and into verification, so bad designs and bad code cannot quietly propagate forward.

**2. Human in the loop** — the AI cannot self-advance between phases. Every transition requires an explicit user invocation, keeping the human in the decision loop at every meaningful boundary rather than letting the model talk itself into proceeding.

**3. Persistent context** — planning artifacts (analysis, design docs, review reports) live in `planning/` alongside the code and are synced to a backup. Context survives session resets and machine switches without manual reconstruction.

**4. Composable utilities** — a set of utility commands handles targeted jobs (review loops, ticketing, Codex delegation, debugging, writing) without replacing the main cycle. Each is scoped to a single responsibility and composes cleanly with the phases above.

### Fighting Hallucinations

LLM reviews are unreliable when a single model judges its own output. This workflow uses three layered mechanisms to catch hallucinated findings and missed issues:

**1. Mandatory phase gates** — Design must be reviewed and approved before implementation begins; code must be reviewed and approved before verification. The AI cannot self-advance between phases; the user must explicitly invoke each step. This prevents an LLM from convincing itself its own output is correct.

**2. Multi-agent consensus** — Every review spawns three independent Claude (Opus) reviewer agents with differentiated focus areas (safety/security/performance; testability/correctness; observability/maintainability). A finding is included only if at least 2 of 3 agents flag it independently. Single-agent findings go through a separate 2-agent reverification pass before inclusion.

**3. Cross-model verification** — Codex runs in parallel with the Claude reviewers using a different model architecture. Codex-only findings are reverified by two additional Claude agents before inclusion. Findings confirmed by both Claude consensus and Codex are marked as corroborated.

```mermaid
flowchart TD
    INPUT["Design doc / code diff"]

    INPUT --> R1["Reviewer 1<br/>Safety · Security · Performance"]
    INPUT --> R2["Reviewer 2<br/>Testability · Correctness"]
    INPUT --> R3["Reviewer 3<br/>Maintainability · Observability"]
    INPUT --> CX["Codex<br/>cross-model verification"]

    R1 --> AGG["Consensus<br/>2/3 agreement required"]
    R2 --> AGG
    R3 --> AGG

    AGG -->|"2+ agents agree"| OK["Confirmed finding"]
    AGG -->|"1 agent only"| RV["Reverification<br/>2 fresh agents"]
    CX -->|"Codex-only finding"| RV

    RV -->|"1+ confirms"| OK
    RV -->|"both reject"| DROP["Discarded"]

    OK --> REPORT["Final review report"]
```

---

## Planning Structure

Planning documents live in `planning/` and follow a per-issue layout:

```
planning/
├── progress.md                      # Active work: current issue, recently merged, next steps
├── reviews/                         # Ephemeral operational files (MR YAMLs, review-request docs)
└── <goal>/
    └── milestone-XX-<name>/
        ├── status.md
        └── issues/
            └── <NNN-name>/
                ├── analysis.md      # Phase 1: research output
                ├── design.md        # Phase 2: design proposal
                ├── design-review.md # Phase 3: reviewer verdict
                └── code-review.md   # Phase 5: reviewer verdict
```

The layout is designed to function as a knowledge base, not just a task tracker.

**1. Per-issue audit trail** — every issue folder accumulates all artifacts from all phases in one place: codebase research, the design decision with its rationale and trade-offs, the reviewer verdict, and the code review findings. Together they form an architectural decision record that explains not just what was built but why.

**2. Context that survives sessions** — LLMs have no persistent memory across conversations. The planning folder is the fix: after a break, `/active` runs `projctl planning status`, which reads the Active entries in `progress.md` and reports each issue folder's phase, design and review status, and open failures. The model never has to guess what was decided or why.

**3. Institutional memory across machines** — the entire `planning/` tree is synced to a Google Drive backup via [`projctl sync`](https://github.com/astavonin/projctl). Starting work on a different machine is a pull away from the same state; no artifacts exist only in a local session.

**4. Separation from code history** — design rationale, review findings, and open questions belong in planning files, not in commit messages or PR descriptions that get buried over time. The folder structure makes them first-class, searchable, and co-located with the work they describe.

---

## Proprietary Information

This repo is public. Behavioral rules, workflow definitions, and skill files belong here; company names, internal project identifiers, and client-specific details do not — those go into local project memory at `~/.claude/projects/.../memory/`, which is gitignored and never committed.

[`projctl guard`](https://github.com/astavonin/projctl) is installed as this repo's `pre-commit`, `commit-msg` and `pre-push` hooks. It blocks `/home/*/work/` paths, terms listed in a local denylist, and secrets. Replacing proprietary nouns that are not on the denylist with generic equivalents is a manual responsibility the guard does not cover; `projctl guard scan` sweeps the whole work tree, not just what is staged.

---

## Platform Configurations

Backup of AI platform configurations that live in `~/.claude/`, `~/.codex/`, and `~/.kimi-code/`.

### Claude (`platforms/claude/`)

| Path | Contents |
|------|----------|
| `CLAUDE.md` | Workflow rules: phase gates, commit format, agent dispatch, quality standards |
| `agents/` | 5 agent definitions (architecture-research-planner, coder, devops-engineer, reviewer, debugger) |
| `commands/` | 24 slash commands covering the full workflow and utility operations |
| `skills/` | Modular knowledge base: languages, domains, workflows |
| `scripts/` | Helper scripts: `codex-pipe` (pipes Claude output to Codex), `projctl-post-create.sh` (post-ticket-creation hook) |
| `memory/` | Persistent memory files (user feedback, project context) synced across sessions |
| `settings.json` | Claude Code settings: permissions, hooks, and environment variables |

**Agents:**

| Agent | Model | Role |
|-------|-------|------|
| `architecture-research-planner` | Opus | Investigate codebase, produce analysis docs, write architecture documentation |
| `coder` | Opus | Write code (C++, Go, Rust, Python, Zig) |
| `devops-engineer` | Opus | CI/CD, Docker, infrastructure |
| `reviewer` | Opus | Design and code reviews using 8-attribute quality checklist |
| `debugger` | Opus | Root cause analysis, hypothesis-driven investigation, fix recommendations |

**Skills:**

- **`languages/`** — Coding standards for C++, Go, Rust, Python, Zig, Shell
- **`domains/`** — Code quality, architecture, testing, DevOps, quality attributes (8-attribute review checklist + consensus protocol)
- **`workflows/`** — Complete workflow reference, planning templates, review gates, status-marker verification

### Codex (`platforms/codex/`)

| Path | Contents |
|------|----------|
| `AGENTS.md` | Core Codex guidance: active skill scope, implementation and review roles. The CLI discovers this filename only — `CODEX.md` was never read |
| `config.toml` | Default profile and trusted project settings |
| `rules/` | Command allow rules for Codex shell execution |
| `skills/` | Architecture/review skills, code quality, testing, and language guidance (C++, Go, Python, Rust, Shell, Zig) |
| `templates/` | Input templates for `codex-flow` (`implementation-input.md`, `review-input.md`) |

Codex is invoked from Claude via `/codex-implement` and `/codex-review`, which use `codex-flow` with the templates above.

### Kimi (`platforms/kimi/`)

| Path | Contents |
|------|----------|
| `AGENTS.md` | Implementation and independent review scope and workflow boundaries |
| `REVIEW-PROTOCOL.md` | Canonical bounded three-provider design/code review protocol, installed as `~/.kimi-code/REVIEW-PROTOCOL.md` |
| `agents/` | Designer, coder, reviewer, and DevOps profiles |
| `config.toml.example` | Sanitized model, `yolo` permission mode, Kimi-owned skills, and broad Claude/Codex command approvals |

Kimi's live provider configuration, OAuth, MCP, sessions, credentials, and logs are excluded from backup. Merge `config.toml.example` manually rather than overwriting live OAuth state.

`/flow-review <review-request>` and `/flow-status <issue-folder>` are thin Kimi entry points to neutral `agent-flow review` and `agent-flow status`. They relay execution without making review-protocol decisions; direct CLI usage avoids the main-model turn.

### Agent Flow (`tools/agent-flow/`)

`agent-flow` provides shared request parsing, workflow guidance, structured output, progress, repository checks, and atomic artifacts for Codex, Kimi, and Claude. Neutral `agent-flow review` runs one fresh sequential three-provider review over shared staged evidence; provider-free `agent-flow status` reads the persisted run. It publishes `agent-flow`, `codex-flow`, `kimi-flow`, and `claude-flow`; `tools/codex-flow` is a compatibility symlink and legacy `codex_flow` imports remain supported throughout 0.1.x.

Kimi uses `~/.kimi-code` by default; `AGENT_FLOW_KIMI_HOME` selects an isolated home when needed. Run `kimi-flow login` directly in a terminal to authenticate and validate the selected home. Kimi review uses a read-only tool profile and staged evidence. Article factual-accuracy reviews are explicitly unsupported.

### Contract Harness (`tools/contract-harness/`)

Executable design-contract schemas, rules, cases, and an independent pytest suite for the single-round review design. See [its README](tools/contract-harness/README.md) for the distinction between the text review protocol, this self-authored executable specification, and production `agent-flow`. Run `python tools/contract-harness/check.py` and `pytest tools/contract-harness/tests/` from the repository root.

### Sync Script (`sync-configs.sh`)

```bash
./sync-configs.sh sync              # Backup all configs (home → repo)
./sync-configs.sh sync --dry-run    # Preview what would be backed up
./sync-configs.sh install           # Restore configs (repo → home, interactive)
./sync-configs.sh install --force   # Restore without confirmation prompts
./sync-configs.sh sync --kimi       # Back up only Kimi instructions and agent profiles
```

