"""Independent checks for allocation, uncertain orders, displays and paired scores."""

import json
import sys
import unittest
from dataclasses import replace
from fractions import Fraction
from itertools import combinations, permutations, product
from math import comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from batchlib import cuts, flow, rules, surface
from batchlib.design import normalized
from batchlib.score import compare, score


def allocations(size, slots):
    """Enumerate material totals for every assignment of one to four batches."""
    totals = {(0,) * size}
    plans = []
    for _ in range(4):
        for choices in slots:
            # Equal totals have identical costs for every possible continuation.
            totals = {
                used[:i] + (used[i] + 1,) + used[i + 1:]
                for used in totals
                for i in choices
            }
        plans.append(totals)
    return plans


def available(stock, reserved):
    return tuple(max(0, n - r) for n, r in zip(stock, reserved, strict=True))


def purchase_curve(stock, plans):
    """Price each complete assignment by buying exactly its uncovered units."""
    def cost(used):
        return sum(n - have for n, have in zip(used, stock) if n > have)

    return tuple(min(map(cost, choices)) for choices in plans)


def decision(shortages):
    classes = {n if n < 2 else 2 for n in shortages}
    return classes.pop() if len(classes) == 1 else 3


def batches_needed(card):
    # Count the production steps starting below the target.
    return len(range(card.held, card.target, card.output))


def order_oracle(card):
    """Visit every integer stock vector, including the interior of each interval."""
    plans = allocations(len(card.lower), card.slots)
    ranges = [range(a, b + 1) for a, b in zip(card.lower, card.upper)]
    curves = [purchase_curve(available(stock, card.reserved), plans)
              for stock in product(*ranges)]
    columns = tuple(zip(*curves))
    bands = tuple((min(column), max(column)) for column in columns)
    return bands, tuple(map(decision, columns))


def canonical_order(card):
    """Try every material labeling, even when the stock intervals differ."""
    low = available(card.lower, card.reserved)
    high = available(card.upper, card.reserved)
    intervals = tuple(zip(low, high))

    def relabel(order):
        inventory = tuple(intervals[i] for i in order)
        rows = [tuple(sorted(order.index(i) for i in row)) for row in card.slots]
        return inventory, tuple(sorted(rows))

    best = min(map(relabel, permutations(range(len(intervals)))))
    return (*best, batches_needed(card))


class AllocationTests(unittest.TestCase):
    def test_all_small_recipes(self):
        # At most four usable units, so four batches cover every possible capacity.
        choices = ((0,), (1,), (0, 1))
        stocks = list(product(range(3), repeat=2))
        reservations = list(product(range(2), repeat=2))
        for width in range(1, 4):
            for slots in product(choices, repeat=width):
                plans = allocations(2, slots)
                for stock, reserved in product(stocks, reservations):
                    with self.subTest(slots=slots, stock=stock, reserved=reserved):
                        net = available(stock, reserved)
                        curve = purchase_curve(net, plans)
                        capacity = curve.count(0)
                        frontier = cuts.frontier(net, slots)
                        self.assertEqual(frontier.capacity, capacity)
                        self.assertEqual(frontier.deficit(0), 0)
                        self.assertEqual(frontier.curve(4), curve)
                        self.check_orders(stock, reserved, slots, capacity, curve)

    def check_orders(self, stock, reserved, slots, capacity, curve):
        # Two held units and three per batch. Alternate partial and exact batches.
        for needed, target in enumerate((1, 3, 8, 9, 14)):
            extra = (0, *curve)[needed]
            expected = dict(capacity=capacity, needed=needed,
                            feasible=extra == 0, min_extra=extra)
            args = stock, reserved, slots, 3, target, 2
            self.assertEqual(cuts.summarize(*args), expected, args)
            self.assertEqual(flow.solve(*args), expected, args)

    def test_reassignment_and_shared_bottlenecks(self):
        # The last slot forces both earlier slots to switch materials.
        slots = ((0, 1), (1, 2), (0,))
        for solve in (cuts.summarize, flow.solve):
            result = solve((1, 1, 1), (0, 0, 0), slots, 1, 1, 0)
            self.assertEqual(result, dict(capacity=1, needed=1, feasible=True, min_extra=0))

        # The first two slots compete for two units even with surplus elsewhere.
        slots = ((0, 1), (0, 1), (1, 2), (2, 3))
        frontier = cuts.frontier((1, 1, 4, 8), slots)
        self.assertEqual(frontier.supply, (2, 2, 6, 14))
        self.assertEqual(frontier.curve(5), (0, 2, 4, 6, 9))

    def test_limits_and_validation_with_no_demand(self):
        for solve in (cuts.summarize, flow.solve):
            full = solve((64,) * 8, (0,) * 8, (tuple(range(8)),), 16, 128, 128)
            self.assertEqual(full, dict(capacity=512, needed=0, feasible=True, min_extra=0))
            empty = solve((0,) * 8, (64,) * 8, ((0,),) * 8, 1, 128, 0)
            self.assertEqual(empty, dict(capacity=0, needed=128, feasible=False,
                                         min_extra=1024))
            for slots in ((), ((),), ((0, 0),), ((2,),), ((True,),)):
                with self.subTest(solver=solve.__module__, slots=slots):
                    with self.assertRaises(ValueError):
                        solve((1, 1), (0, 0), slots, 1, 0, 0)


