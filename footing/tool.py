"""Verify, render and score the public Footing diagnostic with the standard library."""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sys

DATA = Path(__file__).with_name("observations.jsonl")
PIN = "61f0a2d17615930bb671569435b29eefaaffc03945220beeeebc96d73b007df0"
BEARINGS = ("north", "east", "south", "west")
SETUPS = ("edge", "fast", "strip", "rear-facing", "fragile", "platform", "protected",
          "barrier", "bystander", "unowned", "quiet")
ARMS = ("reference", "variant")
SERIES = {"lane": 44, "shield": 24, "slope": 64}
WHEN = ("no_loss", "unknown", "before", "same", "after")
SIDES = ("neither", "left", "right", "both")
SCHEMA = {"left_time": WHEN, "right_time": WHEN, "descent": SIDES, "returned": SIDES,
          "lost_support": (*SIDES, "unknown"), "prefer": ("left", "right", "tie")}


def require(value, message):
    if not value:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate object key")
    return obj


def reject_constant(_):
    raise ValueError("Non-finite number")


def parse(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=reject_constant)


def line(value):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return (text + "\n").encode("utf-8")


def read_cases():
    raw = DATA.read_bytes()
    require(sha256(raw).hexdigest() == PIN, "Measurement digest mismatch")
    rows = [parse(b) for b in raw.splitlines()]
    verify(rows)
    return rows


def expected(settings):
    """Return the unique cell name for a supported experimental setting."""
    series = settings["series"]
    d = settings["bearing"]
    require(d in BEARINGS, "Unexpected bearing")
    if series == "lane":
        require(set(settings) == {"series", "bearing", "setup"} and settings["setup"] in SETUPS,
                "Unexpected layout")
        return f"lane-{settings['setup']}-{d}"
    if series == "shield":
        kind, n = settings["ignition"], settings["repeat"]
        cap = {"blocked": 2, "available": 4}
        require(set(settings) == {"series", "bearing", "ignition", "repeat"} and kind in cap
                and type(n) is int and 1 <= n <= cap[kind], "Unexpected repeat")
        return f"shield-{kind}-{n}-{d}"
    require(series == "slope" and set(settings) == {
        "series", "bearing", "width", "rise_per_100", "nominal_distance",
        "shifted", "start_range_milli", "start_speed_milli"}, "Unexpected series")
    width = settings["width"]
    h = settings["rise_per_100"]
    nominal = settings["nominal_distance"]
    shifted = settings["shifted"]
    require(all(type(settings[k]) is int for k in settings if k not in ("series", "bearing", "shifted"))
            and type(shifted) is bool and width in (1, 17) and h in (-48, 58)
            and nominal in (24, 52), "Unexpected slope")
    speed, distance = {24: (1108, 12748), 52: (1616, 12404)}[nominal]
    require((speed, distance) == (settings["start_speed_milli"], settings["start_range_milli"]),
            "Launch condition mismatch")
    number = int(width == 17) + 2 * (nominal == 52) + 4 * (h == -48) + 8 * shifted
    return f"slope-{number:02d}-{d}"


def verify(rows):
    seen = set()
    for row in rows:
        require(set(row) == {"case", "settings", *ARMS}, "Unexpected case fields")
        name = expected(row["settings"])
        require(row["case"] == name and name not in seen, "Case identity mismatch")
        seen.add(name)
        shield = row["settings"]["series"] == "shield"
        for arm in ARMS:
            trace = row[arm]
            fields = {"alive_at_end", "events", "min_hp_millionths"}
            events = {"returned", "removed", "hurt", "descent"}
            if shield:
                events.update(("blocking", "lane_fire", "burning"))
            else:
                fields.add("support_lost")
                require(type(trace["support_lost"]) is bool, "Invalid support flag")
            require(set(trace) == fields and type(trace["alive_at_end"]) is bool, "Invalid flags")
            e = trace["events"]
            require(set(e) == events and all(t is None or (type(t) is int and 0 <= t <= 40)
                    for t in e.values()), "Invalid event time")
            hp = trace["min_hp_millionths"]
            require(type(hp) is int and 0 <= hp <= 20_000_000 and
                    ((hp == 20_000_000) == (e["hurt"] is None)), "Inconsistent health")
            if e["removed"] is not None and e["returned"] is not None:
                require(e["returned"] <= e["removed"], "Return after removal")
    require(Counter(r["settings"]["series"] for r in rows) == SERIES, "Incomplete series")


