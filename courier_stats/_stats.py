"""Family-level contrasts. No model, numerical library or task generator is required."""

from fractions import Fraction
from functools import lru_cache
from math import comb, fsum

ARMS = ("RF", "LF", "RS", "LS", "RP", "RG", "LG", "RG0", "RS0")
CONTROLS = ("RF", "RS", "RP")
PLANNED = tuple("RG/" + arm for arm in (*CONTROLS, "RG0"))
PAIRS = PLANNED + ("RS/RS0", "LG/LF", "LG/LS", "RG/LG")
BLOCK = 96


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def count(x, high):
    return type(x) is int and 0 <= x <= high


def exact(wins, losses):
    """Two-sided conditional test on discordant families, including the zero case."""
    n = wins + losses
    tail = sum(comb(n, k) for k in range(min(wins, losses) + 1))
    return min(Fraction(1), Fraction(tail * 2, 2**n))


def holm(raw):
    ordered = sorted(raw, key=raw.get)
    adjusted = {}
    maximum = Fraction(0)
    for i, name in enumerate(ordered):
        maximum = max(maximum, raw[name] * (len(ordered) - i))
        adjusted[name] = min(maximum, Fraction(1))
    return adjusted


def intervals(n):
    """Invert binomial tails on the supported range of 1 to 768 families."""
    coeff = [comb(n, r) for r in range(n + 1)]

    @lru_cache(None)
    def lower(k, tail):
        if k == 0:
            return 0.0
        lo, hi = 0.0, 1.0
        for _ in range(48):
            p = (lo + hi) * 0.5
            prob = fsum(coeff[r] * p**r * (1 - p)**(n - r) for r in range(k, n + 1))
            if prob < tail:
                lo = p
            else:
                hi = p
        return lo

    def rate(k):
        return [lower(k, .025), 1 - lower(n - k, .025)]

    def paired(g, l):
        # Each probability has a 97.5% interval. Simultaneous coverage is at least
        # 95% by the union bound, without assuming independent gains and losses.
        return [lower(g, .0125) + lower(n - l, .0125) - 1,
                1 - lower(n - g, .0125) - lower(l, .0125)]

    return rate, paired


