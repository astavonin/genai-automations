---
name: planning
description: Planning directory structure and progress tracking workflow. Use when organizing project work, creating planning files, or updating progress.md and status.md to follow the standard planning structure.
allowed-tools: Glob, Grep, Read, Write, Edit
compatibility: claude-code
metadata:
  version: 1.0.0
  category: workflows
  tags: [planning, workflow, project-management]
---

# Planning Skill

Planning directory structure and progress tracking workflow.

## Directory Structure

```
planning/
├── progress.md                           # Active work only: current, last 3 merged, next steps
├── reviews-orphan/                       # Fix reviews for unlinked work (uncommon; hand-managed)
├── <epic-slug>/
│   ├── overview.md                       # Epic summary + milestone roadmap
│   ├── reviews/                          # External MR reviews touching this epic
│   │   └── MR<N>-review.yaml             # Final published output only
│   └── milestone-XX-<name>/
│       ├── status.md                     # Issue list with phase + dependency diagram
│       ├── tickets/                      # YAML files for projctl create
│       └── issues/
│           └── <NNN-name>/              # One folder per issue
│               ├── analysis.md          # Research findings (Phase 1)
│               ├── design.md            # Design proposal (Phase 2)
│               ├── design-review.md     # Design review (Phase 3)
│               ├── code-review.md       # Code review (Phase 5)
│               ├── codex-review.md      # Codex review of our issue
│               ├── observed-failures.md # Append-only ledger of failures that actually occurred
│               └── dropped-findings.md  # Append-only ledger of findings a review pass dropped
```

## File Purposes

### progress.md (Root Level)
**Purpose:** Current active work tracking
**Updated:** Daily/frequently

**Contains:**
- Current active milestone/epic
- Tasks in progress
- Blockers
- Next immediate steps
- Timestamp

**Style:** Brief bullet points

#### The Active section is machine-read — `projctl planning status` parses it

`projctl planning status` reports one item per Active entry and `projctl planning verify` lists every malformed record with the fix to make. Both are offline and read-only. **A progress.md that does not validate has no status report at all** — `status` prints findings and no table on exit 1, so a free-prose Active section silently costs every reader the report.

The form, which the whole file must hold:

```markdown
# Current Work Progress

**Last Updated:** <YYYY-MM-DD>

## Active

- `planning/<goal>/milestone-XX/issues/<NNN-name>/` — <state, one line>
  - on-device: run
  - design review ✅ APPROVED — ready for implementation

## Recently merged

...
```

- **Exactly one `**Last Updated:**` line**, with a date.
- **Exactly one line reading `## Active`** — the heading takes no suffix. `## Active Work` and `## Active Goal: <x>` are not it.
- **Every entry is `` - `planning/<path>` `` followed by text**, and the path resolves to a folder inside `planning/`. One entry per folder.
- **Every other line in the section is indented under an entry**, or blank. A phase line, an `on-device:` line and a review verdict are indented continuation lines of their entry — never new top-level bullets.
- **Nothing else lives between `## Active` and the next heading** — no `---` rule, no prose note, no table. An empty Active section is valid and is how "nothing in flight" is written; the note about why goes under another heading.

Run `projctl planning verify` after any edit to `progress.md` or a `status.md`. It also checks that `design.md`, `design-review.md`, `code-review.md` and each `status.md` up the tree carry a `**Status:**` value in their first 20 lines (`**State:**` is not read), and that each `observed-failures.md` entry carries exactly one `**Status:**` of `open`, `covered`, `waived` or `out-of-scope`. Full rule list: `projctl/CLAUDE.md` → Planning Status.

### overview.md
**Purpose:** High-level roadmap for the epic
**Updated:** When milestones added/completed

**Contains:**
- Goal description (2-3 sentences)
- Milestone list (3-5 lines per milestone)
- Dependency chain
- Execution phases

**Style:** Concise, focus on WHAT not HOW

### status.md
**Purpose:** Full milestone picture — all issues, phases, dependency order
**Updated:** When issue phase changes

**Contains:**
- Issue table with phase column (see canonical vocabulary below)
- Dependency order diagram
- Artifact index (links to issue folders)

**Style:** Scannable table; no backlog lists in progress.md

### Canonical Phase Vocabulary

Every command that updates the Phase column in `status.md` MUST use exactly these labels:

| Phase | Meaning | Set by |
|-------|---------|--------|
| `backlog ⏳` | Not started | Initial state |
| `research ✅` | `analysis.md` written | `/research` |
| `design 📝` | `design.md` written, awaiting review | `/design` |
| `changes requested 🔄` | Review returned CHANGES REQUESTED (design or code) | `/review-design` or `/review-code` |
| `implementing 🔨` | Design approved, implementation in progress | `/review-design` APPROVED |
| `code review ⏳` | Implementation done, awaiting code review | `/implement` |
| `code review ✅` | Code review APPROVED, ready for MR | `/review-code` APPROVED |
| `in review 👀` | MR open, awaiting human review | `/mr` |
| `merged ✅` | MR merged and closed | `/complete` |
| `rejected ❌` | Review returned REJECTED — redesign required | `/review-design` or `/review-code` |

Do not invent new phase labels. If a transition is not listed here, leave the Phase column unchanged and record the event in the Notes column only.

### issues/<NNN-name>/
**Purpose:** All artifacts for one issue in one place
**Updated:** During research, design, review phases

