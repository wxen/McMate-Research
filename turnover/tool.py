"""Generate and score Turnover questions. Standard library only."""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
TABLE = "4c41076f8435e40dd12b930d614412ff3d24466b0670ce18ff1e372fc8c54910"
SYSTEM = (
    "只考虑同一种物品。期末数量等于期初数量加流入量再减流出量。"
    "两种流量都是非负整数，流入量可以超过已确认的下界。"
    "只输出一个有两个整数的 JSON 数组，按顺序填入流入量和流出量各自可能的最小值。"
)


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def group(a, b):
    return min(a, b), max(a, b)


def split(a, b):
    lo, hi = group(a, b)
    tag = f"turnover-v1|{lo}|{hi}".encode("ascii")
    return "dev" if int.from_bytes(sha256(tag).digest(), "big") % 5 == 0 else "reference"


@dataclass(frozen=True, order=True)
class Case:
    start: int
    end: int
    floor: int

    def __post_init__(self):
        if any(type(v) is not int or v < 0 for v in (self.start, self.end, self.floor)):
            raise ValueError("Nonnegative integers required")

    @property
    def key(self):
        identity = f"turnover-question-v1|{self.start}|{self.end}|{self.floor}"
        return sha256(identity.encode("ascii")).hexdigest()[:24]

    def masked(self):
        return Case(self.start, self.end, 0)

    def solution(self):
        delta = self.end - self.start
        incoming = max(self.floor, delta)
        return [incoming, incoming - delta]

    def prompt(self):
        q = f"期初有{self.start}个，期末有{self.end}个。已确认期间至少流入{self.floor}个。两种流量各至少是多少？"
        return {"id": self.key, "system": SYSTEM, "question": q}


def observations(path=HERE / "observations.csv"):
    data = path.read_bytes()
    if sha256(data).hexdigest() != TABLE:
        raise ValueError("Unexpected observation file")
    out = {}
    for line in data.decode("ascii").splitlines():
        a, b, floor, total, count = map(int, line.split(","))
        case = Case(a, b, floor)
        if total < floor or count <= 0 or case in out:
            raise ValueError("Invalid or ambiguous histogram bin")
        out[case] = total, count
    return out


def synthetic(obs):
    """Produce four bounds per endpoint pair without using recorded labels."""
    occupied = {group(q.start, q.end) for q in obs}

    def rank(xy):
        return sha256(f"turnover-practice-v1|{xy[0]}|{xy[1]}".encode("ascii")).digest()

    pairs = [(a, b) for b in range(257) for a in range(b) if (a, b) not in occupied]
    off_diagonal = sorted(pairs, key=rank)
    equal = [(a, a) for a in range(257) if (a, a) not in occupied]
    selected = off_diagonal[:256] + [(b, a) for a, b in off_diagonal[256:448]]
    selected += sorted(equal, key=rank)[:64]
    if len(selected) != 512:
        raise ValueError("Insufficient endpoint pairs")
    for a, b in selected:
        extra = 2 + rank((a, b))[0] % 31
        d = b - a
        if d > 1:
            below = 1 + int.from_bytes(rank((a, b))[1:3], "big") % (d - 1)
            excess = 1 if rank((a, b))[3] % 2 else extra
            bounds = (0, below, d, d + excess)
        else:
            bounds = (0, 1, extra, extra + 1)
        for floor in bounds:
            yield Case(a, b, floor)


def training_bytes(obs):
    rows = []
    for q in sorted(synthetic(obs), key=lambda x: x.key):
        row = {"start": q.start, "end": q.end, "floor": q.floor, "answer": q.solution()}
        rows.append(compact(row) + "\n")
    return "".join(rows).encode("ascii")


def panel(obs, partition):
    if partition == "practice":
        return {q: 1 for q in synthetic(obs)}
    if partition not in ("reference", "dev"):
        raise ValueError("Unknown split")
    return {q: n for q, (_, n) in obs.items() if split(q.start, q.end) == partition}


def schedule(weights):
    cases = set(weights) | {q.masked() for q in weights}
    items = {q.key: q for q in sorted(cases, key=lambda x: x.key)}
    if len(cases) != len(items):
        raise ValueError("Question ID collision")
    return items


def arithmetic(q):
    return q.end - q.start, q.floor


def challenge(obs, partition):
    """One original row per key absent from both other schedules."""
    if partition not in ("reference", "dev"):
        raise ValueError("Challenge requires an observation subset")
    other = "reference" if partition == "dev" else "dev"
    occupied = {arithmetic(q) for name in ("practice", other)
                for q in schedule(panel(obs, name)).values()}
    picked = {}
    for q in sorted(panel(obs, partition), key=lambda item: item.key):
        key = arithmetic(q)
        if key not in occupied:
            picked.setdefault(key, q)
    return {q.key: q for q in picked.values()}


def is_answer(value):
    return (type(value) is list and len(value) == 2
            and all(type(x) is int and x >= 0 for x in value))


def strict_fields(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("Duplicate field")
        result[k] = v
    return result


def nonfinite(value):
    raise ValueError("Non-finite number")


def answers(lines, expected):
    values = {}
    for index, line in enumerate(lines, 1):
        try:
            row = json.loads(line, object_pairs_hook=strict_fields, parse_constant=nonfinite)
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"Invalid JSON record {index}") from exc
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise ValueError(f"Missing ID at record {index}")
        key = row["id"]
        if key not in expected or key in values:
            raise ValueError(f"Unknown or repeated ID at record {index}")
        val = row.get("answer")
        valid = set(row) == {"id", "answer"} and is_answer(val)
        values[key] = val if valid else None
    return values


