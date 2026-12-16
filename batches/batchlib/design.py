"""Finite candidate enumeration for paired synthetic allocation problems."""
from collections import defaultdict
from dataclasses import replace
from hashlib import sha256
from itertools import combinations, permutations, product
from .rules import KINDS, Order, changed, number


class Draw:
    """Cross-platform integer stream for materializing a specified distribution."""

    def __init__(self, seed):
        if type(seed) is not bytes or len(seed) != 32:
            raise ValueError("expected 32 seed bytes")
        self.state = seed
        self.counter = 0
        self.buffer = b""

    def below(self, n):
        number(n, 1, 2**24)
        limit = 2**32 - 2**32 % n
        while True:
            if not self.buffer:
                key = b"BatchCases/1/" + self.state + self.counter.to_bytes(8, "big")
                self.buffer = sha256(key).digest()
                self.counter += 1
            x = int.from_bytes(self.buffer[:4], "big")
            self.buffer = self.buffer[4:]
            if x < limit:
                return x % n

    def one(self, seq):
        return seq[self.below(len(seq))]

    def shuffle(self, seq):
        values = list(seq)
        for end in range(len(values) - 1, 0, -1):
            j = self.below(end + 1)
            values[end], values[j] = values[j], values[end]
        return values


def altered(row, i, value):
    return row[:i] + (value,) + row[i + 1:]


def overlapping(rows):
    return any(a != b and set(a).intersection(b) for a, b in combinations(rows, 2))


def variants(r, kind):
    """Enumerate possible values of one field, before any decision is computed."""
    m = 3 + r.below(2)
    width = 2 + r.below(3)
    slot_menu = [row for k in range(1, min(3, m) + 1) for row in combinations(range(m), k)]
    slots = tuple(r.one(slot_menu) for _ in range(width))
    q = r.below(4) + 1
    output, held = r.below(4) + 1, r.below(9)
    target = held + output * q - r.below(output)
    reserve = tuple(r.below(4) for _ in range(m))
    # Draw the tightness once for a group. Units of one resource may be in
    # any of several slots, or surplus if no slot happens to need it.
    scale = r.one((2, 3, 4, 5, 6, 8, 10))
    lo = tuple(max(0, v + r.below(scale + 1) - r.below(2)) for v in reserve)
    hi = tuple(x + r.one((0, 0, 0, 0, 1, 2, 3)) for x in lo)
    base = Order(lo, hi, reserve, slots, output, target, held)
    if kind == "slot":
        i = r.below(width)
        for row in slot_menu:
            other = altered(slots, i, row)
            if overlapping(other):
                yield replace(base, slots=other)
        return
    if not overlapping(slots):
        return
    if kind == "request":
        for k in range(1, 5):
            yield replace(base, target=held + k * output - r.below(output))
        return
    i = r.below(m)
    if kind == "reserve":
        for value in range(9):
            yield replace(base, reserved=altered(reserve, i, value))
        return
    if kind != "inventory":
        raise ValueError("unknown intervention")
    for value in range(13):
        for delta in (0, 1, 3):
            yield replace(base, lower=altered(lo, i, value), upper=altered(hi, i, value + delta))

def normalized(card):
    """Remove display order and material identity from one net stock state."""
    lo, hi, slots = card.stock_key()
    inventory = list(zip(lo, hi))
    groups = [[i for i, v in enumerate(inventory) if v == value] for value in sorted(set(inventory))]
    def graph(order):
        rename = {v: i for i, v in enumerate(order)}
        return tuple(sorted(tuple(sorted(rename[x] for x in row)) for row in slots))
    shape = min(graph(sum(rows, ())) for rows in product(*(permutations(g) for g in groups)))
    return tuple(sorted(inventory)), shape, card.batches


def effective(card):
    """Resource graph after removing inert supplies and clipping each useful bound."""
    lo, hi, slots = card.stock_key()
    limits = [card.batches * sum(i in row for row in slots) for i in range(len(lo))]
    items = {
        i: (min(lo[i], cap), min(hi[i], cap))
        for i, cap in enumerate(limits) if cap and hi[i] > 0
    }
    groups = [[i for i, v in items.items() if v == value] for value in sorted(set(items.values()))]

    def graph(order):
        rename = {v: i for i, v in enumerate(order)}
        return tuple(sorted(tuple(sorted(rename[x] for x in row if x in rename)) for row in slots))

    shape = min(graph(sum(rows, ())) for rows in product(*(permutations(g) for g in groups)))
    return tuple(sorted(items.values())), shape, card.batches


def quotas(repeats):
    """Keep every direction equally common overall and both endpoints balanced by kind.

    Increasing demand strictly increases a positive deficit. If the stock interval
    has exactly one missing unit at both ends, any smaller order needs none and
    any larger one needs at least two. Three request transitions are impossible.
    """
    r = number(repeats, 4, 24)
    if r % 2:
        raise ValueError("use an even number of repetitions")
    t = 2 * (r // 4)
    # Each row and column sums to 4r. The trace also sums to 4r.
    q0 = ((r, 2*r, 0, r), (2*r, 0, 2*r, 0), (0, 2*r, r, r), (r, 0, r, 2*r))
    # Restore both directions of the feasible 0-to-2 transition.
    q = ((r-t//2, 2*r, t, r-t//2), (2*r, 0, 2*r, 0),
         (t, 2*r, r-t//2, r-t//2), (r-t//2, 0, r-t//2, 2*r+t))
    counts = {k: {} for k in KINDS}
    for i, j in product(range(4), repeat=2):
        rest = r - (q0[i][j] - r) // 2
        allocations = (rest - (q[i][j] - q0[i][j]), rest, q[i][j], r)
        for k, n in zip(KINDS, allocations, strict=True):
            if n < 0:
                raise ValueError("invalid design")
            if n:
                counts[k][i, j] = n
    return counts


def sample(seed, repeats, blocked=()):
    """Balance four interventions by all sixteen ordered transitions."""
    counts = quotas(repeats)
    r = Draw(seed)
    used = set(blocked)
    pairs = []
    stats = {}
    for kind in KINDS:
        remaining = counts[kind].copy()
        for attempt in range(1, 20001):
            choices = defaultdict(list)
            seen = set()
            for card in variants(r, kind):
                k = card.card_key()
                if k not in seen:
                    choices[card.action()].append(card)
                    seen.add(k)
            possible = [(a, b) for a, b in remaining if choices[a] and choices[b]
                        and (a != b or len(choices[a]) >= 2)]
            if not possible:
                continue
            # Exactly one pair from a sampled context. Favor the least-filled
            # cell without using any trained model, response or ranking.
            gap = max(remaining[p] for p in possible)
            a, b = r.one([p for p in possible if remaining[p] == gap])
            first = r.one(choices[a])
            second = r.one([x for x in choices[b] if x != first])
            key = effective(first), effective(second)
            if key[0] == key[1] or set(key) & used:
                continue
            if changed(first, second) != kind:
                raise ValueError("intervention disagreement")
            pairs.append((first, second))
            used.update(key)
            remaining[a, b] -= 1
            if not remaining[a, b]:
                del remaining[a, b]
            if not remaining:
                stats[kind] = attempt
                break
        else:
            raise ValueError(f"insufficient coverage for {kind}: {remaining}")
    return r.shuffle(pairs), used, stats
