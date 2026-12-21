# GenAI Automations — Config Backup Repo

Config backup repo for Claude, Codex, and Kimi platforms.

## Workflow Roles

This repo backs a combined Claude + Codex workflow.

- **Claude** is the primary workflow orchestrator for research, investigation, planning, design, and checkpoint coordination. The Claude config also retains implementation, review, verification, and utility commands, including wrappers that delegate implementation and review to Codex through `codex-flow`.
- **Codex** is the narrower implementation and review partner. The tracked Codex config focuses on architecture/design documentation, implementation support for C++, Python, Go, Rust, and Shell, testing/code-quality guidance, and architecture/design review. Code review is integrated from the Claude side through Codex review-request workflows.
- **Kimi** is an independent review partner from the Claude side, through `agent-flow` / `kimi-flow`. Interactive Kimi also has designer, coder, reviewer, and DevOps profiles plus broad development permissions.

The practical operating split is: use Claude for research/investigation and workflow planning; send every fix to a Claude agent chosen by file type (`platforms/claude/CLAUDE.md` → `# Agents`); use Codex for implementation follow-through; use Codex and Kimi for independent review when delegated through `agent-flow`.

## Repository Structure

### `platforms/`
Backup of AI platform configurations:
- **`claude/`** - Claude Code configs (mirrors `~/.claude/`)
  - `CLAUDE.md` - Workflow rules, phase gates, commit format, agent dispatch, quality standards
  - `agents/*.md` - Agent definitions (architecture-research-planner, coder, devops-engineer, reviewer, debugger)
  - `commands/*.md` - 25 slash command definitions (start, research, design, implement, review-*, verify, complete, and utilities)
  - `skills/` - Modular knowledge base: languages (C++, Go, Rust, Python, Zig, Shell), domains (architecture, testing, code-quality, devops, quality-attributes), workflows (complete-workflow, planning, review gates, regression-test, issue-folder-resolve, push-planning)
  - `scripts/` - Helper scripts: codex-pipe, projctl-post-create.sh
  - `memory/` - Persistent memory files synced across sessions
  - `settings.json` - Claude Code permissions, hooks, env vars
- **`codex/`** - Narrowed Codex config backup (subset of `~/.codex/`)
  - `AGENTS.md` - Core Codex guidance and active-skill scope. **Named `AGENTS.md`, not `CODEX.md`** — the Codex CLI discovers only this filename for global instructions, so the old name was never read
  - `config.toml` - Default profile and trusted project settings
  - `rules/` - Command allow rules
  - `skills/` - Architecture/review skills plus C++, Python, Go, Rust, Shell, Zig guidance
  - `templates/` - Input templates for `codex-flow` (implementation-input.md, review-input.md)
- **`kimi/`** - Sanitized Kimi config backup and interactive profiles (subset of `~/.kimi-code/`)
  - `AGENTS.md` - Implementation/review scope and workflow boundaries
  - `REVIEW-PROTOCOL.md` - Canonical bounded three-provider design/code review protocol; installed as `~/.kimi-code/REVIEW-PROTOCOL.md` and required for Kimi-led review loops
  - `agents/*.md` - Designer, coder, reviewer, and DevOps profiles
  - `config.toml.example` - Sanitized model and broad permission reference; merge manually, never overwrite live OAuth state

### `tools/`
Python packages that support the workflow.