def validate_totals(rows, n, balanced):
    require(len(rows) in (1, (n + BLOCK - 1) // BLOCK), "total row count")
    schema = set(rows[0])
    required = {"index", "n", "both"}
    require(required <= schema <= required | {"shared", "checks"}, "total fields")
    for i, row in enumerate(rows):
        size = n if len(rows) == 1 else min(BLOCK, n - i * BLOCK)
        require(set(row) == schema and count(row["index"], i) and row["index"] == i
                and count(row["n"], size) and row["n"] == size, "total order or size")
        both = row["both"]
        require(type(both) is dict and both.keys() == set(ARMS)
                and all(count(x, size) for x in both.values()), "both counts")
        if "shared" in row:
            shared = row["shared"]
            require(type(shared) is dict and shared and shared.keys() <= set(PAIRS)
                    and shared.keys() == rows[0]["shared"].keys(), "shared fields")
            for name, value in shared.items():
                a, b = (both[k] for k in name.split("/"))
                require(count(value, min(a, b)) and a + b - value <= size, "impossible overlap")
        if "checks" not in row:
            continue
        info = row["checks"]
        require(type(info) is dict and set(info) == {
            "correct", "reversed", "robust", "cheapest", "retained"
        }, "check fields")
        cheap = info["cheapest"]
        require(count(cheap, size) and (not balanced or cheap * 2 == size), "cheapest count")
        for key in ("correct", "reversed", "robust"):
            require(type(info[key]) is dict and info[key].keys() == set(ARMS), "check arms")
        for arm, x in both.items():
            hit, rev, robust = (info[k][arm] for k in ("correct", "reversed", "robust"))
            require(count(rev, size - x) and count(hit, size + x - rev) and hit >= 2*x
                    and count(robust, x) and (arm.startswith("L") or robust == x), "outcome counts")
        kept = info["retained"]
        require(type(kept) is list and len(kept) == 3 and all(
            count(k, 2*size) and k == 2*size for k in kept), "structural R retention")


def _decision(stage, arms, pairs, cheap, retained, passes):
    if stage not in ("validation", "sealed"):
        return None
    rg = arms["RG"]
    net = {a: pairs["RG/" + a]["net"] for a in CONTROLS}
    ready = cheap is not None
    direction = rg["both"] > rg["reversed"] if ready else None
    if stage == "validation":
        screen = dict(double_hits=rg["both"] >= 16, direction=direction,
                      paired_gains=min(net.values()) >= 8,
                      single=rg["correct"] >= cheap - 15 if ready else None)
        return dict(screen=screen, proceed=all(screen.values()) if ready else None)
    floor = max(cheap, *(arms[k]["correct"] for k in CONTROLS)) if ready else None
    guards = dict(single=rg["correct"] >= floor if ready else None,
                  order=min(retained) >= 615 if ready else None,
                  robust=all(rg["robust"] > arms[k]["robust"] for k in CONTROLS) if ready else None,
                  direction=direction, uniform_reference=rg["both"] >= 25)
    interaction = pairs["RG/RG0"]["net"] - pairs["RS/RS0"]["net"]
    primary = directional = None
    if ready and passes is not None:
        primary = all(guards.values()) and all(passes[k] for k in PLANNED[:3])
        directional = primary and passes["RG/RG0"] and interaction > 0
    return dict(guards=guards, single_floor=floor, passes=passes, interaction=interaction,
                primary=primary, directional=directional)


def summarize(stage, rows, n):
    validate_totals(rows, n, stage != "exploratory")
    rate_ci, difference_ci = intervals(n)
    both = {a: sum(r["both"][a] for r in rows) for a in ARMS}
    arms = {a: dict(both=k, rate=k / n, rate95=rate_ci(k)) for a, k in both.items()}
    cheap = retained = None
    if "checks" in rows[0]:
        checks = [r["checks"] for r in rows]
        cheap = sum(c["cheapest"] for c in checks)
        retained = [sum(c["retained"][v] for c in checks) for v in range(3)]
        for a in ARMS:
            for key in ("correct", "reversed", "robust"):
                arms[a][key] = sum(c[key][a] for c in checks)

    pairs, raw = {}, {}
    for name in PAIRS:
        a, b = name.split("/")
        net = both[a] - both[b]
        result = dict(net=net, difference=net / n, paired=None)
        if name in rows[0].get("shared", {}):
            overlap = sum(r["shared"][name] for r in rows)
            g, l = both[a] - overlap, both[b] - overlap
            result["paired"] = dict(shared=overlap, gains=g, losses=l, neither=n-overlap-g-l,
                                    difference95=difference_ci(g, l))
            if name in PLANNED:
                raw[name] = exact(g, l)
                result.update(p_exact=float(raw[name]), p_holm=None)
        pairs[name] = result
    passes = None
    if len(raw) == len(PLANNED):
        passes = {}
        for name, p in holm(raw).items():
            pairs[name]["p_holm"] = float(p)
            passes[name] = pairs[name]["net"] >= 20 and p < Fraction(1, 20)

    sensitivity = []
    if len(rows) > 1:
        for r in rows:
            within = {name: r["both"]["RG"] - r["both"][name.split("/")[1]] for name in PLANNED}
            without = {k: pairs[k]["net"] - v for k, v in within.items()}
            sensitivity.append(dict(block=r["index"], families=r["n"], within_net=within,
                                    leave_out_net=without))
    return dict(stage=stage, families=n, endpoints=2*n, arms=arms, cheapest_correct=cheap,
                rg_retained=retained, comparisons=pairs, blocks=sensitivity or None,
                decision=_decision(stage, arms, pairs, cheap, retained, passes))
