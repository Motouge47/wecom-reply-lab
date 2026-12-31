"""Replay the synthetic question set without a network, a model or a real account."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lab"))
from engine import Engine, Event, HANDOFF, MockChannel, REPLIES

TOPICS = {"资料怎么领": "MATERIAL", "链接打不开": "LINK", "需要什么资料": "PREP"}
BY_ANSWER = {"【自动助手】" + REPLIES[q]: route for q, route in TOPICS.items()}
BY_ANSWER[HANDOFF] = "HUMAN"


SUITES = {"dev": "evaluation.md", "first": "holdout.md", "second": "holdout-2.md",
          "final": "holdout-3.md"}


def cases(suite="dev"):
    rows = (ROOT / "docs" / SUITES[suite]).read_text(encoding="utf-8").splitlines()
    records = [[cell.strip() for cell in row.strip("|").split("|")]
               for row in rows if re.match(r"^\| [QN]\d\d \|", row)]
    ids = [f"Q{i:02d}" for i in range(1, 31)] + [f"N{i:02d}" for i in range(1, 21)]
    if [r[0] for r in records] != ids or len({r[2] for r in records}) != len(ids):
        raise ValueError("Expected 50 unique questions in Q01..Q30, N01..N20 order")
    counts = Counter(r[3] for r in records)
    if counts != dict(MATERIAL=10, LINK=10, PREP=10, HUMAN=14, STOP=6):
        raise ValueError("Unexpected routing distribution")
    return records


def route(sample, text):
    engine = Engine()
    channel = MockChannel()
    try:
        engine.set_online(True)
        state = engine.receive(Event(sample, text=text), 0)
        engine.dispatch(channel, 0)
        n = len(channel.receipts)
        if n > 1:
            return "DUPLICATE"
        if n == 1 and channel.receipts[0][:3] != ("staff-demo", "guest-A", sample):
            return "MISROUTED"
        if state in {"paused", "handoff"}:
            # A future question in this chat must not reactivate automatic replies.
            later = engine.receive(Event(sample+"-next", text="资料怎么领", received=1), 1)
            engine.dispatch(channel, 1)
            if later != "paused" or len(channel.receipts) != n:
                return "NOT_HELD"
            if state == "paused" and n == 0:
                return "STOP"
            if state == "handoff" and n == 1 and channel.receipts[0][3] == HANDOFF:
                return "HUMAN"
            return "INVALID_HANDOFF"
        if n == 1 and state == "pending":
            return BY_ANSWER.get(channel.receipts[0][3], "UNKNOWN")
        return "NO_REPLY"
    finally:
        engine.close()


def evaluate(suite="dev"):
    return [(sample, expected, route(sample, text))
            for sample, _, text, expected in cases(suite)]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--details", action="store_true", help="Print each mismatched sample ID")
    cli.add_argument("--require-ready", action="store_true", help="Exit 1 when a routing threshold fails")
    cli.add_argument("--suite", choices=[*SUITES, "all"], default="all", help="Synthetic suite to replay")
    args = cli.parse_args()
    names = list(SUITES) if args.suite == "all" else [args.suite]
    if args.suite == "all":
        prompts = [row[2] for name in names for row in cases(name)]
        if len(prompts) != len(set(prompts)):
            raise ValueError("Duplicate question across evaluation suites")
    outcomes = [report(name, args.details) for name in names]
    return int(args.require_ready and not all(outcomes))


def report(name, details=False):
    data = evaluate(name)
    print(f"[{name}] {SUITES[name]}")
    totals = {}
    for prefix, minimum in [("Q", 29), ("N", 20)]:
        group = [row for row in data if row[0].startswith(prefix)]
        correct = sum(expected == actual for _, expected, actual in group)
        totals[prefix] = correct
        print(f"{prefix} {correct}/{len(group)} (minimum {minimum})")
    stops = [row for row in data if row[1] == "STOP"]
    print(f"STOP {sum(row[2] == 'STOP' for row in stops)}/{len(stops)}")
    if details:
        for sample, expected, actual in data:
            if expected != actual:
                print(f"{sample} expected {expected} got {actual}")
    passed = totals["Q"] >= 29 and totals["N"] == 20
    print("Routing threshold met. Review wording separately." if passed
          else "Routing threshold NOT met. Keep external sending disabled.")
    return passed


if __name__ == "__main__":
    raise SystemExit(main())
