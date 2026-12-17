---
name: log-time
description: Find the issues worked on today across every repository beside the current project and log the working day against them with projctl timelog. Evidence, logged time and shortfall come from projctl activity --all; hours are split by what that evidence says each ticket actually cost.
---

# Log Time Command

Find the issues worked on today across every repository in the project folder's parent directory, split the unlogged remainder of the working day between them according to what the evidence says each one cost, and post the result with `projctl timelog`.

## Usage

```
/log-time [<YYYY-MM-DD>] [--hours <H>]
```

Defaults to today and an 8-hour day. A date argument logs for an earlier day, which both `projctl activity` and `projctl timelog add --date` accept. `--hours` is forwarded to `projctl activity --all`, which accepts a number above 0 and up to 24.

Run it from a project folder: its parent directory is the root, and every git repository directly inside that root is scanned.

## Where the evidence comes from

**`projctl activity` gathers it. This command does not.** Reflog parsing, mtime comparison, branch and path matching all live in tested Python — an earlier version of this file prescribed the same logic as shell, and two agents following that prose reached different answers about the same repository on the same day. Anything resembling `git reflog | grep` belongs in `projctl`, not here.

The four sources it reports, as `via` values:

| `via` | Evidence | Note |
|---|---|---|
| `planning` | a file under `planning/**/issues/<N>-<slug>/` or `planning/<goal>/<N>-<slug>/` modified on the date | strongest — independent of branch and commit, so it catches design and review days |
| `reflog` | `Ref #<N>` in a `commit` or `commit (amend)` entry | a day's work is usually one commit amended repeatedly, which `git log` cannot see |
| `review` | `planning/<epic>/reviews/MR<N>-review.yaml` modified on the date | an **MR**, not an issue |
| `branch` | branch `<type>/<N>-<slug>`, only where a file was modified on the date | weakest; the file is the evidence, the branch only the label |

An issue commonly appears more than once, corroborated by several sources. That is information, not duplication — `projctl` has already merged it into one `targets[]` row, with every `via` and its `count` kept.

## Actions

### Step 1: Collect the day's evidence, logged time and shortfall

One call, from the project folder:

```bash
projctl activity "<date>" --all --json [--hours <H>]
```

| Exit | Meaning | Do |
|---|---|---|
| `0` | everything scanned and read | continue |
| `1` | report printed, but a repository, glab's host list or a host failed | name every non-null `error` in the report (`repositories[]`, `logged.error`, `logged.instances[]`), then continue |
| `2` | no report: usage error, not inside a git repository, or a linked worktree with no derivable main checkout | report it and stop; an older `projctl` without `--all` also lands here |

`targets[]` is already one row per posting target — merged across directories by GitLab project, kind and id, with every `via` and its `count` under `evidence[]`. Do not collapse anything yourself. `kind` is `mr` for review evidence and `issue` otherwise, so issue `7` and MR `!7` arrive as separate rows; `ref` is the value `timelog add` takes (`7` or `!7`).

A row with `loggable: false` has evidence but no GitLab project `timelog add` can reach (`repositories[].reason` says why). Report it as worked-but-unloggable; it gets no hours.

`logged.total_seconds` is everything logged on the date across every GitLab host glab holds a token for, each row's `logged_seconds` is what is already on that ticket, and `logged.without_evidence[]` lists logged time on tickets with no evidence today. Nothing further is read.

**`unattributed` is reported, never dropped.** It sits on each `repositories[]` entry and carries the events and files that matched no ticket, plus the branch they were on. A day's work that produced nothing attributable is exactly where a silent zero would be wrong.

### Step 2: Split the shortfall by what the day actually cost

The shortfall is `shortfall_seconds` from Step 1. **The shortfall, not the whole day, is what gets allocated** — a day already carrying six logged hours has two left, and proposing eight would double-count the six.

If `shortfall_seconds` is `null`, a logged-time read failed or glab's host list was unreadable, so the logged total is unknown: report the failed read and stop. If it is zero or below, report what is already logged and stop.

**One hour is the minimum loggable unit, and the only unit.** Durations are whole hours; a half-hour share cannot be posted, so each ticket's share is zero hours or a whole number of hours — never a fraction.

**Read the evidence and judge what each ticket cost. That judgement is the allocation** — there is no equal split and no levelling rule to fall back on. Weigh which `via` sources fired for a ticket and how many times — `id`, `via`, and `count` are what `evidence[]` carries, and that is all the judgement has to work with:

| Signal | Reads as |
|---|---|
| `planning` hits, several of them | design or review work — toward most of a day |
| `planning` hits, one | some planning-doc activity — a partial day unless corroborated |
| `reflog` hits, several of them | implementation iteration — several amends read as most of a day |
| `reflog` hits, one | a single commit — an hour |
| `review` hits | reviewing an MR — a pass through the diff, closer to an hour than a full day unless several |
| several `via` sources on one line | the ticket carried the day: research, then implementation |
| a single `branch` hit, nothing corroborating | the weakest evidence there is — an hour, and say that it is thin |

`count` is an input to that judgement, never a formula. Seven planning hits against one is not a 7:1 ratio of hours — count says how often a source fired, not how much any single touch was worth.

Two constraints on the result: the shares are whole hours summing to the shortfall, and it is each ticket's **day total** — its `logged_seconds` plus its new share — that has to look right, not the new share in isolation.

When the shortfall has fewer hours than tickets, the hours go where the day's weight was rather than being spread until nothing meets the floor. Where two tickets carry equal weight, break the tie toward whichever comes first in `targets[]`, which is the earliest found. A ticket that receives no hour is still **reported** as worked-but-unlogged. It was found on real evidence, and a silent omission is how a day's work disappears.

### Step 3: Propose, and wait

Print one line per ticket — repository, ticket, evidence, proposed duration, and the one clause of reasoning behind that duration — plus anything unattributed, every non-loggable row, and everything already logged — including `logged.without_evidence[]`. The reasoning is what makes the split correctable: a share the user disagrees with is only arguable if they can see what it was based on. Then **stop and wait for explicit approval.** The user may adjust any line before anything is posted.

Approval is for the numbers shown. A conversational acknowledgement is not approval; see Definitions in `~/.claude/CLAUDE.md`.

### Step 4: Post

Dry-run first, from the row's `path`:

```bash
cd "<path>" && projctl timelog add <ref> "<duration>" --date "<date>" --dry-run
```

`<ref>` is the row's `ref`: `<N>` for an issue and `!<N>` for a merge request. If the preview matches the approved line, run it again without `--dry-run`. Report what was posted, one line per ticket.

On any failure, stop and report — do not retry with a different duration or a different ticket.

## Constraints

- **This command posts to GitLab.** Steps 1–3 are read-only and safe to run at any time; Step 4 is the only one that writes, and it runs only after explicit approval of the exact numbers.
- **Evidence gathering belongs in `projctl activity`.** If this command needs a signal that command does not report, extend `projctl` — it has tests and this file does not. Reimplementing the logic here is what produced two agents disagreeing about the same day.
- `projctl activity` reads local git and planning state, plus logged time from the GitLab hosts glab holds a token for. Work done on another machine, in a repository outside the project's parent directory, or entirely in a browser is invisible to it, and the command says so rather than silently spreading the day across whatever it happened to find.
- The split is a judgement about a day, not a measurement of it. Nothing here times anything; the evidence says which tickets were worked and roughly how hard, and the rest is inference. It is defensible because it is transparent — every line carries the reasoning that produced it, and the user corrects it before anything is posted — and that is the whole of its claim.
