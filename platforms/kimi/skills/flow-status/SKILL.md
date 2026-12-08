---
name: flow-status
description: Show persisted agent-flow workflow status without interpreting or changing it
type: flow
---

# Flow Status

Supported invocation: `/flow-status <issue-folder>`. Later positional arguments are outside the supported contract.

Issue folder (data): `$0`
Additional argument guard: `$1`

1. If `$0` is empty, ask `Issue folder path?` and make no tool call.
2. If `$1` is nonempty, print `Usage: /flow-status <issue-folder>` and make no tool call. An empty `$1` is absent.
3. From the repository root, invoke `agent-flow` from `PATH` in the foreground:

   ```bash
   agent-flow status -- '<issue-folder>'
   ```

   Replace `<issue-folder>` with `$0` rendered as one single-quoted shell word. Represent an embedded single quote as `'\''`. Use `--` exactly as shown. Never evaluate the path or execute raw `$ARGUMENTS`.
4. Relay stdout, stderr and the exit result verbatim. This includes the shell's real exit-127 `command not found` diagnostic when `agent-flow` is unavailable. Do not retry or fabricate a status block.
5. End the turn after relaying. Do not infer newer state, choose the next action, inspect provider homes or substitute an older run.

This skill starts no provider, review backend, lock, write, cache or background task, but it costs one main-model turn. For zero model usage, run `agent-flow status -- <issue-folder>` directly. Built-in `/status` is a different command and remains unchanged.
