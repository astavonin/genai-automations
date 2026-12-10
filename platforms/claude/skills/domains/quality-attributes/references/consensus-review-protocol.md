# Review Protocol

The shared review algorithm for every `/review*` command. It replaces the Step A–H consensus protocol, whose Step G spent two agents per single-source finding with no cap.

Purpose: verified behaviour at bounded provider cost, not repeated document revision.

```text
Freeze the subject and its evidence
        ↓
Local gate — execute every mechanical rule
        ↓
Three providers, one agent each, identical frozen evidence
        ↓
Group by root cause; classify mechanical | corroborated | judgment
        ↓
Two agents adjudicate the whole unresolved set at once
        ↓
Stop. Report. The user decides.
```

The same algorithm serves design, code, spec and MR reviews. Design evidence is the document plus its contracts and executable examples; code evidence is the diff, its tests and verification output.

## 1. Freeze the subject

Record a fingerprint of the subject and every supporting document before launching anything — `sha256sum` over the subject plus each supporting document in sorted path order, or `git rev-parse HEAD` plus a hash of `git diff` where the subject is a working tree. Name the input set in the report beside the digest; a digest over an unnamed set cannot be re-checked, which is what §6's condition 4 compares against. A finding is adjudicated against the bytes that were reviewed, so editing the subject mid-review invalidates the round rather than improving it. Preserve every provider's raw output under its own path; never overwrite a review or reconstruct one from memory.

## 2. Local gate — before any provider

**Execute every mechanical rule locally first.** A provider that spends its budget finding what a checker catches has been wasted, and a finding a checker can settle does not need a model's opinion.

What counts as the gate depends on the subject:

| Subject | Gate |
|---|---|
| Code | the project's tests, lint, type checks, and existing verification suites |
| Design with a contract pack | `check.py` over `rules.json` + `cases.json` |
| Design without one | `doc-metrics`, and template-field validation against the parser that will consume the document |
| Spec, article | `spec-verify`, the citation scan |

**Citation resolution is not yet a gate — list it unchecked.** Every path, symbol, and flag a design cites should be verified to exist, and nothing in `docgate` does that today. Hand-rolling the check per review does not count: the first attempt at it used wrong base paths and could not distinguish a citation to existing code from a citation to code the design proposes, which produced fifteen false unresolved results. Until `doc-metrics --citations` exists, a review records citation resolution as unchecked rather than claiming it. Applying §2's own rule to §2.

A green gate is valid only when every rule has stable positive and negative cases, the report records which case IDs actually executed, every unexecuted rule is listed as unchecked, and decisions derive from real inputs rather than precomputed booleans. Three clauses that a compressed version loses, each of which has passed a gate that was not actually testing anything:

- **A negative case asserts the expected diagnostic and the validation stage it comes from.** An unrelated exception, an earlier guard, or any non-zero exit is not a passing substitute.
- **A positive control proves the mutated input reaches the rule under test** rather than being rejected by an unrelated path upstream.
- **A provider-free claim is tested with provider imports, executables and configuration unavailable** — or it stays listed as unchecked.

**Green means the registered discriminating cases passed. It does not mean approved.**

**Contract data and production behaviour execute the same cases; prose is never a second normative source.** A presence-grep asserting that a document still contains a sentence is not a gate.

### When an executable contract is warranted, and in what form

One is required when the subject introduces state or lifecycle transitions, filesystem writes or destructive operations, security boundaries, concurrent providers or processes, persistence/recovery/migration/compatibility behaviour, structured request/response contracts, or a false-completion risk. Simpler additive behaviour uses ordinary design examples and project-native tests. A subject that declares mechanical rules and ships no way to execute them is not ready for three providers.

**Use the lightest form that actually exercises the behaviour, in this order:**

1. The existing project test framework, with acceptance cases.
2. Schemas plus table-driven validation examples.
3. CLI or API input/output golden cases.
4. A small reference model — **only** when the first three cannot execute the proposed behaviour before it is implemented.

