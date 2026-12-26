"""Synthetic orders. Standard library only. Optional CSV output goes to stdout."""

import csv
from dataclasses import dataclass, replace
from hashlib import sha256
from itertools import product
import sys


PARTS = ("pin", "ring", "wrap", "tag")
# Low demand, small compulsory loss, spread, headroom.
PART_PROFILES = {
    "train": ((5, 2, 2, 2), (4, 4, 3, 3), (7, 3, 2, 4), (6, 4, 4, 4)),
    "dev": ((5, 3, 1, 3), (4, 2, 5, 5), (7, 4, 1, 5), (5, 3, 6, 6)),
}
# Initial wraps and the two amounts to remove.
WRAP_PROFILES = ((11, 2, 4), (14, 3, 5), (17, 2, 6), (19, 4, 7))

RULE = """A bag has five slots. Each holds one stack of a single material.
Each stack has the listed limit. Equal materials are always packed into
as few slots as possible. Process events by increasing time.
For an arrival, fill a matching stack first, then use any empty slots.
Keep as many units as fit. Reject the rest permanently. Removal is compulsory.
Only the stated presentation time permits delivery. The original deadline
is inclusive. A separate identical order is live then and cannot extend it.
Can the original order be delivered from the bag after all removals?
Surplus is allowed. Answer 1 for yes or 0 for no."""


@dataclass(frozen=True)
class Case:
    limit: int
    wrap_limit: int
    stock: tuple
    lots: tuple
    removals: tuple
    first: str
    need: tuple
    discard: tuple
    present: int
    deadline: int
    tags: int = 1
    late_cut: bool = False


def events(c):
    """The final two different materials leave together."""
    t = c.present - 6
    p, r = c.lots
    a, b = c.removals
    second = 3 if c.late_cut else 4
    return ((t, "add", "tag", c.tags),
            (t + 1, "remove", "wrap", a),
            (t + (2 if c.first == "pin" else second), "add", "pin", p),
            (t + (second if c.first == "pin" else 2), "add", "ring", r),
            (t + (4 if c.late_cut else 3), "remove", "wrap", b),
            (t + 5, "remove", "pin", c.discard[0]),
            (t + 5, "remove", "ring", c.discard[1]))


def render(c, alternate=False):
    def pair(amounts):
        return " ".join(f"{name} {n:02d}" for name, n in zip(PARTS, amounts))

    lines = [RULE, f"Stack limits wrap {c.wrap_limit:02d} others {c.limit:02d}",
             "Initial " + pair(c.stock), "Original needs " + pair(c.need),
             f"Original due {c.deadline:02d} present {c.present:02d}"]
    rows = events(c)
    order = (4, 6, 3, 0, 2, 5, 1) if alternate else (0, 1, 2, 3, 4, 5, 6)
    for i in order:
        t, action, name, amount = rows[i]
        lines.append(f"{t:02d} {action} {name} {amount:02d}")
    return "\n".join(lines)


