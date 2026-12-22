"""Exact arithmetic, counterfactual coverage, and the prediction interface."""

from collections import Counter
from dataclasses import replace
import hashlib
import io
import itertools
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import audit
import build
import score


class Arithmetic(unittest.TestCase):
    def test_tangent_oblique_and_degenerate(self):
        self.assertTrue(build.clear((0, 0), (10, 0), (4, 4)))
        self.assertFalse(build.clear((0, 0), (10, 0), (3, -3)))
        self.assertTrue(build.clear((0, 0), (0, 0), (4, 0)))
        self.assertFalse(build.clear((0, 0), (0, 0), (1, 0)))
        self.assertFalse(build.clear((-10, -10), (10, 10), (5, 6)))
        self.assertTrue(build.clear((-10, -10), (10, 10), (3, 9)))

    def test_exact_comparison_across_short_lattice_segments(self):
        for x, z, i, j in itertools.product(range(-3, 4), range(-3, 4), range(-6, 7), range(-6, 7)):
            args = ((0, 0), (x, z), (i, j))
            self.assertEqual(build.clear(*args), audit.segment_sign(*args) >= 0)

    def test_terminal_boundary(self):
        self.assertTrue(build.qualifies((0, 0), [(6, 0), (20, 0)], [(-4, 0)]))
        self.assertFalse(build.qualifies((0, 0), [(6, 0), (19, 0)], [(-4, 0)]))
        self.assertFalse(build.qualifies((0, 0), [(6, 0), (30, 0)], [(3, 1)]))
        with self.assertRaises(ValueError):
            build.qualifies((0, 0), [(4, 0)], [(5, 2)], "unrecognized")


class Corpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build.build()
        cls.rows = cls.data["dev"]
        cls.work = score.tasks(cls.rows)

    def test_membership_and_balance(self):
        ids = set()
        poses = set()
        for split, n in [("train", 512), ("dev", 128)]:
            rows = self.data[split]
            data = b"".join(build.encode(r) + b"\n" for r in rows)
            self.assertEqual(hashlib.sha256(data).hexdigest(), score.PINS[split])
            self.assertEqual(len(rows), n)
            for row in rows:
                self.assertEqual(set(row["answers"]), set(build.LABELS))
                ids.add(row["family"])
                poses.add(build.canonical(row["origin"], row["routes"]))
                audit.check_family(row)
        self.assertEqual((len(ids), len(poses)), (640, 640))

    def test_fixed_endpoints_hide_different_paths(self):
        for split, rows in self.data.items():
            pairs = {}
            for row in rows:
                if len(row["routes"][0]) != 4:
                    continue
                fixed = [row["origin"], row["near"], row["far"], [path[-1] for path in row["routes"]]]
                pairs.setdefault(build.encode(fixed), []).append(row)
            self.assertEqual(len(pairs), len(rows) // 4, split)
            for a, b in pairs.values():
                self.assertNotEqual(a["routes"], b["routes"])
                self.assertEqual([score.SWAP[k] for k in a["answers"]], b["answers"])

    def test_mirrors_rotation_translation_and_order(self):
        for row in self.rows:
            signature = build.canonical(row["origin"], row["routes"])
            for turn in range(8):
                def move(p):
                    x, z = build.pose(p, turn)
                    return [x + 3, z - 7]

                other = {
                    "origin": move(row["origin"]), "near": move(row["near"]),
                    "routes": [[move(p) for p in route] for route in reversed(row["routes"])],
                }
                self.assertEqual(signature, build.canonical(other["origin"], other["routes"]))
                answers = [build.answer(other, move(p)) for p in row["far"]]
                self.assertEqual(answers, [score.SWAP[k] for k in row["answers"]])

    def test_questions_have_no_metadata(self):
        work = self.work
        self.assertEqual(len(work), 1024)
        self.assertEqual(len({t.question for t in work}), 1024)
        self.assertEqual(Counter(t.gold for t in work), dict.fromkeys(build.LABELS, 256))
        for t in work:
            self.assertEqual(set(t.render()), {"id", "system", "question"})
            self.assertNotIn(t.family, t.question)
            self.assertEqual(t.render(True)["answer"], t.gold)
            self.assertEqual(t.render()["id"], replace(t, gold="A").render()["id"])

    def test_labels_do_not_change_query_identity(self):
        original = self.rows[0]
        changed = dict(original, answers=["A"] * 4, family="f" * 16)
        self.assertEqual([t.render() for t in score.tasks([original])],
                         [t.render() for t in score.tasks([changed])])

    def test_controls(self):
        for method, hits, families in [
            ("nearest", 128, 0), ("end", 320, 64), ("vertices", 320, 64),
            ("segments", 320, 64), ("full", 512, 128),
        ]:
            p = score.control(self.rows, self.work, method)
            r = score.metrics(self.work, p)
            self.assertEqual(r["fully_correct_families"], families)
            self.assertEqual(r["twice_correct_states"], hits)
            self.assertEqual(r["order_consistent_pairs"], 512)
            self.assertEqual(r["correct"], 2 * hits)

    def test_one_order_only_does_not_complete_a_state(self):
        pred = {t.uid: t.gold for t in self.work if not t.reversed_order}
        r = score.metrics(self.work, pred)
        self.assertEqual((r["correct"], r["missing"]), (512, 512))
        self.assertEqual(r["fully_answered_pairs"], 0)
        self.assertEqual(r["twice_correct_states"], 0)
        self.assertEqual(r["fully_correct_families"], 0)

    def test_constant_a_is_not_order_consistent(self):
        out = score.metrics(self.work, dict.fromkeys((t.uid for t in self.work), "A"))
        self.assertEqual(out["correct"], 256)
        self.assertEqual(out["order_consistent_pairs"], 0)

    def test_parse_missing_and_invalid_are_counted(self):
        vals = ["A", " A", True, 1, None, [], {}, "a", "BA", "A\n"]
        buf = io.BytesIO(b"".join(
            build.encode({"id": t.uid, "answer": v}) + b"\n"
            for t, v in zip(self.work, vals)
        ))
        r = score.metrics(self.work, score.predictions(buf, self.work))
        self.assertEqual((r["valid"], r["invalid"], r["missing"]), (1, len(vals)-1, 1024-len(vals)))
        self.assertEqual(score.metrics(self.work, {})["missing"], 1024)

    def test_ambiguous_or_unknown_inputs_stop(self):
        uid = self.work[0].uid.encode()
        valid = b'{"id":"' + uid + b'","answer":"AB"}\n'
        cases = [
            valid + valid, b"[]\n", b"{}\n", b"\n", b"\xff", b"{",
            valid.replace(uid, b"outside"),
            valid.replace(b'"AB"', b'NaN'),
            valid.replace(b'"AB"', b'"AB","answer":"B"'),
            valid.replace(b'"AB"', b'"AB","other":4'),
        ]
        for value in cases:
            with self.subTest(value=value), self.assertRaises(ValueError):
                score.predictions(io.BytesIO(value), self.work)

    def test_duplicate_questions_rejected(self):
        with self.assertRaises(ValueError):
            score.tasks([self.rows[0], self.rows[0]])
        with self.assertRaises(ValueError):
            score.metrics(self.work[:-1], {})
        with self.assertRaises(ValueError):
            score.metrics(self.work, {"missing": "A"})


if __name__ == "__main__":
    unittest.main()
