"""从 geometry 目录运行，两个包都按顶层名称导入。"""

from hashlib import sha256
from itertools import permutations, repeat
import json
import unittest
from unittest.mock import patch

import ray_equiv
import ray_pairs
from ray_pairs import Observation, project, trace

from ray_equiv import VIEWS, iter_observations, score, score_ordered
from ray_equiv import _schedule, scoring
from ray_equiv._geometry import decide, transform
from ray_equiv.example import absolute_template, witness


class GeometryTests(unittest.TestCase):
    def test_eight_distinct_views(self):
        self.assertEqual(ray_equiv.__name__, "ray_equiv")
        self.assertEqual(ray_pairs.__name__, "ray_pairs")
        obs = Observation((2, 100, 12, 14), (-8, 7, 40, 6, 3),
                          ((-7, 1, 4, 2, 5, 8), (1, -3, 10, 2, 1, 12), (4, 3, 60, 8, 5, 80)))
        views = [transform(obs, i) for i in range(len(VIEWS))]
        for invalid in (-1, True, len(VIEWS)):
            with self.assertRaises(ValueError):
                transform(obs, invalid)
        self.assertEqual(len(views), 8)
        self.assertEqual(len(set(views)), 8)
        self.assertEqual(views[0], obs)
        self.assertEqual(views[1].marker, (8, 7, 40, 6, 3))
        self.assertEqual(views[1].boxes[0], (-2, 1, 4, 7, 5, 8))
        self.assertEqual(transform(views[1], 1), obs)
        self.assertEqual(views[2].camera, (4, 200, 12, 14))
        self.assertEqual(views[2].marker, (-16, 14, 80, 12, 6))
        self.assertEqual(views[2].boxes[0], (-14, 2, 8, 4, 10, 16))
        orders = [views[0].boxes] + [item.boxes for item in views[3:]]
        self.assertEqual(orders, list(permutations(obs.boxes)))

    def test_closed_boundaries_and_zero_components(self):
        back = ((1, 0, 130, 3, 1, 140), (2, 3, 160, 8, 5, 180))
        for x, z, near, label in ((0, 96, 96, "N"), (0, 96, 97, "C"),
                                   (-32, 96, 97, "C"), (32, 96, 97, "C"),
                                   (33, 96, 97, "R"), (-33, 96, 97, "L"),
                                   (0, 0, 96, "N"), (0, -1, 96, "N")):
            obs = Observation((1, 200, 16, 16), (x, 0, z, 12, 8),
                              ((-15, -10, near, 15, 10, 104), *back))
            self.assertEqual(decide(obs)[0], label)
            for solver in (trace, project):
                actual = solver(obs)
                self.assertEqual(decide(obs), (actual.label, actual.states))

    def test_scale_witness(self):
        a, b = witness()
        for obs in (a, b):
            self.assertEqual(decide(obs), ("C", "+++++"))
            self.assertEqual(project(obs).states, "+++++")
        self.assertEqual((absolute_template(a), absolute_template(b)), ("C", "N"))


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ray_pairs.get_shard("train", 0)

    def test_reject_invalid_envelopes(self):
        for split in ("dev", "", 0, True, None):
            with self.subTest(split=split), self.assertRaises(ValueError):
                score(split, iter(()))
        for unstreamed in ("L", [(0, "C")], None):
            with self.assertRaises(TypeError):
                score("train", unstreamed)
        with self.assertRaises(TypeError):
            score_ordered("train", "LCRN")
        with patch.object(_schedule, "get_shard", return_value=self.data):
            for invalid in ("L", (0,), [0, "L"], (0, "L", "extra"), (True, "C"), (0.0, "L"),
                            (0, "X"), (0, "LC"), (0, "l"), (0, True), (0, b"L"), (0, "N\n")):
                with self.subTest(item=invalid), self.assertRaises(ValueError):
                    score("train", iter((invalid,)))

    def test_repeat_gap_reorder_and_truncation(self):
        with patch.object(_schedule, "get_shard", return_value=self.data):
            for stream in ([(0, "L"), (0, "C")], [(0, "L"), (2, "C")],
                           [(1, "N"), (0, "N")], [(-1, "L")]):
                with self.subTest(stream=stream), self.assertRaisesRegex(ValueError, "行号"):
                    score("train", iter(stream))
            with self.assertRaisesRegex(ValueError, "缺少第 2 行"):
                score_ordered("train", iter(["C", "C"]))

    def test_reject_extra_even_for_infinite_stream(self):
        # 最多额外探测一次，不会把迭代器物化成列表。
        def infinite():
            i = 0
            while True:
                self.assertLessEqual(i, 4608)
                yield i, "C"
                i += 1

        with self.assertRaisesRegex(ValueError, "多余"):
            score("holdout", infinite())

    def test_reject_altered_bundle_before_consuming_answers(self):
        for name in self.data:
            bad = dict(self.data)
            bad[name] = bad[name] + b" "
            stream = iter([(0, "L")])
            with patch.object(_schedule, "get_shard", return_value=bad):
                with self.assertRaises(ValueError):
                    score("train", stream)
            self.assertEqual(next(stream), (0, "L"))
        with patch.object(_schedule, "get_shard", return_value=self.data):
            with self.assertRaisesRegex(ValueError, "清单"):
                score("holdout", iter(()))
            with patch.object(scoring, "decide", return_value=("C", "+++++")):
                with self.assertRaisesRegex(ValueError, "独立判定"):
                    score("train", iter(()))

    def test_reject_duplicate_or_missing_view(self):
        a, _ = witness()
        with self.assertRaisesRegex(ValueError, "重复"):
            next(_schedule._schedule([a, a], set()))
        with patch.object(_schedule, "get_shard", return_value=self.data):
            with patch.object(scoring, "_schedule", return_value=iter(())):
                with self.assertRaisesRegex(ValueError, "不完整"):
                    score("train", iter(()))
        with self.assertRaisesRegex(ValueError, "变换"):
            scoring._verify_view(a, 2, ("C", "-++++"))


