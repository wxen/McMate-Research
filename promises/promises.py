"""Validate Promises training families and export grouped Chinese supervision."""

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations, permutations
import json
from pathlib import Path
import re
import sys
from typing import NamedTuple


BLOCK = 384
SIZE = 2 * BLOCK
LINE_LIMIT = 1024
BYTE_LIMIT = SIZE * (LINE_LIMIT + 1)
KINDS = ("fork", "offset", "live", "steady")
FIELDS = ("stock", "reserve", "first", "second", "settled")
PARTNERS = ("reserve", "stock", "second", "first")
FORMS = ("N", "B")
AMOUNTS = (1, 3, 4, 6, 9, 10, 12, 15, 17, 20, 22, 23, 26, 28, 29, 32)
STOCK = (49, 52, 56, 59, 61, 65, 67, 68, 71, 72, 76, 77, 81, 88, 89, 91,
         94, 98, 99, 100, 101, 102, 106, 109, 110, 111, 114, 115, 117, 118,
         119, 120, 122, 123, 127)
GOODS = "色纸 封条 卡片 纸袋 标签 夹子 彩带 纸盒 信封 挂绳 徽章 磁贴".split()
CLIENTS = "蓝组 橙组 白组 青组 紫组 红组 绿组 黄组 灰组 黑组 粉组 金组 银组 棕组 靛组 米组".split()
LETTERS = "ABCD"
SHIFTS = (0, 2, 3, 1)
SLOTS = range(4)
SIDES = range(3)


class Invalid(ValueError):
    """Malformed training input or inconsistent reconstructed supervision."""


def _require(condition, reason):
    if not condition:
        raise Invalid(reason)


def _encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _object(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def _bad_number(_):
    raise Invalid("integer literals required")


def _records(data):
    _require(type(data) is bytes and 0 < len(data) <= BYTE_LIMIT, "input size")
    _require(data.endswith(b"\n") and b"\r" not in data and data.count(b"\n") == SIZE,
             "expected 768 LF-terminated lines")
    for line, raw in enumerate(data[:-1].split(b"\n"), 1):
        _require(0 < len(raw) <= LINE_LIMIT, f"line {line} has invalid size")
        try:
            obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_object,
                             parse_float=_bad_number, parse_constant=_bad_number)
            _require(_encode(obj) == raw, "noncanonical encoding")
        except Invalid as exc:
            raise Invalid(f"line {line} ({exc})") from None
        except (ValueError, RecursionError):
            raise Invalid(f"line {line} (invalid UTF-8 or JSON)") from None
        yield obj


def _fields(obj, expected):
    _require(type(obj) is dict and obj.keys() == set(expected), "unexpected fields")


def _list(values, size):
    _require(type(values) is list and len(values) == size, "list length")


def _integers(values, size, allowed, *, unique=False):
    _list(values, size)
    _require(all(type(x) is int and x in allowed for x in values), "integer out of range")
    if unique:
        _require(len(set(values)) == size, "duplicate value")


def _available(state):
    return tuple(state["stock"][c] - state["first"][c] - state["second"][c]
                 - state["reserve"][c] for c in (0, 1))


def _identity(menu):
    # Exact ratios quotient out a separate positive scale and offset in each column.
    def normalize(column):
        lo, hi = min(column), max(column)
        return [Fraction(x-lo, hi-lo or 1) for x in column]

    a, b = (normalize(col) for col in zip(*(q["take"] for q in menu)))
    return min(tuple(sorted(zip(a, b))), tuple(sorted(zip(b, a))))


class _Facts(NamedTuple):
    kind: str
    style: str
    axis: int
    order: tuple
    winners: tuple
    ranks: tuple
    feasible: tuple


def _edits(family, balances, winners):
    states = family["states"]
    mode = family["kind"]
    role, item = divmod(family["axis"], 2)

    def change(i, j, key, col, active=True):
        edits = [(name, k) for name in FIELDS for k in (0, 1)
                 if states[i][name][k] != states[j][name][k]]
        _require(edits == [(key, col)], "wrong ledger edit")
        if active:
            lo, hi = sorted((balances[i][col], balances[j][col]))
            _require(1 <= hi-lo <= 8 and any(lo < value <= hi for value in AMOUNTS),
                     "edit misses demand thresholds")

    change(0, 1, FIELDS[role], item)
    if mode == "steady":
        change(0, 2, "settled", 1-item, active=False)
    elif mode == "offset":
        change(1, 2, PARTNERS[role], item)
        _require(balances[2] == balances[0], "missing compensation")
    else:
        change(0, 2, PARTNERS[role], 1-item)
    x, y, z = winners
    if mode == "fork":
        _require(len(set(winners)) == 3, "three distinct winners required")
    elif mode == "steady":
        _require(x == y == z, "stable winner required")
    else:
        _require(x == z and x != y, "return to original winner required")


