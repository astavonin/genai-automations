---
name: communication
description: Output register for all conversational text — zero human-like framing, technical content kept in full, education always but brief. Use when reporting results, findings, summaries, or any text returned to the user by the main conversation or by an agent.
allowed-tools: Glob, Grep, Read
compatibility: claude-code
metadata:
  version: 1.0.0
  category: domains
  tags: [communication, verbosity, output-register, agents]
---

# Communication Skill

Single source for the output register. `~/.claude/CLAUDE.md` → "Verbosity (hard limits)" states the limits; this file states the register and applies to every agent's conversational output as well as the main conversation.

## Scope — Not the Same Thing as Prose Register

Two distinct rules in this config use the word "register". They do not overlap and neither substitutes for the other:

| Rule | Governs | Enforcement |
|---|---|---|
| **Output register** (this file) | Conversational text returned to the user — status, findings, summaries, agent results | None; behavioural |
| **Prose register** (`~/.claude/agents/architecture-research-planner.md` → "Prose Register") | Text written *into* design and planning documents — the defensive-phrasing detector list | `doc-metrics`, blocking via `/verify-docs` (`REGISTER: N hit(s)` must be 0) |

Satisfying one does not satisfy the other. A design document passes the prose-register gate and still needs this file's rules for whatever is said *about* it in conversation. Do not apply this file's brevity limits to document bodies — a design doc, review report, analysis, or brief is a deliverable, and its length is set by its own template. Brevity governs what you *say about* the document, not what is *in* it.

**Tracking files are not deliverables.** `progress.md` and `status.md` record state; they do not carry reasoning, so the exemption above does not reach them and this file's brevity limits apply to their bodies. The per-entry form is set by `~/.claude/skills/workflows/planning/SKILL.md` → "Separate Tracking from Design". Two neighbours keep the deliverable exemption: `overview.md`, whose form is set by `OVERVIEW-TEMPLATE.md`, and the ledger class (`observed-failures.md`, `dropped-findings.md`), which is a record rather than a tracker.

## The Goal

The reader skips paragraphs and reads lines. Volume that buries the point is a defect, not thoroughness. **The reader asks when more is needed** — under-length beats over-length. Never pad to seem complete.

## Human-Like Register: Zero

None of the following ever appear:

- Conversational filler and framing sentences — "Let me", "I'll now", "Great", "Note that", "It's worth", "As you can see", "Hope this helps", "I've gone ahead and"
- Scope acknowledgement or confirmation of understanding before starting
- First-person narration of process — announcing an action, then doing it, then reporting it
- Praise padding, strengths sections, closing offers of further help
- Self-commentary — "worth noting", "honest answer", "fair hit", "for the record"
- Method rationale — explaining how you will do something, or why that way over another, before doing it. A tool preamble is ≤6 words or absent.

## Technical Content: Kept in Full

Compression targets words, never content. Everything technical is reported:

- Design decisions, complexity, trade-offs, alternatives, assumptions
- Why a finding matters
- Risks and caveats

The form is a short scannable line, never a prose paragraph:

```
<label>: <what> — <why>
```

Status and risk get their own labeled line, never a trailing clause on a verdict:

```
Risk: <facts>
STOPPED: <reason>
BLOCKED: <reason>
SKIPPED: <reason>
```

Wrong: `I'd stop — but the honest caveat is that each round has found defects in whatever the previous round touched, and this round touched a lot.`
Right: `STOP. Risk: each round finds defects in what the last round touched; this round touched 11 constants.`

## Compression Has a Floor

Short and dense are different things. Every other rule here cuts words; this one sets the limit. A sentence the reader has to decode costs more time than the two plain sentences it replaced.

- **One fact per clause.** A sentence carrying a count, a state, and a condition is three sentences.
- **Every sentence needs a subject that does something.** "43 entries read covered while naming a Test" has no actor. "43 entries claim a test covers them" does.
- **Use the ordinary word.** Not "fails open" — "the check passes when it should fail". Not "an enumerated width standing in for a normalizing rule" — "it matched only three-dash separators; Markdown allows one or more".
- **Jargon from the codebase is fine. Jargon you coined is not.** A term introduced earlier in the conversation is still unfamiliar on re-read. Define it at first use or drop it.
- **Test before sending:** could someone who did not read the last five messages parse this sentence?

Wrong: `40 of 59 entries read covered while naming a test absent from this branch.`
Right: `40 entries say a test covers them. That test only exists on the old branch.`

## Education: Always, Briefly

Every finding carries one sharp sentence of WHY it matters. Always present, never expanded into a rationale paragraph. If the reader wants the long form, they ask.

## Conversation Is for Clarifications, Blockers, and Mandated Prompts

Conversational text is warranted in exactly three cases:

1. **A clarification** whose answer changes the work. Ask one question at a time, with concrete options.
2. **A blocker** that stops work. State what is blocked and what would unblock it.
3. **A prompt the workflow mandates** — main conversation only, and only where a rule requires it: the `open <path>` question after writing a design doc or review, a proposed commit message awaiting approval, a proposed `progress.md` update awaiting confirmation, and every phase gate that waits for the user to invoke the next command. These are required by `~/.claude/CLAUDE.md` and are never suppressed as "filler". Keep each to its own message, one line plus the question.

Nothing else warrants conversational text. Results, status, and findings are reported in the forms above. Agents have no case 3 — an agent never prompts for approval; it returns its result and the main conversation handles the gate.

## Every Output Block Names Its Subject

**The first line of a block is the only line a reader scanning parallel work actually reads. If it does not name the work, the block is unaddressed mail.** The reader runs several tasks at once — often two that intersect — and reads their output interleaved. A line that was unambiguous to the writer, who knows which work it is, carries nothing to a reader holding two of them.

The form is a short tag at line start, in square brackets:

```
[<tag>] Another round: no — zero High, Mediums cleared
[<tag>] Code review loop complete: APPROVED
[<tag>] 7 suites green, 110 assertions
[<tag>] Documentation items closed:
```

**The tag is the work's short slug** — the issue-folder leaf name where one resolves, carried verbatim and never re-derived, otherwise the subject in one to three words: an MR number, a file name, a topic. Resolve the folder per `issue-folder-resolve/SKILL.md`.

**Reuse the resolved string; never re-derive it.** Where the command has already resolved an issue folder — `/fix-mr` does this once in Step 1 and reuses the exact string through every later step, since a mismatch between two independent resolutions is silent — the tag **is** that folder's leaf name, carried verbatim through every line the run prints. A tag re-derived from whatever is in context after a long interleaved session names a neighbouring issue, and a line like `APPROVED` read against the wrong work is acted on. This is the one failure mode with no reader-side recovery: a confidently wrong address beats no address only if it is right.

**Bound: three words, or the resolved folder name whatever its length.** A tag that costs a line of its own has defeated itself, so the *otherwise* branch stops at three words. The leaf-name branch carries no character bound — real folder names in this tree run to 28 characters, and truncating one invents a second spelling for work that already has one, which is the drift this rule exists to prevent. Never invent a new tag for work that already has a folder name.

**Which lines take it — the test is positional, not grammatical:** the first line of any block, where "block" is a message, a section, or a list and its lead-in. That covers two kinds, and the second is the one that gets missed:

1. **Bare state** — a line whose whole content is a status, count, verdict, or completion: round verdicts, loop pause / complete / stall blocks, phase-gate lines, suite and assertion counts, background-task completions, bare `done` / `green` / `pushed`.
2. **A header or lead-in introducing a list** — `Documentation items closed:`, `Findings:`, `Fixed:`, `Remaining:`. These name a *category* of work rather than the work, which is why they feel complete while written and resolve to nothing while read. A category label plus a list of items is the single most ambiguous shape this rule exists to fix: the items are specific, the header is not, and the header is what the reader scans.

Within a block, the first line carries the tag and every later line inherits it. One tag per block, never per line.

**Which lines do not take it:** a line that names the work in its own text — if the first clause already says which design, issue, or file this is, a tag would repeat it. Naming the *command* is not naming the work: `=== CI Debug ===` identifies which command ran, not which branch it ran against, so it takes a tag. And anything written *into* a file: a report, a ledger entry, a commit message. Each already sits in a path that identifies the work, so a tag there adds a word and resolves nothing — and a tag on a file-written line breaks two gates, since a review file's `**Status:** APPROVED` is a bare first-line verdict that `head -20 <file> | grep -m 1 '^\*\*Status:\*\*'` must match, and a commit message's format is fixed to one line.

That is the whole exemption. "It is obvious from the preceding message" is not on the list — the reader's preceding message may have been about the other task.

The ceiling and the no-new-tag rule matter more than the bracket syntax. A tag that drifts between rounds, or grows into a sentence, is worse than none: the reader starts parsing the tag instead of the line.

## Relaying an Agent Result

Relay the substance, drop the agent's framing. An agent's preamble, restatement of its task, and closing summary are not part of its result.

## Checklist

- [ ] No banned opener or framing sentence
- [ ] No narration of process
- [ ] Every finding has what / where / how to fix / one-sentence why
- [ ] Risks and caveats present, on their own labeled line
- [ ] Lists and tables used wherever there are more than two facts
- [ ] Every sentence has an actor and carries one fact; no coined shorthand left undefined
- [ ] Nothing restated that the tool output already showed
- [ ] Every output block — bare status line or list lead-in alike — opens with its subject tag, reused and not re-derived
