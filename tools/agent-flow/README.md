# agent-flow

`agent-flow` runs external-agent implementation and review workflows from shared Markdown requests.
It publishes three commands:

- `agent-flow review ...`, `agent-flow status ...` and `agent-flow check ...` (neutral three-provider runs and their preflight)
- `agent-flow codex|claude implement|review ...` or `agent-flow kimi review ...`
- `codex-flow implement|review ...` (the unchanged compatibility interface)
- `kimi-flow review|login ...`
- `claude-flow implement|review ...`

Examples: `agent-flow review planning/<issue>/review-request.md` and `agent-flow claude review planning/<issue>/review-request.md`.

Codex, Kimi, and Claude share request parsing, workflow guidance, schemas, output rendering, progress, atomic artifact publication, and review repository checks. `tools/codex-flow` remains a compatibility symlink and `codex_flow` imports remain available throughout 0.1.x.

Kimi uses `~/.kimi-code` by default so headless reviews share the interactive OAuth setup; `AGENT_FLOW_KIMI_HOME` selects a different home when isolation is needed. The selected home must have a valid model and, for managed Kimi OAuth, completed credentials. Run `kimi-flow login` directly in a terminal to authenticate and validate that setup. Reviews use an explicit read-only agent and its bundled `agent-flow-review` skill for design-only, code-only, and mixed design/code reviews. The skill supplies the canonical quality-attribute checklists plus test-quality, cross-site consistency, and dead-symbol passes without changing the shared review-request grammar, prompt, or response schema. Article factual-accuracy reviews are rejected because the local review profile has no external research tools.

## Neutral three-provider review

`agent-flow review <request>` accepts the existing Review Request grammar plus a required repository-relative `**Issue Folder:**` field. Start from `platforms/claude/skills/workflows/planning/REVIEW-REQUEST-TEMPLATE.md`, fill its placeholders, add the Issue Folder and retain a nonempty Evidence fence. Request-grammar failures include this preparation guidance after the original diagnostic. Post-parse evidence-staging, Git, filesystem and provider failures keep their bare diagnostics.

The command creates one fresh UUID run under `<issue-folder>/round-reviews/`, stages one evidence manifest and one common prompt, then invokes Codex, Claude and Kimi sequentially. The legacy `Output File` field remains required for compatibility but the neutral runner does not write it.

Each run retains its request, prompt, frozen inventory, raw slot JSON, progress and `run.json`; Kimi's `authoritative-prompt.md`, `agent.md` and copied `skills/` are retained provider scaffolding. Raw slots stay outside the provider-visible run until all providers stop, then move into `slots/` for diagnosis. Providers are instructed not to read other provider outputs or other runs. A complete run publishes `review.md` beside those records.

`agent-flow status <issue-folder>` imports no provider backend. Valid runs are ordered by `created_at`; an unreadable candidate produces a blocked projection rather than exposing an older complete run. Status validates the run schema and verifies freeze, per-slot and artifact digests before reporting phase, provider slots, execution verdict, blockers, next action and artifact path.

`agent-flow check <request>` imports no provider backend either. It runs a review request through the checks the Kimi and Claude slots run on a request at launch — `parse_review_request()`, `ensure_repository()`, then `prepare_review_evidence()` against a temporary directory removed on every outcome — so a request any provider would reject fails before any slot starts. It takes no lease, derives no output path, emits no progress and writes nothing under the repository; it does not run Kimi's environment check. The Claude review hard gate runs it before the launch message and chained with `&&` before each provider invocation.

| Outcome | stdout | stderr | Exit |
|---|---|---|---|
| every check passes | `PASS requirements=<n> constraints=<n> focus=<n> evidence=<semantics>` | empty | 0 |
| a check raises | empty | `agent-flow: <message>`, the message the backends raise at launch | 1 |
| argument error | empty | argparse usage | 2 |

`<semantics>` is the `semantics` value of the staged evidence manifest, such as `design-only` or `review bundle plus optional design`; it ends the line because it contains spaces. The first defect ends the run.

The execution verdict is `REJECTED`, `CHANGES REQUESTED` or `COMPLETE`; any non-`APPROVE` provider status prevents `COMPLETE`, and the verdict is evidence for Kimi's findings quorum, never approval. Missing evidence, provider failure, evidence mutation or any live-tree change outside the active run blocks publication. The neutral inventory hashes regular files and classifies directories, symlinks and special files, excluding only `.git` and the active run. Working-tree Git evidence excludes `round-reviews` so current and historical runs cannot be re-staged. This initial slice has no resume, stop, automatic retry or reclamation: correct the recorded cause and create a fresh run. Complete and blocked run evidence is retained, and `round-reviews/` is Git-ignored so bulk operations cannot commit retained repository snapshots.

