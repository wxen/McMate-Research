"""Small invented families for the standalone Promises training tools."""

from copy import deepcopy
from itertools import permutations
import json
import unittest

if __package__:
    from . import promises as api
else:
    from importlib.util import module_from_spec, spec_from_file_location
    from pathlib import Path

    spec = spec_from_file_location("promises", Path(__file__).with_name("promises.py"))
    api = module_from_spec(spec)
    spec.loader.exec_module(api)


def sample(kind="fork", style="desk"):
    base = dict(stock=[49, 49], reserve=[10, 10], first=[12, 12],
                second=[12, 12], settled=[1, 3])
    one, two = deepcopy(base), deepcopy(base)
    one["stock"][0] = 56
    times = [10, 3, 4, 1]
    gold = [0, 1, 0]
    if kind == "fork":
        two["reserve"][1] = 4
        gold[2] = 2
    elif kind == "live":
        two["reserve"][1] = 6
    elif kind == "offset":
        two["stock"][0] = 56
        two["reserve"][0] = 17
    elif kind == "steady":
        two["settled"][1] = 22
        times = [1, 3, 4, 10]
        gold[1] = 0
    else:
        raise AssertionError("unknown test family")
    takes = [[15, 15], [20, 15], [15, 20], [26, 26]]
    menu = [dict(client=k+2, take=take, minutes=times[k]) for k, take in enumerate(takes)]
    return dict(stage="train", axis=0, style=style, kind=kind, goods=[0, 1],
                clients=list(range(6)), menu=menu, states=[base, one, two], gold=gold)


