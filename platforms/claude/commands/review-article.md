---
name: review-article
description: Review an article for factual accuracy — code accuracy, facts accuracy, and internal consistency, with every new claim verified rather than left unjudged.
---

# Article Review Command

**MANDATORY CHECKPOINT:** Review article before publication.

Review an article's factual claims using the standard three-provider shape plus two
adjudicators, on identical evidence. Implementation correctness is handled by `/review-code`
before this command runs; this command covers only the article's factual accuracy.

Applies equally to drafts, final articles, blog posts, and any other written format.

## Usage

```
/review-article <issue-folder-path>                                         # explicit issue folder — REQUIRED, no derivation fallback
/review-article <issue-folder-path> <article-path>                          # also review the article at this path instead of the default <issue-folder-path>/draft.md
/review-article <issue-folder-path> <article-path> <companion-repo-path>    # also override the companion repo location — position decides which argument is which: issue folder, then article, then companion repo
```

## Verification Scopes

```
Read ~/.claude/skills/workflows/article-review/SCOPES.md
```

Three scopes: Code Accuracy (when a companion repo is in scope), Facts Accuracy (extended to
classify every new claim the spec does not cover), Internal Consistency. Each criterion
specifies what to check, how to confirm it, and severity. All three provider slots receive
every scope — there is no per-slot assignment.

## Agents

**3 provider slots, one agent each** — Claude (`reviewer` (opus) Agent call), Codex
(`codex-flow`), Kimi (`kimi-flow`), launched in one message over identical frozen evidence.
**2 adjudicators** — one call each over the whole unresolved set, per §5 of the review protocol.

Review runs in one direction, `article → evidence`: a verified spec fact the article does not
use is expected, never a finding.

---

## Setup

```
Read ~/.claude/skills/workflows/review-setup/SKILL.md
```

### 1. Locate required files

The spec and the article must exist before launching any agents; stop and report which is
missing. The companion repo is always optional — see the resolution rule below.

**Issue-folder path.** The first positional argument is always the issue folder — **mandatory,
no derivation fallback.** `planning/progress.md` → `## Active` names no issue-folder path, so
there is none to derive. Position, not shape, decides which argument is which: a second
positional argument, if one is given, is the article path, and a third, if given, is the
companion-repo-path override (see Companion repo resolution below).

| File | Default location |
|------|-----------------|
| Spec | `<issue-folder>/spec.md` |
| Article | `<issue-folder>/draft.md` — the default when no article path is given |
| Companion repo | See resolution rule below — always optional |

`draft.md` is the canonical article filename and the default candidate, selected when the
second positional argument is omitted; a given `<article-path>` is the candidate otherwise. The
candidate is called the resolved article from here on. An absent selected candidate is a stop —
error and stop, report the missing path. The command does not scan for candidate files.

**Article admission.** The resolved article is admitted only as a readable regular file;
anything else — a directory, an unreadable path — stops the command and reports the path. This
runs before Companion repo resolution, so an unreadable article stops before any repo lookup.

**Companion repo resolution:**

Precondition: `CLAUDE.local.md`, if present, carries a companion repos table naming each
clone and its local path — measured shape is `Repo` and `Local path` columns, not `part`
and `repo-name`/`path`. Neither an absent `CLAUDE.local.md` nor an absent table is a stop
condition: a repo this command cannot resolve from the table is the same case as no
`<companion-repo-path>` argument, and falls through to step 3. A missing or unresolvable
companion repo is never a stop condition and never a finding — many articles (LLM behaviour,
process, economics topics) have no code at all; note it and review without one, treating any
companion repo that was resolved as a source for Scope 1 and as corroboration elsewhere.

1. If `<companion-repo-path>` provided, use it directly — verify the directory exists.
2. Else read `CLAUDE.local.md`'s companion repos table, if one exists, for context — the table is keyed by repo name, not by article identity, so it does not by itself tell this command which row an article needs.
3. With no explicit path and no table entry this command can select on its own, proceed with `Companion repo: none` — absence is the ordinary case, never a stop condition. Ask the user only when several candidate repositories are plausible and none can be chosen without input — genuine ambiguity, not absence.

### 2. Check for prior review

If `article-review.md` exists in the issue folder, read it and route prior findings:
- **A-prefixed findings** → every provider slot (all three now receive every scope).
  Append: "Re-raise if unresolved at same severity; note explicitly if resolved."
- **AC-prefixed findings** → the review-request's Context section.
  Append: "Re-raise if still present."

### 3. Build the review bundle, enumerate and pre-read files

`agent_flow/evidence.py` → `prepare_review_evidence` refuses any request whose Context carries
`Article` or `Companion code repo` as a field name, so Codex and Kimi can only be reached
through a `Review bundle` locator — one file. Build it before writing the review-request:

Extract type names and behaviour identifiers from `spec.md`'s §2 Claims (and, when a companion
repo is in scope, its §6 Functional Requirements). Locate corresponding source files in the
companion repo. Collect files referenced by either annotation form — a GitHub permalink
(`blob/<hash>/<path>#LN-LM`, the required form per `SCOPES.md` Scope 1.1) or the legacy
`<!-- file: path:L10-L25 -->` comment. Collecting only the comment form leaves a correctly
permalinked article with no pre-read source. Deduplicate. When no companion repo is in scope,
this collection is empty — that is expected, not an omission; do not report it as
`Files omitted:`.

Large repo: if >20 files or >4000 lines, prioritise annotation-cited files then spec-named
files. Record omissions as `Files omitted: <list>` in the review header.

Concatenate `spec.md`, the resolved article, and the collected companion-repo excerpts
(each under a heading naming its path) into `<issue-folder>/article-review-bundle.md`.
This is the file the `Review bundle` field in Step 1 names, and the same content the
Claude slot and the two adjudicators receive inline — one bundle, read once, reused
everywhere rather than re-resolved per slot.

---

## File Overwrite Convention

Always writes a single file `article-review.md` inside the issue folder, overwriting
any prior content. No versioning suffixes.

Only **APPROVED** and **CHANGES REQUESTED** are valid Status values. REJECTED is
intentionally omitted — articles never require redesign; unresolvable problems map to
CHANGES REQUESTED with High findings driving revision.

---

## Review

### Step 1 — Write the review-request

```
Read ~/.claude/skills/workflows/article-review/CODEX-REQUEST-TEMPLATE.md
```