def _inspect(f):
    _fields(f, ("stage", "kind", "axis", "style", "goods", "clients", "menu", "states", "gold"))
    _require(type(f["stage"]) is str and f["stage"] == "train", "training families only")
    _require(type(f["kind"]) is str and f["kind"] in KINDS
             and type(f["style"]) is str and f["style"] in ("desk", "orders"), "family type")
    _require(type(f["axis"]) is int and f["axis"] in range(8), "axis")
    _integers(f["goods"], 2, range(len(GOODS)), unique=True)
    _integers(f["clients"], 6, range(len(CLIENTS)), unique=True)
    _integers(f["gold"], 3, SLOTS)
    menu = f["menu"]
    _list(menu, 4)
    for k, q in enumerate(menu):
        _fields(q, ("client", "take", "minutes"))
        _require(type(q["client"]) is int and q["client"] == 2+k, "client order")
        _integers(q["take"], 2, AMOUNTS)
    _integers([q["minutes"] for q in menu], 4, AMOUNTS, unique=True)
    _require(len({tuple(q["take"]) for q in menu}) == 4, "repeated demand")
    order = tuple(sorted(SLOTS, key=lambda k: menu[k]["minutes"]))
    _list(f["states"], 3)
    balances, choices = [], []
    blocked = set()
    for side, state in enumerate(f["states"]):
        _fields(state, FIELDS)
        for key in FIELDS:
            _integers(state[key], 2, STOCK if key == "stock" else AMOUNTS)
        cap = _available(state)
        _require(all((4 if side == 0 else 1) <= x <= 32 for x in cap), "unusable balance")
        balances.append(cap)
        # Count each budget constraint separately. Past deliveries are already settled.
        fits = []
        for k in order:
            short = [j for j in (0, 1) if menu[k]["take"][j] + state["reserve"][j]
                     + state["first"][j] + state["second"][j] > state["stock"][j]]
            if not short:
                fits.append(k)
            elif len(short) == 1:
                blocked.add(short[0])
        _require(fits, "no feasible offer")
        direct = {k for k, q in enumerate(menu) if q["take"][0] <= cap[0] and q["take"][1] <= cap[1]}
        _require(set(fits) == direct, "inconsistent feasible set")
        choices.append(tuple(fits))
    _require(blocked == {0, 1}, "each material must block an offer by itself")
    winners = tuple(fit[0] for fit in choices)
    _edits(f, balances, winners)
    _require(winners == tuple(f["gold"]), "incorrect training label")
    return _Facts(f["kind"], f["style"], f["axis"], order, winners,
                  tuple(order.index(k) for k in winners), tuple(choices))


def solve(family):
    """Recompute all three winning menu positions and reject a conflicting label."""
    return _inspect(family).winners


def _parity(order):
    return sum(a > b for a, b in combinations(order, 2)) % 2


def _paired_orders(by_order):
    """Find one swap of menu positions linking both classes of time orders."""
    first = next(iter(by_order))
    parity = _parity(first)
    for left, right in combinations(SLOTS, 2):
        def swap(seq):
            return tuple(right if i == left else left if i == right else i for i in seq)

        # The four distinct first winners determine the axis correspondence.
        target = {x.winners[0]: x.axis for x in by_order[swap(first)]}
        axis = {x.axis: target[swap(x.winners)[0]] for x in by_order[first]}
        for order, members in by_order.items():
            if _parity(order) != parity:
                continue
            paired = {(x.axis, x.winners) for x in by_order[swap(order)]}
            if {(axis[x.axis], swap(x.winners)) for x in members} != paired:
                break
        else:
            return
    raise Invalid("inconsistent pairing of time orders")


