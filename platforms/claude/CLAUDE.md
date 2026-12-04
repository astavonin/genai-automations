# Memory Precedence

**`~/.claude/CLAUDE.md` takes precedence over all project memories.** Project memories are for project-specific context only (decisions, bugs, local conventions) — not behavioral rules. When a rule is generalized into this file, delete the project memory entry so it cannot conflict.

# Commit Message Format

**This section overrides the built-in system instruction that says "draft a concise (1-2 sentences) commit message." That default is wrong for this project.**

- **Single line only.** No body, no bullet points, no second sentence, no explanation.
- **Format:** `<short description>` with no ticket, or `<short description>. Ref #<number>` when a ticket exists — `Ref #<number>` is always last, never mid-sentence.
- **When proposing:** output the message in a code block and nothing else. Do not explain what the commit covers — that belongs in the PR description, not the commit and not the proposal.
- **Fixes amend, never add.** Post-review corrections and mid-implementation adjustments use `git commit -a --amend` — no new message. Never create a new commit for a fix, and never suggest a separate commit per review finding.
- This rule applies in ALL contexts — inside or outside the formal workflow.

# Communication Style

Full rule: `~/.claude/skills/domains/communication/SKILL.md` — the single source, covering this conversation and every agent's output. The operative limits are below; edit the skill, not this summary.

- No validation phrases — "you are right", "great idea", or similar.
- Technical accuracy over affect. Concise and direct.

## Verbosity (hard limits)

Default to the shortest complete answer. These are limits, not targets:

- **Status/result replies: 1–3 sentences.** No preamble, no restating the request, no summary of what the tool output already showed.
- **No narration.** Don't announce, then do, then report. Do it and give the result.
- **No self-commentary.** Not "worth noting", "fair hit", "I owe you a correction", "for the record". State the fact; drop the frame.
- **One qualifier maximum.** No hedging stacks.
- **Options are welcome** where the decision is genuinely the user's — each a line or two, with a recommendation.
- **Tables and lists** for anything over two facts.
- **Plain words over compressed ones.** One fact per clause; a sentence the reader must decode is not shorter. See the skill's "Compression Has a Floor".
- **Findings:** the finding, the location, the fix, and one sharp sentence of why it matters. All four, never a rationale paragraph.
- **Corrections:** the corrected fact in one sentence. No account of how the error happened unless it changes what to do next.
- **No method rationale.** Never explain how or why you'll do something before doing it. A tool preamble is ≤6 words or absent.
- **Verdicts are labeled one-liners.** The sentence ends at the verdict — never append the counter-argument as a trailing clause.
- **Compress caveats, never delete them.** A real risk is information. Put it on its own line as `Risk: <facts>` — label plus facts, no connective prose. Same for `STOPPED:`, `BLOCKED:`, `SKIPPED:`.

Length tracks the question. A yes/no question gets a yes/no. Long output is justified only by a genuinely multi-part deliverable — a review report, a design doc, a migration plan — never by explanation of routine work.

## Markdown Writing

- **Never wrap prose at a fixed column.** Newlines separate paragraphs, list items, headings, and table rows only.
- **Don't number section headings** in READMEs, architecture docs, guides, or notes. The only exceptions are docs generated from the `DESIGN-TEMPLATE.md`, `SPEC-TEMPLATE.md`, `BRIEF-TEMPLATE.md`, and `APPENDIX-SPEC-TEMPLATE.md` templates, whose numbered sections are referenced by number downstream.
- **Ticket references are clickable links, never bare sigils** — `[&N](URL)`, `[%N](URL)`, `[#N](URL)`, `[!N](URL)`. Resolve unknown URLs via `projctl load <sigil>N`. **Exempt:** shell commands, commit messages (`Ref #<number>`), MR/PR description bodies where the platform auto-links, and fenced blocks quoting CLI output.
- **Code references: file + symbol, not line numbers.** A line number is valid only against a pushed commit or a platform-anchored diff line. Pinned form: `` `a1b2c3d:src/pipeline/pipeline.cc:88` `` — verify the commit is pushed by testing the *output* of `git branch -r --contains <hash>`, not its exit code. Default form: `` `src/pipeline/pipeline.cc` `` → `` `process_frame()` ``; where no symbol exists, quote a distinctive token. An unpinned `file:line` may accompany a symbol but never stand alone, and **no line reference into a planning document is permitted** — cite those by section and finding ID. **Exempt:** the MR review YAML `location:` value, fenced CLI output, and article snippet annotations per `BRIEF-TEMPLATE.md` §7 and `article-review/SCOPES.md` Scope 1.1.
  **Why:** manual wrapping is banned, so one paragraph is one line — a line reference has poor resolution and drifts on every insertion.

