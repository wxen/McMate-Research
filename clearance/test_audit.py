"""Offline checks using small hand-built families and temporary JSON lines."""

import importlib.util
import io
import json
import unittest
from contextlib import redirect_stdout
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


# Isolated Python does not add the script directory to the import path.
spec = importlib.util.spec_from_file_location("audit", Path(__file__).with_name("audit.py"))
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def terminal_family(number=0, first=3):
    # In state A the first endpoint is exactly 24 units below the far point.
    return {
        "family": f"{number:016x}",
        "origin": [0, 0],
        "near": [-16, -10],
        "routes": [[[first, 0], [7, 0]], [[0, 5], [0, 15]]],
        "far": [[7, 24], [25, 0], [-25, 0], [15, 20]],
        "answers": ["A", "B", "AB", "NONE"],
    }


def path_family(number=1, first=30):
    # In state AB the second route grazes the circle at (-3, 24).
    # In state B the first segment crosses the threat between safe vertices.
    return {
        "family": f"{number:016x}",
        "origin": [0, 0],
        "near": [-16, -10],
        "routes": [
            [[first, 0], [15, 20], [60, 20]],
            [[-3, 0], [-3, 30], [15, 20], [15, 60]],
        ],
        "far": [[0, 25], [25, 0], [-7, 24], [15, 20]],
        "answers": ["A", "B", "AB", "NONE"],
    }


def transform(row, turns, reflect, swap, shift=(8, -11)):
    def move(point):
        x, z = point
        if reflect:
            x = -x
        for _ in range(turns):
            x, z = -z, x
        return [x + shift[0], z + shift[1]]

    routes = [[move(p) for p in route] for route in row["routes"]]
    answers = row["answers"][:]
    if swap:
        routes.reverse()
        exchange = {"A": "B", "B": "A", "AB": "AB", "NONE": "NONE"}
        answers = [exchange[s] for s in answers]
    return dict(
        row,
        origin=move(row["origin"]),
        near=move(row["near"]),
        routes=routes,
        far=[move(p) for p in row["far"]],
        answers=answers,
    )


class GeometryTests(unittest.TestCase):
    def test_closed_segment_sign_in_both_directions(self):
        for p, q, expected in [
            ((5, 0), (9, 0), 1),       # Only the extension hits the circle.
            ((4, 0), (9, 0), 0),
            ((3, 0), (9, 0), -1),
            ((-1, -8), (5, 0), 0),     # Oblique interior tangency.
            ((-127, 3), (127, 5), -1),  # Just inside.
            ((-128, 3), (127, 5), 1),   # Just outside.
            ((-7, 0), (7, 0), -1),
        ]:
            with self.subTest(start=p, end=q):
                self.assertEqual(audit.segment_sign(p, q, (0, 0)), expected)
                self.assertEqual(audit.segment_sign(q, p, (0, 0)), expected)

    def test_categories_and_allowed_boundaries(self):
        terminal = audit.check_family(terminal_family())
        path = audit.check_family(path_family())
        self.assertEqual((terminal.category, terminal.accepted_at_24), ("terminal", 1))
        self.assertEqual((path.category, path.accepted_at_4), ("path", 1))

    def test_near_can_supply_the_boundary(self):
        path = path_family()
        path["near"] = [1, 10]
        path["far"][2] = [-25, 0]
        self.assertEqual(audit.check_family(path).accepted_at_4, 2)
        terminal = terminal_family()
        terminal["near"] = [-16, 0]
        terminal["routes"][0][-1] = [8, 0]
        terminal["routes"][1][-1] = [0, 18]
        self.assertEqual(audit.check_family(terminal).accepted_at_24, 2)

    def test_reversed_actions_and_all_square_symmetries(self):
        for row in (terminal_family(), path_family()):
            expected = audit.check_family(row)
            for options in product(range(4), (False, True), (False, True)):
                with self.subTest(category=expected.category, options=options):
                    moved = transform(row, *options)
                    moved["answers"].reverse()
                    moved["far"].reverse()
                    self.assertEqual(audit.check_family(moved), expected)

    def test_state_order_must_match_the_geometry(self):
        for row in (terminal_family(), path_family()):
            row["answers"] = ["B", "A", "AB", "NONE"]
            with self.assertRaisesRegex(ValueError, r"answers\[0\] must be A"):
                audit.check_family(row)

    def test_near_alone_must_allow_both_routes(self):
        for row, near in [(path_family(), [0, 10]), (terminal_family(), [-15, -8])]:
            with self.assertRaisesRegex(ValueError, "near alone"):
                audit.check_family(dict(row, near=near))

    def test_visible_failures_alone_do_not_make_a_path_family(self):
        row = path_family(first=25)
        row["routes"][1][:2] = [[0, 25]]
        with self.assertRaisesRegex(ValueError, "vertex"):
            audit.check_family(row)

    def test_reject_mixed_failures_even_with_correct_answers(self):
        row = path_family()
        row["routes"][1][-1] = [15, 40]
        with self.assertRaisesRegex(ValueError, "mix"):
            audit.check_family(row)


