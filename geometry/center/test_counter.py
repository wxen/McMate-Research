"""只生成内存合成样本。分数区间法不依赖审计器的分离轴或设计命中表。"""
from __future__ import annotations

import sys
import unittest
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit import REFLECTIONS, audit, check_group, intersects, solve, transform
from compare import paired_counts
from counter import CELLS, SIZE, content_key, groups, observations

EXPECTED = "7699c0f320f19274e991f47ac3cd64b652a94a38b4f4421ef3eff6288226cd9d"


def interval(point, box):
    low, high = Fraction(0), Fraction(1)
    for i, step in enumerate(point):
        left, right = box[i], box[i+3]
        if not step:
            if not left <= 0 <= right:
                return None
            continue
        a, b = sorted((Fraction(left, step), Fraction(right, step)))
        low, high = max(low, a), min(high, b)
        if low > high:
            return None
    return low, high


def reference(scene):
    n, f, h, v = scene.camera
    x, y, z, dx, dy = scene.marker
    if not n <= z <= f:
        raise AssertionError("深度出界")
    points = [(x+i*dx, y+j*dy, z) for i, j in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1))]
    hits = [set() for _ in scene.boxes]
    clear, blocked = 0, set()
    for name, pt in zip("OLRDU", points):
        if abs(Fraction(pt[0], z)) > Fraction(h, 16) or abs(Fraction(pt[1], z)) > Fraction(v, 16):
            raise AssertionError("标记超出视锥")
        for j, box in enumerate(scene.boxes):
            segment = interval(pt, box)
            if segment is None:
                continue
            t = sum(segment)/2
            if not all(box[i] < t*pt[i] < box[i+3] for i in range(3)):
                raise AssertionError("实际命中只接触边界")
            hits[j].add(name)
            blocked.add(name)
        clear += name not in blocked
    pos = Fraction(16*x, z*h)
    label = "C" if abs(pos) <= Fraction(1, 3) else ("L" if pos < 0 else "R")
    return (label if clear >= 3 else "N"), blocked, tuple(hits)


class GeometryTests(unittest.TestCase):
    def test_full_audit(self):
        report = audit()
        self.assertEqual(report["groups"], 432)
        self.assertEqual(report["observations"], 1728)
        self.assertEqual(report["checks"], 41472)
        self.assertEqual(report["labels"], {"L": 288, "C": 288, "R": 288, "N": 864})
        self.assertEqual(report["subset_counts"],
                         {(2, True): 36, (2, False): 24, (3, True): 24, (3, False): 36})
        self.assertEqual(report["digest"], EXPECTED)

    def test_rational_recompute(self):
        # 全部原样和三种镜像。每次同时比较标签、遮挡点集、逐盒命中。
        checked = 0
        for g in groups():
            for scene in g.scenes:
                for signs in REFLECTIONS:
                    view = transform(scene, signs, (0, 1, 2))
                    self.assertEqual(reference(view), solve(view))
                    checked += 1
        self.assertEqual(checked, 6912)

    def test_closed_contacts_and_misses(self):
        box = (1, -1, 3, 2, 1, 4)
        for p, expected in (((1, 0, 4), True), ((0, 0, 4), False), ((1, 0, 2), False),
                            ((2, 0, 8), True), ((3, 0, 4), False), ((-1, 0, 4), False)):
            self.assertEqual(intersects(p, box), expected)
            self.assertEqual(interval(p, box) is not None, expected)

    def test_reject_bad_cell_and_nuisance_change(self):
        group = next(groups())
        first, second, *rest = group.scenes
        # 标签相同但丢失了中央切换。
        with self.assertRaisesRegex(ValueError, "中央"):
            check_group(replace(group, scenes=(second, second, *rest)))
        # 在单格改变固定盒的宽度，即使标签和全部命中集合不变也应拒绝。
        boxes = list(first.boxes)
        j = group.order.index(0)
        b = boxes[j]
        boxes[j] = (b[0]-1, *b[1:])
        changed = replace(first, boxes=tuple(boxes))
        self.assertEqual(solve(changed), solve(first))
        with self.assertRaisesRegex(ValueError, "其他盒子"):
            check_group(replace(group, scenes=(changed, second, *rest)))

    def test_no_metadata_or_shared_lists(self):
        previous, seen = b"", set()
        for row in observations():
            self.assertEqual(set(row), {"camera", "marker", "boxes"})
            self.assertEqual([len(row[x]) for x in ("camera", "marker", "boxes")], [4, 5, 3])
            for seq in (row["camera"], row["marker"], *row["boxes"]):
                self.assertIs(type(seq), list)
                self.assertTrue(all(type(x) is int for x in seq))
            key = content_key(row)
            self.assertGreater(key, previous)
            previous = key
            seen.add(key)
        self.assertEqual(len(seen), 4*SIZE)
        first = next(observations())
        first["boxes"][0].clear()
        self.assertEqual(len(next(observations())["boxes"][0]), 6)


def synthetic(mode):
    # 故意按组内倒序给测试结果，检查计数不使用输入次序猜测配对。
    for group in groups():
        for count, center in reversed(CELLS):
            scene = group.at(count, center)
            if mode == "correct":
                label = solve(scene)[0]
            elif mode == "center":
                label = "N" if center else group.lane
            else:
                label = "N"
            yield scene.public(), label


class ComparisonTests(unittest.TestCase):
    def test_perfect_pairs(self):
        report = paired_counts(synthetic("correct"))
        for view, row in report.items():
            n = SIZE if view == "all" else SIZE//3
            self.assertEqual(row["groups"], n)
            for metric in ("all_four", "same_2", "same_3", "count_pair_off", "count_pair_on"):
                self.assertEqual(row[metric], n)
            self.assertEqual(row["enter_N_2"] + row["exit_N_3"], 0)

    def test_constant_vs_center_shortcut(self):
        fixed = paired_counts(synthetic("constant"))["all"]
        central = paired_counts(synthetic("center"))["all"]
        for row in (fixed, central):
            hits = sum(row[f"{s}_correct_{k}"] for s in ("off", "on") for k in (2, 3))
            self.assertEqual(hits, 2*SIZE)
            self.assertEqual(row["all_four"], 0)
        for k in (2, 3):
            self.assertEqual(fixed[f"same_{k}"], SIZE)
            self.assertEqual(central[f"same_{k}"], 0)
            self.assertEqual(central[f"enter_N_{k}"], SIZE)
            self.assertEqual(central[f"exit_N_{k}"], 0)

    def test_missing_repeated_unknown_or_invalid(self):
        sample = next(observations())
        for bad in ([], [(sample, "N")]*2, [({}, "N")], [(sample, "?")]):
            with self.assertRaises(ValueError):
                paired_counts(bad)


if __name__ == "__main__":
    unittest.main()