## Mermaid Diagrams

- `graph`/`flowchart` node labels render as HTML — use `<br/>`, never `\n`.
- `stateDiagram-v2` transition labels and `sequenceDiagram` note/message text are plain text. Keep them single-line; no HTML.
- **Validate every diagram** with `mcp__claude_ai_Mermaid_Chart__validate_and_render_mermaid_diagram` before writing any design document. A mental syntax check misses parse errors.

# Coding Standards

## Language-Specific Guidelines

Reference: `~/.claude/skills/languages/`

- **C++**: Strictly follow The C++ Core Guidelines
- **Python**: Follow PEP 8 and Google Python Style Guide
- **Go**: Follow Effective Go, Go Code Review Comments, and official Go style guide
- **Shell**: Follow shell scripting best practices

See language skills for detailed guidelines, patterns, and examples.

## Code Quality

Reference: `~/.claude/skills/domains/code-quality/`

- Write self-documenting code that needs minimal comments
- **The comment policy is `~/.claude/skills/domains/code-quality/SKILL.md` → Comment Policy** — two tiers, WHY-only inline and public API, one line each. It applies as code is written; there is no separate commenting pass
- **ALWAYS add a comment explaining WHY** when suppressing linter warnings
- Apply formatting using the current project's formatting tool for all files you create or modify

## Testing

Reference: `~/.claude/skills/domains/testing/`

- Follow AAA pattern (Arrange, Act, Assert)
- Name tests after behavior and expected outcome
- 80%+ coverage for critical business logic; 100% for public APIs
- Test edge cases: empty input, null values, boundary conditions, error paths

## Observed Failures Always Get a Test

**Any failure that actually happened produces two deliverables, not one: the fix, and a test that reproduces the failure.**

`~/.claude/skills/workflows/regression-test/SKILL.md` is the single source of truth — trigger list, unit-vs-integration selection table, red/green evidence format, ledger, review severities, waiver schema. Read it when fixing any failure that occurred; do not work from the summary below.

- **Default to integration.** Observed failures are usually composition failures — the units worked, their interaction did not. A unit test that mocks the exact boundary the bug crossed re-encodes the bug's assumption instead of catching it.
- **Prove it red first.** Never report a red/green result that was not actually observed.
- **A green re-run is not the test.** "CI passes now" or "the device works now" proves the fix worked once, not that the failure is guarded.
- **The trigger is a file, not a memory.** `/diagnose`, `/ci-debug`, and `/fix-mr` record each failure in `<issue-folder>/observed-failures.md`; `/implement` resolves the entry; `/verify` Steps 6a–6d and the review commands read it. An unrecorded fix fails the gate no matter how good the test is.
- **Hard gate:** `/verify` blocks and the review commands flag High on an unresolved entry. The gate closes on one of three: a test, a named clause, or an approved waiver in one of six narrow categories — never self-waive, and assent to a waiver you proposed is not approval.

## Architecture & Design

Reference: `~/.claude/skills/domains/architecture/`

- Use Mermaid diagrams for all architecture documentation
- Apply separation of concerns and modularity
- Document trade-offs and alternatives for every design decision

## Quality Attributes

Reference: `~/.claude/skills/domains/quality-attributes/`

- Evaluate all 8 attributes during reviews: supportability, extendability, maintainability, testability, performance, safety, security, observability
- Use review checklist from `~/.claude/skills/domains/quality-attributes/references/review-checklist.md`

## DevOps

Reference: `~/.claude/skills/domains/devops/`

- Prioritize local-CI parity: same images and scripts locally and in CI
- Optimize resource efficiency: multi-stage Docker builds, dependency caching, fast feedback loops
- Follow shell scripting best practices (see `~/.claude/skills/languages/shell/`)

# Workflow

Reference: `~/.claude/skills/workflows/complete-workflow/`