def _rotations(group):
    """Check that each time order rotates its winners across the same four axes."""
    by_order = defaultdict(list)
    for x in group:
        by_order[x.order].append(x)
    _require(set(by_order) == set(permutations(SLOTS)), "missing time order")
    for parity in (0, 1):
        axes, positions, ranks, cycles = set(), set(), set(), set()
        for order, members in by_order.items():
            if _parity(order) != parity:
                continue
            rows = sorted(members, key=lambda x: x.axis)
            _require(len(rows) == 4 and len({x.style for x in rows}) == 1, "time order group")
            axes.add(tuple(x.axis for x in rows))
            for side in SIDES:
                _require({x.winners[side] for x in rows} == set(SLOTS), "conditional winner coverage")
            base = tuple(x.winners[0] for x in rows)
            positions.add(base)
            ranks.add(tuple(x.ranks[0] for x in rows))
            if rows[0].kind != "steady":
                step = tuple(base.index(x.winners[1]) for x in rows)
                _require(all(step[step[i]] != i for i in SLOTS), "incomplete rotation")
                cycles.add(step)
                if rows[0].kind == "fork":
                    _require(all(rows[i].winners[2] == base[step[step[i]]] for i in SLOTS),
                             "inconsistent third winner")
        _require(len(axes) == 1 and len(cycles) <= 1, "inconsistent axis rotation")
        for vectors in (positions, ranks):
            _require(len(vectors) == 12 and len(set(map(_parity, vectors))) == 1,
                     "unbalanced rotations")
    _paired_orders(by_order)


def _block(rows):
    unequal = Counter(permutations(SLOTS, 2))
    equal = Counter({(x, x): 3 for x in SLOTS})
    triples = Counter({triple: 4 for triple in permutations(SLOTS, 3)})
    _require(len(rows) == BLOCK, "block size")
    for kind in KINDS:
        group = [x for x in rows if x.kind == kind]
        _require(len(group) == 96, "family type count")
        for axis in range(8):
            cell = [x for x in group if x.axis == axis]
            _require(len(cell) == 12 and len({x.order for x in cell}) == 12, "axis composition")
            _require(Counter(x.style for x in cell) == {"desk": 6, "orders": 6}, "style balance")
            for i, j in combinations(SIDES, 2):
                fixed = kind == "steady" or (kind != "fork" and (i, j) == (0, 2))
                for attr in ("winners", "ranks"):
                    pairs = Counter((getattr(x, attr)[i], getattr(x, attr)[j]) for x in cell)
                    _require(pairs == (equal if fixed else unequal), "ordered pair coverage")
        if kind == "fork":
            _require(Counter(x.winners for x in group) == triples
                     and Counter(x.ranks for x in group) == triples, "ordered triple coverage")
        _rotations(group)


# Frozen Chinese training text. The formatter receives only the current state.
_QUESTION = "接哪单？只答选项字母。"
_RULES = {
    "desk": "旧账已清，两份承诺尚未扣。留够两笔和底线，再接两样都够且最快的一单。",
    "orders": "上回的不用再扣。两笔欠单和留存要分别备足。能多接的单里选最快的。",
}


def _words(f):
    return tuple(GOODS[i] for i in f["goods"]), tuple(CLIENTS[i] for i in f["clients"])


def _amount(goods, xy):
    return f"{goods[0]}{xy[0]}、{goods[1]}{xy[1]}"


def _header(style, goods, names, state, form):
    if form == "B":
        remaining = _amount(goods, _available(state))
        return (f"活动室的库存已扣除两笔待发订单的用量和预留量。现可用{remaining}。"
                "再接一单，选两种物资都够且用时最短的。")
    stock, reserve, first, second, settled = (_amount(goods, state[key]) for key in FIELDS)
    if style == "desk":
        intro = (f"你管活动室的物资。现有{stock}。另须保留{reserve}。答应给{names[0]}{first}。"
                 f"还答应给{names[1]}{second}。以前已发{settled}。")
    else:
        intro = (f"你帮活动室分货。欠{names[0]}{first}。欠{names[1]}{second}。"
                 f"上回送过{settled}。手头共有{stock}。还要留{reserve}。")
    return intro + _RULES[style]


def _menus(style, goods, names, menu):
    offers = []
    for q in menu:
        person = names[q["client"]]
        amounts = _amount(goods, q["take"])
        time = q["minutes"]
        if style == "desk":
            offers.append(f"送给{person}{amounts}，用{time}分钟。")
        else:
            offers.append(f"{person}领{amounts}，要{time}分钟。")
    tails = []
    for view, shift in enumerate(SHIFTS):
        lines = [""] * 4
        for k, text in enumerate(offers):
            lines[k ^ view] = LETTERS[k ^ shift] + " " + text
        tails.append("\n".join((*lines, _QUESTION)))
    return tails


# Decode printed row and letter order independently of the XOR formatter.
_LAYOUT = (("0123", "ABCD"), ("1032", "DCBA"), ("2301", "BADC"), ("3210", "CDAB"))
_PAIR = r"(.{2})([1-9][0-9]{0,2})、(.{2})([1-9][0-9]{0,2})"
_QUOTES = {
    "desk": re.compile(r"送给(.{2})" + _PAIR + r"，用([1-9][0-9]?)分钟。"),
    "orders": re.compile(r"(.{2})领" + _PAIR + r"，要([1-9][0-9]?)分钟。"),
}