def fraction(outcomes):
    checks = list(outcomes)
    return {"pass": sum(checks), "total": len(checks)}


def evaluate(weights, values):
    slots = schedule(weights)
    if not values.keys() <= slots.keys():
        raise ValueError("Answers outside selected schedule")
    values = {k: v if is_answer(v) else None for k, v in values.items()}
    correct = {q: values.get(k) == q.solution() for k, q in slots.items()}
    arithmetic_groups = defaultdict(list)
    for q in weights:
        arithmetic_groups[arithmetic(q)].append(q)
    families = defaultdict(list)
    groups = defaultdict(list)
    contrast = []
    for q in weights:
        families[q.start, q.end].append(q)
        groups[group(q.start, q.end)].append(q)
        if q.floor:
            contrast.append(q)

    def intact(items):
        return all(correct[q] and correct[q.masked()] for q in items)

    def pairs(changed):
        return fraction(intact([q]) for q in contrast
                        if (q.solution() != q.masked().solution()) == changed)

    # Natural contrasts use only rows with an observed floor in the source table.
    flips = [qs for qs in families.values() if len({q.solution()[1] > 0 for q in qs}) > 1]
    return {
        "missing": len(slots) - len(values),
        "invalid": sum(v is None for v in values.values()),
        "questions": fraction(correct.values()),
        "source_rows": fraction(correct[q] for q in weights),
        "weighted_source_rows": {"pass": sum(n for q, n in weights.items() if correct[q]),
                                 "total": sum(weights.values())},
        "positive_below_growth": fraction(correct[q] for q in weights
                                          if 0 < q.floor < q.end - q.start),
        "complete_arithmetic_groups": fraction(all(correct[q] for q in qs)
                                               for qs in arithmetic_groups.values()),
        "changed_pairs": pairs(True),
        "stable_pairs": pairs(False),
        "observed_flip_families": fraction(all(correct[q] for q in qs) for qs in flips),
        "ordered_families_with_masks": fraction(intact(qs) for qs in families.values()),
        "unordered_groups_with_masks": fraction(intact(qs) for qs in groups.values()),
    }


def score_challenge(slots, values):
    if not values.keys() <= slots.keys():
        raise ValueError("Answers outside challenge")
    return {
        "missing": len(slots) - len(values),
        "invalid": sum(not is_answer(v) for v in values.values()),
        "questions": fraction(is_answer(values.get(k)) and values[k] == q.solution()
                              for k, q in slots.items()),
    }


def describe(obs, weights):
    rows = {"in": 0, "out": 0, "masked_out": 0, "sum_out": 0,
            "must_out_despite_no_drop": 0, "raw_differs": 0, "sum_changes_bound": 0}
    for q, n in weights.items():
        total, count = obs[q]
        if n != count:
            raise ValueError("Histogram weight mismatch")
        incoming, out = q.solution()
        substitute = Case(q.start, q.end, total).solution()[1]
        rows["in"] += incoming * n
        rows["out"] += out * n
        rows["masked_out"] += q.masked().solution()[1] * n
        rows["sum_out"] += substitute * n
        rows["must_out_despite_no_drop"] += n * int(out > 0 and q.end >= q.start)
        rows["raw_differs"] += n * int(q.floor != total)
        rows["sum_changes_bound"] += n * int(out != substitute)
    return rows


def controls(obs, weights, partition):
    items = schedule(weights)
    # A tempting error is to assume any positive bound is an exact count.
    def literal(q):
        incoming = q.floor or max(0, q.end - q.start)
        return [incoming, max(0, q.start + incoming - q.end)]

    result = {
        "literal_positive": evaluate(weights, {k: literal(q) for k, q in items.items()}),
        "minimum": evaluate(weights, {k: q.solution() for k, q in items.items()}),
        "endpoints": evaluate(weights, {k: q.masked().solution() for k, q in items.items()}),
        "always_zero": evaluate(weights, {k: [0, 0] for k in items}),
    }
    if partition != "practice":
        result["weighted_sensitivity"] = describe(obs, weights)
        held = challenge(obs, partition)
        result["challenge_endpoints"] = score_challenge(
            held, {k: q.masked().solution() for k, q in held.items()})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("controls", "questions", "score", "examples", "training"))
    parser.add_argument("--split", choices=("practice", "reference", "dev"))
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--challenge", action="store_true")
    opt = parser.parse_args()
    if (opt.command == "score") != (opt.predictions is not None):
        parser.error("Only score requires --predictions")
    if opt.challenge and (opt.command not in ("questions", "score") or opt.split == "practice"):
        parser.error("Challenge mode requires questions or score on an observation subset")
    obs = observations()
    if opt.command in ("training", "examples"):
        if opt.split not in (None, "practice"):
            parser.error("Training examples are synthetic only")
        if opt.command == "training":
            sys.stdout.buffer.write(training_bytes(obs))
        else:
            for q in schedule(panel(obs, "practice")).values():
                print(compact({**q.prompt(), "answer": q.solution()}))
        return
    partition = opt.split or "dev"
    weights = panel(obs, partition)
    items = challenge(obs, partition) if opt.challenge else schedule(weights)
    if opt.command == "questions":
        for q in items.values():
            print(compact(q.prompt()))
    elif opt.command == "score":
        with opt.predictions.open(encoding="utf-8") as f:
            values = answers(f, items)
        result = score_challenge(items, values) if opt.challenge else evaluate(weights, values)
        print(compact(result))
    else:
        print(json.dumps(controls(obs, weights, partition), indent=2))


if __name__ == "__main__":
    main()