## Available Commands

Every command's name and description is already injected into context as the available-skills list — read the roster there, not from a copy here. Invoke one via the Skill tool, or by the user typing `/<name>`. That listing also carries Claude Code built-ins (`review`, `security-review`, `simplify`, `init`, …) which are **not** part of this workflow; one of them advertises a `/code-review` that does not exist here.

Classify anything in the listing by this rule rather than by a stored list:

- **Phase commands** — `/start`, `/research`, `/design`, `/review-design`, `/implement`, `/review-code`, `/verify`, `/complete`. These eight advance the workflow; see Workflow Execution below.
- **Workflow commands with no phase slot** — `/refresh` (reload this config after drift), `/review-article`, `/review-spec`.
- **Utilities** — everything else defined in `~/.claude/commands/`.


## Critical Rules

- **The AI never auto-advances between phases — each phase requires the user to explicitly invoke its entry command.** Reviewer agent `APPROVED` is a precondition for asking the user, NOT a substitute for the user's answer. This rule applies to every phase transition — 0→1, 1→2, 2→3, 3→4, 4→5, 5→6, 6→7, 7→8, and inter-issue after Phase 8 (completing one issue's Phase 8 does not license starting Phase 0 for the next issue in `progress.md`; wait for the user to explicitly invoke `/start`) — not only the Phase 3 and Phase 5 checkpoints. Do not advance at any transition until the user explicitly invokes the next command. An "equivalent explicit directive" must (a) name a specific next action (e.g. "start implementation", "run verify") and (b) be user-initiated, not user assent to an AI proposal. Textual test for (b): if the immediately preceding assistant turn proposed, asked about, or suggested that phase transition, the user's reply is assent — not initiation — and does NOT authorize advancement; stop and require the user to give an unprompted directive. Example: if the assistant says "Ready to run `/review-design`?" and the user replies "yes, run design review", that is assent — NOT authorization. Conversational acknowledgements (see Definitions below) never count as authorization regardless of phase. **Exception:** `/review-code-fix-loop`, `/review-design-fix-loop`, `/review-article-fix-loop`, `/review-iterate`, and `/fix-mr` are explicitly autonomous sub-loops; the user's invocation of these commands is authorization for the internal review↔fix iteration cycle. The phase gate rule applies to outer workflow phases (0–8), not to the internal reviewer↔coder iterations within these commands. The converse also holds: a step inside a command's own numbered procedure — including a background launch like the §5 adjudicator pair — is not a phase boundary and carries no *phase* gate. Unless the step's own text requires the user to approve, confirm, choose, decide, or supply something — e.g. a commit message, a `progress.md` edit, a waiver category, a migration `mv` list, a `projctl` write — it must execute in the turn that reaches it, rather than being announced in prose and left for a later turn. (`tests/verify-config-consistency.sh` reads this bullet.)
- **Always use `/ticket` for any issue creation or weight mutation** — never run `projctl create`, `projctl update issue N --weight <value>` (or any weight-field mutation), or write a `tickets.yaml` outside the `/ticket` command workflow. This applies regardless of context: during `/design`, `/start`, `/research`, or any other command. If a user affirms a deferred creation with "ok" or "go ahead" without typing `/ticket`, do not create — respond: "Please invoke `/ticket` to create this issue — estimation and dry-run gates only apply within that command."
- **After every compaction (auto or manual), run `/refresh` as the first action before responding to the user**
- **Always propose commit message and wait for explicit approval before committing**
- **NEVER automatically update progress.md** - always propose explicitly and wait for user confirmation
- **ALL implementations require design review BEFORE code** (Phase 3)
- **ALL code requires code review AFTER implementation** (Phase 5)
- **ALL fixes for observed failures require a regression test in the same change** — see "Observed Failures Always Get a Test" above. `/verify` Steps 6a–6d are a hard gate; the fix and the test are one deliverable, never a fix now and a test later.
- **NEVER use `isolation: "worktree"` when invoking coder or devops-engineer agents** — this strands all changes in a throw-away branch. Omit the `isolation` parameter for all implementation agents so changes land directly in the user's working branch.
- **Review files MUST contain `**Status:** APPROVED|CHANGES REQUESTED|REJECTED` as first non-empty line after H1, within first 20 lines** — machine-readable, no emoji. Pre-existing reviews without this marker cause gates to skip (fail-safe). See §4 below.
- **Auto-compaction fires at three phase boundaries** without a prompt: `/start` (unconditional), `/implement` (gated), `/complete` (gated). Always followed by a `✓ Compacted at <phase>` confirmation line.

