---
name: usage-track
description: Collect a usage snapshot via ccusage and append a dated entry to the usage-accounting tracking log
---

# Usage Track Command

Append one dated entry to `## Usage tracking log` in `planning/genai-automations/usage-accounting/analysis.md`, so the token-consumption trend after the `/clear` change is recorded rather than re-derived each time.

This is a project-local, temporary command. It exists only while that section is live; when tracking stops, delete this file and `planning/genai-automations/usage-accounting/collect.py` with it.

## Arguments

`$ARGUMENTS` is the `/usage` panel, pasted. The panel is a TUI surface with no machine-readable form, so it cannot be collected — if it is absent, the entry is written from `ccusage` alone and says so. The user runs `/usage`, presses `d` for the day view, and pastes the "What's contributing to your usage?" block.

## Procedure

**1. Find the window.** Read the last `### Entry <date>` heading in the tracking log:

```bash
grep -o '^### Entry [0-9-]*' planning/genai-automations/usage-accounting/analysis.md | tail -1
```

The window starts the day after that date. With no prior entry, default to seven days back.

**2. Collect.** Run the script. It does every calculation, including pricing Kimi, which `ccusage` reports as $0:

```bash
python3 planning/genai-automations/usage-accounting/collect.py \
  --since <YYYYMMDD> --cache "${CLAUDE_JOB_DIR:-/tmp}/tmp"
```

It prints the entry as Markdown with two placeholders: the panel-shares line and the closing `_Reading:_` paragraph. Do not recompute any figure it prints, and do not round or restate one — paste its tables verbatim.

`ccusage` runs through `npx` and is not installed. The first invocation of a session downloads it; allow up to ten minutes.

**3. Fill the panel shares.** With `$ARGUMENTS` present, replace the placeholder line with a table of the contributor hints and their percentages, carrying forward the previous entry's column so the movement is visible:

| Contributor hint | <previous entry date> | <this entry date> |
|---|---:|---:|

Mark a hint that left the panel entirely as `absent` and one that is new as `—` in the older column; a hint leaving the list is a stronger signal than one shrinking. Record the panel's subagent and skill shares below the table as a plain sentence. Both panels are marked "approximate · shares overlap" over a rolling 24h, so always state that two readings cover different workloads and are not a controlled comparison.

With `$ARGUMENTS` absent, delete the placeholder line and write instead, as plain italic text: _No `/usage` panel was captured for this entry._

**4. Write the Reading.** Replace the closing placeholder with one paragraph: what moved, what held, and what would confirm it. Judge movement by `cread/out` and by the largest single session, never by daily cost alone — cost tracks how much work the day contained, and the point of the log is to separate a cheaper day from a lighter one. Name the composition when it explains a share: a research-heavy day and a review-heavy day do not produce comparable subagent tables.

**5. Append and stop.** Append the finished entry to the end of the tracking log. Then report the path and the one-line headline.

Do not commit. Do not update `planning/progress.md`. Do not touch any section of `analysis.md` above `## Usage tracking log` — the rest of that document is dropped work, retained as a record.

## Framing

No dollar figure in this log is a charge. Claude, Codex and Kimi are all used on subscriptions; the constraint being tracked is each subscription's token quota, and the dollar figure is only the index that makes a token from one provider comparable to a token from another. Write every cost as equivalent-work. Never call it spend, cost incurred, or money saved.