**Contains:**
- `analysis.md` — research findings (Phase 1)
- `design.md` — design proposal (Phase 2)
- `design-review.md` — design review (Phase 3)
- `code-review.md` — code review (Phase 5)
- `codex-*.md` — codex review outputs (optional)
- Any member of the **ledger class** — `observed-failures.md`, and `dropped-findings.md` alongside it — is **exempt from the one-final-output convention**: each is an append-only ledger, never overwritten or consolidated, so each entry keeps its own record.
  - `observed-failures.md` — ledger of failures that actually occurred and how each is covered (written by `/diagnose`, `/ci-debug`, and `/fix-mr`'s Fix Chain, resolved by `/implement`, read by `/verify` and the review commands). Also valid at `planning/reviews-orphan/<slug>/` for unlinked hotfixes.
  - `dropped-findings.md` — ledger of findings a review pass dropped, written by `/review-code`'s and `/review-design`'s `## Actions`, against the folder, on every outcome — not only a fix-route close, since §5 can refute or split a finding in a pass that still approves. One entry per drop, or one dated `No findings dropped` entry per pass that drops none. Read by the orchestrator and pasted whole into every provider prompt — never Read by an agent itself. Entry format:

    ```markdown
    # Dropped Findings — <issue or fix name>

    ## <YYYY-MM-DD> <the dropped finding, restated in one line>
    **Round:** <review command, round N>
    **Dropped by:** <§5, both refuted | §5, split | orchestrator | provider>
    **Why:** <free text — the refuting ground, or why this is recorded though still believed live>

    ## <YYYY-MM-DD> No findings dropped
    **Round:** <review command, round N>
    ```

    An entry carries no `**Status:**` field, no finding ID, and no severity. An entry body quotes code or config in a backtick fence and never uses `~~~` — the outer paste fence into a reviewer prompt is `~~~markdown`, and an entry's own `~~~` would end that section early.

**Style:** Detailed technical content; filenames inside the folder are generic (no issue-number prefix)

**Key Difference:**
- `status.md` = WHAT phase each issue is in
- `issues/<NNN-name>/` = HOW — the full design and review record for that issue

## Workflow Integration

### Starting Work
1. `projctl planning status` — the Active entries with each one's phase, review markers and open-failure count, read from the tree in one call. Add `--all` for every issue folder, `--json` to parse it.
2. Open an issue folder only for what the report leaves unanswered — the design, the analysis, a review's findings.
3. Load live state for every active issue and open MR: `projctl load issue N` / `projctl load mr N`

### Research & Design
1. Create `issues/<NNN-name>/` directory
2. Research phase → `issues/<NNN-name>/analysis.md`
3. Design phase → `issues/<NNN-name>/design.md`

### Progress Updates
- Active issue changes: Update `progress.md`
- Issue phase changes: Update phase column in `status.md`
- Then `projctl planning verify` — an edit that breaks the form costs every later reader the status report

## File Location Rules

**ALL project-related files go under `planning/`, never `/tmp` or other system directories.**

This includes:
- YAML input files for `projctl` (tickets, epics) → `planning/<epic-slug>/milestone-XX/tickets/`
- MR review YAMLs → `planning/<epic-slug>/reviews/MR<N>-review.yaml` (grouped by the epic the MR touches; never at top level)
- Design, analysis, review artifacts → `planning/<epic-slug>/milestone-XX/issues/<NNN-name>/`

`/tmp` is for throwaway system scratch only. If a file is related to the project — even if it is a draft pending user confirmation — it belongs in `planning/`.

## Planning Principles

### Concise Over Comprehensive
- Use task checklists
- Focus on WHAT needs to be done
- Brief descriptions (3-5 sentences)
- Status indicators (✅ 🔶 🔴 ⬜)

### Separate Tracking from Design
- Don't put architecture diagrams in `status.md`
- Don't put code snippets in `status.md` or `progress.md`
- Don't put detailed design in `status.md`
- ✅ DO: Put architecture/design in `issues/<NNN-name>/` folder
- ✅ DO: Keep `status.md` as the phase table + dependency diagram only
- ✅ DO: Keep `progress.md` to ≤ 30 lines — active item, last 3 merged, next steps

#### Entry Form — One Line, ≤ 25 Words

Applies to every entry in `progress.md` and `status.md`. The `≤ 30 lines` cap above bounds lines, not words: a 90-word bullet is still one line and passes it, which is why this cap exists alongside it. `overview.md` is out of scope — `OVERVIEW-TEMPLATE.md` sets its form.

- ✅ DO: State the current fact, its date, and its ticket. Nothing else fits in 25 words.
- ✅ DO: Put the WHY in `issues/<NNN-name>/analysis.md` or `design.md`, and point the entry at that file.
- ❌ DON'T: write a WHY clause or a consequence chain into the entry. "This also removes…", "since…", "so a missing board is a wait rather than a fault" — all of it belongs in the issue folder.
- ❌ DON'T: record the file's own history. "The entry previously here named a serial that no longer enumerates and was dropped" — git holds that.

Wrong — one line, a consequence chain, and a coined phrase ("the only prove-first host"):

```markdown
- **The local bench board is dead (D-19, 2026-10-12)** — does not boot at all, no cause established, diagnosis blocked on a UART cable. On-device verification has no bench host; it runs on HIL through the `ota-e2e` job meanwhile. This also removes the fleet's only prove-first host for WiFi-risky actions, since HIL WiFi cannot be restored remotely (D-12).
```

Right:

```markdown
- 🔴 Bench board dead since 2026-10-12 (D-19) — blocked on UART cable. On-device verification runs on HIL.
- 🔶 HIL: 0–2 boards online, selected dynamically; never address by serial. See `issues/<NNN-name>/analysis.md`.
```

### Update Frequently
- `progress.md` - daily or every work session
- `status.md` - weekly or when status changes
- `overview.md` - when milestones added/completed

## References

See `references/` directory for:
- Detailed planning templates
- Example progress files
- Status file formats
