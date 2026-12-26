"""Independent verification of the published numeric bins and practice labels."""

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
ALL = "4c41076f8435e40dd12b930d614412ff3d24466b0670ce18ff1e372fc8c54910"
REFERENCE = "c696f12909cfcd66cac449e59b0babeb12d4391f4c07f22d79a48e51650f735a"
DEV = "c64a547e6a294531978f725d800b80dc836cca920cdc35892a3c89a7758f2b81"
PRACTICE = "6c27a48508d5257dad73cd4a7e029f53655cbae469cbf9aa2ffa41efd103f616"


def require(condition, label):
    if not condition:
        raise ValueError(label)


def check_bytes(data, expected):
    require(hashlib.sha256(data).hexdigest() == expected, "Unexpected file digest")


def first_feasible(before, after, bound):
    """Enumerate incoming units. Each has exactly one possible outgoing count."""
    for incoming in range(bound, bound + after + 1):
        outgoing = before + incoming - after
        if outgoing >= 0:
            require(before + incoming == after + outgoing, "Conservation")
            require(incoming == bound or outgoing == 0, "Nonminimal witness")
            return [incoming, outgoing]
    raise ValueError("A valid witness must exist")


def contrast_count(families):
    return sum(len(labels) > 1 for labels in families.values())


def observations(data):
    check_bytes(data, ALL)
    ordered = [set(), set()]
    groups = [set(), set()]
    flips = [defaultdict(set), defaultdict(set)]
    parts = [bytearray(), bytearray()]
    totals = [Counter(), Counter()]
    prior = None
    for line in data.splitlines(keepends=True):
        require(re.fullmatch(rb"(?:[0-9]+,){4}[0-9]+\n", line), "Five integer columns")
        start, end, floor, raw, n = map(int, line.split(b","))
        key = (start, end, floor)
        require(prior is None or prior < key, "Order or duplicate question")
        require(n > 0 and floor <= raw and (floor == 0) == (raw == 0), "Receipt order")
        prior = key
        lo, hi = sorted((start, end))
        code = hashlib.sha256(b"turnover-v1|%d|%d" % (lo, hi)).hexdigest()
        lane = int(int(code, 16) % 5 == 0)
        parts[lane].extend(line)
        ordered[lane].add((start, end))
        groups[lane].add((lo, hi))
        credited = first_feasible(start, end, floor)
        minimal = first_feasible(start, end, 0)
        upper = first_feasible(start, end, raw)
        require(minimal[1] <= credited[1] <= upper[1], "Decreasing minimum")
        flips[lane][start, end].add(credited[1] > 0)
        totals[lane].update(rows=1, count=n, incoming=n * credited[0],
                            outgoing=n * credited[1], masked=n * minimal[1],
                            raw=n * upper[1], changed=int(credited != minimal),
                            sensitive=n * int(credited != upper),
                            hidden=n * int(credited[1] > 0 and end >= start))
    for part, digest in zip(parts, (REFERENCE, DEV)):
        check_bytes(part, digest)
    require([len(g) for g in groups] == [463, 132] and groups[0].isdisjoint(groups[1]),
            "Unordered grouping")
    require([len(g) for g in ordered] == [540, 149], "Ordered groups")
    require(list(map(contrast_count, flips)) == [28, 2], "Receipt contrasts")
    require(totals == [
        dict(rows=626, count=22347, incoming=7370, outgoing=5893, masked=2257,
             raw=5904, changed=136, sensitive=4, hidden=125),
        dict(rows=170, count=1175, incoming=2071, outgoing=1569, masked=591,
             raw=1569, changed=41, sensitive=0, hidden=30),
    ], "Split measures")
    return groups[0] | groups[1]


def practice(data, reserved):
    check_bytes(data, PRACTICE)
    seen = defaultdict(set)
    order = []
    for line in data.splitlines():
        row = json.loads(line)
        require(list(row) == ["start", "end", "floor", "answer"], "Practice fields")
        a, b, floor = row["start"], row["end"], row["floor"]
        require(all(type(n) is int and n >= 0 for n in (a, b, floor, *row["answer"])),
                "Practice types")
        require(row["answer"] == first_feasible(a, b, floor), "Practice witness")
        require(tuple(sorted((a, b))) not in reserved, "Overlapping endpoints")
        require(floor not in seen[a, b], "Repeated practice input")
        seen[a, b].add(floor)
        tag = b"turnover-question-v1|%d|%d|%d" % (a, b, floor)
        order.append(hashlib.sha256(tag).hexdigest()[:24])
    require(order == sorted(set(order)) and len(order) == 2048, "Practice order")
    require(len({tuple(sorted(pair)) for pair in seen}) == 512, "Practice grouping")
    require(all(len(bounds) == 4 and 0 in bounds for bounds in seen.values()), "Practice views")
    below = sum(0 < f < b - a for (a, b), bounds in seen.items() for f in bounds)
    require(below == 255, "Missing strictly positive lower bounds below growth")
    for (a, b), bounds in seen.items():
        if b > a:
            require(b - a in bounds and max(bounds) > b - a, "Growth threshold")
    require(Counter((b > a) - (b < a) for a, b in seen) == {1: 256, -1: 192, 0: 64},
            "Practice distribution")


def run(root=ROOT):
    reserved = observations((root / "observations.csv").read_bytes())
    practice((root / "train.jsonl").read_bytes(), reserved)


if __name__ == "__main__":
    run()
    print("Verified 796 observation bins and 2,048 synthetic practice questions.")
