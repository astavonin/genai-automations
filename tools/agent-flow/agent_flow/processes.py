"""Bounded process-group cleanup shared by backends."""

from __future__ import annotations

import os
import signal
import subprocess
import time

MAX_CAPTURE_BYTES = 16 * 1024 * 1024


def terminate_process_group(process: subprocess.Popen, grace: float) -> str:
    """Signal the child's whole group, escalating to SIGKILL, and say what was done.

    Returns a one-line record of the signals sent and whether the group ended. A kill the
    supervisor performed is otherwise indistinguishable in the result from a provider that
    exited on its own: the caller sees exit code -15 or -9 with nothing stating who sent it.

    **`grace` is the budget per escalation step, not one total.** SIGTERM is waited on for up
    to `grace`, then SIGKILL for up to `grace`, then the leader is reaped. One shared budget
    starves the escalation: the SIGTERM wait spends it, and the SIGKILL that follows is never
    waited on at all, so a SIGTERM-ignoring descendant survives a cleanup that reports sending
    both signals. A caller that needs a hard total bounds it outside this function.
    """
    process_group = process.pid

    # The group-leader precondition is NOT checked here, and cannot be: `os.getpgid(pid)`
    # raises once the leader is reaped, which is the ordinary case -- cleanup usually runs
    # after the provider exited, and its surviving descendants are the whole point. Checking it
    # here made cleanup a no-op in exactly that case. The precondition is instead enforced at
    # launch, by `start_new_session=True` and the assertion every fake launch in
    # tests/test_runner.py carries.
    sent = []
    try:
        os.killpg(process_group, signal.SIGTERM)
        sent.append("SIGTERM")
    except ProcessLookupError:
        pass
    # Both waits, and in this order. `process.poll()` reaps the leader, which is what lets
    # `group_exists` go false at all -- a zombie leader keeps its group alive, so polling only
    # the group would spend the whole budget and escalate to SIGKILL on every cleanup, however
    # promptly the provider honoured SIGTERM.
    #
    # Reaping does free the leader's pid while this function still uses it as the group id, so
    # the escalation below is guarded by `group_exists` rather than sent unconditionally: once
    # the group is empty that pid is eligible for reuse, and an unguarded SIGKILL could land on
    # whatever unrelated group inherited it.
    term_deadline = time.monotonic() + grace
    while process.poll() is None and time.monotonic() < term_deadline:
        time.sleep(0.05)
    while group_exists(process_group) and time.monotonic() < term_deadline:
        time.sleep(0.05)

    if group_exists(process_group):
        try:
            os.killpg(process_group, signal.SIGKILL)
            sent.append("SIGKILL")
        except ProcessLookupError:
            pass
        # SIGKILL returns as soon as the signal is forced, not once the target is gone, and a
        # zombie keeps killpg(pg, 0) succeeding. Checking `ended` immediately reported a
        # successful kill as "still present" -- which the README escalates to an operator
        # action -- so the end of the group is polled for, within the same budget.
        kill_deadline = time.monotonic() + grace
        while group_exists(process_group) and time.monotonic() < kill_deadline:
            time.sleep(0.05)

    try:
        process.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        # A child in uninterruptible sleep outlives SIGKILL until its syscall returns. Raising
        # the raw TimeoutExpired here would escape from inside the caller's own timeout handler
        # and discard the diagnostic that handler exists to produce.
        return (
            f"cleanup incomplete: sent {'+'.join(sent) or 'nothing'} to group {process_group};"
            f" process did not exit within {grace}s of SIGKILL"
        )
    if not sent:
        # Every killpg raised ProcessLookupError. Either the group was already gone, or the
        # child was never a group leader and this pid is not a group id at all -- the two are
        # indistinguishable after the fact. Reporting "group ended" would read as a successful
        # kill for a cleanup that signalled nothing, which is what the second case is.
        return (
            f"cleanup signalled nothing: no process group {process_group} to signal -- it had "
            "already ended, or the child was not launched with start_new_session=True"
        )
    ended = not group_exists(process_group)
    return (
        f"cleanup sent {'+'.join(sent)} to group {process_group}; "
        f"group {'ended' if ended else 'still present'}"
    )


def group_exists(process_group: int) -> bool:
    try:
        os.killpg(process_group, 0)
    except ProcessLookupError:
        return False
    return True
