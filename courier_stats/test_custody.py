"""Boundaries where a statistical calculation can outlive its assumptions."""
import json
import io
from unittest import TestCase

from . import collapse, demo, report
from ._feasible import possible
from .test_recount import lines, summary


class Boundaries(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = demo()
        cls.handles = [i.to_bytes(32, "big") for i in range(96)]

    def test_float_range(self):
        from . import _lines
        for value in (b"1e-528", b"-1e-999", b"1e400"):
            with self.assertRaises(ValueError):
                list(_lines(b'{"x":' + value + b'}\n'))
        for value in (b"-0.0e-930", b"0e990"):
            self.assertEqual(list(_lines(b'{"x":' + value + b'}\n')), [{"x": 0.0}])

    def test_short_writes(self):
        from .__main__ import _deliver

        class Short(io.BytesIO):
            def write(self, data):
                return super().write(data[:2])

        out = Short()
        _deliver(out, b"example")
        self.assertEqual(out.getvalue(), b"example")
        out.write = lambda data: 0
        with self.assertRaises(OSError):
            _deliver(out, b"cannot finish")

    def test_counter_is_not_an_interaction_test(self):
        result = report(lines(summary("sealed")))
        self.assertFalse(result["decision"]["interaction_tested"])
        self.assertEqual(result["decision"]["interaction_basis"], "sign_of_difference_in_net_counts")

    def test_local_handles(self):
        result = report(self.data, family_ids=self.handles)
        self.assertTrue(result["distinct_handles_checked"])
        self.assertFalse(result["family_identity_verified"])
        self.assertFalse(result["independence_verified"])
        self.assertFalse(result["disclosure_reviewed"])
        self.assertNotIn("family_ids", json.dumps(result))
        self.assertEqual(collapse(self.data, family_ids=self.handles), collapse(self.data))

    def test_repeated_panel(self):
        head, *rows = map(json.loads, self.data.splitlines())
        head.update(stage="sealed", families=384)
        stream = lines([head] + [dict(rows[i % 96], index=i) for i in range(384)])
        result = report(stream)
        self.assertTrue(result["quotas_checked"])
        self.assertFalse(result["distinct_handles_checked"])
        self.assertTrue(result["decision"]["arithmetic_only"])
        for fn in (report, collapse):
            with self.assertRaisesRegex(ValueError, "reused family"):
                fn(stream, family_ids=self.handles * 4)

    def test_malformed_handles(self):
        for values in (self.handles[1:], self.handles + [b"extra"], ["a" * 32] * 96, [b"b"] * 96):
            with self.assertRaises(ValueError):
                report(self.data, family_ids=values)
        with self.assertRaises(ValueError):
            report(collapse(self.data), family_ids=self.handles)

    def test_tail(self):
        head, *rows = map(json.loads, self.data.splitlines())
        head.update(stage="exploratory", families=97)
        raw = lines([head, *rows, dict(rows[0], index=96)])
        self.assertEqual(report(raw)["families"], 97)
        for flag in (False, 1, "true", None):
            with self.assertRaisesRegex(ValueError, "partial"):
                collapse(raw, allow_partial=flag)
        self.assertEqual(report(collapse(raw, allow_partial=True))["families"], 97)

    def test_conditional_claims(self):
        for label in ("sealed", "validation"):
            result = report(lines(summary(label)))
            self.assertTrue(result["decision"]["arithmetic_only"])
            self.assertEqual(result["decision_basis"], "caller_declared_panel")
            self.assertFalse(result["quotas_checked"])

    def test_load_boundaries(self):
        for axis in range(8):
            if axis < 4:
                good, bad = [3, 63, 3, 3], [3, 64, 3, 3]
            elif axis == 4:
                good, bad = [6, 66, 3, 3], [5, 3, 3, 3]
            else:
                good, bad = [12, 72, 3, 3], [11, 3, 3, 3]
            self.assertTrue(possible(axis, [15, 14], good))
            self.assertFalse(possible(axis, [15, 14], bad))
        self.assertTrue(possible(4, [15, 14], [20, 80, 3, 3]))
        self.assertFalse(possible(4, [3, 2], [20, 80, 3, 3]))

    def test_joint_constraint_exercised(self):
        head, row, *_ = map(json.loads, self.data.splitlines())
        head.update(stage="exploratory", families=1)
        row.update(axis=4, valid=[3, 2], load=[20, 80, 3, 3], gold=[0, 1], ranks=[0, 1, 2, 3])
        with self.assertRaisesRegex(ValueError, "incompatible loads"):
            report(lines([head, row]))