def history(c):
    """Use the total space available after packing every other material."""
    limits = dict.fromkeys(PARTS, c.limit)
    limits["wrap"] = c.wrap_limit
    bag = dict(zip(PARTS, c.stock, strict=True))
    yield c.stock
    for _, action, name, units in sorted(events(c)):
        if action == "add":
            other = sum((n + limits[k] - 1) // limits[k] for k, n in bag.items() if k != name)
            bag[name] = min(bag[name] + units, (5 - other) * limits[name])
        else:
            bag[name] -= units
        if min(bag.values()) < 1:
            raise ValueError("Nonpositive stock")
        yield tuple(bag.values())


def answer(c):
    p, r, _, _ = tuple(history(c))[-1]
    return int(c.present <= c.deadline and p >= c.need[0] and r >= c.need[1])


def oriented(low, high, side):
    return (high, low) if side == "pin" else (low, high)


def core_families(split):
    """Yield matched sets. Membership and slice names stay outside the questions."""
    offset = {"train": 0, "dev": 1}[split]
    for i, (q, s, d, h) in enumerate(PART_PROFILES[split]):
        n, a, b = WRAP_PROFILES[(i + offset) % len(WRAP_PROFILES)]
        k, extra, now = q + s + d, d + 1, 10 + i
        stock = (k - h, k - h - 1, n, 2)
        lots = (h + extra, h + 1 + extra)
        schedules = [Case(k, n - gap, stock, lots, cuts, first, (q, q), (k - q, k - q), now, now)
                     for gap, cuts, first in product((a, b, b + 1), ((a, b), (b, a)), PARTS[:2])]
        for bias, demand, loss in product((0, 1), PARTS[:2], PARTS[:2]):
            req = oriented(q, q + d + bias, demand)
            take = oriented(s, s + d + 1 - bias, loss)
            yield "timing", tuple(replace(c, need=req, discard=take) for c in schedules)

        for c in schedules:
            # Both must reach their threshold. Development leaves one unit of headroom.
            m = h - offset
            yield "merge", tuple(replace(c, stock=g + (n, 2), lots=lot, discard=(k - q - offset,) * 2)
                                 for g in (stock[:2], stock[:2][::-1])
                                 for lot in ((m, m + 1), (m + 1, m)))
            # Put the tight requirement on the material that can open a stack.
            early = n - c.removals[0] <= c.wrap_limit
            side = c.first if early else ("ring" if c.first == "pin" else "pin")
            job = replace(c, need=oriented(q, q + d + 1, side), discard=oriented(s, s + d, side))
            m = h + extra
            fixed = oriented(k - h - 1, k - h, side) + (n, 2)
            yield "surplus", (
                replace(job, lots=(m, m)), replace(job, lots=(m, m), stock=stock[:2][::-1] + (n, 2)),
                replace(job, stock=fixed, lots=(m + 1, m - 1)),
                replace(job, stock=fixed, lots=(m - 1, m + 1)))

            if n - c.wrap_limit == a:
                # A lot that fits exactly leaves the slot for the second material.
                second = "ring" if c.first == "pin" else "pin"
                g = h + 1
                fit = replace(c, stock=(k - g, k - g, n, 2), need=oriented(q, q + d + 1, second),
                              discard=oriented(s, s + d, second),
                              lots=oriented(g, g + extra + 1, second))
                over = replace(fit, lots=oriented(g + 1, g + extra, second))
                between = replace(over, wrap_limit=n - b - 1)
                yield "transfer", (fit, over, between, replace(between, late_cut=True))


def views(c):
    """A live reference followed by layout, harmless stock, extension and expiry controls."""
    return ((c, False), (c, True), (replace(c, tags=2), False),
            (replace(c, deadline=c.present + 1), False), (replace(c, deadline=c.present - 1), False))


def _capacity_families(split):
    """Keep every flip and score selected three-limit sweeps on both edges."""
    for kind, group in core_families(split):
        for base in group:
            label = answer(base)
            neighbors = []
            for delta in (-1, 1):
                other = replace(base, limit=base.limit + delta)
                # All prescribed variants start full. Even the larger tag lot fits.
                p, r, w, t = other.stock
                if (not other.wrap_limit < w <= 2 * other.wrap_limit
                        or max(p, r, t + 2) > other.limit):
                    raise ValueError("Invalid initial packing or tag reserve")
                states = tuple(history(other))
                if any(have < need for have, need in zip(states[-3][:2], other.need, strict=True)):
                    raise ValueError("Bill infeasible before compulsory losses")
                changed = answer(other) != label
                neighbors.append((other, changed))
                if changed:
                    yield "capacity", (base, other)

            # Timing supplies both transition shapes. All transfer jobs also
            # include flat controls. Extending merge jobs would mix signatures.
            if kind == "transfer" or (kind == "timing" and any(flip for _, flip in neighbors)):
                for other, changed in neighbors:
                    if not changed:
                        yield ("stable_one" if label else "stable_zero"), (base, other)
                yield "triplet", (neighbors[0][0], base, neighbors[1][0])


def capacity_pairs(split):
    """Yield every live answer flip in reference-first order."""
    for kind, group in _capacity_families(split):
        if kind == "capacity":
            yield group


def families(split):
    """Family memberships overlap. Only the question table removes duplicates."""
    yield from core_families(split)
    yield from _capacity_families(split)


def questions(split):
    """Emit a shared job only once, with all five views."""
    emitted = set()
    for _, group in families(split):
        for base in group:
            if base in emitted:
                continue
            emitted.add(base)
            for c, layout in views(base):
                yield render(c, layout), c


VIEW_NAMES = ("base", "layout", "tag", "extension", "expired")


def grade(split, replies):
    """Accept (question, integer) pairs. Score shared answers in every relevant family."""
    truth = {text: answer(c) for text, c in questions(split)}
    seen, correct = set(), set()
    for text, value in replies:
        if not isinstance(text, str):
            raise ValueError("Expected question text")
        key = text.replace("\r\n", "\n")
        if key not in truth or key in seen:
            raise ValueError("Unknown or repeated question")
        seen.add(key)
        if type(value) is int and value == truth[key]:
            correct.add(key)

    report = {}
    for kind, group in families(split):
        if kind not in report:
            report[kind] = {name + "_correct": 0 for name in VIEW_NAMES}
            report[kind].update(per_view=0, complete=0, families=0)
        counts = report[kind]
        counts["families"] += 1
        counts["per_view"] += len(group)
        complete = True
        for base in group:
            for name, (case, layout) in zip(VIEW_NAMES, views(base), strict=True):
                hit = render(case, layout) in correct
                counts[name + "_correct"] += hit
                complete = complete and hit
        counts["complete"] += complete
    return report


def grade_dev(replies):
    """Score the development questions without including labels in their table."""
    return grade("dev", replies)


def write_table(split, stream):
    labeled = split == "train"
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["question", "answer"] if labeled else ["question"])
    for text, case in sorted(questions(split), key=lambda row: sha256(row[0].encode("ascii")).digest()):
        writer.writerow([text, answer(case)] if labeled else [text])


if __name__ == "__main__":
    if sys.argv[1:] not in (["train"], ["dev"]):
        raise SystemExit("Choose train or dev for CSV on stdout.")
    write_table(sys.argv[1], sys.stdout)