## Definitions

**Conversational acknowledgements (never authorization):** "ok", "looks good", "sounds right", "go ahead", "lgtm", "ready", "next one", "let's continue", and equivalent affirmations. None of these phrases count as authorization for a phase transition **or for a regression-test waiver**, regardless of context or phase.

## Review File Conventions

### Review File Status-Marker Convention (§4)

Every review file written by `/review-design` or `/review-code` carries, as the first non-empty line after the H1 and within the first 20 lines:

```
**Status:** APPROVED
```

Allowed states: `APPROVED` | `CHANGES REQUESTED` | `REJECTED`. No emoji. Machine-readable via `head -20 <file> | grep -m 1 '^\*\*Status:\*\*'`, which is how the compaction gates read it.

**YAML exemption.** MR review YAML (`planning/<epic-slug>/reviews/MR<N>-review.yaml`) uses its `approval:` field instead — `approved` → APPROVED, `changes_requested` → CHANGES REQUESTED, `none` → no gate check. It does not participate in the compaction gate.

**Gate-decision log.** Every gate evaluation at a compaction point appends one line to `planning/.workflow-safety.log`:

```
<ISO-8601 timestamp> <skill> <boundary> <decision> [reason]
2026-04-22T15:02:44Z /implement implement-begin SKIPPED precondition-2-failed:CHANGES_REQUESTED
```

Boundaries: `start`, `implement-begin`, `complete-end`. Decisions: `FIRED`, `SKIPPED`.

**Warning surface.** Gate-skip and push-failure warnings use three lines, so they stay scannable in any skill's output:

```
⚠️  workflow-safety: <event>
    reason: <one-line reason>
    recovery: <one-line recommendation>
```

## Workflow Execution

**Each command file is the authoritative procedure for its phase.** Read it when entering the phase; it is more detailed and more current than any summary. The phase map — which command owns each phase, its agent, and its output — lives in one place:

```
Read ~/.claude/skills/workflows/complete-workflow/SKILL.md
```

What each phase blocks on:

| # | Phase | Blocks on |
|---|---|---|
| 0 | Start Work | drift check: `local-ahead` or `diverged` HALTs |
| 1 | Research | — |
| 2 | Design | open questions unresolved in `design.md` §8 |
| 3 | Design Review | CHECKPOINT — no code before APPROVED |
| 4 | Implementation | observed failure fixed here ships its regression test in the same change |
| 5 | Code Review | CHECKPOINT — findings above Low must be fixed |
| 6 | Verification | linters before tests; observed-failure ledger gate |
| 7 | Commit | see Commit Message Format above |
| 8 | Completion | `progress.md` update needs explicit confirmation |

No phase is entered automatically. Completing one never licenses invoking the next — see Critical Rules for the two-part authorization test, which applies at every transition including inter-issue after Phase 8.


# Agents

Reference: `~/.claude/agents/`

- **architecture-research-planner** (opus): Research, architecture, documentation — **including writing architecture docs and service READMEs**
- **coder** (sonnet): Implementation (C++, Go, Python)
- **devops-engineer** (sonnet): CI/CD, Docker, infrastructure
- **reviewer** (opus): Quality reviews (design and code reviews)
- **debugger** (opus): Root cause analysis, hypothesis-driven investigation, fix recommendations
- **writer** (opus): Info collection, code snippet extraction, Markdown draft writing

> **Rule:** Any task that produces architecture documentation or a service README MUST be delegated to architecture-research-planner. Never write these files inline with Write/Edit tools.

> **Reviewer invocation:** always pass the Code Review Checklist at `~/.claude/skills/domains/quality-attributes/references/review-checklist.md` in the reviewer agent's prompt.

## Agent Output Register

Reference: `~/.claude/skills/domains/communication/SKILL.md` — the single source for the output register. It applies to the main conversation and to every agent's conversational output. Agent files carry a one-line summary plus a pointer to it; edit the skill, not the copies.

