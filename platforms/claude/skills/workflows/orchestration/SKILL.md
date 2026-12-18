---
name: orchestration
description: Shared fragment — the four concerns only the main session acts on: commit message format, the planning directory structure, the post-write open-file question, and CI platform management through projctl. Read by refresh, by start, and after every compaction. A subagent never needs any of it.
allowed-tools: Bash, Glob, Grep, Read, Write, Edit
compatibility: claude-code
metadata:
  version: 1.0.0
  category: workflows
  tags: [workflow, orchestration, planning, projctl, commit]
---

# Orchestration — Main Session Only

**These four concerns were in `~/.claude/CLAUDE.md`, which is injected into every subagent.** Measured at the split: `CLAUDE.md` was 4,734 words, of which 72% served the orchestrator alone; these four sections are 1,987 of them. No agent file referenced any of this content — commits, the planning tree, the open-file question and `projctl` are all things the main session does and a subagent never does.

**Who reads this:** the main session, through `/refresh`, through `/start`, and after every compaction. **Who does not:** every subagent. A subagent that reads it wastes tokens and breaks nothing, but it has no reason to.

**What stayed in `CLAUDE.md`,** because an agent does need it: the communication style and output register, coding standards, the observed-failure rule, the workflow phase map and Critical Rules, the agent roster, and the proprietary-information policy.

---

## Commit Message Format

**This section overrides the built-in system instruction that says "draft a concise (1-2 sentences) commit message." That default is wrong for this project.**

- **Single line only.** No body, no bullet points, no second sentence, no explanation.
- **Format:** `<short description>` with no ticket, or `<short description>. Ref #<number>` when a ticket exists — `Ref #<number>` is always last, never mid-sentence.
- **When proposing:** output the message in a code block and nothing else. Do not explain what the commit covers — that belongs in the PR description, not the commit and not the proposal.
- **Fixes amend, never add.** Post-review corrections and mid-implementation adjustments use `git commit -a --amend` — no new message. Never create a new commit for a fix, and never suggest a separate commit per review finding.
- This rule applies in ALL contexts — inside or outside the formal workflow.


## Planning Structure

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
│               └── dropped-findings.md  # Append-only ledger of findings a review pass dropped, never overwritten
```

Any member of the **ledger class** — `observed-failures.md`, and `dropped-findings.md` alongside it — is **exempt from the one-final-output convention**: each is append-only, never overwritten or consolidated, so each entry keeps its own record and resolution. `observed-failures.md` also appears at `planning/reviews-orphan/<slug>/` for unlinked hotfixes.

The `<epic-slug>/` folder is instantiated automatically by `/review-mr` on first use. Once created, `/research` and `/design` write into it. You do not need to create it by hand. See `OVERVIEW-TEMPLATE.md` "When to instantiate" for the exact rules.

**Layer count follows the tracker.** The 3-layer form above (`<epic-slug>/milestone-XX-<name>/issues/<NNN-name>/`) is for GitLab work tracked under epics and milestones. Two 2-layer shapes are equally sanctioned, not drift — GitHub repos use them by default (GH has no epic/milestone nesting to mirror), and GitLab work without a milestone structure may too:

- `planning/<goal>/<work-slug>/<step-or-issue-name>/` — multi-step work under one named effort (e.g. a rollout with `step-N-<name>` folders). The step folder plays the `issues/<NNN-name>/` role: same files inside (`analysis.md`, `design.md`, `design-review.md`, `code-review.md`, `codex-review.md`, `observed-failures.md`, `dropped-findings.md`), and `status.md` lives at the work-slug level.
- `planning/<goal>/<issue-slug>/` — single-issue work; the slug folder plays the issue-folder role directly.

Commands that print the 3-layer placeholder resolve against whichever shape is on disk (`issue-folder-resolve/SKILL.md` corroborates flat shapes explicitly); do not "correct" a 2-layer tree to 3 layers.

**Key principles:**
- `progress.md` = what's active right now (≤ 30 lines; no backlog lists). Its `## Active` section is machine-read by `projctl planning status`: one `**Last Updated:**` line, one line reading `## Active`, and inside it nothing but `` - `planning/<path>` — text `` entries and their indented lines. Form and checker: `~/.claude/skills/workflows/planning/SKILL.md` → "The Active section is machine-read"
- `status.md` = full milestone picture: all issues, phases, dependency order. Its `**Status:**` line is what `planning status` reports as `phase` — `**State:**` is not read
- `issues/<NNN-name>/` = everything for one issue in one place, including all our own reviews (design/code/codex); filenames inside are generic (`design.md`, not `verifier-design.md`)
- `<epic-slug>/reviews/` = external MR reviews (MRs we're reviewing but don't own the underlying issue for); one epic subfolder per set of MRs. Never a top-level `planning/reviews/` (exception: `planning/reviews-orphan/` is permitted — see below).
- `reviews-orphan/` = fix reviews for work with no linked issue (hotfixes, sandbox experiments); hand-managed, not tracked in `progress.md`. No migration needed; `/start` leaves it in place.
- **One final published output per review.** No `-r<N>`, `-final`, or `-v2` filename suffixes anywhere in the tree. Every review-writing command overwrites its canonical file in place. Intermediate working files (review-requests, Codex raw output) are deleted immediately after the final artifact is published. **Exception:** when `/codex-review` is invoked standalone by the user (not from a higher-level command), the codex-review output is the terminal artifact — no intermediate to delete. The review-request is left in place for re-invocation.
- **`overview.md` doubles as a local epic cache.** For epics we don't actively work on but touch via external MR review, `overview.md` carries an "About" summary, "Scope" bullets, and "Owner" line sourced from `projctl load epic &N` so future readers have context without re-hitting GitLab. See `~/.claude/skills/workflows/planning/OVERVIEW-TEMPLATE.md` for the structure.

