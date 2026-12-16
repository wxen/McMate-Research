"""Small synthetic checks. No training file is opened."""

import importlib.util
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("courier_check", Path(__file__).with_name("check.py"))
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def family(axis=0):
    start = dict(stock_a=8, stock_b=8, reserve_a=2, reserve_b=2, limit=8,
                 allow_terrain=True, allow_chest=True, closed="山口", site_a="山口", site_b="高地",
                 material_a="纸张", material_b="面包", destination="工坊", previous_minutes=24)
    change = (("stock_a", 7), ("stock_b", 7), ("reserve_a", 3), ("reserve_b", 3),
              ("limit", 7), ("allow_terrain", False), ("allow_chest", False), ("closed", "高地"))
    end = start.copy()
    field, end_value = change[axis]
    end[field] = end_value

    def offer(name, fee, a, b, minutes, gated=False):
        return dict(proposal=name, fee=fee, use_a=a, use_b=b, minutes=minutes,
                    needs_terrain=gated, needs_chest=gated, via="高地" if gated else None)

    menu = [offer("走金穗线", 19, 1, 1, 2), offer("走秋叶线", 1, 0, 1, 10),
            offer("走松风线", 13, 6, 6, 8, True), offer("走朝阳线", 31, 2, 1, 4)]
    return dict(axis=axis, states=[start, end], menu=menu, gold=[2, 0])


