---
name: planning
description: Planning directory structure and progress tracking workflow. Use when organizing project work, creating planning files to follow the standard planning structure, or recording planning state through the projctl planning writers.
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

**Contains:**
- Current active milestone/epic
- Tasks in progress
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

- `planning/<goal>/milestone-XX/issues/<NNN-name>/` — design: complete — design.md written, awaiting review
  - on-device: run
  - design review: ✅ APPROVED — ready for implementation

## Recently merged

...
```

- **Exactly one `**Last Updated:**` line**, with a date.
- **Exactly one line reading `## Active`** — the heading takes no suffix. `## Active Work` and `## Active Goal: <x>` are not it.
- **Every entry is `` - `planning/<path>` `` followed by text**, and the path resolves to a folder inside `planning/`. One entry per folder.
- **Every other line in the section is indented under an entry**, or blank. A phase line, an `on-device:` line and a review verdict are indented continuation lines of their entry — never new top-level bullets.
- **A line's key is the text before its first `: `** — one key per kind of fact, the same string every time: `on-device`, `verification`, `mr`, `mr-review`, `research`, `design`, `implementation`, and the review labels `design review`, `code review` and `fix review`. `projctl planning record` replaces the line carrying its key.
- **A `## Next` bullet for work that has a folder is headed `` - `planning/<path>/` — ``** — a hyphen, a space, the folder in backticks with its trailing `/`, a space, an em dash and a space. `projctl planning complete` removes only bullets with that head; any other separator after the folder leaves the bullet unkeyed, and it stays.
- **Nothing else lives between `## Active` and the next heading** — no `---` rule, no prose note, no table. An empty Active section is valid and is how "nothing in flight" is written; the note about why goes under another heading.

Every write to these records goes through a writer — `projctl planning record`, `record-status` or `complete` (see `### Writer Calls`) — which validates the whole tree before and after its write. The one hand edit left is `/complete`'s trim of `## Recently merged`, and `projctl planning verify` runs after it. `verify` also checks that `design.md`, `design-review.md`, `code-review.md` and each `status.md` up the tree carry a `**Status:**` value in their first 20 lines (`**State:**` is not read), and that each `observed-failures.md` entry carries exactly one `**Status:**` of `open`, `covered`, `waived` or `out-of-scope`. Full rule list: `projctl/CLAUDE.md` → Planning Status.

### overview.md
**Purpose:** High-level roadmap for the epic

**Contains:**
- Goal description (2-3 sentences)
- Milestone list (3-5 lines per milestone)
- Dependency chain
- Execution phases
- Work items — one line per work-item folder, written by `projctl`

**Style:** Concise, focus on WHAT not HOW

### status.md
**Purpose:** Full milestone picture — all issues, phases, dependency order
**Updated:** When issue phase changes

**Contains:**
- Issue table with phase column (see canonical vocabulary below)
- Dependency order diagram
- Artifact index (links to issue folders)

**Style:** Scannable table; no backlog lists in progress.md

**Key:** a status-table row names its work item in a cell reading exactly `` `planning/<path>/` ``, trailing `/` included. The writers set the Phase and Notes cells of that row only; a row without that cell is unkeyed, and the writers leave it unchanged and report it. A flat folder's own `status.md` carries a `**Status:**` line within its first 20 lines, which holds the phase, with an optional `**Notes:**` line directly below it; no writer creates that line.

### Canonical Phase Vocabulary

Every `--phase` value passed to `projctl planning record-status` or `complete` MUST be exactly one of these labels:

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

Do not invent new phase labels. A transition not listed here passes `--notes` alone, which leaves the phase as it is.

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
- A fact about in-flight work → `projctl planning record <folder> <key> "<text>"`, into its Active entry; a folder with no entry gets one
- A phase or notes change → `projctl planning record-status <folder> --phase "<phase>" [--notes "<notes>"]`, into the nearest `status.md`
- A goal overview line outside completion → `projctl planning record-overview <folder> "<text>"`, into `planning/<goal>/overview.md` → `## Work items`
- Finished work → `projctl planning complete <folder> "<text>" --phase "merged ✅" --notes "<notes>" --overview "<title>, merged ✅"`, run by `/complete` alone
- A write no writer covers is not made

`<folder>` is the path the site already resolved — the Active entry's path from `projctl planning status`, or its `issue_folder` input — never a folder looked up by number.

### Writer Calls

Every writer call quotes each value that holds a space and acts on the exit code (contract: `projctl/CLAUDE.md` → Planning Status):

| Exit | What the writer did | The site |
|---|---|---|
| 0 | printed `written:`, `unchanged:` or `absent:` per record | continues, relaying each `absent:` line |
| 1 | printed findings and wrote nothing | stops the step and reports the findings; a finding can sit in another folder's record, so the user fixes it and re-runs the step |
| 2 | refused the input, a symlinked target or a concurrent change; stdout empty | stops the step and reports the call and its message; a `complete` message ending `rerun` names any file already replaced, and running the step again converges |

An `absent:` line ending `no status.md from the folder up to planning/` or `<file> does not exist` means the folder's shape has no such record. Any other reason names an existing file the writer cannot address — no row keyed by the folder, a keyed row with no Phase or Notes cell, or no `**Status:**` line — and the site reports that record as left unchanged. A phase or notes value holding `|` or a line break exits 2.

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

## References

See `references/` directory for:
- Detailed planning templates
- Example progress files
- Status file formats
