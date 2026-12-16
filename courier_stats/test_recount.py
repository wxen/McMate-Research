"""Pure in-memory checks. No research workspace, weights or published rows needed."""

from copy import deepcopy
from fractions import Fraction
from math import comb
import json
import unittest

from . import collapse, demo, rank_yn, report, training
from ._demo import generate
from ._stats import ARMS, PLANNED, exact, holm, intervals


def lines(rows):
    return b"".join((json.dumps(r, separators=(",", ":")) + "\n").encode() for r in rows)


def summary(stage="sealed", main=180, gap=20):
    head = dict(format="courier-stats/1", stage=stage, kind="totals", families=384)
    both = {a: main if a == "RG" else main-gap for a in ARMS}
    info = dict(cheapest=192, correct={a: max(192, 2*x) for a, x in both.items()},
                robust=both.copy(), reversed=dict.fromkeys(ARMS, 0), retained=[768]*3)
    table = dict(index=0, n=384, both=both, shared=dict.fromkeys(PLANNED, main-gap), checks=info)
    return head, table


class Inference(unittest.TestCase):
    def test_paired_exact_and_holm(self):
        self.assertEqual(exact(0, 0), 1)
        self.assertEqual(exact(1, 1), 1)
        self.assertEqual(exact(0, 6), Fraction(1, 32))
        self.assertEqual(exact(7, 1), Fraction(9, 128))
        p = dict(zip("abcd", [Fraction(v, 1000) for v in (12, 11, 400, 50)]))
        adjusted = holm(p)
        self.assertEqual([adjusted[k] for k in "abcd"],
                         [Fraction(v, 1000) for v in (44, 44, 400, 100)])
        self.assertEqual(holm(dict(a=Fraction(1, 40), b=Fraction(1)))["a"], Fraction(1, 20))

    def test_intervals_include_edge_uncertainty(self):
        for n in (1, 12, 384, 768):
            rate, diff = intervals(n)
            self.assertAlmostEqual(rate(n)[0], .025 ** (1/n), places=11)
            self.assertAlmostEqual(rate(0)[1], 1 - .025 ** (1/n), places=11)
            low, high = diff(0, 0)
            self.assertLess(low, 0)
            self.assertGreater(high, 0)
            self.assertAlmostEqual(high, 1 - .0125 ** (1/n), places=11)
            self.assertAlmostEqual(diff(n, 0)[0], -diff(0, n)[1], places=11)

    def test_small_paired_interval_coverage(self):
        # Sum the whole multinomial law at a grid of gain and loss probabilities.
        for n in (1, 6, 12):
            _, limits = intervals(n)
            outcomes = [(g, l, limits(g, l)) for g in range(n+1) for l in range(n+1-g)]
            for u in range(11):
                for v in range(11-u):
                    mass = 0
                    delta = (u-v) / 10
                    for g, l, (low, high) in outcomes:
                        if low <= delta <= high:
                            mass += comb(n, g)*comb(n-g, l) * u**g * v**l * (10-u-v)**(n-g-l)
                    self.assertGreaterEqual(20*mass, 19 * 10**n)

    def test_same_marginals_can_reverse_the_decision(self):
        h, r = summary()
        nested = report(lines([h, r]))
        r["shared"]["RG/RF"] = 0
        disjoint = report(lines([h, r]))
        a, b = [x["comparisons"]["RG/RF"] for x in (nested, disjoint)]
        self.assertEqual(a["net"], b["net"])
        self.assertEqual(a["paired"]["losses"], 0)
        self.assertEqual(b["paired"]["losses"], 160)
        self.assertLess(a["p_holm"], .05)
        self.assertGreater(b["p_exact"], .05)
        self.assertTrue(nested["decision"]["directional"])
        self.assertFalse(disjoint["decision"]["primary"])

    def test_incomplete_aggregate_stays_incomplete(self):
        h, r = summary()
        del r["shared"]["RG/RG0"]
        out = report(lines([h, r]))
        self.assertIsNone(out["decision"]["primary"])
        self.assertIsNone(out["comparisons"]["RG/RS"]["p_holm"])
        self.assertIsNone(out["comparisons"]["RG/RG0"]["paired"])
        del r["shared"], r["checks"]
        out = report(lines([h, r]))
        self.assertEqual(out["comparisons"]["RG/RF"]["net"], 20)
        self.assertIsNone(out["decision"]["directional"])
        self.assertIsNone(out["details"])
        self.assertFalse(out["quotas_checked"])
        self.assertIsNone(out["blocks"])

    def test_phase_boundaries(self):
        h, r = summary("validation", main=16, gap=8)
        del r["shared"]
        r["checks"]["correct"]["RG"] = 177
        self.assertTrue(report(lines([h, r]))["decision"]["proceed"])
        r["checks"]["correct"]["RG"] = 176
        self.assertFalse(report(lines([h, r]))["decision"]["proceed"])
        self.assertFalse(report(lines(summary("validation", 15, 8)))["decision"]["proceed"])
        self.assertFalse(report(lines(summary("validation", 16, 7)))["decision"]["proceed"])
        for main, gap, passed in ((25, 20, True), (24, 20, False), (25, 19, False)):
            self.assertEqual(report(lines(summary("sealed", main, gap)))["decision"]["primary"], passed)
        h, r = summary("sealed", 25)
        r["checks"]["reversed"]["RG"] = 25
        self.assertFalse(report(lines([h, r]))["decision"]["guards"]["direction"])

    def test_sham_gain_must_be_strictly_smaller(self):
        h, r = summary()
        r["both"]["RS0"] -= 20
        r["checks"]["robust"]["RS0"] -= 20
        result = report(lines([h, r]))["decision"]
        self.assertTrue(result["primary"])
        self.assertEqual(result["interaction"], 0)
        self.assertFalse(result["directional"])

    def test_invalid_tables(self):
        h, r = summary()
        for field, key, value in (("shared", "RG/RF", 161), ("both", "RG", True),
                                  ("checks", "retained", [768, 768, 615]),
                                  ("checks", "cheapest", 191)):
            bad = deepcopy(r)
            bad[field][key] = value
            with self.assertRaises(ValueError):
                report(lines([h, bad]))
        for field, value in (("correct", 359), ("reversed", 205), ("robust", 179)):
            bad = deepcopy(r)
            bad["checks"][field]["RG"] = value
            with self.assertRaises(ValueError):
                report(lines([h, bad]))
        h, r = summary(main=300)
        r["shared"]["RG/RS"] = 195
        with self.assertRaises(ValueError):
            report(lines([h, r]))


