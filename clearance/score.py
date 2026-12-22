"""Render Clearance questions and score complete groups with missing responses retained."""

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from build import LABELS, answer, key

PINS = {
    "train": "41c49e0e512fa7b56cfb8c94e2cd988a8b5b6c5cabd9e1899f3273b369fc76e9",
    "dev": "5def52b4b79e6941c88de5065ed86e3fd706d8137f9a4fa38f59869e6fafe476",
}
SWAP = {"A": "B", "B": "A", "AB": "AB", "NONE": "NONE"}
SYSTEM = (
    "判断两条路线中哪些符合条件。地图是平面，坐标为 [X,Z]，使用欧氏距离。"
    "两条路线都从起点出发，按顺序以直线连接列出的各点，最后一个点是终点。"
    "威胁点静止。整条路线上的每个位置（含起点、拐点、线段内部和终点）"
    "到两个威胁点的距离都必须至少为 4。终点到两个威胁点的距离还必须都至少为 24。"
    "恰好等于阈值算合格。只根据上述条件判断，不考虑速度或地形。"
    "只输出一个答案。仅 A 合格输出 A，仅 B 合格输出 B，两条都合格输出 AB，都不合格输出 NONE。"
)


@dataclass(frozen=True)
class Task:
    uid: str
    family: str
    state: int
    reversed_order: bool
    question: str
    gold: str

    def render(self, labeled=False):
        message = {"id": self.uid, "system": SYSTEM, "question": self.question}
        if labeled:
            message["answer"] = self.gold
        return message


def cases(name, root=ROOT):
    data = (root / (name + ".jsonl")).read_bytes()
    if hashlib.sha256(data).hexdigest() != PINS[name]:
        raise ValueError("Unexpected dataset contents")
    return [json.loads(s) for s in data.splitlines()]


def point(p):
    return f"[{p[0]},{p[1]}]"


def path(route):
    return " → ".join(map(point, route))


def tasks(rows):
    work = []
    for row in rows:
        for i, far in enumerate(row["far"]):
            for reverse in (False, True):
                a, b = reversed(row["routes"]) if reverse else row["routes"]
                question = (
                    f"起点 {point(row['origin'])}\n"
                    f"威胁点 {point(row['near'])} 和 {point(far)}\n"
                    f"路线 A　{path(a)}\n路线 B　{path(b)}"
                )
                uid = hashlib.sha256((SYSTEM + "\n" + question).encode("utf-8")).hexdigest()[:24]
                gold = row["answers"][i]
                work.append(Task(uid, row["family"], i, reverse, question, SWAP[gold] if reverse else gold))
    if not work or len({item.uid for item in work}) != len(work):
        raise ValueError("Empty or repeated question")
    return sorted(work, key=lambda item: key("presentation", item.uid))


def unique(fields):
    out = {}
    for k, v in fields:
        if k in out:
            raise ValueError("Duplicate JSON key")
        out[k] = v
    return out


def invalid_number(_):
    raise ValueError("Invalid JSON number")


def predictions(lines, work):
    """Invalid answers count as misses. Ambiguous ID or file structure stops scoring."""
    known = {t.uid for t in work}
    out = {}
    for i, line in enumerate(lines, 1):
        try:
            obj = json.loads(line.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid_number)
            if not isinstance(obj, dict) or set(obj) != {"id", "answer"}:
                raise ValueError("Wrong fields")
            uid = obj["id"]
            if type(uid) is not str or uid not in known or uid in out:
                raise ValueError("Unknown or duplicate question")
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"Invalid response record on line {i}") from exc
        value = obj["answer"]
        out[uid] = value if type(value) is str and value in SWAP else None
    return out


def metrics(work, pred):
    if not work or not pred.keys() <= {t.uid for t in work}:
        raise ValueError("Unknown response or empty task set")
    indexed = {(t.family, t.state, t.reversed_order): t for t in work}
    families = sorted({t.family for t in work})
    if len(work) != len(indexed) or len(work) != 8 * len(families):
        raise ValueError("Expected four complete order pairs per family")
    ordered = [0, 0]
    valid = matched = equivariant = both_right = perfect = 0
    for family in families:
        hits = 0
        for state in range(4):
            pair = [indexed[family, state, reverse] for reverse in (False, True)]
            values = [pred.get(t.uid) for t in pair]
            correct = [value == task.gold for value, task in zip(values, pair)]
            valid += sum(value in LABELS for value in values)
            for k in range(2):
                ordered[k] += correct[k]
            if all(value in LABELS for value in values):
                matched += 1
                equivariant += SWAP[values[1]] == values[0]
            hits += all(correct)
        perfect += hits == 4
        both_right += hits
    return {
        "families": len(families),
        "states": len(work) // 2,
        "presentations": len(work),
        "missing": len(work) - len(pred),
        "invalid": len(pred) - valid,
        "valid": valid,
        "correct": sum(ordered),
        "forward_correct": ordered[0],
        "reversed_correct": ordered[1],
        "fully_answered_pairs": matched,
        "order_consistent_pairs": equivariant,
        "twice_correct_states": both_right,
        "fully_correct_families": perfect,
    }


def control(rows, work, rule):
    lookup = {row["family"]: row for row in rows}
    pred = {}
    for t in work:
        row = lookup[t.family]
        guess = answer(row, row["far"][t.state], rule)
        pred[t.uid] = SWAP[guess] if t.reversed_order else guess
    return pred


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=PINS, default="dev")
    cmds = parser.add_subparsers(dest="command", required=True)
    export = cmds.add_parser("emit")
    export.add_argument("output", type=Path)
    export.add_argument("--labeled", action="store_true")
    cmds.add_parser("controls")
    score = cmds.add_parser("score")
    score.add_argument("file", type=Path)
    args = parser.parse_args()
    rows = cases(args.split)
    work = tasks(rows)
    if args.command == "emit":
        with args.output.open("xb") as f:
            for task in work:
                line = json.dumps(task.render(args.labeled), ensure_ascii=False, separators=(",", ":"))
                f.write(line.encode("utf-8") + b"\n")
        print(len(work), "presentations")
    elif args.command == "score":
        with args.file.open("rb") as stream:
            result = metrics(work, predictions(stream, work))
        print(json.dumps(result, sort_keys=True))
    else:
        for rule in ("nearest", "end", "vertices", "segments", "full"):
            result = metrics(work, control(rows, work, rule))
            print(rule, json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