class EndToEndTests(unittest.TestCase):
    def test_stream_order_and_perfect_scores(self):
        cases = (
            ("train", 9216, "e3fb8b03165540da2d1b6b8719c718f7fe43b1efa8d800e138412d457283cbb7"),
            ("holdout", 4608, "2875d15192f84195a1d63ac9ecb619fc0211af06c73c962b9599fc7d36389043"),
        )
        for split, size, expected in cases:
            digest = sha256()

            def answers():
                for i, obs in enumerate(iter_observations(split)):
                    self.assertIs(type(obs), Observation)
                    doc = obs.public()
                    self.assertEqual(set(doc), {"camera", "marker", "boxes"})
                    raw = json.dumps(doc, sort_keys=True, separators=(",", ":")) + "\n"
                    digest.update(sha256(raw.encode("ascii")).digest())
                    yield i, trace(obs).label

            result = score(split, answers())
            self.assertEqual(digest.hexdigest(), expected)
            self.assertEqual(result["predictions"], size)
            self.assertEqual(tuple(result["views"]), VIEWS)
            for item in (*result["views"].values(), result["box_orders"], result["all_views"]):
                self.assertEqual(item["correct"], size//8)
                self.assertEqual(item["both_correct"], size//16)
                self.assertEqual(item["macro_pair_rate"], 1)
            self.assertEqual(result["comparisons"]["matches"], 7*size//8)
            self.assertEqual(result["all_views"]["equivariance"], 1)

    def test_equivariance_without_correctness(self):
        result = score_ordered("train", repeat("C", 9216))
        joint = result["all_views"]
        self.assertEqual(joint["equivariance"], 1)
        self.assertEqual(joint["row_rate"], 0.25)
        self.assertEqual(joint["both_correct"], 0)
        self.assertEqual(result["comparisons"]["rate"], 1)
        self.assertNotIn("equivariance", result["views"]["original"])

    def test_mirror_requires_label_swap(self):
        result = score_ordered("holdout", repeat("L", 4608))
        self.assertEqual(result["views"]["mirror"]["equivariance"], 0)
        self.assertEqual(result["all_views"]["equivariance"], 0)
        self.assertEqual(result["box_orders"]["equivariance"], 1)
        self.assertEqual(result["comparisons"]["rate"], 6/7)

    def test_distinct_pair_failures_are_intersected(self):
        # 在两个不同的对上各错一个不同视图，逐视图最低分会高估联合成绩。
        data = ray_pairs.get_shard("holdout", 0)
        failures = set()
        first = None
        for raw, info in zip(data["observations.jsonl"].splitlines(),
                             data["pairs.jsonl"].splitlines(), strict=True):
            pair = json.loads(info)["pair"]
            if pair == first:
                continue
            obs = Observation.parse(json.loads(raw))
            if first is None:
                failures.add(transform(obs, 1))
                first = pair
            else:
                failures.add(transform(obs, 2))
                break

        def labels():
            for obs in iter_observations("holdout"):
                label = trace(obs).label
                if obs in failures:
                    label = "C" if label == "N" else "N"
                yield label

        result = score_ordered("holdout", labels())
        self.assertEqual(result["box_orders"]["both_correct"], 288)
        for name in ("mirror", "scale2"):
            self.assertEqual(result["views"][name]["both_correct"], 287)
        self.assertEqual(result["all_views"]["correct"], 574)
        self.assertEqual(result["all_views"]["both_correct"], 286)
        self.assertEqual(result["all_views"]["equivariant_rows"], 574)
        self.assertEqual(result["comparisons"]["matches"], 4030)

    def test_absolute_template_and_macro(self):
        result = score_ordered("holdout", map(absolute_template, iter_observations("holdout")))
        self.assertEqual(result["views"]["original"]["both_correct"], 288)
        scaled = result["views"]["scale2"]
        self.assertEqual((scaled["correct"], scaled["both_correct"]), (281, 87))
        self.assertEqual(result["box_orders"]["both_correct"], 288)
        joint = result["all_views"]
        self.assertEqual((joint["correct"], joint["both_correct"]), (281, 87))
        by_task = {k: v["both_correct"] for k, v in joint["by_task"].items()}
        self.assertEqual(by_task, {"direction": 37, "depth": 26, "union": 0, "border": 24})
        self.assertEqual(joint["pair_rate"], 87/288)
        self.assertAlmostEqual(joint["macro_pair_rate"], (37/144 + 26/48 + 0 + 24/48)/4)
        self.assertEqual(joint["equivariance"], 281/576)
        self.assertEqual(result["comparisons"]["matches"], 6*576+281)


if __name__ == "__main__":
    unittest.main()
