"""Decode caller-supplied families into per-block paired tables and optional diagnostics."""

from fractions import Fraction
from math import isfinite
from struct import pack, unpack

from ._feasible import possible
from ._stats import ARMS, BLOCK, PAIRS, count, require

P = (0, 2, 3, 1)
K = range(4)
AXES = ("stock_a", "stock_b", "reserve_a", "reserve_b", "limit",
        "allow_terrain", "allow_chest", "closed")


def indices(values, n=4):
    require(type(values) is list and len(values) == n and all(count(x, 3) for x in values)
            and len(set(values)) == n, "action indices")


def _vector(values):
    require(type(values) is list and len(values) == 4 and all(
        (type(v) is float and isfinite(v)) or (type(v) is int and abs(v) <= 2**53)
        for v in values), "four finite scores")
    return values


def rank_yn(pairs):
    """Subtract in binary64 after checking four already rounded binary32 pairs."""
    require(type(pairs) is list and len(pairs) == 4, "four Y/N pairs")
    result = []
    for pair in pairs:
        require(type(pair) is list and len(pair) == 2, "Y/N pair")
        for x in pair:
            require(type(x) in (int, float) and abs(x) <= 3.4028234663852886e38
                    and unpack(">f", pack(">f", x))[0] == x, "expected binary32")
        result.append(float(pair[0]) - float(pair[1]))
    return result


def _read(entry, letter, tie):
    require(type(entry) is list and len(entry) == 3, "two states and one shared mask")
    for v in K if letter else (0,):
        picks, tied, vectors = [], [], []
        for part in entry:
            if letter:
                require(type(part) is list and len(part) == 4, "four L views")
                part = part[v]
            if tie is None:
                require(count(part, 3), "semantic pick")
                picks.append(part)
            else:
                raw = _vector(part)
                vec = [raw[k ^ P[v]] for k in K] if letter else raw
                pick = max(tie, key=vec.__getitem__)
                picks.append(pick)
                tied.append(vec.count(vec[pick]) > 1)
                vectors.append(vec)
        yield tuple(picks), tied, vectors


def _view(scored, letter):
    totals = dict(correct=0, both=0, reversed=0, unchanged=0, other_switch=0,
                  retained=0, mask_correct=0, mask_agreement=0)
    if scored:
        totals.update(tied_endpoints=0, tied_menus=0, tied_families=0,
                      strict_both=0, strict_correct=0, positive_D=0,
                      positive_D_same=0, both_positive=0, third_wins=0)
    if letter:
        totals.update(letter_retained=0, row_retained=0)
    return totals


def _observe(out, observation, gold, original, view):
    (a, b, mask), tied, vectors = observation
    i, j = gold
    good = (a, b) == gold
    reverse = (b, a) == gold
    out["correct"] += (a == i) + (b == j)
    out["both"] += good
    out["reversed"] += reverse
    out["unchanged"] += a == b
    out["other_switch"] += a != b and not good and not reverse
    out["retained"] += (a == original[0]) + (b == original[1])
    if "letter_retained" in out:
        out["letter_retained"] += sum((k ^ P[view]) == j for k, j in zip((a, b), original))
        out["row_retained"] += sum((k ^ view) == j for k, j in zip((a, b), original))
    out["mask_correct"] += mask in gold
    out["mask_agreement"] += (a == mask) + (b == mask)
    if vectors:
        out["tied_endpoints"] += sum(tied[:2])
        out["tied_menus"] += tied[2]
        out["tied_families"] += any(tied[:2])
        out["strict_correct"] += (a == i and not tied[0]) + (b == j and not tied[1])
        out["strict_both"] += good and not any(tied[:2])
        x, y, _ = vectors
        # Exact signs of differences of the received binary64 values.
        u = Fraction(x[i]) - Fraction(x[j])
        v = Fraction(y[j]) - Fraction(y[i])
        positive = u + v > 0
        out["positive_D"] += positive
        out["positive_D_same"] += positive and a == b
        out["both_positive"] += u > 0 and v > 0
        out["third_wins"] += u > 0 and v > 0 and not good


def _zeros():
    return dict.fromkeys(ARMS, 0)


def _new(index):
    return dict(index=index, n=0, both=_zeros(), shared=dict.fromkeys(PAIRS, 0),
                checks=dict(correct=_zeros(), reversed=_zeros(), robust=_zeros(),
                            cheapest=0, retained=[0, 0, 0]))