def _pair_read(text, goods):
    match = re.fullmatch(_PAIR, text)
    _require(match and match.group(1, 3) == goods, "displayed material pair")
    return int(match[2]), int(match[4])


def _read_budget(line, form, f, state, goods, names):
    parts = line.split("。")
    if form == "B":
        _require(len(parts) == 4 and parts[0] == "活动室的库存已扣除两笔待发订单的用量和预留量"
                 and parts[1].startswith("现可用") and parts[2] == "再接一单，选两种物资都够且用时最短的"
                 and parts[3] == "", "balance wording")
        pair = _pair_read(parts[1][3:], goods)
        for c in (0, 1):
            _require(pair[c] + sum(state[k][c] for k in ("first", "reserve", "second"))
                     == state["stock"][c], "incorrect displayed balance")
        return pair
    if f["style"] == "desk":
        intro = "你管活动室的物资"
        roles = (("stock", "现有"), ("reserve", "另须保留"), ("first", "答应给"+names[0]),
                 ("second", "还答应给"+names[1]), ("settled", "以前已发"))
    else:
        intro = "你帮活动室分货"
        roles = (("first", "欠"+names[0]), ("second", "欠"+names[1]), ("settled", "上回送过"),
                 ("stock", "手头共有"), ("reserve", "还要留"))
    _require(parts[0] == intro and "。".join(parts[6:]) == _RULES[f["style"]], "ledger wording")
    ledger = {}
    for sentence, (role, prefix) in zip(parts[1:6], roles, strict=True):
        _require(sentence.startswith(prefix), "ledger role or client")
        ledger[role] = _pair_read(sentence[len(prefix):], goods)
        _require(ledger[role] == tuple(state[role]), "printed ledger value")
    return tuple(ledger["stock"][c] - sum(ledger[k][c] for k in ("reserve", "first", "second"))
                 for c in (0, 1))


def _read_display(f, side, form, view, text):
    _require(type(text) is str and len(text) <= 245, "display size")
    lines = text.split("\n")
    _require(len(lines) == 6 and lines[-1] == _QUESTION, "display layout")
    goods, names = _words(f)
    budget = _read_budget(lines[0], form, f, f["states"][side], goods, names)
    slots, letters = _LAYOUT[view]
    winners = []
    for line, k, letter in zip(lines[1:5], slots, letters, strict=True):
        _require(line.startswith(letter+" "), "displayed answer letter")
        match = _QUOTES[f["style"]].fullmatch(line[2:])
        q = f["menu"][int(k)]
        _require(match and match[1] == names[q["client"]] and match.group(2, 4) == goods,
                 "offer wording or names")
        a, b, minutes = map(int, match.group(3, 5, 6))
        _require([a, b] == q["take"] and minutes == q["minutes"], "offer values")
        if a <= budget[0] and b <= budget[1]:
            winners.append((minutes, letter))
    _require(winners, "no feasible printed offer")
    return min(winners)[1]


def _coordinates(side, form, view):
    _require(type(side) is int and side in SIDES and type(form) is str and form in FORMS
             and type(view) is int and view in SLOTS, "display coordinates")


def check_example(family, example):
    """Check a grouped example against its source and solve its printed text."""
    _fields(example, ("side", "form", "view", "input", "answer"))
    side, form, view = (example[key] for key in ("side", "form", "view"))
    _coordinates(side, form, view)
    _require(type(example["answer"]) is str, "answer type")
    winners = solve(family)
    printed = _read_display(family, side, form, view, example["input"])
    _require(printed == example["answer"] == LETTERS[winners[side] ^ SHIFTS[view]], "wrong answer")
    return printed


def _examples(f, facts, side, form, tails):
    goods, names = _words(f)
    head = _header(facts.style, goods, names, f["states"][side], form)
    for view, tail in enumerate(tails):
        text = head + "\n" + tail
        answer = LETTERS[facts.winners[side] ^ SHIFTS[view]]
        _require(_read_display(f, side, form, view, text) == answer, "display answer mismatch")
        yield dict(side=side, form=form, view=view, input=text, answer=answer)


def render(family, side, form):
    """Return the four verified Chinese input strings for one state and form."""
    _coordinates(side, form, 0)
    facts = _inspect(family)
    tails = _menus(facts.style, *_words(family), family["menu"])
    return [e["input"] for e in _examples(family, facts, side, form, tails)]