def record(f):
    return json.dumps(f, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode() + b"\n"


class LedgerTests(unittest.TestCase):
    def test_all_patterns_and_equality_at_capacity(self):
        for kind, expected in (("fork", (0, 1, 2)), ("offset", (0, 1, 0)),
                               ("live", (0, 1, 0)), ("steady", (0, 0, 0))):
            f = sample(kind)
            self.assertEqual(api.solve(f), expected)
            self.assertEqual(api._inspect(f).feasible[0], (0,))
            self.assertEqual(api._inspect(f).feasible[1], (1, 0) if kind != "steady" else (0, 1))
        self.assertEqual(api._inspect(sample("live")).feasible[2], (0,))

    def test_all_eight_axes(self):
        for axis in range(8):
            role, col = divmod(axis, 2)
            first, partner = (("stock", "reserve"), ("reserve", "stock"),
                              ("first", "second"), ("second", "first"))[role]
            relaxed = dict(stock=56, reserve=4, first=6, second=6)
            f = sample()
            f["axis"] = axis
            f["states"][1:] = [deepcopy(f["states"][0]) for _ in range(2)]
            f["states"][1][first][col] = relaxed[first]
            f["states"][2][partner][1-col] = relaxed[partner]
            f["gold"] = [0, 2, 1] if col else [0, 1, 2]
            with self.subTest(axis=axis):
                self.assertEqual(api.solve(f), tuple(f["gold"]))

    def test_tighter_budget_and_recovery(self):
        f = sample("offset")
        f["states"][0]["stock"][0] = 56
        f["states"][1]["stock"][0] = 49
        f["states"][2]["stock"][0] = 49
        f["states"][2]["reserve"][0] = 3
        f["gold"] = [1, 0, 1]
        self.assertEqual(api.solve(f), (1, 0, 1))
        self.assertEqual(api.render(f, 0, "B"), api.render(f, 2, "B"))

    def test_metadata_and_types(self):
        for updates in (dict(extra=0), dict(stage=""), dict(axis=True), dict(goods=[0, 0]),
                        dict(clients=[0, 1, 2, 3, 4, 4]), dict(style=""), dict(kind=""),
                        dict(gold=[False, 1, 2]), dict(gold=[0, 1, 3]), dict(axis=1)):
            with self.subTest(fields=tuple(updates)), self.assertRaises(api.Invalid):
                api.solve({**sample(), **updates})

    def test_raw_values_are_stricter_than_derived_balances(self):
        f = sample("live")
        self.assertEqual(api._available(f["states"][2]), (15, 19))
        self.assertEqual(api.solve(f), (0, 1, 0))
        f["states"][2]["reserve"][1] = 5
        with self.assertRaises(api.Invalid):
            api.solve(f)

    def test_wrong_edits_even_when_winner_is_unchanged(self):
        for kind, side, key, col, value in (
            ("live", 2, "reserve", 1, 9),    # No possible threshold in (15, 16].
            ("fork", 1, "stock", 0, 59),     # The active change is too large.
            ("offset", 2, "reserve", 0, 15),  # Correct winner, incomplete offset.
            ("steady", 2, "settled", 0, 6),  # Extra edit to the other column.
            ("steady", 1, "settled", 1, 4),
        ):
            f = sample(kind)
            f["states"][side][key][col] = value
            with self.subTest(kind=kind, side=side), self.assertRaises(api.Invalid):
                api.solve(f)

    def test_order_distinctness_and_eligibility(self):
        for key, value in (("take", [20, 15]), ("minutes", 3), ("minutes", True),
                           ("client", 3), ("take", [15, 17]), ("take", [0, 15])):
            f = sample()
            f["menu"][0][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(api.Invalid):
                api.solve(f)
        f = sample()
        f["menu"][0]["client"], f["menu"][1]["client"] = 3, 2
        with self.assertRaisesRegex(api.Invalid, "client order"):
            api.solve(f)

    def test_both_materials_must_matter(self):
        f = sample("live")
        f["menu"][2]["take"] = [23, 20]
        with self.assertRaisesRegex(api.Invalid, "block an offer"):
            api.solve(f)


class DisplayTests(unittest.TestCase):
    def test_printed_text_and_independent_letters(self):
        expected = (
            "你管活动室的物资。现有色纸49、封条49。另须保留色纸10、封条10。答应给蓝组色纸12、封条12。"
            "还答应给橙组色纸12、封条12。以前已发色纸1、封条3。旧账已清，两份承诺尚未扣。"
            "留够两笔和底线，再接两样都够且最快的一单。\n"
            "A 送给白组色纸15、封条15，用10分钟。\nB 送给青组色纸20、封条15，用3分钟。\n"
            "C 送给紫组色纸15、封条20，用4分钟。\nD 送给红组色纸26、封条26，用1分钟。\n"
            "接哪单？只答选项字母。"
        )
        self.assertEqual(api.render(sample(), 0, "N")[0], expected)
        for style in ("desk", "orders"):
            f = sample(style=style)
            for side, answers in enumerate(("ACDB", "BDCA", "CABD")):
                for form in ("N", "B"):
                    texts = api.render(f, side, form)
                    self.assertEqual(len(texts), 4)
                    for view, (text, answer) in enumerate(zip(texts, answers, strict=True)):
                        rows = text.split("\n")
                        labels = "".join(row[0] for row in rows[1:5])
                        self.assertEqual(labels, ("ABCD", "DCBA", "BADC", "CDAB")[view])
                        item = dict(form=form, side=side, view=view, input=text, answer=answer)
                        self.assertEqual(api.check_example(f, item), answer)

    def test_last_menu_slot(self):
        f = sample()
        for field in ("take", "minutes"):
            a, b = f["menu"][0], f["menu"][3]
            a[field], b[field] = b[field], a[field]
        f["gold"][0] = 3
        for view, answer in enumerate("DBAC"):
            text = api.render(f, 0, "B")[view]
            item = dict(form="B", side=0, view=view, input=text, answer=answer)
            self.assertEqual(api.check_example(f, item), answer)

    def test_only_expected_identical_balances(self):
        for kind in ("fork", "offset", "live", "steady"):
            f = sample(kind)
            self.assertNotEqual(api.render(f, 0, "N"), api.render(f, 2, "N"))
            self.assertEqual(api.render(f, 0, "B") == api.render(f, 2, "B"),
                             kind in ("offset", "steady"))

    def test_balance_hides_the_decomposition_and_settled_history(self):
        f = sample("steady")
        g = deepcopy(f)
        for state in g["states"]:
            state["reserve"], state["first"] = state["first"], state["reserve"]
            state["settled"][0] = 32
        for side in range(3):
            self.assertEqual(api.render(f, side, "B"), api.render(g, side, "B"))
            self.assertNotEqual(api.render(f, side, "N"), api.render(g, side, "N"))
        for form in ("N", "B"):
            tails = {api.render(f, side, form)[2].split("\n", 1)[1] for side in range(3)}
            self.assertEqual(len(tails), 1)

    def test_corrupted_display_even_with_correct_answer(self):
        f = sample(style="orders")
        for form in ("N", "B"):
            text = api.render(f, 0, form)[0]
            rows = text.split("\n")
            bad = [text + "\n", text.replace("白组", "青组"), text.replace("26", "23"),
                   text.replace("D ", "A "), text.replace("分钟", ""),
                   text.replace("49" if form == "N" else "15", "17", 1),
                   "\n".join((rows[0], rows[2], rows[1], *rows[3:]))]
            item = dict(side=0, form=form, view=0, input=text, answer="A")
            for update in [dict(input=x) for x in bad] + [
                    dict(answer="C"), dict(side=False), dict(view=True), dict(form=""),
                    dict(extra=1), dict(side=2), dict(view=3)]:
                with self.assertRaises(api.Invalid):
                    api.check_example(f, {**item, **update})

    def test_conflicting_or_unrelated_repeat(self):
        item = dict(side=0, view=0, form="B", input=api.render(sample(), 0, "B")[0], answer="A")
        seen = {}
        api._track(seen, 0, "offset", item)
        api._track(seen, 0, "offset", dict(item, side=2))
        for ix, change in ((1, {}), (0, dict(side=2, answer="B")),
                           (0, dict(side=2, view=1)), (0, dict(side=1))):
            with self.assertRaises(api.Invalid):
                api._track(seen, ix, "offset", {**item, **change})


class SourceTests(unittest.TestCase):
    def test_one_consistent_swap_across_all_orders(self):
        # Exercise the cross-order check in isolation with invented position vectors.
        orders = {}
        for order in permutations(range(4)):
            odd = api._parity(order)
            winners = (1, 0, 2, 3) if odd else (0, 1, 2, 3)
            members = []
            for i, k in enumerate(winners):
                members.append(api._Facts("steady", "desk", 4*odd+i, order,
                                          (k,)*3, (order.index(k),)*3, ((k,),)*3))
            orders[order] = members
        api._paired_orders(orders)
        # One local axis exchange preserves all four winners in each order.
        group = orders[(1, 0, 2, 3)]
        group[0] = group[0]._replace(axis=5)
        group[1] = group[1]._replace(axis=4)
        with self.assertRaisesRegex(api.Invalid, "pairing of time orders"):
            api._paired_orders(orders)

    def test_framing_and_json(self):
        line = record(sample())
        tail = line * 767
        self.assertEqual(next(api._records(line+tail)), sample())
        for raw in (tail, tail+line+line, tail+line[:-1], line.rstrip()+b"\r\n"+tail,
                    b"\xef\xbb\xbf"+line+tail, b" "+line+tail, b"\xff\n"+tail,
                    b"\n"+tail, b"["*1025+b"\n"+tail, b'{"a":1,"a":2}\n'+tail,
                    b'{"a":{"b":2,"b":2}}\n'+tail, b'{"b":0,"a":1}\n'+tail,
                    b"-0\n"+tail, b"0.0\n"+tail, b"NaN\n"+tail, b"Infinity\n"+tail):
            with self.assertRaises(api.Invalid):
                next(api._records(raw))

    def test_normalized_identity(self):
        f = sample()
        menu = f["menu"]
        transformed = [dict(take=[2*q["take"][1]+3, 3*q["take"][0]+8])
                       for q in reversed(menu)]
        self.assertEqual(api._identity(menu), api._identity(transformed))
        transformed[-1]["take"][0] += 1
        self.assertNotEqual(api._identity(menu), api._identity(transformed))
        for duplicate in (f, dict(f, goods=[9, 10], style="orders")):
            with self.assertRaisesRegex(api.Invalid, "repeated normalized menu"):
                api.export(record(f)+record(duplicate)*767, form="B", flat=True)

    def test_incomplete_source_and_wrong_export_options(self):
        with self.assertRaisesRegex(api.Invalid, "768 LF"):
            api.export(record(sample()))
        for options in (dict(form=""), dict(flat=1)):
            with self.assertRaisesRegex(api.Invalid, "export options"):
                api.export(record(sample()), **options)


if __name__ == "__main__":
    unittest.main()
