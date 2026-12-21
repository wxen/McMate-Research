"""Offline validation, order reversal and shortcut checks for Footing."""
import copy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tool


class Footing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = tool.read_cases()
        cls.tasks = tool.questions(cls.rows)
        cls.expected = {k: v for k, _, _, v in cls.tasks}
        cls.key = cls.tasks[0][0]

    def predict(self, raw):
        return tool.read_predictions(BytesIO(raw), set(self.expected))

    def test_counts(self):
        self.assertEqual(len(self.rows), 132)
        self.assertEqual(len(self.tasks), 59)
        self.assertEqual(sum(len(m) for _, m, _, _ in self.tasks), 264)

    def test_content_addresses(self):
        for k, _, prompt, _ in self.tasks:
            self.assertEqual(sha256(prompt.encode()).hexdigest()[:20], k)
            self.assertNotIn("variant", prompt)
            self.assertNotIn("reference", prompt)

    def test_totals(self):
        overview = tool.summary(self.rows)
        all_rows = overview["all"]
        self.assertEqual(all_rows["prefer"], {"reference": 6, "variant": 58, "tie": 68})
        for side, returns, downs, hurts, support in (("reference", 0, 52, 75, 4), ("variant", 52, 8, 26, 0)):
            row = all_rows[side]
            self.assertEqual((row["returned"], row["descent"], row["hurt"], row["support_lost"]),
                             (returns, downs, hurts, support))
            self.assertEqual(row["support_observed"], 108)

    def test_reference_score(self):
        raw = b"".join(tool.line({"id": k, "answer": v}) for k, v in self.expected.items())
        got = tool.score(self.tasks, self.predict(raw))
        self.assertEqual((got["exact"], got["paired"], got["swaps_correct"]), (59, 132, 23))
        self.assertEqual(got["paired_by_series"], tool.SERIES)

    def test_empty(self):
        result = tool.score(self.tasks, self.predict(b""))
        self.assertEqual((result["submitted"], result["exact"], result["paired"]), (0, 0, 0))

    def test_partial(self):
        result = tool.score(self.tasks, {self.key: self.expected[self.key]})
        self.assertEqual(result["exact"], 1)
        self.assertEqual(result["swaps_correct"], 0)
        self.assertEqual(result["questions"], 59)

    def test_reversal(self):
        mirror = {"left": "right", "right": "left"}
        groups = tool.groups(self.tasks)
        self.assertEqual(sum(v["reference"] == v["variant"] for v in groups.values()), 63)
        for g in groups.values():
            a, b = (self.expected[g[k]] for k in tool.ARMS)
            for field in ("descent", "lost_support", "returned", "prefer"):
                self.assertEqual(b[field], mirror.get(a[field], a[field]))
            self.assertEqual(a["left_time"], b["right_time"])
            self.assertEqual(a["right_time"], b["left_time"])

    def test_membership(self):
        self.assertEqual(tool.questions(list(reversed(self.rows)))[0][0], self.key)
        self.assertEqual(tool.groups(self.tasks), tool.groups(tool.questions(list(reversed(self.rows)))))
        with self.assertRaises(ValueError):
            tool.groups(self.tasks + [self.tasks[0]])

    def test_zero(self):
        self.assertEqual(tool.timing({"hurt": 0, "removed": 0}), "same")
        self.assertEqual(tool.timing({"hurt": 0, "removed": 1}), "before")
        self.assertEqual(tool.timing({"hurt": 1, "removed": 0}), "after")

    def test_absence(self):
        self.assertEqual(tool.timing({"hurt": 1, "removed": None}), "unknown")
        self.assertEqual(tool.timing({"hurt": None, "removed": None}), "no_loss")

    def test_fire_window(self):
        for r in self.rows:
            if r["settings"]["series"] != "shield":
                continue
            self.assertEqual(tool.answer(r["reference"], r["variant"])["lost_support"], "unknown")
            for arm in tool.ARMS:
                e = r[arm]["events"]
                self.assertLessEqual(e["blocking"], e["removed"])
                if e["hurt"] is not None:
                    self.assertLess(e["removed"], e["hurt"])
                    self.assertLessEqual(e["lane_fire"], e["hurt"])

    def test_descent_shortcut(self):
        errors = sum(trace["events"]["descent"] is not None and trace.get("support_lost") is False
                     for r in self.rows for trace in (r["reference"], r["variant"]))
        self.assertEqual(errors, 56)

    def test_fixed_preference(self):
        for choice, expected in (("left", 20), ("right", 20), ("tie", 19)):
            preds = {k: dict(v, prefer=choice) for k, v in self.expected.items()}
            self.assertEqual(tool.score(self.tasks, preds)["exact"], expected)

    def test_lexicographic(self):
        a, b = copy.deepcopy(self.rows[0]["reference"]), copy.deepcopy(self.rows[0]["variant"])
        a["events"]["descent"] = 0
        b["min_hp_millionths"] = 1
        b["events"]["hurt"] = 0
        self.assertEqual(tool.answer(a, b)["prefer"], "right")

    def mutate(self, change):
        rows = copy.deepcopy(self.rows)
        change(rows)
        with self.assertRaises(ValueError):
            tool.verify(rows)

    def test_duplicate_record(self):
        self.mutate(lambda rows: rows.__setitem__(1, rows[0]))

    def test_missing_record(self):
        self.mutate(lambda rows: rows.pop())

    def test_invalid_time(self):
        for value in (-1, 41, True, 1.5):
            self.mutate(lambda rows: rows[0]["variant"]["events"].update(removed=value))

    def test_no_false_health(self):
        self.mutate(lambda rows: rows[0]["variant"].update(min_hp_millionths=18_000_000))

    def test_extra_metadata(self):
        self.mutate(lambda rows: rows[0].update(private_note="unused"))

    def test_bad_setup(self):
        self.mutate(lambda rows: rows[-1]["settings"].update(start_speed_milli=0))

    def test_duplicate_answer(self):
        row = tool.line({"id": self.key, "answer": self.expected[self.key]})
        self.assertRaises(ValueError, self.predict, row + row)

    def test_duplicate_field(self):
        self.assertRaises(ValueError, tool.parse, b'{"x":1,"x":1}')

    def test_bad_values(self):
        for v in (None, [], 0, True, "either"):
            row = {"id": self.key, "answer": dict(self.expected[self.key], returned=v)}
            self.assertRaises(ValueError, self.predict, tool.line(row))

    def test_extra_fields(self):
        obj = dict(self.expected[self.key], score=1)
        self.assertRaises(ValueError, self.predict, tool.line({"id": self.key, "answer": obj}))

    def test_unknown_id(self):
        self.assertRaises(ValueError, self.predict, tool.line({"id": "other", "answer": self.expected[self.key]}))

    def test_malformed(self):
        for row in (b"\xff", b"{}", b"\n", b'{"id": NaN}', b" " * 8192, b"null"):
            self.assertRaises(ValueError, self.predict, row)


if __name__ == "__main__":
    unittest.main()
