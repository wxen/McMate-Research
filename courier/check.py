"""Validate the ordered courier training split and report descriptive counts."""

import json
import sys
from collections import Counter
from fractions import Fraction
from io import BytesIO
from itertools import permutations
from pathlib import Path

AXES = "stock_a stock_b reserve_a reserve_b limit allow_terrain allow_chest closed".split()
EXPECTED_PAIRS = Counter(permutations(range(4), 2))
BLOCK_SIZE = len(AXES) * len(EXPECTED_PAIRS)
ROW_COUNT = 8 * BLOCK_SIZE
LINE_LIMIT = 4096
BYTE_LIMIT = ROW_COUNT * (LINE_LIMIT + 1)

# Literal field values belong to the wire format.
MATERIALS = set("圆石 木板 木棍 梯子 沙子 泥土 火把 煤炭 玻璃 皮革 石砖 红石 纸张 羊毛 铁锭 面包".split())
SITES = set("东岗 北坡 南桥 山口 旧井 林口 河湾 沙洲 渡口 湖口 溪边 石台 西门 谷口 长堤 高地".split())
DESTINATIONS = set("仓库 农庄 前哨站 哨所 工坊 村庄 林场 牧场 码头 矿场 营地 驿站".split())
ROUTES = {"走" + name + "线" for name in (
    "彩虹 明月 春雨 晚霞 晴云 晨星 月影 朝阳 松风 橙花 清风 灰雁 白羽 秋叶 紫藤 红枫 苍松 蓝花 金穗 银铃 青禾 青竹 青鸟 黄鹂"
).split()}
STATE = dict(material_a=MATERIALS, material_b=MATERIALS, site_a=SITES, site_b=SITES,
             destination=DESTINATIONS, previous_minutes=range(1, 25),
             stock_a=range(4, 17), stock_b=range(4, 17), reserve_a=range(10), reserve_b=range(10),
             allow_chest=bool, allow_terrain=bool, closed=SITES, limit=range(3, 19))
OFFER = dict(fee=range(1, 49), minutes=range(1, 19), proposal=ROUTES, via=SITES | {None},
             use_a=range(10), use_b=range(10), needs_chest=bool, needs_terrain=bool)
FIXED = tuple(field for field in STATE if field not in AXES)


class Invalid(ValueError):
    """A stable error code, optionally located at a one-based line or block."""


def _record(obj, schema):
    if type(obj) is not dict or obj.keys() != schema.keys():
        raise Invalid("fields")
    for key, domain in schema.items():
        value = obj[key]
        if domain is bool:
            valid = type(value) is bool
        elif isinstance(domain, range):
            valid = type(value) is int and value in domain
        else:
            valid = (type(value) is str or value is None) and value in domain
        if not valid:
            raise Invalid("invalid_" + key)


def _eligible(state, quote):
    return (quote["via"] != state["closed"] and quote["minutes"] <= state["limit"]
            and all(not quote["needs_" + gate] or state["allow_" + gate] for gate in ("terrain", "chest"))
            and all(quote["use_" + x] + state["reserve_" + x] <= state["stock_" + x] for x in "ab"))


def check_family(family: dict) -> dict:
    """Recompute positions, zero-based price ranks and feasible positions for both states."""
    if type(family) is not dict or family.keys() != {"axis", "states", "menu", "gold"}:
        raise Invalid("family_fields")
    axis = family["axis"]
    if type(axis) is not int or axis not in range(len(AXES)):
        raise Invalid("axis")
    for key, length in (("states", 2), ("menu", 4), ("gold", 2)):
        if type(family[key]) is not list or len(family[key]) != length:
            raise Invalid(key + "_length")
    states, menu, gold = family["states"], family["menu"], family["gold"]
    for state in states:
        _record(state, STATE)
        if any(state["reserve_" + x] > state["stock_" + x] for x in "ab"):
            raise Invalid("reserve_exceeds_stock")
        sites = {state["site_a"], state["site_b"]}
        if len(sites) != 2 or state["closed"] not in sites or state["material_a"] == state["material_b"]:
            raise Invalid("state_names")
    if any((states[0][k] != states[1][k]) != (k == AXES[axis]) for k in STATE):
        raise Invalid("axis_change")
    for quote in menu:
        _record(quote, OFFER)
        if quote["via"] is not None and quote["via"] not in sites:
            raise Invalid("unknown_site")
        if quote["use_a"] == quote["use_b"] == 0:
            raise Invalid("empty_demand")
    if any(len({q[k] for q in menu}) < 4 for k in ("fee", "proposal")):
        raise Invalid("duplicate_fee_or_proposal")
    order = sorted(range(4), key=lambda i: menu[i]["fee"])
    feasible = [[i for i in order if _eligible(state, menu[i])] for state in states]
    if not all(feasible):
        raise Invalid("no_feasible_offer")
    positions = [side[0] for side in feasible]
    if positions[0] == positions[1]:
        raise Invalid("unchanged_winner")
    if any(type(i) is not int or i not in range(4) for i in gold) or gold != positions:
        raise Invalid("gold")
    return dict(axis=axis, positions=positions, price_ranks=[order.index(i) for i in positions],
                feasible_positions=feasible)