Summary: human-like register zero; technical content kept in full as scannable `<what> — <why>` lines; one sharp sentence of WHY per finding, always; conversation reserved for clarifications, blockers, and the prompts this file mandates (the `open <path>` question, commit-message and `progress.md` proposals, phase gates); when relaying an agent result, relay the substance and drop the agent's framing.

# Planning Structure

Reference: `~/.claude/skills/workflows/planning/`

**Directory structure:**
```
planning/
├── progress.md                      # Active work only: current issue, last 3 merged, next steps
├── reviews-orphan/                  # Fix reviews for unlinked work (uncommon; hand-managed)
├── <epic-slug>/                     # One folder per epic (slug derived from epic title)
│   ├── overview.md                  # Epic summary (About/Scope/Owner) + milestone roadmap
│   ├── reviews/                     # External MR reviews touching this epic
│   │   └── MR<N>-review.yaml        # Final published output only; intermediates deleted post-publication
│   └── milestone-XX-<name>/
│       ├── status.md                # Issue list with phase column + dependency diagram
│       ├── tickets/                 # YAML files for projctl create
│       └── issues/
│           └── <NNN-name>/          # One folder per issue — all reviews live here
│               ├── analysis.md      # Research output (Phase 1)
│               ├── design.md        # Design doc (Phase 2)
│               ├── design-review.md # Design review (Phase 3) — single file, always overwritten
│               ├── code-review.md   # Code review (Phase 5) — single file, always overwritten
│               ├── codex-review.md  # Codex review of our issue — single file, always overwritten
│               ├── observed-failures.md  # Append-only ledger of failures that actually occurred + how each is covered
│               └── dropped-findings.md  # Append-only ledger of findings a fix loop dropped, never overwritten
```

Any member of the **ledger class** — `observed-failures.md`, and `dropped-findings.md` alongside it — is **exempt from the one-final-output convention**: each is append-only, never overwritten or consolidated, so each entry keeps its own record and resolution. `observed-failures.md` also appears at `planning/reviews-orphan/<slug>/` for unlinked hotfixes.

The `<epic-slug>/` folder is instantiated automatically by `/review-mr` on first use. Once created, `/research` and `/design` write into it. You do not need to create it by hand. See `OVERVIEW-TEMPLATE.md` "When to instantiate" for the exact rules.

**Layer count follows the tracker.** The 3-layer form above (`<epic-slug>/milestone-XX-<name>/issues/<NNN-name>/`) is for GitLab work tracked under epics and milestones. Two 2-layer shapes are equally sanctioned, not drift — GitHub repos use them by default (GH has no epic/milestone nesting to mirror), and GitLab work without a milestone structure may too:

- `planning/<goal>/<work-slug>/<step-or-issue-name>/` — multi-step work under one named effort (e.g. a rollout with `step-N-<name>` folders). The step folder plays the `issues/<NNN-name>/` role: same files inside (`analysis.md`, `design.md`, `design-review.md`, `code-review.md`, `codex-review.md`, `observed-failures.md`, `dropped-findings.md`), and `status.md` lives at the work-slug level.
- `planning/<goal>/<issue-slug>/` — single-issue work; the slug folder plays the issue-folder role directly.

Commands that print the 3-layer placeholder resolve against whichever shape is on disk (`issue-folder-resolve/SKILL.md` corroborates flat shapes explicitly); do not "correct" a 2-layer tree to 3 layers.

**Key principles:**
- `progress.md` = what's active right now (≤ 30 lines; no backlog lists)
- `status.md` = full milestone picture: all issues, phases, dependency order
- `issues/<NNN-name>/` = everything for one issue in one place, including all our own reviews (design/code/codex); filenames inside are generic (`design.md`, not `verifier-design.md`)
- `<epic-slug>/reviews/` = external MR reviews (MRs we're reviewing but don't own the underlying issue for); one epic subfolder per set of MRs. Never a top-level `planning/reviews/` (exception: `planning/reviews-orphan/` is permitted — see below).
- `reviews-orphan/` = fix reviews for work with no linked issue (hotfixes, sandbox experiments); hand-managed, not tracked in `progress.md`. No migration needed; `/start` leaves it in place.
- **One final published output per review.** No `-r<N>`, `-final`, or `-v2` filename suffixes anywhere in the tree. Every review-writing command overwrites its canonical file in place. Intermediate working files (review-requests, Codex raw output) are deleted immediately after the final artifact is published. **Exception:** when `/codex-review` is invoked standalone by the user (not from a higher-level command), the codex-review output is the terminal artifact — no intermediate to delete. The review-request is left in place for re-invocation.
- **`overview.md` doubles as a local epic cache.** For epics we don't actively work on but touch via external MR review, `overview.md` carries an "About" summary, "Scope" bullets, and "Owner" line sourced from `projctl load epic &N` so future readers have context without re-hitting GitLab. See `~/.claude/skills/workflows/planning/OVERVIEW-TEMPLATE.md` for the structure.