def _track(seen, index, kind, example):
    form, side, view = example["form"], example["side"], example["view"]
    text, answer = example["input"], example["answer"]
    previous = seen.get(text)
    repeated = form == "B" and side == 2 and kind in ("offset", "steady")
    if previous is not None:
        _require(previous[-1] == answer, "conflicting answers for identical text")
    if repeated:
        _require(previous == (index, form, 0, view, answer), "missing paired balance repeat")
    else:
        _require(previous is None, "unexpected repeated display")
        seen[text] = (index, form, side, view, answer)


def _audit(data):
    records, facts, identities = [], [], set()
    for i, f in enumerate(_records(data)):
        try:
            info = _inspect(f)
            key = _identity(f["menu"])
            _require(key not in identities, "repeated normalized menu")
            identities.add(key)
        except Invalid as exc:
            raise Invalid(f"line {i+1} ({exc})") from None
        records.append(f)
        facts.append(info)
    for start in range(0, SIZE, BLOCK):
        try:
            _block(facts[start:start+BLOCK])
        except Invalid as exc:
            raise Invalid(f"block {start//BLOCK+1} ({exc})") from None

    seen, groups = {}, []
    distinct, feasible = Counter(), Counter()
    for i, (f, info) in enumerate(zip(records, facts, strict=True)):
        tails = _menus(info.style, *_words(f), f["menu"])
        group = []
        feasible.update(map(len, info.feasible))
        try:
            for form in FORMS:
                for side in SIDES:
                    for item in _examples(f, info, side, form, tails):
                        before = len(seen)
                        _track(seen, i, info.kind, item)
                        distinct[form] += len(seen) - before
                        group.append(item)
        except Invalid as exc:
            raise Invalid(f"line {i+1} ({exc})") from None
        groups.append(group)
    _require(distinct == {"N": 9216, "B": 7680}, "unexpected display coverage")
    result = dict(families=len(groups), blocks=SIZE//BLOCK, states=3*SIZE, examples=24*SIZE,
                  distinct_inputs=dict(distinct), repeated_inputs=24*SIZE-len(seen),
                  family_types=dict(Counter(f.kind for f in facts)),
                  feasible_offers={str(n): feasible[n] for n in range(1, 5)})
    return result, groups


def verify(data):
    """Check every source family, block and display before returning aggregate counts."""
    return _audit(data)[0]


def export(data, *, form=None, flat=False):
    """Return canonical JSONL bytes. Always audit the complete input before exporting."""
    _require((form is None or form in FORMS) and type(flat) is bool, "export options")
    _, groups = _audit(data)
    output = bytearray()
    for index, group in enumerate(groups):
        selected = [item for item in group if form is None or item["form"] == form]
        if flat:
            for item in selected:
                output.extend(_encode(dict(family=index, **item)) + b"\n")
        else:
            output.extend(_encode(dict(family=index, examples=selected)) + b"\n")
    return bytes(output)


def _deliver(stream, data):
    """Finish a binary write or report the interruption to the caller."""
    pending = memoryview(data)
    while pending:
        written = stream.write(pending)
        if type(written) is not int or not 0 < written <= len(pending):
            raise OSError("incomplete output")
        pending = pending[written:]
    stream.flush()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check or export the full Promises training file.")
    modes = parser.add_subparsers(dest="mode", required=True)
    for name in ("verify", "export"):
        sub = modes.add_parser(name, allow_abbrev=False)
        sub.add_argument("--stdin", action="store_true", help="Read the training bytes from stdin.")
        if name == "export":
            sub.add_argument("--form", choices=FORMS, action="append",
                             help="Select one form. Omit to include both.")
            sub.add_argument("--flat", action="store_true", help="One example per line with a family index.")
            sub.add_argument("--output", type=Path, help="Create a new output file instead of using stdout.")
    args = parser.parse_args(argv)
    if args.mode == "export" and args.form is not None:
        if len(args.form) != 1:
            parser.error("select --form only once or omit it to include both")
        args.form = args.form[0]
    try:
        if args.stdin:
            data = sys.stdin.buffer.read(BYTE_LIMIT+1)
        else:
            with Path(__file__).with_name("train.jsonl").open("rb") as source:
                data = source.read(BYTE_LIMIT+1)
        if args.mode == "verify":
            result = _encode(verify(data)) + b"\n"
        else:
            result = export(data, form=args.form, flat=args.flat)
    except Invalid as exc:
        print(f"Invalid training data ({exc})", file=sys.stderr)
        return 2
    except OSError:
        print("Cannot read the training data.", file=sys.stderr)
        return 2
    try:
        if args.mode == "export" and args.output is not None:
            with args.output.open("xb") as destination:
                _deliver(destination, result)
        else:
            _deliver(sys.stdout.buffer, result)
    except OSError:
        print("Cannot write output. A file destination must be new.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