Write the populated document to `<issue-folder>/article-codex-review-request.md` (this is the
Codex and Kimi **input** — not the review output). The `Output File` field in this document
must point to `<issue-folder>/article-codex-review.md` (Codex's **output**, read in Step 3;
Kimi's lands beside it per `review-hard-gate/SKILL.md` → "Where the Kimi review lands"). Use
the **article project root** (the repo containing `planning/`) as `Repository`. Reference the
bundle built in Setup Step 3 as `**Review bundle:**`. Copy the `## Codex Review-Request
Requirements` bullets from `SCOPES.md` verbatim.

### Step 2 — Hard gate + parallel launch

```
Read ~/.claude/skills/workflows/review-hard-gate/SKILL.md
```

Launch simultaneously:
- **Claude slot** — `reviewer` (opus) Agent call; the bundle built in Setup Step 3 passed
  inline (agents must not call Read themselves); include the full Scope 1, 2 and 5 criteria
  from `SCOPES.md`.
- **Codex slot** — `codex-flow` Bash call (`run_in_background: true`) with the review-request
  from Step 1.
- **Kimi slot** — `kimi-flow` Bash call (`run_in_background: true`) with the same
  review-request.

**Agent instruction (all three slots):** This is an article factual-accuracy review. Do not
apply the 8-attribute software quality checklist. Apply only the scope criteria in `SCOPES.md`,
including the new-claim verification instruction in Scope 2.8, plus any High issues observed
outside those scopes.

### Step 3 — Aggregate

Wait for all three slots per `review-hard-gate/SKILL.md` and the review protocol §3. Read
Codex's output at `<issue-folder>/article-codex-review.md` and Kimi's at its derived sibling.
Apply the review protocol's §3 "When a provider does not return" and the Codex-failure
handler for a non-zero Codex exit.

**Deduplication:** Two findings are duplicates when they cover the same criterion and the same
location. Use the Codex label → scope criterion mapping table in `SCOPES.md`.

**Findings — group by root cause, then classify** per the review protocol §4: mechanical,
corroborated (2 of 3 agree), or judgment (neither decidable nor agreed — routes to Step 4).

**`requirement_coverage[]` — the new-claim verdicts.** Collect every slot's entries, grouped by
claim. A majority `correct` across the three slots stays coverage — render it under
`## New Claims Verified`, no finding. Anything else (no majority, or a `wrong`/`unknown` split)
routes to Step 4 with every slot's reason. Independently of this grouping, every slot's `wrong`
verdict is already an ordinary finding under the criterion it violates (`SCOPES.md` Scope 2.8)
and is classified and reported exactly like any other finding.

### Step 4 — Adjudicate

Send every judgment finding and every split coverage item to the two adjudicators in one call
each, per the review protocol §5. Both confirm → included. Both refute → dropped, with the
reason recorded. Split → `## Unadjudicated`, carrying both verdicts.

**Edge cases:**
- A slot fails to launch → fix and relaunch that slot in the same turn; completed siblings
  stand (`review-hard-gate/SKILL.md`).
- Fewer than two slots return → void the round, report why, do not aggregate.
- Empty pool → mark review clean.

---

## Output

Write `<issue-folder>/article-review.md`:

```markdown
# Article Review

**Status:** APPROVED

**Article:** <title>
**Article path:** <resolved article path>
**Spec:** <issue-folder>/spec.md
**Companion repo:** <path used, or "none">
**Fingerprint:** <digest recorded at bundle-build time, before any provider launched>
**Providers:** Claude ✓ ran | ✗ not run — <reason> · Codex ✓ ran | ✗ not run — <reason> · Kimi ✓ ran | ✗ not run — <reason>
**Adjudication:** <J> judgment of <N> findings → <C> confirmed, <R> refuted, <S> split | ✗ not run — empty judgment set (<M> mechanical, <K> corroborated, 0 judgment) | ✗ not run — unresolved required path: <path>
**Files omitted:** <list> — exceeded inline budget  *(omit if nothing omitted)*

---

## Code Accuracy

*(Clean, or no companion repo in scope.)* OR list findings:

- **A1** [High | Medium | Low]
  Providers: <which of Claude/Codex/Kimi raised or confirmed it>
  Location: `<article section, or companion-repo <short-hash>:path:line using the article-wide commit hash>`
  Evidence: <what was found vs what is expected>
  Confirmation: `<short-hash>:<path>:<line>` — read to verify

## Facts Accuracy

- **A2** [High | Medium | Low]  Providers: ...  Location: ...
  Evidence: <claim vs correct>  Source: `<URL or spec section and version>`

## Internal Consistency

- **A3** [High | Medium | Low]  Providers: ...  Locations: `<A>` and `<B>`
  Evidence: <quoted contradicting statements>

## New Claims Verified

*(Rendered from `requirement_coverage[]` — not findings; informational only. Write "None." if empty.)*

- `<claim>` — **correct** | **wrong** (see A<N> above) | **unknown** — <reason>

## Unadjudicated

Always include. Write "None." if empty.

- **U1** [severity] [split | author-provider] <verdict A> / <verdict B> — Description...

---

## Recommendation

<what must change; reference findings by ID>
```

**Finding IDs:** A-prefix globally sequential across all scopes.

---

## Assessment

- ✅ **Approve:** Zero Critical and zero High findings, and every Medium fixed — the same
  Approve and Request-Changes bar every review type now uses
  (`review-output-format/SKILL.md` → Assessment Criteria); the ❌ Reject row does not apply
  here, since `## File Overwrite Convention` admits only two Status values. A Medium costs a
  fix, not a round.
- ⚠️ **Request Changes:** One or more Critical or High findings, **or open Mediums.**

**Report the outcome in the conversation.**

```
Read ~/.claude/skills/workflows/round-verdict/SKILL.md
```

State its line, unprompted: **`Another round: yes|no — <reason>`**. The fragment carries the
signals the reason rests on; do not restate them here.

Verify the status marker:

```
Read ~/.claude/skills/workflows/status-marker-verify/SKILL.md
```
(`review_file = <issue-folder>/article-review.md`)

Ask the user if they want to `open <path>` the review file.

**Block until the user explicitly approves** before the article proceeds to publication
or any revision cycle.

---

## After Resolving Findings

**Fixing the findings:**

```
Read ~/.claude/skills/workflows/fix-pass/SKILL.md
```

Pass both of its instructions to whoever fixes the findings, verbatim.

1. Edit the article file to address the findings.
2. Re-run `/review-article` with the same arguments, naming `<article-path>` where one was given.

**Unless the resolved findings were Mediums only.** A Medium costs a fix, not a round, so
re-running would spend the round this bar exists to save. Where the review carried zero
Critical and zero High, and the Mediums are now fixed, close it without another review pass:
overwrite `article-review.md`'s `**Status:**` to `APPROVED`, its `## Recommendation` to name
the closed findings; add a `## Mediums Fixed Without Re-Review` heading listing them; then run
`~/.claude/skills/workflows/review-planning-update/SKILL.md` so the phase leaves
`changes requested 🔄`. Without this step the work parks there indefinitely, because no other
command writes that approval.

---

## Final Step

```
Read ~/.claude/skills/workflows/review-planning-update/SKILL.md
```
(`approved_phase = article approved ✅`, `review_label = article review`, `approved_next = ready for publication or revision`, `escalation = standard`, `caller = /review-article`, `issue_folder = <issue-folder>`)

`review-planning-update` pushes to backup as its last step — no separate push needed. Steps 1-2
auto-skip for this caller — see the fragment's Step 1.
