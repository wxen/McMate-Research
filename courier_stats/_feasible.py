"""Numerical feasibility of paired masks and loads under the public Courier ranges."""

from functools import cache, reduce
from itertools import combinations, product
from operator import and_


@cache
def _universe():
    # A bit identifies one possible demand with duration, permissions and route.
    # Index 0 of the route column represents an offer bypassing both sites.
    caps = [[0]*k for k in (10, 10, 19, 2, 2, 3)]
    weights = [0]*82
    options = product(range(10), range(10), range(1, 19), range(2), range(2), range(3))
    for i, attributes in enumerate(options):
        a, b, t, terrain, chest, site = attributes
        if not a+b:
            continue
        bit = 1 << i
        weights[2*(a+b)+t+9*(terrain+chest+int(site != 0))] |= bit
        for column, value in zip(caps, attributes, strict=True):
            column[value] |= bit
    for column in caps[:5]:
        for i in range(1, len(column)):
            column[i] |= column[i-1]
    caps[-1] = [~caps[-1][1], ~caps[-1][2]]
    return caps, weights


def possible(axis, valid, load):
    """Check joint numerical existence after shape, ranges and gold checks."""
    caps, weights = _universe()
    index = (0, 1, 0, 1, 2, 3, 4, 5)[axis]
    left, right = valid
    if left == right:
        return False
    if index != 5:
        if (left & right) not in (left, right):
            return False
        if (left & right) == right:
            left, right = right, left

    # A capacity above 9 is equivalent to 9. For stock changes use reserve 4.
    # For reserve changes use stock 9. The fixed closure may be called site 0.
    domains = [range(10), range(10), range(3, 19), range(2), range(2), range(1)]
    changes = [(0, 1)] if index == 5 else list(combinations(domains[index], 2))
    fixed = [[caps[j][v] for v in values] for j, values in enumerate(domains) if j != index]
    requirements = {(weights[w], bool(left & (1 << k)), bool(right & (1 << k)))
                    for k, w in enumerate(load)}
    for selected in product(*fixed):
        allowed = reduce(and_, selected)
        for low, high in changes:
            first = allowed & caps[index][low]
            second = allowed & caps[index][high]
            for choices, a, b in requirements:
                if not (choices & (first if a else ~first) & (second if b else ~second)):
                    break
            else:
                return True
    return False
