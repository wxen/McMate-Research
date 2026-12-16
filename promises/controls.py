"""Reproduce the Promises shortcut counts without a model or external data."""

from collections import Counter
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys

if __package__:
    from . import promises as api
else:
    spec = spec_from_file_location("promises", Path(__file__).with_name("promises.py"))
    api = module_from_spec(spec)
    spec.loader.exec_module(api)


def choices(menu, state):
    """Return menu indices without consulting a winner or a family identifier."""
    def fits(k, deductions):
        return all(
            menu[k]["take"][j] + sum(state[field][j] for field in deductions)
            <= state["stock"][j]
            for j in (0, 1)
        )

    order = sorted(range(len(menu)), key=lambda k: menu[k]["minutes"])
    possible = [k for k in order if fits(k, ("reserve", "first", "second"))]
    if not possible:
        raise ValueError("no feasible offer")
    return {
        "speed": order[0],
        "no_orders": next(k for k in order if fits(k, ("reserve",))),
        "complete": possible[0],
    }, len(possible)


def count(families):
    """Count hits once per state and per complete three-state family."""
    policies = ("speed", "no_orders", "complete")
    scores = {name: dict(states=0, families=0, dynamic=0) for name in policies}
    feasible = Counter()
    total = dynamic = 0
    for family in families:
        gold = api.solve(family)
        changed = len(set(gold)) > 1
        total += 1
        dynamic += changed
        hits = Counter()
        for state, correct in zip(family["states"], gold, strict=True):
            decisions, size = choices(family["menu"], state)
            feasible[size] += 1
            if decisions["complete"] != correct:
                raise ValueError("solver disagreement")
            for name, index in decisions.items():
                hits[name] += int(index == correct)
        for name in policies:
            scores[name]["states"] += hits[name]
            scores[name]["families"] += hits[name] == 3
            scores[name]["dynamic"] += changed and hits[name] == 3
    return dict(totals=dict(states=3 * total, families=total, dynamic=dynamic),
                feasible_counts=dict(sorted(feasible.items())), correct=scores)


def report(data):
    """Reject a partial file even if every supplied family passes individually."""
    api.verify(data)
    return count(json.loads(line) for line in data.splitlines())


def main():
    if len(sys.argv) != 1:
        sys.exit("Run controls.py without arguments.")
    try:
        with Path(__file__).with_name("train.jsonl").open("rb") as source:
            result = report(source.read(api.BYTE_LIMIT + 1))
    except (OSError, ValueError) as exc:
        sys.exit(f"Cannot check the training set ({exc}).")
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