Record which form was chosen and why it is proportionate. Prefer data and existing runners over a new framework. **If a reference model approaches the complexity of the implementation it is meant to gate, or needs substantial tooling of its own, stop and simplify the subject rather than expand the harness** — a harness that costs what the implementation costs has stopped being a gate and become a second implementation to maintain.

A design-stage reference checker stays a **test oracle**: passing its cases does not make its structure production implementation, and promoting it is a separate decision. During implementation, run the same cases against production behaviour — through ordinary contract tests, or through an independent adapter where a reference model was necessary. Never by importing the oracle's own algorithms, which would make the two agree by construction rather than by test.

### Gate the harness, not only the subject

**Preflight the request's evidence before launching anything.** Two of the three providers resolve evidence from paths and the third does not, so a request that satisfies Codex can lose the other two at launch — which is a rejected launch, not a failed review, and leaves a one-provider round that §3's floor voids. A design or spec review names a document rather than a diff, so for it the `Design doc` path is the only evidence source; pasting the document into the request's prose does not supply it. Resolve the field to a readable regular file first.

**Dry-validate every provider invocation before any of them runs — by invocation, never by grepping help text.** A substring search is not a check: grepping `codex-flow review --help` for `output` matched the line *"Progress output mode"* and reported a flag that does not exist. Match a flag exactly (`^\s+--output\b`) or attempt the call and read its exit code. A provider lost at launch turns a three-provider round into a two-provider round, and §6's approval condition 1 catches that only at the end — after the survivors have been paid for.

Providers are not interchangeable slots. Each difference below has already dropped a run:

| Provider | Constraint |
|---|---|
| `codex-flow` | accepts `--idle-timeout` and `--total-timeout`, and no `--output` or `--model`; writes to the request's `Output File` field. `verify-codex-flow-contract.sh` asserts that surface **by invoking `--help`**, not by grepping this sentence — the previous version of this row claimed a pin that did not exist, and so went silently false the day the timeout flags were added. **Reads the request document directly — it resolves no evidence paths** |
| `kimi-flow`, `claude-flow` | **resolve evidence from paths, not from the request's prose.** One of `working-tree`, a Git revision/range, a readable `Review bundle`, or a readable `Design doc` must be present, or the slot is rejected at launch |
| `kimi-flow` | schema compliance is advisory — `kimi` has no `--json-schema` equivalent, so a run can return substantive findings that fail validation |
| `claude-flow` | idle detection cannot work against its own `--output-format json`; `total_timeout` is the only real bound |

**An outer supervisor's deadline must exceed what it wraps:** `outer timeout > provider total timeout + shutdown grace + reporting margin`. Record all four values.

**The Monitor tool caps at one hour, so it cannot wrap a long provider run** — `timeout_ms` maxes at 3600000. A watch armed over an implementation run expires while the run is still healthy, and its expiry says nothing about the run. Pass `persistent: true` instead, and treat the provider's own completion notification as the authority either way.

**Bound a provider by silence, not by elapsed time, wherever its output stream permits.** A total ceiling cannot tell an hour of honest work from a run that stopped making progress, so it has to be set high enough to be useless as a hang detector. Measured on one Codex implementation run: 260 progress events, median gap 0.01s, worst gap 202.5s — an idle bound of 900s catches a stuck run in minutes and never fires on a healthy one, while the total stays a backstop for the one case idle cannot see, a run looping forever on a tool that keeps emitting. An equal or smaller outer deadline is a configuration error, not a safety margin — it erases the provider's own diagnostic and cleanup, so the run reports a timeout with nothing explaining it.

**Launch each provider as its own tracked background task.** One call that spawns three subshells and then returns loses them: when the launching shell exits, its children are killed with it. A Kimi review died mid-retry that way, after the schema-rejection retry had already started, and its exit code was never written — so the channel read as "running" with no process alive. One task per provider also gives one completion notification per provider, which is what makes a missing slot visible instead of silent.

