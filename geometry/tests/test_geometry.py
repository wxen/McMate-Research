"""独立手算例、对称性与随机交叉检查。"""
from dataclasses import replace
from random import Random
import unittest
from unittest.mock import patch

from ray_pairs import Observation, Decision, project, trace
from ray_pairs.audit import certify, folded_key
from ray_pairs.design import Pair


class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.air = Observation((1, 200, 16, 16), (0, 0, 96, 12, 8),
                               ((3, 4, 120, 7, 6, 121), (-8, 5, 106, 7, 8, 127),
                                (8, 1, 125, 9, 6, 152)))

    def expect(self, obs, label, states):
        for solver in (project, trace):
            self.assertEqual(solver(obs), Decision(label, states))

    def test_direction_and_border(self):
        for x, label in [(-33, "L"), (-32, "C"), (0, "C"), (32, "C"), (33, "R")]:
            self.expect(replace(self.air, marker=(x, 0, 96, 12, 8)), label, "+++++")
        end = replace(self.air, marker=(84, 0, 96, 12, 8))
        self.expect(end, "R", "+++++")
        self.expect(replace(end, camera=(1, 200, 15, 16)), "R", "++*++")
        for z in (-8, 0, 201):
            self.expect(replace(self.air, marker=(0, 0, z, 12, 8)), "N", "*****")

    def test_depth_contact(self):
        for z, label, states in ((96, "N", "-----"), (97, "C", "+++++")):
            box = (-15, -10, z, 15, 10, 104)
            self.expect(replace(self.air, boxes=(box, *self.air.boxes[1:])), label, states)

    def test_tangent_and_zero_components(self):
        box = (5, -1, 48, 6, 1, 50)
        self.expect(replace(self.air, boxes=(box, *self.air.boxes[1:])), "C", "++-++")
        self.expect(replace(self.air, boxes=((0, 0, 40, 1, 1, 41), *self.air.boxes[1:])),
                    "C", "-++++")

    def test_equal_unsigned_offsets(self):
        fixed = ((2, -1, 23, 4, 1, 25), (-1, 5, 71, 1, 7, 73))
        a = replace(self.air, boxes=(*fixed, (5, -1, 47, 7, 1, 49)))
        b = replace(self.air, boxes=(*fixed, (-7, -1, 47, -5, 1, 49)))
        self.assertNotEqual(a, b)
        self.assertEqual(folded_key(a), folded_key(b))
        self.expect(a, "C", "++-+-")
        self.expect(b, "N", "+--+-")
        self.assertEqual(certify(Pair("union", a, b), "holdout"), ("C", "N"))

    def test_reject_same_answer_different_states(self):
        left = replace(self.air, marker=(-40, 0, 96, 12, 8))
        with patch("ray_pairs.audit.trace", return_value=Decision("L", "-++++")):
            with self.assertRaises(ValueError):
                certify(Pair("LC", left, self.air), "train")

    def test_schema_is_closed(self):
        row = self.air.public()
        self.assertEqual(Observation.parse(row), self.air)
        for key in ("label", "group", "pair", "split", "task", "id", "states"):
            with self.assertRaises(ValueError):
                Observation.parse({**row, key: 1})
        for change in ({"camera": [True, 200, 16, 16]}, {"camera": [1, 200, 0, 16]},
                       {"marker": [0, 0, 96, 1.5, 8]}, {"marker": [0, 0, 96, 12, 0]},
                       {"boxes": [[0, 0, 1, 0, 1, 2]]*3}, {"boxes": []}):
            with self.assertRaises(ValueError):
                Observation.parse({**row, **change})

    def test_cross_check(self):
        rng = Random(1147)
        for _ in range(1200):
            def box():
                a, b, c = rng.randint(-30, 22), rng.randint(-28, 24), rng.randint(1, 80)
                return a, b, c, a+rng.randint(1, 11), b+rng.randint(1, 12), c+rng.randint(1, 14)
            x, y, z = rng.randint(-40, 40), rng.randint(-40, 40), rng.randint(-3, 100)
            marker = x, y, z, rng.randint(1, 20), rng.randint(1, 18)
            obs = Observation((1, 96, rng.randint(4, 25), 15), marker, (box(), box(), box()))
            self.assertEqual(project(obs), trace(obs))
            self.assertEqual(project(obs), trace(replace(obs, boxes=obs.boxes[::-1])))