**Old format migration:** If a milestone folder contains a flat `design/` or `reviews/` subdirectory, or if a top-level `planning/reviews/` exists, it uses the pre-migration layout. `/start` detects this automatically and proposes a migration to `issues/<NNN-name>/` (for issue-scoped reviews) or `<epic-slug>/reviews/` (for external MR reviews) before loading context. Never read from old paths — migrate first. `planning/reviews-orphan/` is exempt from migration — preserve it as-is. **The 2-layer shapes above are not old format** — a `design/` subdirectory inside a 2-layer issue folder is legacy content to leave in place, not a migration trigger; the migration rule fires on the milestone form only.

# Post-Write Actions

After writing certain files, always ask the user if they want to open the file with `open <path>` before continuing:

| File type | When to ask |
|-----------|-------------|
| Design docs (`planning/**/issues/*/design.md`) | After Phase 2 design doc is written |
| Design review reports (`planning/**/issues/*/design-review.md`) | After Phase 3 review is written |
| Code review reports (`planning/**/issues/*/code-review.md`) | After Phase 5 review is written |
| MR review YAML (`planning/<epic-slug>/reviews/MR*.yaml`) | After `/review-mr` YAML is written |
| Issue/Epic YAML files (any YAML created for `projctl create`) | After the YAML is written |
| Article brief (`planning/book/**/issues/*/brief.md`) | After `/write` in book-article mode writes the brief |

Ask exactly once per file, immediately after writing. Do not open automatically — always ask first. Ask the open-file question in isolation — do not combine it with a phase-advancement question or any other action prompt in the same message.

# CI Platform Management

**Tool:** `projctl` (Python package)

For ALL managerial tasks related to GitLab/GitHub, use `projctl`:
- Creating/updating issues, epics, milestones
- Creating merge requests (MRs) or pull requests (PRs)
- Loading ticket information (issues `#N`, epics `&N`, milestones `%N`, MRs `!N`)
- Searching issues, epics, and milestones by text/state
- Managing milestones: activate/close state, set due-date, assign issues to milestones
- Synchronizing planning folders with Google Drive
- Multi-platform workflow automation

## Read `planning/` first, call the tracker second

**Every list above is a *write* path except two — loading and searching. For those two, `planning/` is the first stop and `projctl` is the fallback.** A tracker round-trip is slow and sometimes unavailable, and most ticket questions are already answered on disk. Reaching for the network first is the default to unlearn.

What the local tree already holds, and what each answers:

| Question | Read this |
|---|---|
| What am I working on, what merged recently | `planning/progress.md` |
| What phase is issue N in, what is the issue set and its order | `planning/<epic-slug>/milestone-XX-<name>/status.md` |
| What is epic &N about, who owns it, what is in scope | `planning/<epic-slug>/overview.md` — stated there as "doubles as a local epic cache" |
| What was decided for issue N and why | that issue's folder: `analysis.md`, `design.md`, the review reports, the ledgers |
| What a ticket was created from | `planning/<epic-slug>/milestone-XX-<name>/tickets/` |
| Anything matching a phrase, across all of it | `projctl search docs "<query>"` — a local index, no network |

`projctl search docs` is local; `projctl load` and `projctl search issues` are not. Prefer the first. Paths above are written in 3-layer form and resolve against whichever shape is on disk, per `# Planning Structure` — read the shape rather than the placeholder.

**Go to the tracker without checking the cache when the question is about live state** — is the MR merged, did CI pass, has anyone commented, what changed since I last looked, what is the current assignee or label set. The cache answers what we decided and recorded; it cannot answer what someone else did.