- **`agent-flow/`** — shared engine with Codex, Kimi, and Claude implementation/review backends plus neutral `agent-flow review` and provider-free `agent-flow status`. Installed separately; publishes `agent-flow`, `codex-flow`, `kimi-flow`, and `claude-flow`; `pytest tests/` from that directory. `tools/codex-flow` is a compatibility symlink and `codex_flow` imports remain supported throughout 0.1.x.
- **`contract-harness/`** — executable design-contract schemas, rules, cases, standard-library checker, and independent pytest suite for the single-round review design. Run `python tools/contract-harness/check.py` and `pytest tools/contract-harness/tests/` from the repository root.
- **`docgate/`** — publishes three commands: `doc-metrics` (per-section prose-word, defensive-register, design-field, and test-identifier metrics for Markdown), `spec-verify` (re-runs an appendix spec's §5 verification rows and checks its §2↔§5 claim graph), and `extract-section` (prints the body of the section one ATX heading opens in one Markdown file; exits 1 — never a silent empty print at exit 0 — on a missing anchor). `pip install -e ./tools/docgate`; `pytest tests/` from that directory. `tests/verify-config-consistency.sh` hard-requires `extract-section` on `PATH`: it exits 1 immediately if the console script is missing, rather than silently skipping the assertions that depend on it. It also hard-requires `shellcheck` on `PATH`, for the same reason — its `fix-mr.md` shell-text assertions pipe extracted blocks to `shellcheck -s bash`.

**Which Codex config governs which path — this distinction matters, and it differs per mode.** The authority is `agent_flow/backends/codex/runner.py` (available through the `codex_flow` compatibility import; see the `sandbox == "danger-full-access"` branch): review mode passes `--ignore-user-config --ignore-rules`, implementation mode does not.

| Path | Sandbox | Governed by |
|------|---------|-------------|
| Interactive Codex sessions | — | `platforms/codex/` → `~/.codex/` |
| `codex-flow review` | `read-only` + `--ignore-user-config --ignore-rules` | **bundled resources only** — `tools/agent-flow/agent_flow/resources/` plus the request document. Nothing in `~/.codex/` reaches it. |
| `codex-flow implement` | `danger-full-access` (no ignore flags) | bundled resources **and** `~/.codex/` config and rules |

The consequence: a behavioural rule that must reach a **review** has to live in the bundled resources or the request document — editing only `platforms/codex/` leaves review runs unchanged, silently, since nothing errors. Requests are validated by `agent_flow/markdown_parser.py`, so a required request section must be added to **both** review-request templates (`skills/workflows/planning/REVIEW-REQUEST-TEMPLATE.md` and `skills/workflows/article-review/CODEX-REQUEST-TEMPLATE.md`) or the command using the un-updated one fails to launch Codex.

### `sync-configs.sh`
Two-way sync utility for platform configurations between this repo and `~/.claude/`, `~/.codex/`, and `~/.kimi-code/`. Kimi sync excludes live provider config, OAuth, MCP, sessions, credentials, and logs.

```bash
./sync-configs.sh sync              # Backup all configs (home → repo)
./sync-configs.sh sync --dry-run    # Preview what would be backed up
./sync-configs.sh install           # Restore configs (repo → home, interactive)
./sync-configs.sh install --force   # Restore without confirmation prompts
./sync-configs.sh sync --kimi      # Back up Kimi instructions and agent profiles only
```

### `planning/`
Project planning documents for ongoing and completed work.

**Ignored and never committed.** The global `~/.gitignore` excludes `planning/*` in every repo, and this repo does not re-include it. The tree is working material — roughly 7,000 files, some carrying work-context paths and denylist terms that must not reach a public repo. Nothing in it is published, and `git add planning/` is never correct. Anything from it that has to be kept moves into `resources/` and is committed from there, file by file.

### `resources/`
Durable records that outlive the planning document they came from, tracked because they are meant to be kept and read later.

- **`usage-accounting/`** — the token and usage measurement, its `## Usage tracking log`, and `collect.py`, which prints a tracking entry from `ccusage` and prices Kimi (which `ccusage` reports as $0). Written by the project-local `/usage-track` command; temporary, and deleted with that command when tracking stops.

---

## Extracted Tools (now in separate repos)

| Tool | Location |
|------|----------|
| `projctl` | `~/projects/projctl` |

`projctl` is installed from `~/projects/projctl`.
Use `projctl --help` to see usage and find its CLAUDE.md.