class OrderTests(unittest.TestCase):
    def test_every_deficit_interval(self):
        for low in range(65):
            for high in range(low, 65):
                expected = decision(range(low, high + 1))
                self.assertEqual(rules.bounds(low, high), expected, (low, high))
        for pair in ((-1, 1), (2, 1), (0, 65), (False, 1)):
            with self.assertRaises(ValueError):
                rules.bounds(*pair)

    def test_all_two_slot_recipes_with_three_materials(self):
        choices = [row for size in (1, 2, 3) for row in combinations(range(3), size)]
        for slots in product(choices, repeat=2):
            for reserved in product(range(2), repeat=3):
                card = rules.Order((0, 1, 1), (2, 2, 2), reserved, slots, 2, 2, 1)
                with self.subTest(card=card):
                    bands, actions = order_oracle(card)
                    self.assertEqual(card.curve(), bands)
                    for count, action in enumerate(actions, 1):
                        order = replace(card, target=2 * count)
                        self.assertEqual(order.batches, count)
                        self.assertEqual(order.action(), action)

    def test_training_orders_against_all_assignments_and_stocks(self):
        with Path(__file__).with_name("train.jsonl").open(encoding="utf-8") as data:
            for line in data:
                row = json.loads(line)
                cards = tuple(map(rules.Order.parse, row["cards"]))
                self.assertEqual(rules.changed(*cards), row["intervention"])
                cases = zip(cards, row["actions"], row["deficits"], strict=True)
                for card, label, table in cases:
                    with self.subTest(card=card):
                        self.check_training_order(card, label, table)

    def check_training_order(self, card, label, table):
        bands, actions = order_oracle(card)
        batches = batches_needed(card)
        action = actions[batches - 1]
        self.assertEqual(card.batches, batches)
        self.assertEqual(card.curve(), bands)
        self.assertEqual(card.action(), action)
        self.assertEqual(tuple(map(tuple, table)), bands)
        self.assertEqual(label, action)
        self.assertEqual(normalized(card), canonical_order(card))

        # The oracle only prices four batches. Capacity can exceed that horizon.
        for stock, curve in zip((card.upper, card.lower), zip(*bands), strict=True):
            extra = curve[batches - 1]
            for solve in (cuts.summarize, flow.solve):
                result = solve(stock, card.reserved, card.slots,
                               card.output, card.target, card.held)
                self.assertEqual(min(result["capacity"], 4), curve.count(0))
                self.assertEqual(result["needed"], batches)
                self.assertEqual(result["min_extra"], extra)
                self.assertEqual(result["feasible"], extra == 0)

    def test_visible_changes_and_rounding(self):
        card = rules.Order((0, 2, 2), (1, 3, 2), (2, 1, 0), ((0, 1), (1, 2)), 2, 4, 1)
        self.assertEqual(card.stock_key(), ((0, 1, 2), (0, 2, 2), card.slots))
        shifted = replace(card, lower=(0, 3, 2), upper=(1, 4, 2))
        self.assertEqual(rules.changed(card, shifted), "inventory")
        self.assertEqual(rules.changed(card, replace(card, target=6)), "request")
        self.assertEqual(rules.changed(card, replace(card, reserved=(2, 0, 0))), "reserve")
        self.assertEqual(rules.changed(card, replace(card, slots=((0,), (1, 2)))), "slot")

        # Both reservation levels exhaust the first material. Both targets need two batches.
        for same in (replace(card, reserved=(1, 1, 0)), replace(card, target=5)):
            self.assertEqual(normalized(card), normalized(same))
            with self.assertRaises(ValueError):
                rules.changed(card, same)
        with self.assertRaises(ValueError):
            rules.changed(card, replace(shifted, target=6))

    def test_order_limits_and_invalid_choices(self):
        card = rules.Order((0,) * 5, (24,) * 5, (8,) * 5, ((0,),) * 5, 4, 24, 8)
        self.assertEqual(card.batches, 4)
        self.assertEqual(card.curve()[-1], (4, 20))
        self.assertEqual(card.action(), 2)
        for change in (dict(target=8), dict(target=25), dict(output=True),
                       dict(lower=(1,) * 5, upper=(0,) * 5), dict(reserved=(9,) * 5),
                       dict(slots=((1, 0), (2,))), dict(slots=((0, 0), (2,)))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(card, **change)

    def test_tied_materials_and_repeated_slots(self):
        card = rules.Order((2,) * 4, (3,) * 4, (1,) * 4,
                           ((0, 1), (0, 1), (1, 2)), 1, 2, 0)
        expected = canonical_order(card)
        for order in permutations(range(4)):
            slots = tuple(tuple(sorted(order[i] for i in row)) for row in reversed(card.slots))
            self.assertEqual(normalized(replace(card, slots=slots)), expected)
        disjoint = replace(card, slots=((0, 1), (0, 1), (2, 3)))
        self.assertNotEqual(normalized(disjoint), expected)


class MenuTests(unittest.TestCase):
    def test_letters_match_displayed_actions(self):
        card = rules.Order((1, 0, 1), (2, 0, 1), (0, 0, 0), ((0,), (0, 2)), 1, 1, 0)
        # Read across a string to find the letter for each base menu entry.
        letters = ("ABCD", "CDAB", "DCBA", "BADC")
        for menu in permutations(range(4)):
            for form in ("N", "B", "T"):
                with self.subTest(menu=menu, form=form):
                    prompts = surface.views(card, form, menu)
                    choices = [prompt.splitlines()[-5:-1] for prompt in prompts]
                    for view, keys in enumerate(letters):
                        for key, action in zip(keys, menu):
                            self.assertEqual(surface.decode(menu, view, key), action)
                            self.assertIn(f"{key} {surface.ACTIONS[action]}", choices[view])
                    for position in zip(*choices, strict=True):
                        self.assertCountEqual([line[0] for line in position], "ABCD")
                        self.assertCountEqual([line[2:] for line in position], surface.ACTIONS)

    def test_invalid_choices(self):
        menu = (0, 1, 2, 3)
        for letter in ("", "a", "A ", "AB", "E", None):
            with self.assertRaises(ValueError):
                surface.decode(menu, 0, letter)
        for view in (-1, 4, True):
            with self.assertRaises(ValueError):
                surface.decode(menu, view, "A")
        for invalid in ((0, 0, 2, 3), (False, 1, 2, 3), list(menu)):
            with self.assertRaises(ValueError):
                surface.decode(invalid, 0, "A")


def balanced_truth(repeats=1):
    return [list(pair) for pair in product(range(4), repeat=2) for _ in range(repeats)]


def perfect_arm(truth):
    return [[[a] * 4, [b] * 4] for a, b in truth]


class ScoreTests(unittest.TestCase):
    def test_missing_inconsistent_and_consistently_wrong_views(self):
        truth = balanced_truth()
        arm = perfect_arm(truth)
        arm[0][0] = [None] * 4         # 0 -> 0
        arm[1][1] = [1, None, 2, 1]   # 0 -> 1
        arm[6][0] = [3] * 4            # 1 -> 2
        arm[15][1] = [None, 3, 3, 3]  # 3 -> 3

        result = score(truth, arm)
        self.assertEqual(result["k"], 1)
        self.assertEqual(result["all"], dict(n=16, first_joint=13, strict_joint=12))
        self.assertEqual(result["stable"], dict(n=4, first_joint=2, strict_joint=2))
        self.assertEqual(result["changed"], dict(n=12, first_joint=11, strict_joint=10))
        for i, (a, b) in enumerate(truth):
            expected = dict(n=1, first_joint=int(i not in (0, 6, 15)),
                            strict_joint=int(i not in (0, 1, 6, 15)))
            self.assertEqual(result["by_direction"][a][b], expected)
        self.assertEqual(result["views"], {
            "n": 128, "correct": 117, "missing": 6,
            "correct_by_state_view": [[14] * 4, [15, 15, 15, 16]],
            "missing_by_state_view": [[1] * 4, [1, 1, 0, 0]],
        })
        first = [[3, 0, 0, 0, 1], [0, 3, 0, 1, 0], [0, 0, 4, 0, 0], [0, 0, 0, 4, 0]]
        second = [[4, 0, 0, 0, 0], [0, 4, 0, 0, 0], [0, 0, 4, 0, 0], [0, 0, 0, 3, 1]]
        self.assertEqual(result["states"], {
            "n": 32, "consistent": 29, "consistent_by_state": [15, 14],
            "first_confusion_by_state": [first, second],
            "first_confusion": [[a + b for a, b in zip(x, y)] for x, y in zip(first, second)],
        })

        paired = compare(truth, arm, perfect_arm(truth))
        self.check_table(paired["first_joint"], wins=0, losses=3, both=13, neither=0)
        self.check_table(paired["strict_joint"], wins=0, losses=4, both=12, neither=0)
        reverse = compare(truth, perfect_arm(truth), arm)
        self.check_table(reverse["strict_joint"], wins=4, losses=0, both=12, neither=0)

    def check_table(self, table, wins, losses, both, neither):
        # Count all equally likely sign patterns at least as extreme as observed.
        m = wins + losses
        outcomes = range(m + 1)
        two_sided = sum(comb(m, k) for k in outcomes if abs(2 * k - m) >= abs(wins - losses))
        greater = sum(comb(m, k) for k in outcomes if k >= wins)
        self.assertEqual(table["primary_only"], wins)
        self.assertEqual(table["control_only"], losses)
        self.assertEqual(table["both_correct"], both)
        self.assertEqual(table["neither_correct"], neither)
        self.assertEqual(table["discordant"], m)
        self.assertEqual(table["rate_difference"], (wins - losses) / (m + both + neither))
        self.assertEqual(Fraction(table["p_two_sided"]), Fraction(two_sided, 2 ** m))
        self.assertEqual(Fraction(table["p_primary_greater"]), Fraction(greater, 2 ** m))

    def test_paired_sign_probabilities(self):
        cases = [(wins, losses, 16) for wins in range(17) for losses in range(17 - wins)]
        # Include tails close enough to one to expose rounding to a float.
        cases.extend([(1, 63, 64), (63, 1, 64)])
        for wins, losses, n in cases:
            with self.subTest(wins=wins, losses=losses):
                truth = balanced_truth(n // 16)
                primary = perfect_arm(truth)
                control = perfect_arm(truth)
                both = (n - wins - losses) // 2
                for i in range(wins):
                    control[i][1][0] = None
                for i in range(wins, wins + losses):
                    primary[i][0][0] = None
                for i in range(wins + losses + both, n):
                    primary[i][0][0] = control[i][1][0] = None
                paired = compare(truth, primary, control)
                self.assertEqual((paired["n"], paired["k"]), (n, n // 16))
                for name in ("first_joint", "strict_joint"):
                    self.check_table(paired[name], wins, losses, both, n - wins - losses - both)

    def test_invalid_balance_and_predictions(self):
        truth = balanced_truth()
        arm = perfect_arm(truth)
        unbalanced = truth[:-1] + [truth[0]]
        with self.assertRaises(ValueError):
            score(unbalanced, arm)
        for value in (False, 1.0, -1, 4, "A"):
            invalid = perfect_arm(truth)
            invalid[-1][1][-1] = value
            with self.assertRaises(ValueError):
                score(truth, invalid)
            with self.assertRaises(ValueError):
                compare(truth, arm, invalid)


if __name__ == "__main__":
    unittest.main()