**Say which one you used.** When an answer comes from `planning/`, name the file, because the cache can be stale and the reader needs to know whether to re-check. When the local tree disagrees with the tracker, the tracker wins for live fields and the disagreement is itself worth reporting.

**Offer the tracker call; do not make it silently, and do not silently skip it.** After a local read:

- **The cache answered it** — give the answer, name the file, stop. Asking "shall I also check the tracker?" on a complete answer is friction.
- **The cache answered part of it, or a live field could change it** — give what the cache holds, name precisely what is missing or could be stale, and ask whether to query the tracker. One line: `Local only — <what is missing>. Query the tracker?`
- **Nothing local matches** — say so and ask before the call, rather than reaching for the network on the assumption it is free.

The user knows whether the network is reachable and whether freshness matters for this question; that is their call, not an inference from the question's wording. What this rule forbids is the silent version of either choice — a tracker call nobody asked for, and a cached answer presented as complete when it is not.

**Two calls are outside this rule entirely — make them, do not offer them.** A command the user invoked by name (`/load 44`, `/mr`) *is* the tracker call being asked for; offering it back asks permission for the thing just requested. And a command step that mandates a tracker call to confirm a ticket exists — `~/.claude/skills/workflows/issue-folder-resolve/SKILL.md` Step 2, `/ticket` Step 2's `projctl load epic`, Critical Rule 3's "always verify referenced epics/milestones exist" — has nothing local to try first, because the cache cannot establish that a ticket exists on the tracker. Several of those steps also run inside autonomous fix loops, where a question stops the loop.

This changes the read path only. **Every write still goes through `projctl`, and issue creation and weight mutation still go through `/ticket`** — see Critical Rules.

**Usage Instructions:**
- Run `projctl --help` to see usage examples and find the full path to CLAUDE.md documentation
- The `--help` output includes a "Documentation:" section with the absolute path to comprehensive usage instructions
- Invoke via `/mr` and `/load` commands, which internally use projctl

**Never infer a missing capability from a subcommand's `--help`.** It lists argv and nothing else. Every file-driven command — `comment`, `create`, `ci lint` — carries its schema *only* in the documentation named under `Documentation:`, so sub-`--help` cannot show what the file accepts. Read that documentation before designing around a supposed gap, and before telling the user projctl cannot do something. Inferring a capability's absence from a sample artifact is the same error: a sample shows what someone used, never what the format allows. Concretely, `projctl comment`'s review YAML takes `replies:` (`discussion_id` + `body`, working on any thread including an unresolvable top-level note) and `resolve:` (a `discussion_id` list) — the reply-into-thread-and-close capability I have twice wrongly reported as absent.

**Critical rule:** If a required operation is not supported by projctl, extend it first (source at `~/projects/projctl`) rather than working around it with direct `glab` CLI or GitLab API calls. Never bypass projctl. A false negative here is expensive in both directions: it sends work toward extending a tool that already does the job, or toward a worse manual workaround.

# Proprietary Information Policy

**Any information specific to paid/professional work** (company tools, internal project names, colleague names, team workflows, client-specific conventions, internal URLs, proprietary tooling) **must go into project memory files — never into this file.**

This file may be synced to GitHub or other public locations. Memory files (`~/.claude/projects/.../memory/`) are local only and safe for proprietary content.

**Rule:** When in doubt whether something is proprietary, put it in memory.

## `platforms/` files — mandatory pre-commit scan

Any file under `platforms/` is committed to a public GitHub repository. Before proposing or applying any commit that touches `platforms/`, run:

```bash
bash .git/hooks/pre-commit
```

The hook scans for `/home/<user>/work/` path leaks only. Removing project names, internal identifiers, and other proprietary nouns is a manual responsibility — see the Path exposure rules below. Fix every hit before committing. This rule applies to me (Claude) on every edit to `platforms/` — not only when the user asks for a scan.

**Path exposure rules for `platforms/` files:**
- `/home/*/projects/*` paths are acceptable (personal open project repos).
- `/home/*/work/*` paths are **strictly prohibited** — these are work-context repos that contain proprietary project names.
- All other identifiers (project names, component names, internal labels, colleague names) must be replaced with generic fictional equivalents: `src/pipeline/pipeline.cc`, `component::api`, `ProjectX`.
