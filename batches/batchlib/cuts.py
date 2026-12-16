"""Determine the feasible production frontier from simultaneous demand subsets.

Use integer quantities throughout. A purchase supplies a usable unit to any
compatible open slot after protected stock has been set aside.
"""
from dataclasses import dataclass
from itertools import combinations

__all__ = ["Frontier", "frontier", "summarize"]


def number(n, lo, hi):
    if type(n) is not int or not lo <= n <= hi:
        raise ValueError("integer out of range")
    return n


def vector(values, lo, hi):
    if type(values) is not tuple or not lo <= len(values) <= hi:
        raise ValueError("invalid tuple length")
    return values


@dataclass(frozen=True, slots=True)
class Frontier:
    """The minimum supply reachable by any k slots, for each width k from one."""

    supply: tuple[int, ...]

    def __post_init__(self):
        prev = 0
        for n in vector(self.supply, 1, 8):
            prev = number(n, prev, 512)

    @property
    def capacity(self):
        return min(s // width for width, s in enumerate(self.supply, 1))

    def deficit(self, batches):
        """Minimum additional usable units for this many batches."""
        number(batches, 0, 512)
        return max(0, *(batches * k - s for k, s in enumerate(self.supply, 1)))

    def curve(self, limit):
        number(limit, 1, 128)
        return tuple(self.deficit(n) for n in range(1, limit + 1))


def frontier(available, slots):
    """Compute the full supply frontier without knowledge of output or demand."""
    for n in vector(available, 1, 8):
        number(n, 0, 64)
    m, n = len(available), len(vector(slots, 1, 8))
    edges = []
    for row in slots:
        choices = frozenset(number(i, 0, m - 1) for i in vector(row, 1, m))
        if len(choices) != len(row):
            raise ValueError("resource repeated within one slot")
        edges.append(choices)
    # Repeated slots are separate demand nodes. Each material contributes
    # at most once to the union for a particular subset.
    return Frontier(tuple(
        min(sum(available[j] for j in frozenset().union(*subset))
            for subset in combinations(edges, width))
        for width in range(1, n + 1)
    ))


def summarize(stock, protected, slots, yield_per_batch, target, held):
    size = len(vector(stock, 1, 8))
    vector(protected, size, size)
    number(yield_per_batch, 1, 16)
    missing = max(number(target, 0, 128) - number(held, 0, 128), 0)
    needed = (missing + yield_per_batch - 1) // yield_per_batch
    usable = tuple(max(0, number(a, 0, 64) - number(b, 0, 64))
                   for a, b in zip(stock, protected, strict=True))
    result = frontier(usable, slots)
    return dict(capacity=result.capacity, needed=needed, feasible=needed <= result.capacity,
                min_extra=result.deficit(needed))
