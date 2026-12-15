"""从原始规则独立计算每个状态的距离，并验证真实逐步输入界面。"""

import hashlib
import unittest
from collections import Counter, deque

import flow


def transitions(world, state):
    location, raw = state
    held = dict(raw)
    for idx, r in enumerate(world.rules):
        if r["here"] != location:
            continue
        after = {}
        for k in set(held) | set(r["spend"]) | set(r["gain"]):
            remaining = held.get(k, 0) - r["spend"].get(k, 0)
            if remaining < 0:
                break
            remaining += r["gain"].get(k, 0)
            if remaining and k not in r["wipe"]:
                after[k] = remaining
        else:
            yield idx, (r["to"], tuple(sorted(after.items())))


def finish(world, state):
    return state[0] == world.end and all(
        dict(state[1]).get(k, 0) >= v for k, v in world.goal.items()
    )


def forward(world, edges, start):
    queue = deque([(start, 0)])
    visited = {start}
    while queue:
        state, depth = queue.popleft()
        if finish(world, state):
            return depth
        for target in edges[state].values():
            if target not in visited:
                visited.add(target)
                queue.append((target, depth + 1))
    return None


class Verify(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worlds, cls.conditions = flow.load()

    def test_schedule(self):
        self.assertEqual(len(self.worlds), 24)
        order = self.conditions["order"]
        self.assertEqual(len(order), 48)
        self.assertEqual({(code, arm) for code in self.worlds for arm in "AB"},
                         {tuple(pair) for pair in order})
        for a, b in zip(order[::2], order[1::2], strict=True):
            self.assertEqual(a[0], b[0])
            self.assertNotEqual(a[1], b[1])
        self.assertEqual(sum(a == "B" for c, a in order[::2]), 12)

    def test_entire_graph(self):
        totals = Counter()
        h = hashlib.sha256()
        for world in self.worlds.values():
            edges = {}
            queue = deque([world.start])
            while queue:
                state = queue.popleft()
                if state in edges:
                    continue
                edges[state] = dict(transitions(world, state))
                self.assertEqual(list(edges[state]), world.allowed(state))
                self.assertEqual(finish(world, state), world.done(state))
                for a, target in edges[state].items():
                    self.assertEqual(target, world.move(state, a))
                    queue.append(target)
            states, distances = world.graph()
            self.assertEqual(set(edges), states)
            totals["edges"] += sum(map(len, edges.values()))
            for row in world.labels():
                h.update(flow.encode(row) + b"\n")
                state = row["state"]
                d = forward(world, edges, state)
                self.assertEqual(row["steps"], d)
                totals["dead" if d is None else "done" if d == 0 else "live"] += 1
                best = [
                    world.rules[a]["name"] for a, t in edges[state].items()
                    if d and distances.get(t) == d - 1
                ]
                self.assertEqual(row["optimal"], best)
        self.assertEqual(dict(totals), dict(edges=6064, live=1569, done=103, dead=1342))
        self.assertEqual(
            h.hexdigest(), "6c998ee014bb58cc7c3da5852b669eebb4ce22e11fdb3697dc77fa9b33e256c9"
        )

    def test_interaction(self):
        for world in self.worlds.values():
            state = world.start
            _, d = world.graph()
            answers = []
            self.assertEqual(world.evaluate("A", ["a"])["status"], "format")
            while not world.done(state):
                q = [world.evaluate(arm, answers) for arm in "AB"]
                self.assertTrue(all(set(x) == {"status", "question"} for x in q))
                actions = [
                    [line.split("，执行后缺")[0] for line in
                     x["question"].split("本步可选\n")[1].splitlines()]
                    for x in q
                ]
                self.assertEqual(*actions)
                menu = world.menu(state, world.budget - len(answers))
                for letter, act in menu.items():
                    successor = world.move(state, act)
                    if d.get(successor) == d[state] - 1:
                        answers.append(letter)
                        state = successor
                        break
                else:
                    self.fail("可解状态没有最优后继")
            for arm in "AB":
                result = world.evaluate(arm, answers)
                self.assertEqual(result["status"], "valid")
                self.assertEqual(result["steps"], d[world.start])
                self.assertIsNone(result["first_detour"])
                self.assertIsNone(result["first_fatal"])
                with self.assertRaises(ValueError):
                    world.evaluate(arm, answers + ["A"])


if __name__ == "__main__":
    unittest.main()