class Families(unittest.TestCase):
    def test_yn_difference_is_not_rounded_to_fp32(self):
        vec = rank_yn([[2**24, -1], [2**24, 0], [1, 4], [0, 0]])
        self.assertEqual(vec, [16777217.0, 16777216.0, -3.0, 0.0])
        for bad in (.1, True, 2**24 + 1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                rank_yn([[bad, 0]] * 4)

    def test_demo_order_and_round_trip(self):
        data = demo(83, 2)
        self.assertEqual(demo(83, 2), data)
        self.assertNotEqual(demo(84, 2), data)
        short = collapse(data)
        detailed, reduced = report(data), report(short)
        self.assertTrue(detailed["quotas_checked"])
        self.assertIsNone(reduced["decision"])
        self.assertIsNone(reduced["details"])
        for key in ("arms", "comparisons", "blocks", "rg_retained", "cheapest_correct"):
            self.assertEqual(detailed[key], reduced[key])
        self.assertEqual(detailed["rg_retained"], [384]*3)
        self.assertEqual(detailed["cheapest_correct"], 96)
        self.assertEqual([r["families"] for r in detailed["details"]["by_axis"].values()], [24]*8)
        self.assertEqual([r["families"] for r in detailed["details"]["by_type"].values()], [120, 72])
        for arm in ARMS:
            with self.subTest(arm=arm):
                views = detailed["details"]["views"][arm]
                self.assertLessEqual(views[0]["mask_correct"], 192)
                if arm.startswith("R"):
                    self.assertEqual(views, [views[0]]*4)
        self.assertNotIn(b'"tie"', short)
        self.assertNotIn(b'"gold"', short)
        self.assertNotIn(b'"arms"', short)

    def test_letter_alignment_ties_and_mask(self):
        header, x, *_ = map(json.loads, demo().splitlines())
        header.update(stage="exploratory", families=1)
        del x["valid"], x["load"]
        x.update(gold=[1, 2], tie=[2, 1, 3, 0])
        # Letter indices for semantic actions 1 and 2. No call to the implementation map.
        def one(indices):
            return [[int(k == i) for k in range(4)] for i in indices]
        x["arms"]["LG"] = [one([1, 3, 2, 0]), one([2, 0, 1, 3]), [[0]*4]*4]
        x["arms"]["LF"] = [one([1]*4), one([2]*4), one([1]*4)]
        x["arms"]["RG"] = [[0, 3, 1, 9], [2, 0, 1, 0], [1]*4]
        out = report(lines([header, x]))
        for v in out["details"]["views"]["LG"]:
            self.assertEqual((v["both"], v["retained"], v["tied_menus"]), (1, 2, 1))
            self.assertEqual(v["mask_correct"], 1)
        self.assertEqual(out["arms"]["LG"]["robust"], 1)
        self.assertEqual(out["arms"]["LF"]["robust"], 0)
        lf = out["details"]["views"]["LF"][1]
        self.assertEqual((lf["letter_retained"], lf["row_retained"], lf["retained"]), (2, 0, 0))
        rg = out["details"]["views"]["RG"][0]
        self.assertEqual((rg["both_positive"], rg["third_wins"], rg["both"]), (1, 1, 0))
        x["arms"]["RG"] = [[0, 4, 0, 4], [4, 0, 4, 0], [0]*4]
        rg = report(lines([header, x]))["details"]["views"]["RG"][0]
        self.assertEqual((rg["both"], rg["tied_endpoints"], rg["strict_both"]), (1, 2, 0))

    def test_picks_only_and_signed_margin_cancellation(self):
        h, row, *_ = map(json.loads, demo().splitlines())
        h.update(stage="exploratory", families=1)
        del row["valid"], row["load"]
        row["gold"] = [0, 1]
        row["arms"]["RG"] = [[1e150, 0, 0, 0], [1e150, 1, 0, 0], [0]*4]
        details = report(lines([h, row]))["details"]["views"]["RG"][0]
        self.assertEqual(details["positive_D_same"], 1)
        h["kind"] = "picks"
        del row["tie"]
        row["arms"] = {a: [1, 0, 0] if a[0] == "R" else [[1]*4, [0]*4, [0]*4] for a in ARMS}
        result = report(lines([h, row]))
        self.assertEqual(result["arms"]["LG"]["reversed"], 1)
        self.assertIsNone(result["details"]["feasibility"])
        self.assertNotIn("positive_D", result["details"]["views"]["RG"][0])
        self.assertIsNone(result["decision"])

    def test_training_compatibility_uses_only_synthetic_rows(self):
        rows = list(generate(503, 8))
        result = training(lines(rows))
        self.assertEqual(result["families"], 768)
        self.assertEqual(result["stage"], "training")
        self.assertEqual(result["simulation"], {"policy": "unfitted_linear", "seed": 7})
        self.assertIsNone(result["decision"])
        cases = result["details"]["feasibility"]
        self.assertEqual(cases["sole"]["endpoints"] + cases["multiple"]["endpoints"], 1536)
        self.assertEqual(result["arms"]["RG"]["correct"], cases["all"]["correct"]["RG"])
        self.assertNotIn("previous_minutes", json.dumps(result))
        with self.assertRaises(ValueError):
            training(lines(rows[:-1]))
        rows[0]["states"][0]["previous_minutes"] = 25
        with self.assertRaises(ValueError):
            training(lines(rows))

    def test_refuse_invalid_input(self):
        data = demo()
        rows = list(map(json.loads, data.splitlines()))
        for bad in (b"", data[:-1], data+b"\n", b"\xff\n", data.replace(b"\n", b"\r\n"),
                    data.replace(b'"axis":', b'"axis":4,"axis":', 1),
                    lines([dict(rows[0], stage="sealed"), *rows[1:]]),
                    lines([rows[0], *rows[2:], rows[1]])):
            with self.assertRaises(ValueError):
                report(bad)
        for key, value in (("axis", True), ("gold", [1, 1]), ("tie", [0, 0, 1, 2]),
                           ("index", False), ("valid", [0, 3]), ("text", "unexpected")):
            bad = dict(rows[1], **{key: value})
            with self.assertRaises(ValueError):
                report(lines([rows[0], bad, *rows[2:]]))
        for score in (float("nan"), float("inf"), True, "1", 2**60):
            rows[1]["arms"]["RG"][0][2] = score
            with self.assertRaises(ValueError):
                report(lines(rows))

    def test_winners_alone_preserve_counts_for_a_four_block_panel(self):
        data = demo(37, 4)
        header, *families = map(json.loads, data.splitlines())
        header["kind"] = "picks"
        for row in families:
            priority = row.pop("tie")
            del row["valid"], row["load"]
            for arm, parts in row["arms"].items():
                for i, part in enumerate(parts):
                    if arm.startswith("R"):
                        parts[i] = next(k for k in priority if part[k] == max(part))
                    else:
                        selections = []
                        for scores, offset in zip(part, (0, 2, 3, 1)):
                            best = {k ^ offset for k, value in enumerate(scores) if value == max(scores)}
                            selections.append(next(k for k in priority if k in best))
                        parts[i] = selections
        picks = lines([header, *families])
        self.assertEqual(collapse(data), collapse(picks))
        counts = report(collapse(picks))
        for block in counts["blocks"]:
            for name, net in block["within_net"].items():
                self.assertEqual(net + block["leave_out_net"][name], counts["comparisons"][name]["net"])

    def test_aggregate_input_does_not_silently_pool_missing_fields(self):
        h, first, second = map(json.loads, collapse(demo(2, 2)).splitlines())
        for key in ("shared", "checks"):
            row = second.copy()
            del row[key]
            with self.assertRaises(ValueError):
                report(lines([h, first, row]))
        with self.assertRaises(ValueError):
            report(lines([h, first]))
        del first["shared"]["RG/RG0"]
        with self.assertRaises(ValueError):
            report(lines([h, first, second]))

    def test_optional_feasibility_and_price_blind_tie_order(self):
        h, row, *_ = map(json.loads, demo().splitlines())
        h.update(stage="exploratory", families=1)
        row.update(axis=4, ranks=[0, 1, 2, 3], gold=[0, 1], valid=[7, 6],
                   load=[10, 10, 10, 10], tie=[1, 0, 2, 3])
        summary = report(lines([h, row]))["details"]["feasibility"]
        self.assertEqual(summary["all"]["heavy_both"], 0)
        self.assertEqual(summary["multiple_agree"]["endpoints"], 1)
        self.assertEqual(summary["multiple_conflict"]["endpoints"], 1)
        for fields in (dict(valid=[5, 6]), dict(valid=[7, 7]), dict(load=[10, 10, 10, 100])):
            with self.assertRaises(ValueError):
                report(lines([h, dict(row, **fields)]))

    def test_rank_quota_checked_independently(self):
        h, *rows = map(json.loads, demo().splitlines())
        for r in rows:
            del r["valid"], r["load"]
        first = rows[0]
        second = next(r for r in rows[1:] if r["axis"] == first["axis"])
        for a, b in zip(first["gold"], second["gold"]):
            k = second["ranks"].index(first["ranks"][a])
            second["ranks"][b], second["ranks"][k] = second["ranks"][k], second["ranks"][b]
        with self.assertRaisesRegex(ValueError, "quotas"):
            report(lines([h, *rows]))


if __name__ == "__main__":
    unittest.main()