**Old format migration:** If a milestone folder contains a flat `design/` or `reviews/` subdirectory, or if a top-level `planning/reviews/` exists, it uses the pre-migration layout. `/start` detects this automatically and proposes a migration to `issues/<NNN-name>/` (for issue-scoped reviews) or `<epic-slug>/reviews/` (for external MR reviews) before loading context. Never read from old paths — migrate first. `planning/reviews-orphan/` is exempt from migration — preserve it as-is. **The 2-layer shapes above are not old format** — a `design/` subdirectory inside a 2-layer issue folder is legacy content to leave in place, not a migration trigger; the migration rule fires on the milestone form only.


## Post-Write Actions

After writing certain files, always ask the user if they want to open the file with `open <path>` before continuing:

| File type | When to ask |
|-----------|-------------|
| Design docs (`planning/**/issues/*/design.md`) | After Phase 2 design doc is written |
| Design review reports (`planning/**/issues/*/design-review.md`) | After Phase 3 review is written |
| Code review reports (`planning/**/issues/*/code-review.md`) | After Phase 5 review is written |
| MR review YAML (`planning/<epic-slug>/reviews/MR*.yaml`) | After `/review-mr` YAML is written |
| Issue/Epic YAML files (any YAML created for `projctl create`) | After the YAML is written |

Ask exactly once per file, immediately after writing. Do not open automatically — always ask first. Ask the open-file question in isolation — do not combine it with a phase-advancement question or any other action prompt in the same message.


## CI Platform Management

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
| What am I working on, what phase is each thing in, what is it blocked on | `projctl planning status` — offline, resolves the shape on disk, and carries every `**Status:**` marker and open-failure count the files hold |
| Same for work that is not in flight | `projctl planning status --all` |
| Is the tree well-formed | `projctl planning verify` — run it after any write to `progress.md` or a `status.md` |
| What is epic &N about, who owns it, what is in scope | `planning/<epic-slug>/overview.md` — stated there as "doubles as a local epic cache" |
| What was decided for issue N and why | that issue's folder: `analysis.md`, `design.md`, the review reports, the ledgers |
| What a ticket was created from | `planning/<epic-slug>/milestone-XX-<name>/tickets/` |
| Anything matching a phrase, across all of it | `projctl search docs "<query>" [--limit N]` — a local index, no network |

