"""Check the numerical baselines with small independent ledgers."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from contextlib import redirect_stderr
import io
import unittest


def load(name):
    spec = spec_from_file_location(name, Path(__file__).with_name(name + ".py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


controls = load("controls")
sample = load("test_promises").sample


class Controls(unittest.TestCase):
    def test_repeat_form_refused_before_reading(self):
        for last in ("N", "B"):
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as ex:
                controls.api.main(["export", "--form", "N", "--form", last])
            self.assertEqual(ex.exception.code, 2)
            self.assertIn("only once", err.getvalue())

    def test_checked_output(self):
        class Short(io.BytesIO):
            def write(self, data):
                return super().write(data[:2])

        out = Short()
        controls.api._deliver(out, b"example")
        self.assertEqual(out.getvalue(), b"example")
        out.write = lambda data: None
        with self.assertRaises(OSError):
            controls.api._deliver(out, b"cannot finish")

    def test_boundary_and_settled(self):
        f = sample()
        state = f["states"][0]
        expected = (dict(speed=3, no_orders=3, complete=0), 1)
        self.assertEqual(controls.choices(f["menu"], state), expected)
        state["settled"] = [32, 32]
        self.assertEqual(controls.choices(f["menu"], state), expected)
        state["first"][0] += 1
        with self.assertRaisesRegex(ValueError, "no feasible"):
            controls.choices(f["menu"], state)

    def test_reserve_still_counts(self):
        f = sample()
        f["menu"][3]["take"] = [40, 40]
        choices, _ = controls.choices(f["menu"], f["states"][0])
        self.assertEqual(choices, dict(speed=3, no_orders=1, complete=0))

    def test_family_counts(self):
        result = controls.count(map(sample, ("fork", "live", "steady", "offset")))
        self.assertEqual(result["totals"], dict(states=12, families=4, dynamic=3))
        self.assertEqual(result["correct"]["complete"], result["totals"])
        for key in ("speed", "no_orders"):
            self.assertEqual(result["correct"][key], dict(states=3, families=1, dynamic=0))
        self.assertEqual(sum(result["feasible_counts"].values()), 12)

    def test_reject_mislabel_and_partial_stream(self):
        family = sample()
        family["gold"][0] = 2
        with self.assertRaises(ValueError):
            controls.count([family])
        with self.assertRaises(ValueError):
            controls.report(b"")


if __name__ == "__main__":
    unittest.main()
