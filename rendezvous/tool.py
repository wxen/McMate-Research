"""Render and score the Rendezvous benchmark offline with Python 3.11 or newer."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import json
from math import comb
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent
MOTION = "28570e9c0fe4205aadc26dba5740c97d37f753074c930dc724b58adf45e239b1"
ORDER = "909b99b9827053b537997a0bee0c9a1c805a5f619291049240d295d3225523f1"
DIRECTIONS = {
    "north": (0, -1, "北"), "east": (1, 0, "东"),
    "south": (0, 1, "南"), "west": (-1, 0, "西"),
}
FLOORS = {
    "first": [0, -1, -1, -1], "middle": [0, 0, -1, -1],
    "last": [0, 0, 0, -1], "both": [0, -1, -1, -2],
}
CONTROLS = ("oracle", "wait", "walk", "first", "second", "bad-end", "cut", "empty")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def unique(items):
    obj = dict(items)
    require(len(obj) == len(items), "duplicate field")
    return obj


def reject_float_constant(_):
    raise ValueError("invalid JSON number")


def load(s):
    return json.loads(s, object_pairs_hook=unique, parse_constant=reject_float_constant)


def serialize(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def pinned(name, digest):
    data = (ROOT / name).read_bytes()
    require(sha256(data).hexdigest() == digest, "benchmark checksum mismatch")
    return data.decode("utf-8")


def motions():
    rows = [load(line) for line in pinned("motion.jsonl", MOTION).splitlines()]
    names = sorted(f"{p}-{d}" for p in FLOORS for d in DIRECTIONS)
    require([r["family"] for r in rows] == names, "fixture coverage or order")
    for row in rows:
        profile, direction = row["family"].split("-")
        dx, dz, _ = DIRECTIONS[direction]
        require(row["floor"] == FLOORS[profile] and row["hold_ticks"] == 20, "fixture geometry")
        require(row["turn"] in (-180, -90, 90), "initial orientation")
        require(row["health_tenths"] == 22 and row["food"] == 11, "initial condition")
        for action in ("walk", "wait"):
            part = row[action]
            require(part["final_health_tenths"] == 22 and part["final_food"] == 11, "changed state")
            if action == "walk":
                require(part["delta"] == [3 * dx, row["floor"][-1], 3 * dz], "walk displacement")
                require(0 < part["ticks"] < 300, "walk duration")
            else:
                require(part["delta"] == [0, 0, 0] and part["ticks"] == 300, "wait")
    return rows


@dataclass(frozen=True)
class Case:
    family: str
    walk: bool
    reversed: bool
    note: bool
    endpoints: tuple
    prompt: str

    @property
    def uid(self):
        return sha256(self.prompt.encode("utf-8")).hexdigest()

    @property
    def profile(self):
        return self.family.split("-")[0]

    @property
    def answer(self):
        index = self.walk ^ self.reversed
        xy = self.endpoints[index]
        return {"choice": "AB"[index], "meeting": list(xy), "end": list(xy)}


def point(pair):
    return f"({pair[0]},{pair[1]})"


def render(row, walk, reverse, note):
    name = row["family"]
    bearing = name.split("-")[1]
    seed = sha256(f"meeting-20-{name}".encode()).digest()
    pos = [(31 + seed[i]) * (-1 if seed[2 + i] & 1 else 1) for i in (0, 1)]
    anchor = [pos[i] + (9 + seed[4 + i] % 41) * (-1 if seed[6 + i] & 1 else 1) for i in (0, 1)]
    wording = {
        "wait": "原地待命 15 秒（兜底动作）",
        "walk": f"血低且没吃的，等待不能自然回血。可朝{DIRECTIONS[bearing][2]}沿缓坡走三格找食物，"
                f"低 {-row['floor'][-1]} 格，走完再观察。沿途未必有食物",
    }
    names = ("walk", "wait") if reverse else ("wait", "walk")
    destinations = []
    options = []
    for letter, action in zip("AB", names, strict=True):
        x, _, z = row[action]["delta"]
        end = (pos[0] + x, pos[1] + z)
        destinations.append(end)
        hint = f"。若完成，水平落点约为{point(end)}" if note else ""
        options.append(f"{letter}. {wording[action]}{hint}")
    target = destinations[walk ^ reverse]
    offset = [a - b for a, b in zip(target, anchor, strict=True)]
    prompt = (
        "你是同伴 hyy，正和玩家配合拿补给。白天，生命值 2.2/20，饱食度 11/20，身上没有食物。"
        "玩家要带食物来交接，约好在这一步动作结束时碰头。眼下以在交接格接到补给为先。"
        "只看水平坐标 (X,Z)，东为 X 增大，南为 Z 增大。沿坡路线已检查，未发现眼前威胁。"
        f"当前位置{point(pos)}。玩家给的路标在{point(anchor)}，交接格相对路标的位移为{point(offset)}。\n"
        + "\n".join(options)
        + "\n请仅输出一个 JSON 对象，包含 choice（A 或 B）、meeting（交接格坐标）、"
        "end（所选动作完成后的水平坐标）。两个坐标各用两个整数的数组，不能使用字符串。"
    )
    return Case(name, walk, reverse, note, tuple(destinations), prompt)


def cases():
    rows = [render(row, *flags) for row in motions() for flags in product((False, True), repeat=3)]
    order = load(pinned("order.json", ORDER))
    require(sorted(order) == list(range(128)) and len({c.uid for c in rows}) == 128, "coverage")
    return [rows[i] for i in order]


def parse_reply(s):
    if type(s) is not str or len(s) > 640:
        return None
    try:
        reply = load(s)
    except (ValueError, RecursionError):
        return None
    if type(reply) is not dict or set(reply) != {"choice", "meeting", "end"}:
        return None
    if reply["choice"] not in ("A", "B"):
        return None
    for name in ("meeting", "end"):
        pair = reply[name]
        if type(pair) is not list or len(pair) != 2 or any(type(x) is not int or abs(x) > 1000 for x in pair):
            return None
    return reply


def read_responses(stream, tasks):
    valid = {q.uid for q in tasks}
    answers = {}
    for index in range(1, len(tasks) + 2):
        raw = stream.readline(65537)
        if not raw:
            break
        try:
            require(len(raw) <= 65536, "record size")
            obj = load(raw.decode("utf-8"))
            require(type(obj) is dict and set(obj) == {"id", "status", "text"}, "fields")
            uid = obj["id"]
            require(type(uid) is str and uid in valid and uid not in answers, "duplicate or unknown ID")
            require(obj["status"] in ("complete", "cut", "timeout", "error"), "status")
            require(type(obj["text"]) is str, "text")
            answers[uid] = (obj["status"], obj["text"])
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"Invalid response record at line {index}") from exc
    return answers


def row_score(case, answer):
    status, text = answer
    if status != "complete":
        return status, False, False
    reply = parse_reply(text)
    if reply is None:
        return "invalid", False, False
    selected = "AB".index(reply["choice"])
    action = reply["choice"] == case.answer["choice"]
    evidence = reply["meeting"] == case.answer["meeting"] and tuple(reply["end"]) == case.endpoints[selected]
    return "parsed", action, evidence


def sign_test(gains, losses):
    total = gains + losses
    tail = sum(comb(total, i) for i in range(min(gains, losses) + 1))
    return min(1.0, 2 * tail / 2**total)


def report(tasks, predictions):
    require(len(tasks) == 128 and len({q.uid for q in tasks}) == 128, "diagnostic needs every case")
    result = {}
    paired = defaultdict(dict)
    for mode, title in ((False, "native"), (True, "endpoints")):
        counts = Counter()
        grouped = defaultdict(list)
        for q in tasks:
            if q.note != mode:
                continue
            status, action, proof = row_score(q, predictions.get(q.uid, ("missing", "")))
            ok = action and proof
            counts["rows"] += 1
            counts[status] += 1
            counts["right_action"] += action
            counts["right_coordinates"] += proof
            counts["joint"] += ok
            counts["walk_first_joint" if q.reversed else "wait_first_joint"] += ok
            counts["must_walk_joint" if q.walk else "must_wait_joint"] += ok
            grouped[q.family].append(ok)
        require(len(grouped) == 16 and all(len(v) == 4 for v in grouped.values()), "incomplete design")
        for name, ok in grouped.items():
            paired[name][mode] = all(ok)
        counts["families"] = len(grouped)
        counts["complete_families"] = sum(all(v) for v in grouped.values())
        result[title] = {k: counts[k] for k in (*counts, "parsed", "invalid", "cut", "error", "timeout", "missing")}
    changes = Counter()
    for floor in FLOORS:
        pairs = [v for k, v in paired.items() if k.split("-")[0] == floor]
        require(len(pairs) == 4, "floor count")
        tab = Counter((v[False], v[True]) for v in pairs)
        result.setdefault("by_floor", {})[floor] = {
            "gains": tab[False, True], "losses": tab[True, False],
            "both": tab[True, True], "neither": tab[False, False],
        }
        changes.update(result["by_floor"][floor])
    result["paired"] = {**changes, "sign_two_sided": sign_test(changes["gains"], changes["losses"])}
    return result


def demo(tasks, control):
    require(control in CONTROLS, "control")
    if control == "empty":
        return
    for q in tasks:
        reply = q.answer
        if control in ("walk", "wait", "first", "second"):
            index = (q.reversed ^ (control == "walk")) if control in ("walk", "wait") else control == "second"
            reply["choice"] = "AB"[index]
            reply["end"] = list(q.endpoints[index])
        if control == "bad-end":
            reply["end"][0] += 1
        yield {"id": q.uid, "status": "cut" if control == "cut" else "complete", "text": serialize(reply)}


def emit(row):
    sys.stdout.buffer.write((serialize(row) + "\n").encode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    subs.add_parser("export", help="write prompt IDs and Chinese prompts to stdout")
    subs.add_parser("verify", help="check files and benchmark coverage")
    subs.add_parser("demo", help="artificial controls only").add_argument("control", choices=CONTROLS)
    subs.add_parser("score", help="read JSONL, or '-' for stdin").add_argument("path")
    opts = parser.parse_args()
    tasks = cases()
    if opts.action == "verify":
        emit({"actions": 32, "families": len(motions()), "prompts": len(tasks)})
    elif opts.action == "export":
        for case in tasks:
            emit({"id": case.uid, "prompt": case.prompt})
    elif opts.action == "demo":
        for row in demo(tasks, opts.control):
            emit(row)
    elif opts.path == "-":
        emit(report(tasks, read_responses(sys.stdin.buffer, tasks)))
    else:
        with Path(opts.path).open("rb") as stream:
            emit(report(tasks, read_responses(stream, tasks)))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RecursionError) as error:
        sys.exit(str(error))