def encode(row):
    return (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


class FamilyTests(unittest.TestCase):
    def test_all_axes_and_both_directions(self):
        for axis in range(8):
            row = family(axis)
            original = deepcopy(row)
            result = check.check_family(row)
            self.assertEqual(row, original)
            self.assertEqual(result["feasible_positions"], [[2, 0, 3], [0, 3]])
            self.assertEqual(result["price_ranks"], [1, 2])
            row["states"].reverse()
            row["gold"].reverse()
            self.assertEqual(check.check_family(row)["positions"], [0, 2])

    def test_single_change_and_exact_fields(self):
        for path, key, value in [
            ((), "extra", 1), ((), "axis", 2), (("states", 1), "stock_a", 8),
            (("states", 1), "previous_minutes", 23), (("states", 0), "extra", None),
            (("menu", 1), "extra", False), (("states", 1), "reserve_a", 8),
            (("states", 0), "material_b", "纸张"), (("states", 0), "site_b", "山口"),
            (("states", 0), "closed", "渡口"), (("menu", 0), "via", "渡口"),
            (("menu", 0), "proposal", "走松风线"), (("menu", 0), "fee", 13),
            (("menu", 1), "use_b", 0), (("menu", 2), "proposal", []),
        ]:
            row = family()
            target = row
            for step in path:
                target = target[step]
            target[key] = value
            with self.subTest(path=path, key=key), self.assertRaises(check.Invalid):
                check.check_family(row)
        for key in ("states", "menu", "gold"):
            row = family()
            row[key].pop()
            with self.assertRaises(check.Invalid):
                check.check_family(row)

    def test_strict_types_and_bounds(self):
        for key, values in [("gold", [[2.0, 0], [2, False], [2, 1], [0, 0], [-1, 0], [2, 4]]),
                            ("axis", [False, 0.0, -1, 8])]:
            for value in values:
                with self.assertRaises(check.Invalid):
                    check.check_family({**family(), key: value})
        for table, field, bad in [
            ("menu", "fee", [True, 19.0, 0, 49]), ("menu", "use_a", [True, 1.0, -1, 10]),
            ("menu", "minutes", [True, 2.0, 0, 19]), ("menu", "needs_chest", [0, 0.0]),
            ("states", "stock_a", [True, 8.0, 3, 17]), ("states", "reserve_b", [False, 2.0, -1, 10]),
            ("states", "limit", [8.0, 2, 19]), ("states", "previous_minutes", [True, 0, 25]),
            ("states", "allow_terrain", [1, 1.0]),
        ]:
            for value in bad:
                row = family()
                row[table][0][field] = value
                with self.subTest(field=field, value=value), self.assertRaisesRegex(check.Invalid, "invalid_" + field):
                    check.check_family(row)

    def test_no_winner_and_no_switch(self):
        row = family()
        row["menu"][2]["use_a"] = 5
        with self.assertRaisesRegex(check.Invalid, "unchanged_winner"):
            check.check_family(row)
        row = family()
        for q in row["menu"]:
            q["use_a"] = 6
        with self.assertRaisesRegex(check.Invalid, "no_feasible_offer"):
            check.check_family(row)


class SplitTests(unittest.TestCase):
    def test_framing_and_json(self):
        line = encode(family())
        for data, code in [
            (line[:-1], "missing_final_lf"), (line + b"\t\n", "line_format line 2"),
            (b"\n", "line_format"), (b"{}\r\n", "line_format"),
            (b"\xff\n", "invalid_utf8"), (b"\xef\xbb\xbf" + line, "invalid_json"),
            (b" " * check.LINE_LIMIT + b"0\n", "line_too_long"), (line, "row_count"),
            (line.replace(b'"axis":0', b'"axis":0,"axis":0'), "duplicate_key"),
            (line.replace(b'"via":null', b'"v\\u0069a":null,"via":null', 1), "duplicate_key"),
            (line.replace(b'"axis":0', b'"axis":0e0'), "non_integer_number"),
            (line.replace(b'"axis":0', b'"axis":NaN'), "non_integer_number"),
            (b"[]{}\n", "invalid_json"), (bytearray(line), "expected_bytes"),
            (line[:-1].ljust(check.LINE_LIMIT) + b"\n", "row_count"),
            (b"\xed\xa0\x80\n", "invalid_utf8"), (b"[" * 1500 + b"]" * 1500 + b"\n", "(family_fields|invalid_json)"),
        ]:
            with self.subTest(code=code), self.assertRaisesRegex(check.Invalid, "^" + code):
                check.analyze(data)

    def test_cli_never_echoes_bad_input(self):
        output, errors = StringIO(), StringIO()
        with patch.object(check, "Path") as path, redirect_stdout(output), redirect_stderr(errors):
            path.return_value.with_name.return_value.open.return_value = BytesIO(b"invalid example\n")
            self.assertEqual(check.main(), 1)
            path.return_value.with_name.assert_called_once_with("train.jsonl")
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(errors.getvalue(), "invalid_json line 1\n")

    def test_menu_and_context_duplicates(self):
        row = family(4)
        line = encode(row)
        with self.assertRaisesRegex(check.Invalid, "duplicate_menu line 2"):
            check.analyze(line + line)
        changed = deepcopy(row)
        changed["menu"][1]["minutes"] = 12
        with self.assertRaisesRegex(check.Invalid, "duplicate_offer_context"):
            check.analyze(line + encode(changed))

        # Preserve the shape through relabeling, column exchange, translation and rescaling.
        for s in row["states"]:
            s.update(stock_a=9, stock_b=9, closed="高地", previous_minutes=3)
            s["limit"] //= 2
        for q in row["menu"]:
            q["fee"] += 2
            q["use_a"], q["use_b"] = q["use_b"] + 1, q["use_a"] + 1
            q["minutes"] //= 2
            if q["via"] is not None:
                q["via"] = "山口"
        row["menu"].reverse()
        row["gold"] = [1, 3]
        with self.assertRaisesRegex(check.Invalid, "duplicate_menu"):
            check.analyze(line + encode(row))

    def test_pair_balance_is_per_axis_and_per_measure(self):
        # One block of index pairs only. Each column has a different legal ordering.
        pairs = [(i, j) for i in range(4) for j in range(4) if i != j]
        rows = [dict(axis=k, positions=p, price_ranks=p[::-1]) for p in pairs for k in range(8)]
        check._check_block(rows)
        for r in rows:
            i, j = r["positions"]
            order = list(range(4))
            order[i], order[j] = j, i
            r["feasible_positions"] = [order[k:] for k in r["price_ranks"]]
        report = check._statistics(rows)
        self.assertEqual((report["blocks"], report["rows"]), (1, 96))
        self.assertEqual(report["overall"]["states"], 192)
        self.assertEqual(report["overall"]["cheapest_feasible_rate"], 0.25)
        for axis in report["by_axis"].values():
            self.assertEqual(axis["rows"], 12)
            self.assertEqual([s["cheapest_feasible"] for s in axis["sides"]], [3, 3])
        with self.assertRaisesRegex(check.Invalid, "block_size"):
            check._check_block(rows[:-1])
        for key in ("positions", "price_ranks"):
            altered = deepcopy(rows)
            # Exchange second endpoints of (0,2) and (1,3), preserving both marginal counts.
            for p, other in [((0, 2), (0, 3)), ((1, 3), (1, 2))]:
                next(r for r in altered if r["axis"] == 5 and r[key] == p)[key] = other
            with self.assertRaisesRegex(check.Invalid, "unbalanced_" + key + " axis 5"):
                check._check_block(altered)

    def test_cheapest_means_lowest_fee_in_the_whole_menu(self):
        row = family()
        results = [check.check_family(row)]
        row["menu"][1]["fee"] = 48
        results.append(check.check_family(row))
        left, right = check._summary(results)["sides"]
        self.assertEqual(left["feasible_counts"], {"1": 0, "2": 0, "3": 2, "4": 0})
        self.assertEqual(right["feasible_counts"]["2"], 2)
        self.assertEqual([left["cheapest_feasible"], right["cheapest_feasible"]], [1, 0])
        self.assertEqual(check._distribution(results, (0, 1))["cheapest_feasible_rate"], 0.25)


if __name__ == "__main__":
    unittest.main()
