---
name: flow-review
description: Run one three-provider review through agent-flow from a review-request document
type: flow
---

# Flow Review

Supported invocation: `/flow-review <review-request>`. Later positional arguments are outside the supported contract.

Request path (data): `$0`
Additional argument guard: `$1`

1. If `$0` is empty, ask `Review request path?` and make no tool call.
2. If `$1` is nonempty, print `Usage: /flow-review <review-request>` and make no tool call. An empty `$1` is absent.
3. From the repository root, invoke `agent-flow` from `PATH` through a background Bash task with `run_in_background=true` and `disable_timeout=true`:

   ```bash
   agent-flow review -- '<review-request>'
   ```

   Replace `<review-request>` with `$0` rendered as one single-quoted shell word. Represent an embedded single quote as `'\''`. Use `--` exactly as shown. Never evaluate the path or execute raw `$ARGUMENTS`.
4. Wait for the automatic completion notification; do not poll and do not add an outer timeout. Relay the task's stdout, stderr and exit result verbatim.
5. End the turn after relaying. Do not open, summarize or interpret the published artifact, call status, aggregate findings, run quorum, apply fixes, start another review, advance a phase, commit or push. `COMPLETE` is an execution verdict, not approval.

Do not retry a failed command or substitute another executable. Provider deadlines and sequential execution belong to `agent-flow`.