Neutral diagnostics include `Review evidence changed during the run; correct the mutation and create a fresh run.`, `The live repository changed outside the active run directory: <paths>`, and `Unsupported review evidence type: <path>`.

An outer supervisor must allow all three sequential provider deadlines plus cleanup and reporting margin. `SIGTERM` is converted into a blocked run with completed slots retained; an external `SIGKILL` cannot run cleanup and must never be the normal deadline mechanism.

## Codex runtime contract

`codex-flow` validates the Markdown request, loads the workflow skill bundle into the prompt, invokes
`codex exec`, and writes a standardized Markdown artifact.

`codex-flow` invokes `codex exec` with the model named by `codex_flow/runner.py` →
`DEFAULT_CODEX_MODEL` and `-c model_reasoning_effort=xhigh`. Implementation mode uses
`--dangerously-bypass-approvals-and-sandbox` so local verification commands can run on hosts where
the Codex sandbox fails. Review mode ignores the user full-access profile and runs Codex with
`--sandbox read-only`; only the `codex-flow` runner writes the requested review `Output File`.
Both modes disable Codex app/plugin/tool-discovery features so workflows stay scoped to the local
repository instead of drifting into GitHub or other external connectors.

In review mode, unexpected repository changes do not discard the review output. `codex-flow`
preserves the requested `Output File`, prints a warning to stderr, and writes a diagnostic trace
under the external codex-flow state directory with the changed paths.

## Progress

Both workflows stream normalized progress to stderr by default. The final Markdown output path is
still printed alone on stdout.

```bash
codex-flow review --progress plain planning/reviews/request.md
codex-flow implement --progress json planning/design.md
codex-flow review --progress quiet --no-progress-log planning/reviews/request.md
```

Progress modes:

- `plain` - concise human-readable lines on stderr.
- `json` - JSONL progress events on stderr.
- `quiet` - no terminal progress.

Every JSON progress event uses this marker:

```json
{"marker":"codex-flow.progress.v1"}
```

Normalized progress logs are persisted outside the target repository unless `--no-progress-log` is
set:

```text
$XDG_STATE_HOME/codex-flow/runs/<repo-hash>/<run-id>.jsonl
~/.local/state/codex-flow/runs/<repo-hash>/<run-id>.jsonl
```

`<repo-hash>` is `sha256` of the resolved repository path, truncated to 16 characters, so a
progress monitor cannot rebuild the directory without copying that scheme. Ask instead:

```bash
codex-flow progress-dir planning/design.md
codex-flow progress-dir planning/reviews/request.md
```

It accepts either request type, dispatching on the H1, prints the one directory that request's
runs write into, and exits non-zero rather than guessing if the document is neither. Resolve the
directory this way instead of globbing `runs/*/`, which spans every repository on the machine: a
monitor that does the latter attaches to whichever run wrote most recently and reports its
`workflow_complete` as the current run's success. Note also that both workflows parse the request
*before* the progress log exists, so a request rejected in validation produces no log at all —
check the newest log in the directory is newer than the launch before trusting it.

`codex-flow` does not persist raw Codex JSON traces.

## Install

System-wide install, following the `projctl` pattern:

```bash
cd tools/agent-flow
make install
```

By default, `make install` installs the package globally through `pipx` in editable mode, following the `projctl` pattern.

To upgrade an existing pipx installation, run the migration explicitly so `agent-flow` owns all three executables:

```bash
pipx uninstall codex-flow
pipx install --python python3.12 -e tools/agent-flow
```

For an activated editable-pip environment:

```bash
python -m pip uninstall codex-flow
python -m pip install -e tools/agent-flow
```

Existing editable installations can still import `codex_flow` before this migration through the compatibility bootstrap. New commands appear after installation.
It uses `python3.12` for the `pipx` environment by default. Override that if needed:

```bash
make install PIPX_PYTHON=/full/path/to/python3.12
```

## When a Run Fails

A failed run exits non-zero. **Read the message shape first — it says how far the run got, and
the three stages have different recoveries.**

### Stage 1 — rejected before Codex launched: `codex-flow: <validation message>`

No `codex exec` in the message, and no run log, because validation happens before the run starts.

```text
codex-flow: Review request must include a filled-in Observed-Failure Ledger section
```

Fix the request document, then re-run. The usual cause is a section left as a template
placeholder; `Observed-Failure Ledger` is the newest such section and the one a request written
from memory most often lacks. **A previous run's output file is still on disk** — this stage runs
before the output path is even resolved, so its presence proves nothing about this run.