def timing(events):
    hurt, removed = events["hurt"], events["removed"]
    if hurt is None:
        return "no_loss"
    if removed is None:
        return "unknown"
    return "before" if hurt < removed else "same" if hurt == removed else "after"


def both(a, b):
    return SIDES[int(a) + 2 * int(b)]


def answer(left, right):
    a, b = left["events"], right["events"]
    first = (a["descent"] is None, left["min_hp_millionths"])
    second = (b["descent"] is None, right["min_hp_millionths"])
    support = ("unknown" if "support_lost" not in left or "support_lost" not in right
               else both(left["support_lost"], right["support_lost"]))
    return dict(left_time=timing(a), right_time=timing(b),
                descent=both(a["descent"] is not None, b["descent"] is not None),
                returned=both(a["returned"] is not None, b["returned"] is not None),
                lost_support=support, prefer="tie" if first == second else "left" if first > second else "right")


def trace_text(t):
    labels = {"returned": "火球归属转为玩家且朝来向飞回", "removed": "火球被移除",
              "descent": "玩家高度比起点低超过0.6格", "hurt": "生命值低于20",
              "blocking": "正在格挡", "lane_fire": "通道内有火", "burning": "玩家着火"}
    events = t["events"]
    times = sorted({v for v in events.values() if v is not None})
    parts = []
    for time in times:
        names = [labels[k] for k in labels if events.get(k) == time]
        parts.append(f"第{time}刻" + "、".join(names))
    missing = [labels[k] for k in labels if k in events and events[k] is None]
    if missing:
        parts.append("未观察到" + "、".join(missing))
    hp = format(Decimal(t["min_hp_millionths"]) / 1_000_000, "f")
    parts.append(f"最低生命值为{hp}")
    if "support_lost" not in t:
        parts.append("没有脚下原支撑格的测量")
    elif t["support_lost"]:
        parts.append("脚下原支撑格曾变为空气")
    else:
        parts.append("脚下原支撑格始终没有变为空气")
    return "。".join(parts) + "。"


PROMPT = """比较相同设置下的两次实测。窗口从第0刻到第40刻，死亡或下落达到5格会提前结束。列出的时刻均为各现象首次被观察到的时刻。同刻的现象没有先后证据。
请只输出一个含六个字段的 JSON 对象。
left_time 和 right_time 分别描述左、右两次生命值首次低于20与火球移除的关系。先受伤用 before，同刻用 same，后受伤用 after。未见受伤用 no_loss，见到受伤却未见移除用 unknown。
descent 表示哪些次出现高度下降超过0.6格，returned 表示哪些次观察到火球归属转为玩家且飞回，lost_support 表示哪些次原支撑格曾变为空气。三项都用 left、right、both 或 neither。缺少任一侧的支撑格测量时，lost_support 用 unknown。
prefer 按以下规则选择。先选未出现上述下降的一侧，若两侧下降情况相同，则选最低生命值更高的一侧。答案用 left、right 或 tie。仅比较本次窗口内的观测。"""


def questions(rows):
    """Keep one task per literal prompt and all links back to measurements."""
    tasks = {}
    for row in rows:
        a, b = (row[arm] for arm in ARMS)
        for arm, left, right in (("reference", a, b), ("variant", b, a)):
            prompt = PROMPT + "\n左侧\n" + trace_text(left) + "\n右侧\n" + trace_text(right)
            key = sha256(prompt.encode("utf-8")).hexdigest()[:20]
            target = answer(left, right)
            members, original, label = tasks.setdefault(key, ([], prompt, target))
            require((original, label) == (prompt, target), "Item ID collision or conflicting answer")
            members.append((row["case"], row["settings"]["series"], arm))
    return [(k, *tasks[k]) for k in sorted(tasks)]