def _feasibility(row, gold, selected, summary):
    valid, load = row["valid"], row["load"]
    require(type(valid) is list and len(valid) == 2 and all(count(x, 15) and x for x in valid)
            and type(load) is list and len(load) == 4 and all(count(x, 81) and x >= 3 for x in load),
            "feasibility fields")
    if row["axis"] != 7:
        require((valid[0] & valid[1]) in valid, "non-nested feasibility")
    require(possible(row["axis"], valid, load), "incompatible loads")
    both = True
    for side, mask in enumerate(valid):
        options = [k for k in row["tie"] if mask & (1 << k)]
        best = gold[side]
        require(min(options, key=row["ranks"].__getitem__) == best, "infeasible or nonoptimal gold")
        heavy = max(options, key=load.__getitem__)
        both &= heavy == best
        buckets = ["all", "sole"] if len(options) == 1 else [
            "all", "multiple", "multiple_agree" if heavy == best else "multiple_conflict"]
        for key in buckets:
            totals = summary[key]
            totals["endpoints"] += 1
            totals["heavy_correct"] += heavy == best
            for arm, picks in selected.items():
                totals["valid"][arm] += picks[side] in options
                totals["correct"][arm] += picks[side] == best
    summary["all"]["heavy_both"] += both


def _group():
    return dict(families=0, both=_zeros(), correct=_zeros())


def reduce_rows(rows, scored, balanced):
    """One record per family. A single R result is reused across the four views."""
    keys = {"index", "axis", "gold", "ranks", "arms"}
    if scored:
        keys.add("tie")
    extra = scored and "valid" in rows[0]
    if extra:
        keys.update(("valid", "load"))
    conditions = {k: dict(endpoints=0, heavy_correct=0, valid=_zeros(), correct=_zeros())
                  for k in ("all", "sole", "multiple", "multiple_agree", "multiple_conflict")}
    conditions["all"]["heavy_both"] = 0
    views = {a: [_view(scored, a.startswith("L")) for _ in K] for a in ARMS}
    axes = {key: _group() for key in AXES}
    types = {key: _group() for key in ("numeric", "categorical")}
    blocks = []
    for pos, row in enumerate(rows):
        if pos % BLOCK == 0:
            blocks.append(_new(pos // BLOCK))
            cells, prices = set(), set()
        block = blocks[-1]
        check = block["checks"]
        require(set(row) == keys and count(row["index"], pos) and row["index"] == pos
                and count(row["axis"], 7), "family fields or order")
        indices(row["ranks"])
        indices(row["gold"], 2)
        if scored:
            indices(row["tie"])
        axis, gold = row["axis"], tuple(row["gold"])
        if balanced:
            cells.add((axis, gold))
            prices.add((axis, tuple(row["ranks"][k] for k in gold)))
            require(len(cells) == len(prices) == pos % BLOCK + 1, "block quotas")
        block["n"] += 1
        check["cheapest"] += row["ranks"].index(0) in gold
        groups = (axes[AXES[axis]], types["numeric" if axis < 5 else "categorical"])
        for section in groups:
            section["families"] += 1
        require(type(row["arms"]) is dict and row["arms"].keys() == set(ARMS), "arm set")
        selected, hit = {}, {}
        for arm in ARMS:
            items = list(_read(row["arms"][arm], arm.startswith("L"), row.get("tie")))
            if len(items) == 1:
                items *= 4
            picks = selected[arm] = items[0][0][:2]
            hit[arm] = picks == gold
            correct = sum(a == b for a, b in zip(picks, gold))
            block["both"][arm] += hit[arm]
            check["correct"][arm] += correct
            check["reversed"][arm] += picks[::-1] == gold
            check["robust"][arm] += all(item[0][:2] == gold for item in items)
            for section in groups:
                section["both"][arm] += hit[arm]
                section["correct"][arm] += correct
            for v, item in enumerate(items):
                _observe(views[arm][v], item, gold, picks, v)
                if arm == "RG" and v:
                    check["retained"][v-1] += sum(a == b for a, b in zip(item[0][:2], picks))
        for name in PAIRS:
            left, right = name.split("/")
            block["shared"][name] += hit[left] and hit[right]
        if extra:
            _feasibility(row, gold, selected, conditions)
    return blocks, dict(views=views, by_axis=axes, by_type=types, feasibility=conditions if extra else None)
