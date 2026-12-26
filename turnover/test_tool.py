"""Exercise both file checks, the packet interface and the scoring rules."""

from io import StringIO
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import audit
import tool


class TurnoverTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.obs = tool.observations()
        cls.rows = tool.panel(cls.obs, "dev")
        cls.items = tool.schedule(cls.rows)
        cls.ids = list(cls.items)

    def test_audit(self):
        audit.run()

    def test_rebuild(self):
        self.assertEqual(tool.training_bytes(self.obs), (HERE / "train.jsonl").read_bytes())

    def test_damaged_table(self):
        data = (HERE / "observations.csv").read_bytes()
        with self.assertRaises(ValueError):
            audit.observations(data[:-1])

    def test_solution(self):
        for a, b, c in product(range(13), repeat=3):
            q = tool.Case(a, b, c)
            self.assertEqual(q.solution(), audit.first_feasible(a, b, c))
            incoming, outgoing = q.solution()
            self.assertEqual(a + incoming + 1, b + outgoing + 1)
            self.assertGreaterEqual(incoming, c)
        for q in self.obs:
            self.assertEqual(q.solution(), audit.first_feasible(q.start, q.end, q.floor))

    def test_exact_threshold(self):
        self.assertEqual(tool.Case(8, 13, 5).solution(), [5, 0])
        self.assertEqual(tool.Case(8, 13, 6).solution(), [6, 1])
        self.assertEqual(tool.Case(8, 8, 2).solution(), [2, 2])
        self.assertEqual(tool.Case(8, 3, 2).solution(), [2, 7])

    def test_bad_types(self):
        for n in (-1, 2.0, False, "9", None):
            for arguments in ((0, 0, n), (0, n, 0), (n, 0, 0)):
                with self.assertRaises(ValueError):
                    tool.Case(*arguments)

    def test_partitions(self):
        labels = ["practice", "reference", "dev"]
        parts = [tool.panel(self.obs, name) for name in labels]
        self.assertEqual([len(tool.schedule(p)) for p in parts], [2048, 929, 267])
        self.assertEqual([len(p) for p in parts], [2048, 626, 170])
        seen = set()
        for part in parts:
            fresh = {tool.group(q.start, q.end) for q in part}
            self.assertFalse(seen & fresh)
            seen.update(fresh)
            for q in part:
                self.assertEqual(tool.split(q.start, q.end), tool.split(q.end, q.start))
        with self.assertRaises(ValueError):
            tool.panel(self.obs, "unseen")

    def test_packet_identity(self):
        for name in ("dev", "reference", "practice"):
            weights = tool.panel(self.obs, name)
            slots = tool.schedule(weights)
            self.assertEqual(len(slots), len({q.prompt()["question"] for q in slots.values()}))
            for key, q in slots.items():
                packet = q.prompt()
                self.assertEqual({"id", "system", "question"}, set(packet))
                self.assertEqual(key, packet["id"])
                self.assertEqual(packet["system"], tool.SYSTEM)
                self.assertIn(q.masked().key, slots)
                self.assertNotIn(key, packet["question"])

    def test_perfect(self):
        stream = (tool.compact({"id": k, "answer": q.solution()})
                  for k, q in reversed(list(self.items.items())))
        score = tool.evaluate(self.rows, tool.answers(stream, self.items))
        self.assertEqual((score["missing"], score["invalid"]), (0, 0))
        for value in score.values():
            if isinstance(value, dict):
                self.assertEqual(value["pass"], value["total"])

    def test_nonresponse(self):
        score = tool.evaluate(self.rows, {})
        self.assertEqual(score["missing"], 267)
        self.assertEqual(score["weighted_source_rows"], {"pass": 0, "total": 1175})
        bad = [None, True, [1], [True, 0], [1, -1], [0.0, 0], ["0", 0], "[]", [0, 0, 1]]
        rows = [tool.compact({"id": k, "answer": v}) for k, v in zip(self.ids, bad)]
        rows += [tool.compact({"id": self.ids[9]}),
                 tool.compact({"id": self.ids[10], "answer": [0, 0], "extra": 1})]
        result = tool.evaluate(self.rows, tool.answers(rows, self.items))
        self.assertEqual(result["questions"]["pass"], 0)
        self.assertEqual(result["invalid"], 11)
        self.assertEqual(result["missing"], 256)

    def test_unjoinable(self):
        key = self.ids[0]
        line = tool.compact({"id": key, "answer": [0, 0]})
        for data in (line + "\n" + line, "{}", "[]", "null", "{", '{"id":"fake"}',
                     '{"id":"%s","id":"%s"}' % (key, key),
                     '{"id":"%s","answer":[0,NaN]}' % key):
            with self.assertRaises(ValueError):
                tool.answers(StringIO(data), self.items)
        with self.assertRaises(ValueError):
            tool.evaluate(self.rows, {"fake": [0, 0]})

    def test_mask_reuse(self):
        a, b, c = [tool.Case(2, 5, i) for i in (0, 1, 4)]
        weights = {a: 7, b: 2, c: 5}
        self.assertEqual(len(tool.schedule(weights)), 3)
        predictions = {q.key: q.solution() for q in (b, c)}
        r = tool.evaluate(weights, predictions)
        self.assertEqual(r["missing"], 1)
        self.assertEqual(r["weighted_source_rows"], {"pass": 7, "total": 14})
        for k in ("stable_pairs", "changed_pairs", "observed_flip_families",
                  "unordered_groups_with_masks", "ordered_families_with_masks"):
            self.assertEqual(r[k], {"pass": 0, "total": 1})

    def test_mask_not_observed(self):
        q = tool.Case(6, 7, 3)
        r = tool.evaluate({q: 4}, {q.key: q.solution()})
        self.assertEqual(r["observed_flip_families"]["total"], 0)
        self.assertEqual(r["changed_pairs"], {"pass": 0, "total": 1})
        self.assertEqual(r["source_rows"]["pass"], 1)

    def test_reference_controls(self):
        for name, rows, weight, correct, changes, extra in [
            ("dev", 170, 1175, 1111, 41, 0),
            ("reference", 626, 22347, 22152, 136, 4),
        ]:
            w = tool.panel(self.obs, name)
            result = tool.controls(self.obs, w, name)
            base = result["endpoints"]
            self.assertEqual(base["source_rows"], {"pass": rows - changes, "total": rows})
            self.assertEqual(base["weighted_source_rows"], {"pass": correct, "total": weight})
            self.assertEqual(base["changed_pairs"], {"pass": 0, "total": changes})
            self.assertEqual(result["weighted_sensitivity"]["sum_changes_bound"], extra)

    def test_in_memory_types(self):
        q = tool.Case(0, 0, 0)
        for ans in ([False, False], [0, 0.0], (0, 0), [0, -1]):
            values = {q.key: ans}
            for function, panel in ((tool.evaluate, {q: 1}),
                                    (tool.score_challenge, {q.key: q})):
                score = function(panel, values)
                self.assertEqual(score["invalid"], 1)
                self.assertEqual(score["questions"], {"pass": 0, "total": 1})

    def test_below_growth(self):
        for name, n in (("practice", 255), ("reference", 8), ("dev", 3)):
            c = tool.controls(self.obs, tool.panel(self.obs, name), name)
            self.assertEqual(c["literal_positive"]["positive_below_growth"], {"pass": 0, "total": n})
            self.assertEqual(c["minimum"]["positive_below_growth"]["pass"], n)

    def test_challenge(self):
        expected = {"reference": (76, 11, 169), "dev": (22, 2, 78)}
        training = {(q.end - q.start, q.floor) for q in tool.synthetic(self.obs)}
        for name, (size, base, total) in expected.items():
            orig = tool.panel(self.obs, name)
            other = "dev" if name == "reference" else "reference"
            barred = set(training)
            for q in tool.panel(self.obs, other):
                barred.update([(q.end - q.start, q.floor), (q.end - q.start, 0)])
            unique = {}
            seen = set()
            for q in orig:
                shape = (q.end - q.start, q.floor)
                seen.add(shape)
                if shape not in barred:
                    unique[shape] = min(q.key, unique.get(shape, q.key))
            self.assertEqual(len(seen), total)
            held = tool.challenge(self.obs, name)
            self.assertEqual(set(held), set(unique.values()))
            self.assertEqual(len(held), size)
            self.assertTrue(set(held.values()) <= set(orig))
            self.assertEqual(tool.score_challenge(held, {})["missing"], size)
            values = {k: q.masked().solution() for k, q in held.items()}
            self.assertEqual(tool.score_challenge(held, values)["questions"]["pass"], base)
            with self.assertRaises(ValueError):
                tool.score_challenge(held, {"other": [0, 0]})
        with self.assertRaises(ValueError):
            tool.challenge(self.obs, "practice")

    def test_cli(self):
        def run(*args):
            result = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8",
                                     str(HERE / "tool.py"), *args],
                                    check=True, stdout=subprocess.PIPE, timeout=30)
            return result.stdout

        self.assertEqual(run("training"), (HERE / "train.jsonl").read_bytes())
        emitted = [json.loads(x) for x in run("questions").splitlines()]
        self.assertEqual(emitted, [q.prompt() for q in self.items.values()])
        challenge = [json.loads(x) for x in run("questions", "--challenge").splitlines()]
        self.assertEqual(len(challenge), 22)
        self.assertEqual({q["id"] for q in challenge}, set(tool.challenge(self.obs, "dev")))
        examples = [json.loads(x) for x in run("examples").splitlines()]
        labels = [json.loads(x) for x in run("training").splitlines()]
        self.assertEqual(len(examples), 2048)
        self.assertEqual([e["answer"] for e in examples], [e["answer"] for e in labels])


if __name__ == "__main__":
    unittest.main()