**Retain every provider's stderr.** Clear any per-provider result or exit-code file *before* launch. A stale file from an earlier run reads as this run's outcome — it did, and the first status report of a round was a dead run's results.

 Never pair `--progress quiet` with a discarded error stream: a launch failure then arrives as a bare exit code with no diagnosis, and the run has to be repeated to learn why.

**Invoke each provider bare — never pipe `codex-flow` into `head`, `tail`, or any other command.** A pipeline reports the *last* command's status, so a rejected request exits 0 through `tail` and the round records a review that never ran. Where output must be trimmed, set `pipefail` first or capture to a file and trim the file.

## 3. Three providers, one agent each

Launch one reviewer per provider — Claude, Codex, Kimi — over the identical frozen evidence, in one batch. Each reviews architecture, contracts or implementation, **and the validity of the gate itself**: an author-written harness is not independent evidence for the author's assumptions.

A fresh context is independent context, not independent model provenance. The author's provider may participate; §5 constrains what its verdict can settle.

Each reviewer returns findings with a locator — file and symbol, or document section and finding ID — and the evidence it checked. Never a bare line number.

### When a provider does not return

**A round launches at least two providers. A round that launches fewer is void before any result is read** — corroboration against a single source is unavailable, and §4's classification cannot distinguish corroborated from judgment. Two providers are also the floor on return: below that the round is void for the same reason. The two cases are distinct — a slot never launched, and a launched slot that did not come back — and each keeps its own rule below.

| Outcome | Treatment |
|---|---|
| Launch rejected (bad argv, missing binary, unreachable auth) | fix and relaunch that slot; the other slots' results stand |
| Failed or timed out | one exact-fingerprint relaunch of that slot only; completed siblings are reused, never re-run |
| Returned findings that fail schema validation | the retained payload **is** the slot's evidence — read it; a schema rejection is not an absent review |
| Declined, or empty on a subject with findings elsewhere | no relaunch; record the slot as `not run: <reason>` and report it |
| Fewer than two slots returned | void the round and report why; do not aggregate |

A slot recorded `not run` is named in the report and in §6's approval condition 1. A round completed on two providers is a valid round that says so, not a three-provider round with a gap.

### When a provider fails — the Codex-failure handler

Launching `codex-flow` is not the same as Codex running. Launched with `run_in_background: true`, the Bash tool reports success for the *launch*. **The completion notification's exit code is the authority** — a non-zero exit means no Codex review happened this round, whatever is on disk.

File existence is weaker and only sound once Codex has started: `codex-flow` removes a previous run's output at that point, but a request rejected during validation fails earlier and leaves the prior round's file in place. Aggregating it would record round N−1's findings as round N's independent cross-check — a fabricated "Codex agrees". Gate on the exit code, then confirm the output is non-empty:

```bash
test -s <codex-output-path> && echo "codex output present" || echo "CODEX FAILED — no output"
```

**The message shape says how far the run got.** Three stages, three recoveries.

**Stage 1 — `codex-flow: <validation message>`**, no `codex exec` in the message. The request was rejected before Codex launched; there is no run log, and a previous round's output is still on disk. `Observed-Failure Ledger` is the newest required section — a request written from a stale template will lack it, and document reviews hit this most since they need the explicit `No ledger exists for this work.` line. **Recovery: fix the request, re-run.**

**Stage 2 — `codex-flow: codex exec <problem>`** with no exit code (`failed to start:`, `did not expose expected process streams.`, `completed without producing a final response.`, `returned invalid JSON output.`, `returned a non-object JSON response.`). Codex launched and produced nothing usable. All permanent, none a request defect. **Recovery: surface the message verbatim; do not re-run, do not edit the request.**

**Stage 3 — `codex-flow: codex exec failed with exit code N: <reason>`.** Codex ran and failed; `<reason>`'s **first line is the reason**.

