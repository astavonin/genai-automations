---
name: active
description: Short status for every active task — local planning state plus live in-session work, no tracker calls
---

# Active Command

Answer one question: **what is in flight right now, and what is each thing waiting on.**

This is a read. It spawns no agents, re-runs no gates, writes nothing, and makes no tracker call. It is cheap by design — the user invokes it to re-orient, often after a context break, and an `/active` that costs a minute of tool calls defeats its purpose.

## Sources, in order

**1. Live session state — check this first, because no file holds it.** This is the half a planning-file read cannot answer and is usually what the user most wants:

- Background agents and tasks still running, and what each was asked to do. If a notification has not arrived, the agent is running and its results are unknown — say that, never predict them.
- `git status --porcelain` and the delta against the last commit: uncommitted work is active work.
- Gate results observed **in this session** (build, test, lint exit codes), with their provenance — see Provenance below.

**2. `projctl planning status` — one call for the whole local picture.** It reads the Active entries of `planning/progress.md`, and for each names the folder, its note, the phase from the nearest `status.md`, the `**Status:**` of `design.md` / `design-review.md` / `code-review.md`, and the count of still-`open` `observed-failures.md` entries. Offline, read-only, no tracker call, and it resolves whichever of the three planning shapes is on disk.

```bash
projctl planning status --json
```

Prefer `--json` here: the fields are exactly the status table's columns, so no parsing of prose is involved. `--all` widens it from the Active entries to every issue folder — use it only when the user asks about work that is not in flight.

**3. Exit 1 means the report did not run.** `status` validates the tree first and prints findings instead of a table. Report the findings as the blocker they are — nothing downstream can read planning state until they are fixed — and name `projctl planning verify` as the re-check. Do not fall back to hand-reading `progress.md`: a malformed Active section is why the entries cannot be trusted. Exit 2 means it could not read at all (no `planning/`, not a git work tree); say so and fall through to live session state alone.

**4. The issue folders of anything the report leaves open** — the finding text of a review that returned CHANGES REQUESTED, a `design.md` still `Draft`, which failure an `open_failures` count refers to. The report gives the markers; the folder gives what they are about, and that is the column that matters most.

**No tracker call.** `projctl load` and `projctl search issues` hit the network and answer about live remote state — merged, pipeline, comments, assignee. A status request is about our own work in progress, which the local tree already records. If a row genuinely needs a live field, mark it and offer the call in one line (`Local only — <what is missing>. Query the tracker?`); do not make it silently and do not silently omit it.

## Output

One table, one row per active task, most active first. Columns: the task, and its state.

Each state cell carries what the task is waiting on, not a description of what it is. "Awaiting `/review-design`" beats "design phase". A blocked row names the blocker. A running row says what is running and that results are unknown.

**Hard limits:**

- **One row per task. No row longer than two sentences.**
- **Nothing that is not active.** Completed work belongs in `progress.md`, not here. A row whose only content is "done" earns a single word or no row at all.
- **No preamble, no narration, no summary paragraph after the table.**
- **Name the commands the user must invoke.** The AI never auto-advances a phase, so a row sitting at a gate is waiting on *the user* — say which command. This is the single most useful thing a status can carry.

**Provenance is mandatory on any gate or test number.** Distinguish a result observed in this session from one an agent reported, because an agent's reported success has twice turned out to be a compound command's exit status rather than the operation's. Write "verified this session" or "reported by the implementing agent" — never an unattributed green.

**Flag staleness rather than hiding it.** If `progress.md`'s `**Last Updated:**` predates work that has visibly happened, say so in one line — a status built on a stale file is worse than no status, and `progress.md` is updated only on explicit confirmation, so drift is expected.

After the table, add findings **only** when they change what to do next: a discovered blocker, a contradiction between two sources, a result that invalidates an earlier conclusion. Two or three lines at most, each a fact. Where there is nothing of that kind, the table is the whole answer.

## What not to do

- Do not re-run `./dev.sh build`, `test`, `itest` or `lint` to freshen a number. Report the last observed result with its provenance, and say it is the last observed result.
- Do not open a review, a design doc or an analysis in full to summarise it. `projctl planning status` already carries every status marker; open the file only for the blocking fields behind one.
- Do not re-walk `planning/` by hand — no `awk` over `progress.md`, no `find` for `observed-failures.md`, no `cat` of a milestone `status.md`. One `projctl planning status` call is all three, and a hand-read disagreeing with it is a bug in the hand-read.
- Do not update `progress.md` or `status.md`. Those need explicit user confirmation and this command does not ask for it.
- Do not propose the next phase. Naming which command a row awaits is reporting; suggesting the user run it is advancing, and the two-part authorization test in `~/.claude/CLAUDE.md` → Critical Rules applies.
