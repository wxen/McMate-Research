"""Deterministic reference policies for the published training rows."""

import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("courier_rows", Path(__file__).with_name("examples.py"))
examples = importlib.util.module_from_spec(spec)
spec.loader.exec_module(examples)

RULES = ("materials", "time", "permission", "closure")
METHODS = ("cheapest", "first_valid", "complete", *("omit_" + x for x in RULES))


def choose(state, offers, method):
    """Read one situation without a label, a paired state, or the changed field."""
    if method not in METHODS:
        raise ValueError("Unknown control")
    feasible = []
    for index, offer in enumerate(offers):
        passed = {
            "materials": all(
                state["stock_" + x] - offer["use_" + x] >= state["reserve_" + x]
                for x in ("a", "b")
            ),
            "time": offer["minutes"] <= state["limit"],
            "permission": all(
                state["allow_" + x] or not offer["needs_" + x]
                for x in ("terrain", "chest")
            ),
            "closure": state["closed"] != offer["via"],
        }
        if method == "cheapest" or all(ok or method == "omit_" + key for key, ok in passed.items()):
            feasible.append(index)
    if method == "first_valid":
        return feasible[0]
    return min(feasible, key=lambda k: offers[k]["fee"])


def summarize(families):
    report = {m: dict(correct=0, both=0, reversed=0, unchanged=0) for m in METHODS}
    paired = {m: [0] * 8 for m in METHODS}
    count = 0
    for row in families:
        count += 1
        for method, totals in report.items():
            picks = [choose(state, row["menu"], method) for state in row["states"]]
            gold = row["gold"]
            totals["correct"] += sum(a == b for a, b in zip(picks, gold, strict=True))
            totals["both"] += int(picks == gold)
            paired[method][row["axis"]] += int(picks == gold)
            totals["reversed"] += int(picks == gold[::-1])
            totals["unchanged"] += int(picks[0] == picks[1])
    if report["complete"]["both"] != count:
        raise ValueError("Reference policy and labels disagree")
    return dict(families=count, endpoints=count * 2, policies=report, both_by_axis=paired)


if __name__ == "__main__":
    print(json.dumps(summarize(examples.families()), indent=2))