class SchemaTests(unittest.TestCase):
    def test_inclusive_coordinate_bounds(self):
        for turns, step in [(0, 1), (2, -1)]:
            limit = 68 * step
            audit.check_family(transform(path_family(), turns, False, False, (limit, limit)))
            outside = transform(path_family(), turns, False, False, (limit + step, limit))
            with self.assertRaisesRegex(ValueError, "integer coordinates"):
                audit.check_family(outside)

    def test_exact_fields_and_types(self):
        row = terminal_family()
        missing = row.copy()
        del missing["near"]
        for invalid in [[], None, missing, dict(row, extra=None)]:
            with self.assertRaises(ValueError):
                audit.check_family(invalid)
        cases = {
            "family": [0, None, "0" * 15, "a" * 17, "A" * 16, "g" * 16, "a" * 16 + "\n"],
            "origin": [[False, 0], [0.0, 0], ["0", 0], [0], [0, 0, 0], {"x": 0, "z": 0}],
            "near": [[-129, 0], [0, 129], [None, 0], [-15, -20], [-26, 0]],
            "routes": [None, row["routes"][:1], row["routes"] * 2],
            "far": [row["far"][:3], [[25, 0]] * 4, [[8, 24]] + row["far"][1:]],
            "answers": [
                None, ["A", "B", "AB"], ["A", "B", "AB", "A"],
                ["A", "B", "BA", "NONE"], ["A", "B", "AB", []],
            ],
        }
        for name, values in cases.items():
            for value in values:
                with self.subTest(field=name, value=value), self.assertRaises(ValueError):
                    audit.check_family(dict(row, **{name: value}))

    def test_route_length_and_consecutive_points(self):
        row = terminal_family()
        for route in [
            None, [[7, 0]], [[i, 0] for i in range(1, 7)], [[0, 0], [7, 0]],
            [[3, 0], [0, 0], [7, 0]], [[7, 0], [7, 0]], [[3, False], [7, 0]],
        ]:
            with self.subTest(route=route), self.assertRaises(ValueError):
                audit.check_family(dict(row, routes=[route, row["routes"][1]]))
        row["routes"][0] = [[3, 0], [5, 0], [3, 0], [6, 0], [7, 0]]
        audit.check_family(row)


def write_rows(path, *rows):
    path.write_bytes(b"".join(json.dumps(row).encode("utf-8") + b"\n" for row in rows))


class SplitTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.train = Path(folder.name) / "train.jsonl"
        self.dev = Path(folder.name) / "dev.jsonl"
        write_rows(self.train, terminal_family(), path_family())
        write_rows(self.dev, path_family(2, 31), terminal_family(3, 4))

    def verify_small(self):
        with patch.multiple(audit, TRAIN_SIZE=2, DEV_SIZE=2):
            return audit.verify(self.train, self.dev)

    def test_report_and_default_cli_paths(self):
        result = self.verify_small()
        for split in ("train", "dev"):
            self.assertEqual(result[split], {
                "families": 2, "terminal": 1, "path": 1,
                "accepted_at_4": 1, "accepted_at_24": 1,
            })
        output = io.StringIO()
        script = self.train.with_name("audit.py")
        with patch.multiple(audit, TRAIN_SIZE=2, DEV_SIZE=2, __file__=str(script)):
            with redirect_stdout(output):
                audit.main([])
        self.assertEqual(json.loads(output.getvalue()), result)

    def test_real_sizes_and_missing_input(self):
        with self.assertRaisesRegex(ValueError, "train: expected 512"):
            audit.verify(self.train, self.dev)
        with patch.object(audit, "TRAIN_SIZE", 2):
            with self.assertRaisesRegex(ValueError, "dev: expected 128"):
                audit.verify(self.train, self.dev)
        with self.assertRaisesRegex(ValueError, "cannot read"):
            audit.verify(self.train.with_name("absent.jsonl"), self.dev)

    def test_strict_json_utf8_and_lf(self):
        raw = json.dumps(terminal_family()).encode("utf-8")
        duplicate = rb'{"fam\u0069ly":"0000000000000000",' + raw[1:]
        for invalid in [
            raw, raw + b"\r\n", raw + b"\n\n", b"\n", b"\xef\xbb\xbf" + raw + b"\n",
            b"\xff\n", raw + raw + b"\n", duplicate + b"\n",
            (raw.decode() + "\n").encode("utf-16-be"),
            raw.replace(b"[0, 0]", b"[false, 0]") + b"\n",
            raw.replace(b"[0, 0]", b"[0.0, 0]") + b"\n",
            raw.replace(b"[0, 0]", b"[NaN, 0]") + b"\n",
        ]:
            with self.subTest(raw=invalid), self.assertRaisesRegex(ValueError, "train line"):
                self.train.write_bytes(invalid)
                self.verify_small()

    def test_key_order_whitespace_and_arbitrary_valid_ids(self):
        row = dict(terminal_family(), family="fedcba9876543210")
        wire = json.dumps(row, sort_keys=True).replace("family", r"fam\u0069ly")
        text = "\t" + wire + "  \n" + json.dumps(path_family()) + "\n"
        self.train.write_bytes(text.encode("utf-8"))
        self.verify_small()

    def test_id_uniqueness_within_and_across_files(self):
        write_rows(self.dev, terminal_family(0, 4), path_family(2, 31))
        with self.assertRaisesRegex(ValueError, "dev line 1: duplicate family ID from train"):
            self.verify_small()
        write_rows(self.train, terminal_family(), path_family(0))
        with self.assertRaisesRegex(ValueError, "train line 2: duplicate family ID from train"):
            self.verify_small()

    def test_layout_ignores_both_threats_and_family_id(self):
        other = terminal_family(4)
        other["near"] = [-17, -10]
        other["far"][2] = [0, -25]
        moved = transform(other, 1, True, True)
        write_rows(self.dev, path_family(2, 31), moved)
        with self.assertRaisesRegex(ValueError, "dev line 2: duplicate layout from train line 1"):
            self.verify_small()
        write_rows(self.train, terminal_family(), moved)
        with self.assertRaisesRegex(ValueError, "train line 2: duplicate layout"):
            self.verify_small()

    def test_each_split_needs_balance_and_accepted_equalities(self):
        write_rows(self.dev, path_family(2, 31), path_family(3, 32))
        with self.assertRaisesRegex(ValueError, "dev: terminal and path"):
            self.verify_small()
        # The first waypoint is exactly 4 away only on a rejected route.
        path = path_family(2, 31)
        path["far"][2] = [-25, 0]
        write_rows(self.dev, terminal_family(3, 21), path)
        with self.assertRaisesRegex(ValueError, "dev: no accepted route at distance 4"):
            self.verify_small()
        # The endpoint at distance 24 belongs to a route crossing the threat.
        terminal = terminal_family(3, 4)
        terminal["far"][0] = [0, 25]
        path = path_family(2, 31)
        path["routes"][0][-1] = [49, 0]
        write_rows(self.dev, terminal, path)
        with self.assertRaisesRegex(ValueError, "dev: no accepted route at distance 24"):
            self.verify_small()


if __name__ == "__main__":
    unittest.main()