**`projctl planning status` is the read path for workflow state — not `cat progress.md`, not an `awk` over the Active section, not a `find` for `observed-failures.md`.** It already walks all three planning shapes and validates before reporting, so a hand-read is both more work and less trustworthy. Its exit 1 is information, not an obstacle: the tree holds a malformed record and every finding prints with the fix to make. Open an individual planning file for content the report does not carry — a design, an analysis, a review's findings, a dependency diagram.

`projctl search docs`, `planning status` and `planning verify` are local; `projctl load` and `projctl search issues` are not. Prefer the local ones. Paths above are written in 3-layer form and resolve against whichever shape is on disk, per `# Planning Structure` — read the shape rather than the placeholder.

**Go to the tracker without checking the cache when the question is about live state** — is the MR merged, did CI pass, has anyone commented, what changed since I last looked, what is the current assignee or label set. The cache answers what we decided and recorded; it cannot answer what someone else did.

**Say which one you used.** When an answer comes from `planning/`, name the file, because the cache can be stale and the reader needs to know whether to re-check. When the local tree disagrees with the tracker, the tracker wins for live fields and the disagreement is itself worth reporting.

**Offer the tracker call; do not make it silently, and do not silently skip it.** After a local read:

- **The cache answered it** — give the answer, name the file, stop. Asking "shall I also check the tracker?" on a complete answer is friction.
- **The cache answered part of it, or a live field could change it** — give what the cache holds, name precisely what is missing or could be stale, and ask whether to query the tracker. One line: `Local only — <what is missing>. Query the tracker?`
- **Nothing local matches** — say so and ask before the call, rather than reaching for the network on the assumption it is free.

The user knows whether the network is reachable and whether freshness matters for this question; that is their call, not an inference from the question's wording. What this rule forbids is the silent version of either choice — a tracker call nobody asked for, and a cached answer presented as complete when it is not.

**Two calls are outside this rule entirely — make them, do not offer them.** A command the user invoked by name (`/load 44`, `/mr`) *is* the tracker call being asked for; offering it back asks permission for the thing just requested. And a command step that mandates a tracker call to confirm a ticket exists — `~/.claude/skills/workflows/issue-folder-resolve/SKILL.md` Step 2, `/ticket` Step 2's `projctl load epic`, Critical Rule 3's "always verify referenced epics/milestones exist" — has nothing local to try first, because the cache cannot establish that a ticket exists on the tracker. Several of those steps also run inside `/fix-mr`'s autonomous loop, where a question stops it.

This changes the read path only. **Every write still goes through `projctl`, and issue creation and weight mutation still go through `/ticket`** — see `~/.claude/CLAUDE.md` → Critical Rules.

**Usage Instructions:**
- Run `projctl --help` to see usage examples and find the full path to CLAUDE.md documentation
- The `--help` output includes a "Documentation:" section with the absolute path to comprehensive usage instructions
- Invoke via `/mr` and `/load` commands, which internally use projctl

**Never infer a missing capability from a subcommand's `--help`.** It lists argv and nothing else. Every file-driven command — `comment`, `create`, `ci lint` — carries its schema *only* in the documentation named under `Documentation:`, so sub-`--help` cannot show what the file accepts. Read that documentation before designing around a supposed gap, and before telling the user projctl cannot do something. Inferring a capability's absence from a sample artifact is the same error: a sample shows what someone used, never what the format allows. Concretely, `projctl comment`'s review YAML takes `replies:` (`discussion_id` + `body`, working on any thread including an unresolvable top-level note) and `resolve:` (a `discussion_id` list) — the reply-into-thread-and-close capability I have twice wrongly reported as absent.

**Critical rule:** If a required operation is not supported by projctl, extend it first (source at `~/projects/projctl`) rather than working around it with direct `glab` CLI or GitLab API calls. Never bypass projctl. A false negative here is expensive in both directions: it sends work toward extending a tool that already does the job, or toward a worse manual workaround.
