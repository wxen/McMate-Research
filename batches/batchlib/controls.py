"""State-local allocation controls for Batches. No card methods are needed."""

from __future__ import annotations

from itertools import combinations
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from .rules import Order

__all__ = ["controls", "as_views"]


class _Decisions(NamedTuple):
    optimistic: int
    pessimistic: int
    ignore_reserve: int
    independent_slots: int
    total_stock: int
    greedy: int
    inspect_if_deficit_varies: int
    inspect_if_stock_varies: int
    constant_0: int
    constant_1: int
    constant_2: int
    constant_3: int


def _combine(best: int, worst: int) -> int:
    """Compare deficit classes after saturating both counts at two."""
    low, high = min(best, 2), min(worst, 2)
    return low if low == high else 3


def _usable(stock, reserved):
    return tuple(max(0, n - r) for n, r in zip(stock, reserved, strict=True))


def _requirements(slots, batches):
    """Collect Hall constraints for all subsets, including the empty subset."""
    # A selected slot may include all its copies at no extra neighbor cost.
    # Enumerate positions so identical rows still contribute separate demands.
    return [
        (count * batches, set().union(*group))
        for count in range(len(slots) + 1)
        for group in combinations(slots, count)
    ]


def _deficit(stock, requirements):
    """The largest demand minus reachable supply is the exact shortfall."""
    return max(
        demand - sum(stock[i] for i in choices)
        for demand, choices in requirements
    )


def _independent_slots(stock, slots, batches):
    return sum(max(0, batches - sum(stock[i] for i in row)) for row in slots)


def _total_stock(stock, slots, batches):
    return max(0, batches * len(slots) - sum(stock))


def _greedy(stock, slots, batches):
    remaining = list(stock)
    missing = 0
    for row in slots:
        need = batches
        for i in row:
            taken = min(remaining[i], need)
            remaining[i] -= taken
            need -= taken
            if need == 0:
                break
        missing += need
    return missing


def _predict(order: Order) -> _Decisions:
    """Use only the seven visible fields of one valid order."""
    slots = order.slots
    batches = (order.target - order.held + order.output - 1) // order.output
    lower = _usable(order.lower, order.reserved)
    upper = _usable(order.upper, order.reserved)
    requirements = _requirements(slots, batches)
    best = _deficit(upper, requirements)
    worst = _deficit(lower, requirements)

    def estimate(rule):
        return _combine(rule(upper, slots, batches), rule(lower, slots, batches))

    return _Decisions(
        optimistic=min(best, 2),
        pessimistic=min(worst, 2),
        ignore_reserve=_combine(
            _deficit(order.upper, requirements),
            _deficit(order.lower, requirements),
        ),
        independent_slots=estimate(_independent_slots),
        total_stock=estimate(_total_stock),
        greedy=estimate(_greedy),
        inspect_if_deficit_varies=3 if best != worst else min(best, 2),
        inspect_if_stock_varies=3 if order.lower != order.upper else min(best, 2),
        constant_0=0,
        constant_1=1,
        constant_2=2,
        constant_3=3,
    )


def controls(pairs: list[tuple[Order, Order]]) -> dict[str, list[list[int]]]:
    """Return one two-integer row per family for each fixed strategy."""
    if type(pairs) is not list:
        raise ValueError("pairs must be a list")
    results = {name: [] for name in _Decisions._fields}
    for pair in pairs:
        if type(pair) is not tuple or len(pair) != 2:
            raise ValueError("each family must be a tuple of two orders")
        first, second = map(_predict, pair)
        for rows, a, b in zip(results.values(), first, second, strict=True):
            rows.append([a, b])
    return results


def as_views(rows: list[list[int]]) -> list[list[list[int]]]:
    """Repeat each state decision in four separate view positions for scoring."""
    if type(rows) is not list:
        raise ValueError("rows must be a list")
    arm = []
    for row in rows:
        if type(row) is not list or len(row) != 2:
            raise ValueError("each row must be a list of two decisions")
        if any(type(value) is not int or not 0 <= value <= 3 for value in row):
            raise ValueError("each decision must be an integer in 0..3")
        arm.append([[value] * 4 for value in row])
    return arm