| First line contains | Cause | Recovery |
|---|---|---|
| `at capacity`, `overloaded` | Transient provider capacity | Re-run unchanged. A second failure several minutes later is terminal — surface it, do not retry a third time |
| `model is not supported` | The pinned model is unavailable to this account | Permanent — surface it; `codex-flow`'s `DEFAULT_CODEX_MODEL` needs updating |
| `event carried no message` | A failure carrying no text in a shape `codex-flow` recognizes | Read the rollout transcript, then surface it |
| anything else, or no reason | Unclassified | Treat as permanent. Re-run at most once, then read `~/.codex/sessions/<YYYY>/<MM>/<DD>/rollout-*.jsonl` — three nested date components — and its terminal `task_complete` event, which holds the raw provider error including `codex_error_info` |

A capacity error is not a broken request, and it can strike mid-run after tool calls have executed — a long run dying late is not evidence of a different cause.

Resolve the progress directory through the CLI, never by globbing: `codex-flow progress-dir <request>` scopes the search to this repository, since logs are stored per repository under a `sha256` key.


**Watching a provider run.** Resolve the log directory through the CLI; never rebuild the path in shell. Hand-written `/tmp/...` paths once pointed where the tool never wrote, so monitoring was silently dead on every run, and the glob that replaced them scoped across every repository — attaching to a foreign run and reporting its completion as this one's. Both guards below are load-bearing: `progress-dir` scopes to this repository, and the freshness test rejects a log left by an earlier run.

```bash
sleep 2
PROGRESS_DIR=$(codex-flow progress-dir <review-request-path> 2>/dev/null)
PROGRESS=$(ls -t "$PROGRESS_DIR"/*.jsonl 2>/dev/null | head -1)
if [ -n "$PROGRESS" ] && [ "$(( $(date +%s) - $(stat -c %Y "$PROGRESS") ))" -le 30 ]; then
  tail -n +1 -f "$PROGRESS" | while IFS= read -r line; do
    rendered=$(jq -r '"[codex] \(.status) \(.phase): \(.message)"' <<< "$line" 2>/dev/null)
    if [ -n "$rendered" ] && [ "$rendered" != "$previous" ]; then
      printf '%s\n' "$rendered"
      previous="$rendered"
    fi
    case "$line" in *workflow_complete*|*workflow_failed*) break ;; esac
  done
else
  echo "[codex] no progress log under 30s old in ${PROGRESS_DIR:-<unresolved>} — live progress unavailable; the background task's completion notification is the authority"
fi
```

**Annotating `not run` and continuing is not yours to decide.** That annotation is for a genuinely unavailable provider, not a request you can repair or a run you can retry. Where a stage-2 or stage-3 recovery ends in "surface to the user", stop there.

## 4. Group by root cause, then classify

**Group by root cause, not by counting reports.** Two providers describing one defect in different words are one finding.

Rank by workflow effect, not by quality attribute:

1. Impossible happy path, or a required command that cannot run.
2. Damage or incompatibility with existing workflows.
3. False completion or false approval.
4. Unbounded or provider-wasting behaviour.
5. Edge cases, maintenance, editorial.

Then classify every group:

| Class | Meaning | Resolution |
|---|---|---|
| **Mechanical** | decidable by a concrete local input and expected result | settle it locally; no agent, no quorum |
| **Corroborated** | two or more providers agree | shared concern, **not automatic truth** — it still needs its trigger and case |
| **Judgment** | neither decidable nor agreed | §5 |

Corroboration is not proof and a single source is not doubt. Preserve dissent: never dismiss a judgment finding through severity voting, finding-count reduction, or the mere absence of a second report.

**Every accepted finding needs three things: a concrete trigger, a minimal correction, and a discriminating regression case.** A finding that cannot name all three is deferred to the report's unresolved section, not fixed. This is what stops a correction pass from becoming an append.