def _shape(menu):
    # Exact relative spacing preserves unequal gaps. Enumerate row orders to remove display order.
    def scaled(field):
        values = [q[field] for q in menu]
        low = min(values)
        span = max(values) - low or 1
        return [Fraction(v - low, span) for v in values]

    columns = [scaled(k) for k in ("use_a", "use_b", "minutes")]

    def signature(order):
        a, b, times = (tuple(col[i] for i in order) for col in columns)
        routes = {None: 0}
        gates = []
        for i in order:
            q = menu[i]
            gates.append((routes.setdefault(q["via"], len(routes)), q["needs_terrain"], q["needs_chest"]))
        return min(a, b), max(a, b), times, tuple(gates)

    return min(map(signature, permutations(range(4))))


def _object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise Invalid("duplicate_key")
    return result


def _reject_number(_):
    raise Invalid("non_integer_number")


def _decode(line):
    if len(line) > LINE_LIMIT:
        raise Invalid("line_too_long")
    if b"\r" in line or not line.strip():
        raise Invalid("line_format")
    try:
        return json.loads(line.decode("utf-8"), object_pairs_hook=_object,
                          parse_float=_reject_number, parse_constant=_reject_number)
    except Invalid:
        raise
    except UnicodeDecodeError:
        raise Invalid("invalid_utf8") from None
    except (ValueError, RecursionError):
        raise Invalid("invalid_json") from None


def _check_block(rows):
    if len(rows) != BLOCK_SIZE:
        raise Invalid("block_size")
    for axis in range(len(AXES)):
        group = [r for r in rows if r["axis"] == axis]
        for key in ("positions", "price_ranks"):
            if Counter(tuple(r[key]) for r in group) != EXPECTED_PAIRS:
                raise Invalid(f"unbalanced_{key} axis {axis}")


def _distribution(rows, sides):
    counts = Counter(len(r["feasible_positions"][i]) for r in rows for i in sides)
    n = sum(counts.values())
    cheap = sum(r["price_ranks"][i] == 0 for r in rows for i in sides)
    return dict(states=n, feasible_counts={str(k): counts[k] for k in range(1, 5)},
                cheapest_feasible=cheap, cheapest_feasible_rate=cheap / n)


def _summary(rows):
    return dict(rows=len(rows), sides=[_distribution(rows, (i,)) for i in (0, 1)])


def _statistics(rows):
    axes = {name: dict(axis=i, **_summary([r for r in rows if r["axis"] == i]))
            for i, name in enumerate(AXES)}
    return dict(**_summary(rows), blocks=len(rows) // BLOCK_SIZE, by_axis=axes,
                overall=_distribution(rows, (0, 1)))


def analyze(raw: bytes) -> dict:
    """Validate all eight contiguous blocks and return JSON-compatible statistics."""
    if type(raw) is not bytes:
        raise Invalid("expected_bytes")
    if len(raw) > BYTE_LIMIT:
        raise Invalid("file_too_large")
    if not raw.endswith(b"\n"):
        raise Invalid("missing_final_lf")
    rows, shapes, offers = [], set(), set()
    for number, line in enumerate(BytesIO(raw), 1):
        if number > ROW_COUNT:
            raise Invalid("row_count")
        try:
            family = _decode(line[:-1])
            row = check_family(family)
            shape = _shape(family["menu"])
            if shape in shapes:
                raise Invalid("duplicate_menu")
            shapes.add(shape)
            context = tuple(family["states"][0][k] for k in FIXED)
            for quote in family["menu"]:
                key = context + tuple(quote[k] for k in OFFER)
                if key in offers:
                    raise Invalid("duplicate_offer_context")
                offers.add(key)
        except Invalid as error:
            raise Invalid(f"{error} line {number}") from None
        rows.append(row)
        if number % BLOCK_SIZE == 0:
            try:
                _check_block(rows[-BLOCK_SIZE:])
            except Invalid as error:
                raise Invalid(f"{error} block {number // BLOCK_SIZE}") from None
    if len(rows) != ROW_COUNT:
        raise Invalid("row_count")
    return dict(**_statistics(rows), unique_menus=len(shapes), unique_offer_contexts=len(offers))


def main():
    try:
        with Path(__file__).with_name("train.jsonl").open("rb") as stream:
            report = analyze(stream.read(BYTE_LIMIT + 1))
    except OSError:
        print("input_unavailable", file=sys.stderr)
        return 1
    except Invalid as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