### Stage 2 — Codex launched but produced nothing usable: `codex-flow: codex exec <problem>`

The `codex exec` prefix without an exit code. Each message names its own cause and all of them
are permanent — re-running unchanged will not help.

| Message | Cause |
|---|---|
| `codex exec failed to start: <os error>` | The `codex` binary is missing or not executable — reinstall the Codex CLI |
| `codex exec did not expose expected process streams.` | The process started without stdio pipes; an environment problem, not a Codex one |
| `codex exec completed without producing a final response.` | Codex exited cleanly without writing its structured answer |
| `codex exec returned invalid JSON output.` | The final message was not JSON |
| `codex exec returned a non-object JSON response.` | The final message was JSON but not an object |
| `codex process cleanup failed: <error>` | Reaping Codex's process group raised, on a run that otherwise succeeded. The review is not published — a tool subprocess may still be running against the repository |
| `codex exec ` + (`stopped producing output for <N>s` \| `ran past its total timeout of <N>s`) + ` and was terminated; <record>` + `. Any changes Codex had already made are uncommitted in the working tree — inspect `git status` before re-running, which starts from the current tree` | A deadline fired. **Idle** (`--idle-timeout`, default 900s) means Codex went silent: it emits on every tool call, so silence is a stuck run rather than a slow one. **Total** (`--total-timeout`, default 8h for `implement`, 4h for `review`) is the backstop for a run stuck in a retry loop, which never goes silent and so can never trip idle. Either way the group is terminated and Codex's uncommitted changes stay in the tree | Codex kept emitting past its total backstop — 8h for `implement`, 4h for `review`. This is the bound for a run stuck in a retry loop, which the idle bound cannot catch because such a run never goes silent. Raise either with `--total-timeout` / `--idle-timeout`. Its uncommitted changes remain in the working tree. The watchdog terminated its process group, which ends the blocking read of its stdout. The cleanup record names the signals sent and whether the group ended — a `still present` or `cleanup incomplete` record means a Codex tool subprocess may have outlived the run |

`failed to start` is the only one that leaves a previous run's output intact; the rest run after
Codex started, which is when that file is removed.

### Stage 3 — Codex ran and failed: `codex-flow: codex exec failed with exit code N: <reason>`

`<reason>` is Codex's own error text. **The first line is the reason; later lines are context.**
JSON error events and plain-text crash output both reach it, bounded to the last 20 lines and 500
characters each.

```text
codex-flow: codex exec failed with exit code 1: Selected model is at capacity. Please try a different model.
```

| First line contains | Cause | Recovery |
|---|---|---|
| `at capacity`, `overloaded` | Transient provider capacity | Re-run unchanged. If a second attempt several minutes later also fails, stop and report it — the failure is no longer transient in any useful sense |
| `model is not supported` | The pinned model is unavailable to this account — retired, or not entitled on the current plan | Update `DEFAULT_CODEX_MODEL` in `runner.py` |
| `event carried no message` | Codex reported a failure carrying no text in a shape this version recognizes | Read the rollout transcript below; extend `CODEX_ERROR_MESSAGE_KEYS` or `CODEX_ERROR_FALLBACK_KEYS` if a new shape appears |
| anything else, or no reason at all | Unclassified | Treat as permanent — re-run at most once, then read the rollout transcript below |

A capacity error can strike mid-run, after Codex has already executed tool calls, so a long run
that dies late is not evidence of a different cause.

### Kimi and Claude options

Codex retains its existing progress options. Kimi and Claude accept `--output`, `--model`, and `--total-timeout`; both also accept `--idle-timeout`. Kimi validates the selected home's config, model alias and managed OAuth credential presence before review launch. `kimi-flow login` requires a TTY, waits at most 600 seconds for device authorization, reaps its process group on every outcome and validates the resulting setup. Article factual-accuracy requests are rejected before launch by Kimi and Claude.

### Kimi failures

Kimi writes controlled diagnostics with a `kimi-flow:` CLI prefix and backend detail. The owned backend messages are:

- `kimi failed to start: <os error>` — the executable is unavailable.
- `kimi did not expose an output stream.` — the child process contract is unavailable.
- `kimi failed with exit code N: <detail>` — the CLI/provider failed.
- `kimi completed without producing a final response.` — no eligible assistant response arrived.
- `kimi returned invalid JSON output.` — the selected response was not JSON.
- `kimi returned a non-object JSON response.` — the response JSON was not an object.
- `kimi total timeout after N seconds.` / `kimi idle timeout after N seconds.` — the named deadline expired and the process group was terminated.
- `kimi pending record exceeded N bytes.` — an unterminated record exceeded its byte bound.
- `kimi process cleanup failed: <os error>` — an otherwise successful run could not reap its process group.
- `kimi model is not configured...` / `kimi authentication is not ready...` — setup preflight blocked the review before provider launch; run the named setup command.
- `kimi configuration is invalid...` / `kimi configuration validation timed out...` — `kimi doctor config` rejected the selected home or did not finish within 30 seconds.
- `kimi login failed to start: <os error>` — login could not launch the executable.
- "kimi login requires an interactive terminal; run `kimi-flow login` directly in your terminal rather than through a headless supervisor." — device authorization was not launched headlessly.
- "kimi login timed out after 600 seconds; rerun `kimi-flow login` in a terminal and complete browser authorization before the deadline." — device authorization exceeded its bound.
- Git preparation failures use `git evidence command failed to start: <os error>` or `Unable to prepare review evidence: <detail>`.

### Claude failures

Claude writes controlled diagnostics with a `claude-flow:` CLI prefix and backend detail:

- `claude failed to start: <os error>` — the executable is unavailable.
- `claude prompt is empty; no provider process was launched.` — preflight rejected an empty task before CLI launch.
- `claude failed with exit code N: <detail>` — the CLI/provider failed.
- `claude total timeout after N seconds.` / `claude idle timeout after N seconds.` — the named deadline expired and the process group was terminated.
- `claude captured output exceeded N bytes.` — captured stdout/stderr exceeded the bound.
- `claude did not expose an input stream.` — the child process contract is unavailable.
- `claude prompt delivery failed: <os error>` — the supervised prompt writer failed.
- `claude process cleanup failed: <os error>` — an otherwise successful run could not reap its process group.
- `claude returned invalid JSON envelope: <detail>` — the CLI result envelope was not JSON.
- `claude returned a non-object JSON envelope.` — the envelope was not an object.
- `claude reported an error: <detail>` — the result envelope declared failure.
- `claude structured_output must be an object.` — structured output had the wrong type.
- `claude completed without producing a final response.` — no string result or structured object arrived.
- `claude returned invalid JSON output.` / `claude returned a non-object JSON response.` — the string result was not a JSON object.

### Where the evidence lives

The normalized progress events for every run are kept as JSONL under
`$XDG_STATE_HOME/codex-flow/runs/<repo-key>/` (raw Codex JSON traces are not persisted — see
Progress above). Codex keeps its own full transcript at
`~/.codex/sessions/<YYYY>/<MM>/<DD>/rollout-*.jsonl` — note the three nested date components —
where the terminal `task_complete` event holds the raw provider error including
`codex_error_info`. The rollout filenames are local time; codex-flow's run ids are UTC.

```bash
python3 -c "
import json,sys
for line in open(sys.argv[1]):
    e=json.loads(line); p=e.get('payload') or {}
    if p.get('type')=='task_complete': print(json.dumps(p.get('error'), indent=2))
" ~/.codex/sessions/2026/08/27/rollout-<id>.jsonl
```

## Ubuntu Codex Sandbox Fix

On Ubuntu 23.10+ / 24.04 hosts, `codex-flow review` can fail before any local command runs with:

```text
bwrap: loopback: Failed RTM_NEWADDR: Operation not permitted
```

This happens when AppArmor restricts unprivileged user namespaces and `/usr/bin/bwrap` does not have
a profile that explicitly allows `userns`. Activate the scoped fix on any clean machine with:

```bash
cd tools/agent-flow
make codex-sandbox-status
make codex-sandbox-fix
make codex-sandbox-verify
```

`make codex-sandbox-fix` installs `/etc/apparmor.d/codex-bwrap` and reloads it with
`apparmor_parser`. The profile grants `userns,` only to the bubblewrap binary while leaving the
system-wide `kernel.apparmor_restrict_unprivileged_userns` setting intact. If `bwrap` lives somewhere
else, pass its path:

```bash
BWRAP_PATH=/custom/path/bwrap make codex-sandbox-fix
```

Remove the profile with:

```bash
make codex-sandbox-remove
```

## Test

```bash
cd tools/agent-flow
make test
```

`make test` runs pytest through coverage and enforces the configured 80% coverage threshold.

Integration smoke test fixture:

```bash
cd tools/agent-flow
make itest-implement
```

This recreates `/tmp/codex-flow-smoke-repo` from `itest-fixture/` and runs `pytest` there with the
local `codex-flow` virtualenv.

Review smoke test fixture:

```bash
cd tools/agent-flow
make itest-review
```

This recreates `/tmp/codex-flow-review-smoke-repo`, commits the baseline, applies an uncommitted
greeting-helper change for review, and runs `pytest`.
