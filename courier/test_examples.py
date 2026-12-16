"""Check all 768 paired training problems and four printed layouts, offline."""

from copy import deepcopy
from collections import Counter
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("local_examples", Path(__file__).with_name("examples.py"))
ex = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ex)


class RenderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(ex.families())

    def test_restore_by_proposal(self):
        self.assertEqual(len(self.rows), 768)
        all_text = set()
        positions = [Counter() for _ in range(4)]
        for f in self.rows:
            for side in (0, 1):
                winner = f["gold"][side]
                group = ex.group(f, side)
                self.assertEqual(group["target"], winner)
                singles = group["prompts"]
                self.assertEqual(len(singles), 4)
                all_text.update(singles)
                for layout in range(4):
                    sample = ex.menu(f, side, layout)
                    positions[layout][sample["target"]] += 1
                    lines = sample["prompt"].splitlines()
                    self.assertEqual(len(lines), 8)
                    self.assertCountEqual([s[0] for s in lines[3:7]], "ABCD")
                    self.assertCountEqual([s[2:] for s in lines[3:7]], [s.splitlines()[3] for s in singles])
                    by_letter = {line[0]: line[2:] for line in lines[3:7]}
                    correct = by_letter[sample["target"]]
                    self.assertTrue(correct.startswith(f["menu"][winner]["proposal"] + "，"))
                    self.assertEqual(correct, singles[winner].splitlines()[3])
                    all_text.add(sample["prompt"])
        self.assertEqual(len(all_text), 12288)
        for column in positions:
            self.assertEqual(column, dict.fromkeys("ABCD", 384))

    def test_one_state_in_view(self):
        for f in self.rows:
            for side in (0, 1):
                hidden = deepcopy(f)
                hidden["states"][1 - side] = None
                hidden.pop("axis")
                hidden["gold"][side] ^= 1
                self.assertEqual(ex.group(f, side)["prompts"], ex.group(hidden, side)["prompts"])
                for layout in range(4):
                    before = ex.menu(f, side, layout)
                    after = ex.menu(hidden, side, layout)
                    self.assertEqual(before["prompt"], after["prompt"])
                    self.assertNotEqual(before["target"], after["target"])

    def test_shared_choices(self):
        for f in self.rows:
            a, b = (ex.group(f, side) for side in (0, 1))
            self.assertNotEqual(a["target"], b["target"])
            for left, right in zip(a["prompts"], b["prompts"], strict=True):
                self.assertEqual([1], [i for i, pair in enumerate(zip(
                    left.splitlines(), right.splitlines(), strict=True
                )) if pair[0] != pair[1]])

    def test_invalid_layout(self):
        for bad in (True, None, -1, 4, 1.0):
            with self.assertRaises(ValueError):
                ex.menu(self.rows[0], 0, bad)


if __name__ == "__main__":
    unittest.main()