## 5. Two agents adjudicate, once

Send **the entire unresolved set to two independent agents in one call each** — not two agents per finding. Each returns a verdict per finding with the decisive evidence it checked.

Launch both adjudicators in the turn that reaches this section. An empty unresolved set and an unresolved required path are the only two routes out of §5 without adjudicators. Announcing this stage in prose and leaving the launch for a later turn has happened twice in one session, and the report it produces is indistinguishable from one where the adjudicators ran and refuted everything.

Both prompts are identical, so the quorum means something. Include with each: the frozen subject, the repository, and the instruction to check each finding's citation rather than judge its plausibility. A finding whose cited evidence does not exist is refuted however reasonable it sounds; one whose evidence holds is confirmed however cheap the fix.

**Authorship independence.** A provider cannot settle a judgment finding against work its own model authored. Where **any** adjudicator shares the author's provider, that adjudicator's verdict does not settle a judgment finding — it is recorded as one voice, and the finding needs a non-author adjudicator to confirm it or it goes to `## Unadjudicated` with both verdicts and the reason. Requiring *both* adjudicators to share the provider before the rule fires would exempt the common case: one Claude adjudicator on Claude-authored work. Mechanical findings are exempt: provenance does not affect whether a flag exists. Authorship independence governs how a verdict is **recorded**, never whether the pass **runs**.

Both confirm → included. Both refute → dropped, with the reason recorded. Split → the report's `## Unadjudicated` section carries both verdicts and the reader decides. Nothing is discarded silently.

### The set you send must be the set you have

**Reconcile the adjudication packet against the aggregated findings before launching, and state both counts.** The orchestrator assembles the packet and also decides what goes in it, with nothing checking that the two agree — so a finding left out is not refuted, not deferred, and not reported. It is gone, and the report reads as complete.

Hard bounds allow one adjudication pass, so there is no second call to catch it in. **A finding not sent goes to `## Unadjudicated` with the reason `not sent to adjudication`** — carrying whatever the orchestrator's own read of it is, labelled as that rather than as a verdict. An unverified finding surfaced to the user is a worse outcome than a verified one and a far better outcome than silence.

This has happened: nine of ten findings were sent, both adjudicators returned on the nine, and the tenth had no route back into the round.

### The correction pass

One pass, over the confirmed root causes and the contracts or tests they directly touch. Minimal diffs; never editorial work folded in with core corrections. For each accepted root cause, in order:

1. **Preserve a real pre-fix input and the observed failure.** If it cannot be reproduced, stop and settle the finding's factual basis before editing anything.
2. **Read the existing grammar, schema, artifact writer and compatibility examples that already own the behaviour.** Reuse the established contract rather than inventing a parallel validator or a new sentinel beside it. This step is what stops a correction from adding a second mechanism for something the subject already does.
3. **Add a discriminating case that fails for the stated reason** and asserts the expected branch or diagnostic. Registering a case ID is not evidence.
4. **Apply the minimal correction**, and show the same case now passes for the stated reason.
5. **Replay the whole local gate**, including existing valid inputs and compatibility cases, preserving before/after per-case outcomes.

A correction that cannot satisfy that sequence is incomplete. If it introduces a contradiction, a false-approval path, an unbounded path, or a new mechanism, stop and analyse the process rather than launching another review.

### What verifies the correction

One route, at most, and **the middle one is the default**:

| Route | When |
|---|---|
| **Targeted non-author review** — *default* | any correction to a core rule, any localized judgment or provider-specific behaviour. Core rules: path and containment safety, provider identity and completion, state and resume, validation compatibility, evidence and fingerprint integrity, loop bounds. **Two providers, neither of which authored the disputed decision** — the same two-provider floor §3 states for the initial pass, never a single slot |
| **No verification** | only where all four hold and the report *demonstrates* each: every correction mechanical, every changed rule has passing positive and negative cases, no core rule changed or left unchecked, no judgment finding unresolved |
| **Full three-provider** | architecture, security boundaries, provider roles or shared contracts materially changed; or unresolved judgment needs broader independent context |

