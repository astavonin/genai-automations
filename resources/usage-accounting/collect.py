#!/usr/bin/env python3
"""Print a usage tracking-log entry in Markdown, ready to append to analysis.md.

Throwaway support for `## Usage tracking log`; delete with that section.
Reads ccusage JSON on stdin-free temp files so no arithmetic is left to the caller.
"""

import argparse
import datetime as dt
import json
import pathlib
import statistics
import subprocess
import sys

# Moonshot list prices per MTok: input, output, cached input, 5m cache write.
# LiteLLM carries no entry for these, so ccusage reports Kimi as $0 and it must be priced here.
KIMI_PRICES = {
    "k3.1-pro": (2.00, 10.00, 0.20, 2.00),
    "k3.1-pro-highspeed": (4.00, 20.00, 0.20, 4.00),
    "k3": (3.00, 15.00, 0.30, 3.00),
}

CCUSAGE = ["npx", "-y", "ccusage@latest"]


def run_ccusage(kind: str, since: str, cache: pathlib.Path) -> dict:
    proc = subprocess.run(
        [*CCUSAGE, kind, "--since", since, "--json"],
        capture_output=True, text=True, timeout=600,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        sys.exit(f"ccusage {kind} failed (rc={proc.returncode}): {proc.stderr[-500:]}")
    # Kept for inspection when a figure looks wrong; always refetched, never reused.
    (cache / f"ccusage-{kind}-{since}.json").write_text(proc.stdout)
    return json.loads(proc.stdout)


def kimi_cost(model: str, rec: dict) -> float:
    rate_in, rate_out, rate_cached, rate_write = KIMI_PRICES[model]
    return (
        rec["inputTokens"] * rate_in
        + rec["outputTokens"] * rate_out
        + rec["cacheReadTokens"] * rate_cached
        + rec["cacheCreationTokens"] * rate_write
    ) / 1e6


def split_day(day: dict) -> dict:
    """Per-provider totals for one day, with Kimi priced locally."""
    acc = {
        "claude": {"out": 0, "cwrite": 0, "cread": 0, "cost": 0.0},
        "kimi": {"out": 0, "input": 0, "cread": 0, "cost": 0.0},
        "codex": {"cost": 0.0},
    }
    for rec in day["modelBreakdowns"]:
        name = rec["modelName"]
        if name in KIMI_PRICES:
            k = acc["kimi"]
            k["out"] += rec["outputTokens"]
            k["input"] += rec["inputTokens"]
            k["cread"] += rec["cacheReadTokens"]
            k["cost"] += kimi_cost(name, rec)
        elif name.startswith("claude"):
            c = acc["claude"]
            c["out"] += rec["outputTokens"]
            c["cwrite"] += rec["cacheCreationTokens"]
            c["cread"] += rec["cacheReadTokens"]
            c["cost"] += rec["cost"]
        else:
            acc["codex"]["cost"] += rec["cost"]
    return acc


def ratio(cread: int, out: int) -> float:
    return cread / out if out else 0.0


def main() -> None:
    today = dt.date.today()
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default=(today - dt.timedelta(days=7)).strftime("%Y%m%d"),
                    help="first day of the entry window, YYYYMMDD (default: 7 days back)")
    ap.add_argument("--baseline-since", default="20261201",
                    help="first day of the all-time trend line, YYYYMMDD")
    ap.add_argument("--cache", default="/tmp", help="directory for ccusage JSON")
    args = ap.parse_args()

    cache = pathlib.Path(args.cache)
    cache.mkdir(parents=True, exist_ok=True)
    daily = run_ccusage("daily", args.baseline_since, cache)["daily"]
    session = run_ccusage("session", args.since, cache)["session"]

    window_start = dt.datetime.strptime(args.since, "%Y%m%d").date().isoformat()
    days = [(d["period"], split_day(d)) for d in daily if d.get("agent") == "all"]
    window = [(p, a) for p, a in days if p >= window_start]
    if not window:
        sys.exit(f"no ccusage days at or after {window_start}")

    print(f"### Entry {today.isoformat()}\n")
    print("_`/usage` panel shares: captured by the /usage-track command via `claude -p /usage detailed`._\n")

    print("Claude models, this window. `cread/out` is cache-read tokens per output token — "
          "the context re-read tax, and the column that normalizes for how much work a day held.\n")
    print("| Day | Output | Cache-write | Cache-read | Equivalent | cread/out |")
    print("|---|---:|---:|---:|---:|---:|")
    for period, acc in window:
        c = acc["claude"]
        print(f"| {period[5:]} | {c['out']/1e6:.2f}M | {c['cwrite']/1e6:.1f}M | "
              f"{c['cread']/1e6:.0f}M | ${c['cost']:.2f} | {ratio(c['cread'], c['out']):.0f} |")

    trend = ", ".join(f"{p[5:]} {ratio(a['claude']['cread'], a['claude']['out']):.0f}"
                      for p, a in days)
    print(f"\nFull `cread/out` trend since {daily[0]['period']}: {trend}.\n")

    kimi_total = sum(a["kimi"]["cost"] for p, a in window)
    print(f"Kimi, priced by hand over this window: **${kimi_total:.2f}** "
          f"against the $0 `ccusage` reports.\n")
    print("| Day | Input | Output | Cache read | Equivalent |")
    print("|---|---:|---:|---:|---:|")
    for period, acc in window:
        k = acc["kimi"]
        print(f"| {period[5:]} | {k['input']/1e6:.2f}M | {k['out']/1e6:.2f}M | "
              f"{k['cread']/1e6:.0f}M | ${k['cost']:.2f} |")

    totals = {
        "Claude": sum(a["claude"]["cost"] for p, a in window),
        "Kimi": kimi_total,
        "Codex": sum(a["codex"]["cost"] for p, a in window),
    }
    grand = sum(totals.values()) or 1.0
    print("\nProvider split, this window:\n")
    print("| Provider | Equivalent | Share |")
    print("|---|---:|---:|")
    for name, value in sorted(totals.items(), key=lambda kv: -kv[1]):
        print(f"| {name} | ${value:.2f} | {value/grand*100:.1f}% |")
    print(f"| Total | ${grand:.2f} | |")

    claude_sessions = [s for s in session if s.get("agent") == "claude"]
    if claude_sessions:
        by_day: dict[str, list] = {}
        for s in claude_sessions:
            by_day.setdefault(s["metadata"]["lastActivity"][:10], []).append(s)
        print("\nSession concentration, bucketed by last activity:\n")
        print("| Day | Sessions | Total | Largest single session | Median cread/out |")
        print("|---|---:|---:|---:|---:|")
        for day in sorted(by_day):
            rows = by_day[day]
            med = statistics.median(ratio(s["cacheReadTokens"], s["outputTokens"]) for s in rows)
            print(f"| {day[5:]} | {len(rows)} | ${sum(s['totalCost'] for s in rows):.0f} | "
                  f"${max(s['totalCost'] for s in rows):.0f} | {med:.0f} |")

    print("\n_Reading: <one paragraph — what moved, what held, and what would confirm it>._")


if __name__ == "__main__":
    main()
