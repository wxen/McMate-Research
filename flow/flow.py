"""闭合资源流。离线渲染与评分，依赖 Python 3.10+ 标准库。"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import string
import sys
from collections import Counter, defaultdict, deque
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent


def encode(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def packed(place, items):
    return place, tuple(sorted((k, n) for k, n in items.items() if n > 0))


def counts(items):
    return "、".join(f"{k}×{n}" for k, n in sorted(dict(items).items())) or "无"


def describe(rule):
    line = f"在{rule['here']}可{rule['name']}"
    if rule["spend"]:
        line += "，消耗" + counts(rule["spend"])
    if rule["gain"]:
        line += "，增加" + counts(rule["gain"])
    if rule["wipe"]:
        line += "，清空" + "、".join(rule["wipe"])
    if rule["to"] != rule["here"]:
        line += "，移到" + rule["to"]
    return line


class World:
    def __init__(self, case):
        self.code = case["code"]
        self.rules = case["rules"]
        self.start = packed(case["start"][0], dict(case["start"][1]))
        self.end = case["finish"]
        self.goal = case["goal"]
        self.budget = case["budget"]

    def missing(self, state):
        items = dict(state[1])
        return {
            k: n - items.get(k, 0)
            for k, n in self.goal.items()
            if n > items.get(k, 0)
        }

    def done(self, state):
        return state[0] == self.end and not self.missing(state)

    def allowed(self, state):
        place, items = state
        held = dict(items)
        return [
            i for i, rule in enumerate(self.rules)
            if place == rule["here"]
            and all(held.get(k, 0) >= n for k, n in rule["spend"].items())
        ]

    def move(self, state, action):
        if action not in self.allowed(state):
            raise ValueError("当前操作不可执行")
        rule = self.rules[action]
        held = Counter(dict(state[1]))
        held.subtract(rule["spend"])
        held.update(rule["gain"])
        for item in rule["wipe"]:
            held.pop(item, None)
        return packed(rule["to"], held)

    @cache
    def graph(self):
        """构建完整可达图，反向多源 BFS 求所有可达状态的最短步数。"""
        queue = deque([self.start])
        seen = {self.start}
        distance = {}
        parents = defaultdict(list)
        while queue:
            state = queue.popleft()
            if self.done(state):
                distance[state] = 0
            for act in self.allowed(state):
                other = self.move(state, act)
                parents[other].append(state)
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
                    if len(seen) > 20_000:
                        raise ValueError("超出预期图大小")
        queue.extend(distance)
        while queue:
            state = queue.popleft()
            for prev in parents[state]:
                if prev not in distance:
                    distance[prev] = 1 + distance[state]
                    queue.append(prev)
        return seen, distance

    def menu(self, state, left):
        actions = self.allowed(state)
        seed = hashlib.sha256(encode([self.code, state, left, 24])).hexdigest()
        random.Random(seed).shuffle(actions)
        return dict(zip(string.ascii_uppercase, actions))

    def question(self, state, left, history, arm):
        if arm not in {"A", "B"}:
            raise ValueError("需要 A 或 B")
        lines = [
            f"要在剩下的{left}步内到{self.end}，同时至少拥有{counts(self.goal)}。",
            f"现在位于{state[0]}，账面只有{counts(state[1])}。每步代价相同。"
            "所有数量均为非负整数。未写出的变化不会发生。位置和消耗满足时操作可重复。",
        ]
        if history:
            names = "、".join(self.rules[i]["name"] for i in history[-2:])
            lines.append(f"最近做过的操作依次是{names}。")
        lines.append("全部规则")
        lines.extend(describe(rule) for rule in self.rules)
        if arm == "B":
            lines.append(
                f"观察到当前数量缺口为{counts(self.missing(state))}。"
                "下方额外列出操作后瞬间的数量缺口，未计地点条件或后续步骤。"
            )
        lines.append("本步可选")
        for letter, action in self.menu(state, left).items():
            line = letter + " " + self.rules[action]["name"]
            if arm == "B":
                after = self.move(state, action)
                line += "，执行后缺" + counts(self.missing(after))
            lines.append(line)
        return "\n".join(lines)

    def evaluate(self, arm, answers):
        """answers 逐步提供单字符。若仍能完成且输入用尽，返回下一题。"""
        state = self.start
        _, distances = self.graph()
        history = []
        status = "pending"
        first_detour = first_fatal = None
        for step, letter in enumerate(answers, 1):
            if status != "pending":
                raise ValueError("终止后仍有多余答案")
            left = self.budget - len(history)
            menu = self.menu(state, left)
            if not isinstance(letter, str) or letter not in menu:
                status = "format"
                continue
            action = menu[letter]
            next_state = self.move(state, action)
            history.append(action)
            d = distances.get(next_state)
            if d is None or d >= distances[state]:
                first_detour = first_detour or step
            if d is None or d > left - 1:
                first_fatal = step
                status = "unsolvable" if d is None else "out_of_budget"
            elif self.done(next_state):
                status = "valid"
            state = next_state
        if status == "pending":
            return {"status": status, "question": self.question(
                state, self.budget - len(history), history, arm
            )}
        return dict(
            status=status, steps=len(answers), moves=len(history),
            oracle=distances[self.start], first_detour=first_detour, first_fatal=first_fatal,
        )

    def labels(self):
        """穷举表只供离线检查。完成态没有下一步，死局距离为 null。"""
        states, distances = self.graph()
        for state in sorted(states):
            d = distances.get(state)
            best = []
            if d:
                best = [
                    self.rules[a]["name"] for a in self.allowed(state)
                    if distances.get(self.move(state, a)) == d - 1
                ]
            yield dict(code=self.code, state=state, steps=d, optimal=best)


def load():
    cases = (HERE / "cases.jsonl").read_bytes().splitlines()
    worlds = [World(json.loads(line)) for line in cases]
    conditions = json.loads((HERE / "conditions.json").read_bytes())
    return {w.code: w for w in worlds}, conditions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    stages = parser.add_subparsers(required=True, dest="command")
    stages.add_parser("labels", help="输出全部评估标签，JSONL")
    step = stages.add_parser("step", help="根据已经选择的字母序列取下一题或成绩")
    step.add_argument("case")
    step.add_argument("arm", choices=["A", "B"])
    step.add_argument("answers", nargs="?", default="")
    args = parser.parse_args()
    worlds, conditions = load()
    if args.command == "labels":
        for world in worlds.values():
            for row in world.labels():
                sys.stdout.buffer.write(encode(row) + b"\n")
        return
    if args.case not in worlds:
        parser.error("题目编号不存在")
    try:
        result = worlds[args.case].evaluate(args.arm, list(args.answers))
    except ValueError as error:
        parser.error(str(error))
    if result["status"] == "pending":
        result["system"] = conditions["system"]
    sys.stdout.buffer.write(encode(result) + b"\n")


if __name__ == "__main__":
    main()