Every route that launches providers launches at least two: the no-verification route launches none, and the other two carry their own minimum in the table above — so a scoped verification round is never a single-provider pass.

**The no-verification route is claimed, not granted.** It is chosen by whoever just made the correction, which is the authorship problem one level up — so its four conditions are shown in the report or the targeted route applies. A provider cannot clear its own model's correction to a core rule, the same rule §5 applies to findings.

The review invocation's authorisation covers the correction pass and this one verification. It does not cover another round, implementation, or reopening deferred scope without new evidence.

## 6. Stop, report, hand over

Stop every provider. Then, locally:

- Separate risks closed by executable evidence from those resting on judgment.
- Name any regression the correction pass introduced, and any blind spot in the gate itself.
- Assess scope and architecture stability rather than quoting finding counts.
- Preserve unresolved dissent and open implementation blockers.

Recommend approval, a specifically justified exception, or rework. **Approval is recorded only after explicit user approval, and never advances a phase.**

Approval requires all of:

1. Every required provider slot returned valid evidence with matching identity.
2. No Critical, High or Medium finding is open. Low findings do not block.
3. Every earlier Critical, High or Medium is resolved through evidence. A recurring, omitted, or relabelled finding blocks approval regardless of a later lower severity.
4. The current subject matches the reviewed fingerprint exactly.
5. No unresolved judgment dissent, and no finding cleared by its own author's provider.
6. No correction-introduced regression and no unexecuted core rule.

## Agent cap — overrides every command's own count

**No stage launches more than three agents, and no stage's agent count scales with the number of items it processes.** This clause outranks any count a command file states. Where a command declares more, run three; where it declares a per-item dispatch, run one pass over all items.

| Stage | Agents | Differentiated by |
|---|---|---|
| Review (§3) | 3 | provider — Claude, Codex, Kimi |
| Review of an **article** | 3 Claude + Codex | `prepare_review_evidence` refuses any request carrying `Article` or `Companion code repo`, so the Kimi and Claude backends cannot serve a factual-accuracy review at all. Its three agents are differentiated by **scope** — source files, the live web, the audience baseline — which is this table's own stated justification for more than one. The only sanctioned departure; `/review-article` and `review-hard-gate/SKILL.md` both state it |
| Adjudication (§5) | 2 | nothing; identical prompts are what make a quorum mean something |
| A command's own quorum | ≤3 | evidence, never items |

A quorum sharing one evidence bundle measures the bundle rather than the claim, so lenses must hold *different* evidence. That is the only reason to run three rather than one — not redundancy, and not covering more items.

**Per-item dispatch is what this cap removes.** Three lenses over twenty threads is three agents each returning twenty verdicts, never sixty agents. Two skeptics over twenty-seven findings is two agents each returning twenty-seven verdicts: measured, the per-item form cost 54 agent calls where one pass cost 2, and the verdicts were unanimous.

A command naming a stage this protocol no longer has means the stage its description matches. Read it through §1–§6 rather than treating it as a missing section.

## Hard bounds

Per review invocation:

- One local gate before the providers, and one after any correction.
- One three-provider pass.
- One correction pass, per §5's sequence.
- Two adjudicating agents, one call each — and the packet reconciled against the aggregate, per §5.
- At most one verification route, per §5.
- One exact-fingerprint resume per failed provider slot.

No second three-provider pass, no background retry, no automatic phase advance. **Repeated core regressions mean simplify or replace the approach, not iterate.**

## Report shape

`~/.claude/skills/workflows/review-output-format/SKILL.md` owns the file layout. This protocol requires four sections exist: confirmed findings ranked by workflow effect, `## Unadjudicated`, the gate's executed and unchecked case IDs, and the approval checklist above with each item marked.