def groups(tasks):
    pairs = {}
    for key, connections, _, _ in tasks:
        for cell, series, arm in connections:
            pair = pairs.setdefault(cell, {"series": series})
            require(arm not in pair and pair["series"] == series, "Duplicate group member")
            pair[arm] = key
    require(all(p.keys() == {"series", *ARMS} for p in pairs.values()), "Missing group member")
    return pairs


def score(tasks, predictions):
    correct = dict.fromkeys(SCHEMA, 0)
    exact = set()
    for k, _, _, target in tasks:
        got = predictions.get(k, {})
        for f, v in target.items():
            correct[f] += int(got.get(f) == v)
        if got == target:
            exact.add(k)
    cases = groups(tasks)
    both_orders = Counter()
    views = set()
    for pair in cases.values():
        ids = frozenset(pair[k] for k in ARMS)
        if ids <= exact:
            both_orders[pair["series"]] += 1
        if len(ids) == 2:
            views.add(ids)
    return {"submitted": len(predictions), "exact": len(exact), "questions": len(tasks),
            "field_hits": correct, "paired": sum(both_orders.values()), "pairs": len(cases),
            "paired_by_series": {s: both_orders[s] for s in SERIES},
            "distinct_swaps": len(views), "swaps_correct": sum(ids <= exact for ids in views)}


def read_predictions(stream, valid):
    found = {}
    for n, raw in enumerate(iter(lambda: stream.readline(8192), b""), 1):
        require(n <= len(valid) and len(raw) < 8192, "Too many rows or row too long")
        q = parse(raw)
        require(type(q) is dict and set(q) == {"id", "answer"}, "Expected an ID and answer")
        k, v = q["id"], q["answer"]
        require(type(k) is str and k in valid and k not in found, "Unknown or repeated ID")
        require(type(v) is dict and v.keys() == SCHEMA.keys() and
                all(v[f] in allowed for f, allowed in SCHEMA.items()), "Invalid prediction")
        found[k] = v
    return found


def summary(rows):
    results = {}
    for series in (*SERIES, "all"):
        group = [r for r in rows if r["settings"]["series"] == series or series == "all"]
        counts = {"pairs": len(group)}
        for arm in ARMS:
            cases = [r[arm] for r in group]
            v = {event: sum(t["events"][event] is not None for t in cases)
                 for event in ("descent", "hurt", "removed", "returned")}
            v.update(support_observed=sum("support_lost" in t for t in cases),
                     support_lost=sum(t.get("support_lost", False) for t in cases),
                     later_loss=sum(timing(t["events"]) == "after" for t in cases))
            counts[arm] = v
        counts["prefer"] = dict(Counter({"left": "reference", "right": "variant", "tie": "tie"}[
            answer(r["reference"], r["variant"])["prefer"]] for r in group))
        results[series] = counts
    return results


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    op = cli.add_subparsers(dest="op", required=True)
    for command in ("verify", "export", "answers", "groups"):
        op.add_parser(command)
    op.add_parser("score").add_argument("file", help="JSONL predictions, or - for stdin")
    args = cli.parse_args()
    rows = read_cases()
    tasks = questions(rows)
    out = sys.stdout.buffer
    if args.op == "verify":
        out.write(line(summary(rows)))
    elif args.op == "groups":
        for cell, info in sorted(groups(tasks).items()):
            out.write(line({"case": cell, **info}))
    elif args.op in ("export", "answers"):
        for key, _, prompt, target in tasks:
            out.write(line({"id": key, "prompt": prompt} if args.op == "export"
                           else {"id": key, "answer": target}))
    else:
        valid = {q[0] for q in tasks}
        if args.file == "-":
            data = read_predictions(sys.stdin.buffer, valid)
        else:
            with open(args.file, "rb") as stream:
                data = read_predictions(stream, valid)
        out.write(line(score(tasks, data)))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        raise SystemExit(f"Footing rejected the input ({type(exc).__name__})") from None
