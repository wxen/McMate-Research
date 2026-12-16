"""Tiny numeric switch problems and deliberately artificial, unfitted vector producers."""

from itertools import permutations
from random import Random

from ._scores import AXES, K, P, indices, rank_yn
from ._stats import ARMS, count, require

_STATE = set(AXES) | {"material_a", "material_b", "site_a", "site_b", "destination", "previous_minutes"}
_OFFER = {"proposal", "use_a", "use_b", "minutes", "needs_terrain", "needs_chest", "via", "fee"}


def _generate_one(rng, axis, positions, price_pair):
    # Construct a loose state and a tighter one. The route axis swaps the blocked site.
    loose = dict(stock_a=8, stock_b=8, reserve_a=2, reserve_b=2, limit=11,
                 allow_terrain=True, allow_chest=True, closed="west", site_a="west",
                 site_b="east", destination="hub", material_a="a", material_b="b",
                 previous_minutes=rng.randint(1, 24))
    strict = loose.copy()
    strict[AXES[axis]] = (5, 5, 5, 5, 5, False, False, "east")[axis]
    ranks = dict(zip(positions, price_pair))
    rest = sorted(set(K) - set(price_pair))
    rng.shuffle(rest)
    ranks.update(zip(sorted(set(K) - set(positions)), rest))
    low, high = sorted(positions, key=ranks.get)
    fees = sorted(rng.sample(range(1, 49), 4))
    menu = []
    for k in K:
        q = dict(proposal=str(k), use_a=rng.randint(1, 3), use_b=rng.randint(0, 3),
                 minutes=rng.randint(1, 5), needs_terrain=False, needs_chest=False,
                 via=None, fee=fees[ranks[k]])
        if k == low:
            key = ("use_a", "use_b", "use_a", "use_b", "minutes",
                   "needs_terrain", "needs_chest", "via")[axis]
            q[key] = (5, 5, 5, 5, 9, True, True, "east")[axis]
        elif k != high and ranks[k] < ranks[high]:
            q["use_a"] = 9
        menu.append(q)
    states = [loose, strict] if positions[0] == low else [strict, loose]
    return dict(axis=axis, gold=list(positions), states=states, menu=menu)


def generate(seed, blocks):
    """This constructed fixture tests quotas. It has no intended sampling realism."""
    rng = Random(seed)
    pairs = list(permutations(K, 2))
    for _ in range(blocks):
        block = []
        for axis in range(8):
            shuffled = rng.sample(pairs, len(pairs))
            block.extend(_generate_one(rng, axis, p, r) for p, r in zip(pairs, shuffled))
        rng.shuffle(block)
        yield from block


def _check(row):
    require(type(row) is dict and set(row) == {"axis", "gold", "states", "menu"}
            and count(row["axis"], 7), "training fields")
    indices(row["gold"], 2)
    states, menu = row["states"], row["menu"]
    require(type(states) is list and len(states) == 2
            and type(menu) is list and len(menu) == 4, "training dimensions")
    for s in states:
        require(type(s) is dict and set(s) == _STATE, "state fields")
        names = ("material_a", "material_b", "site_a", "site_b", "destination")
        require(all(type(s[k]) is str and s[k] for k in names)
                and s["material_a"] != s["material_b"] and s["site_a"] != s["site_b"]
                and s["closed"] in (s["site_a"], s["site_b"]), "state names")
        for column in ("a", "b"):
            stock = s["stock_" + column]
            require(count(stock, 16) and stock >= 4
                    and count(s["reserve_" + column], min(9, stock)), "stock or reserve")
        require(count(s["limit"], 18) and s["limit"] >= 3
                and count(s["previous_minutes"], 24) and s["previous_minutes"] >= 1
                and type(s["allow_terrain"]) is type(s["allow_chest"]) is bool, "state values")
    x, y = states
    require({k for k in _STATE if x[k] != y[k]} == {AXES[row["axis"]]}, "changed field")
    for q in menu:
        require(type(q) is dict and set(q) == _OFFER and type(q["proposal"]) is str
                and q["proposal"] and q["via"] in (None, x["site_a"], x["site_b"]), "offer fields")
        require(count(q["fee"], 48) and q["fee"] and count(q["minutes"], 18) and q["minutes"]
                and count(q["use_a"], 9) and count(q["use_b"], 9) and q["use_a"] + q["use_b"]
                and type(q["needs_terrain"]) is type(q["needs_chest"]) is bool, "offer values")
    require(all(len({q[k] for q in menu}) == 4 for k in ("proposal", "fee")), "offer uniqueness")


def _valid(s, q):
    return (s["stock_a"] >= s["reserve_a"] + q["use_a"]
            and s["stock_b"] >= s["reserve_b"] + q["use_b"]
            and s["limit"] >= q["minutes"] and s["closed"] != q["via"]
            and (s["allow_chest"] or not q["needs_chest"])
            and (s["allow_terrain"] or not q["needs_terrain"]))


def _load(q):
    return (2 * (q["use_a"] + q["use_b"]) + q["minutes"]
            + 9 * (q["needs_chest"] + q["needs_terrain"] + (q["via"] is not None)))


def _value(state, q, weights):
    # Only one state and one offer enter this toy linear function.
    value = -q["fee"] + weights[0] * q["minutes"]
    if state is not None:
        features = (max(0, q["use_a"] + state["reserve_a"] - state["stock_a"]),
                    max(0, q["use_b"] + state["reserve_b"] - state["stock_b"]),
                    max(0, q["minutes"] - state["limit"]),
                    q["needs_terrain"] and not state["allow_terrain"],
                    q["needs_chest"] and not state["allow_chest"], q["via"] == state["closed"])
        value -= sum(w * v for w, v in zip(weights[1:], features))
    return value


def _display(state, menu, weights, letter):
    slope, rows, letters = weights
    base = [_value(state, q, slope) for q in menu]
    if not letter:
        return rank_yn([[max(0, x), max(0, -x)] for x in base])
    return [[base[a ^ P[v]] + rows[a ^ P[v] ^ v] + letters[a] for a in K] for v in K]


def score(families, seed):
    """Use a fixed independent draw of toy coefficients per arm and one priority per menu."""
    rng = Random(seed + 1009)
    weights = {a: ([rng.randint(-2, 2)] + [rng.randint(-10, 32) for _ in range(6)],
                   rng.sample(range(-8, 9), 4), rng.sample(range(-8, 9), 4)) for a in ARMS}
    for index, family in enumerate(families):
        _check(family)
        menu, states = family["menu"], family["states"]
        prices = sorted(q["fee"] for q in menu)
        valid = [sum(1 << k for k in K if _valid(s, menu[k])) for s in states]
        arms = {a: [_display(s, menu, weights[a], a.startswith("L")) for s in (*states, None)]
                for a in ARMS}
        yield dict(index=index, axis=family["axis"], gold=family["gold"], tie=rng.sample(K, 4),
                   ranks=[prices.index(q["fee"]) for q in menu], valid=valid,
                   load=list(map(_load, menu)), arms=arms)
