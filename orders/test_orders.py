"""Independent checks using only generated questions and the standard library."""

from collections import Counter, defaultdict
import csv
from hashlib import sha256
from io import StringIO
from itertools import combinations
from pathlib import Path
import re
import sys
import unittest
from dataclasses import replace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import orders


def replay(text, reject_full=False):
    """Parse the printed table and move one unit at a time through explicit stacks."""
    limits, initial, bill, gate, *rows = text.splitlines()[-11:]
    wrap, normal = map(int, re.findall(r"\d+", limits))
    cap = dict(pin=normal, ring=normal, wrap=wrap, tag=normal)
    start = dict(zip(cap, map(int, re.findall(r"\d+", initial)), strict=True))
    need = tuple(map(int, re.findall(r"\d+", bill)))
    due, now = map(int, re.findall(r"\d+", gate))
    assert min(*cap.values(), *start.values(), *need, due, now) > 0
    bins = {k: [] for k in cap}

    def used():
        return sum(map(len, bins.values()))

    def put(k, amount):
        for _ in range(amount):
            if bins[k] and bins[k][-1] < cap[k]:
                bins[k][-1] += 1
            elif used() < 5:
                bins[k].append(1)
            else:
                break

    def snapshot():
        assert 1 <= used() <= 5
        for k, stacks in bins.items():
            assert stacks and all(1 <= n <= cap[k] for n in stacks)
            assert all(n == cap[k] for n in stacks[:-1])
        return tuple(sum(v) for v in bins.values())

    for k in cap:
        put(k, start[k])
    states = [snapshot()]
    assert states[0] == tuple(start.values()) and used() == 5
    entries = []
    for row in rows:
        t, action, name, units = row.split()
        assert name in cap and action in ("add", "remove") and int(units) > 0
        entries.append((int(t), action, name, int(units)))
    assert sorted(t for t, *_ in entries) == list(range(now - 6, now)) + [now - 1]
    assert min(entries)[0] >= 1
    for _, action, k, n in sorted(entries, key=lambda row: row[0]):
        if action == "add":
            if not reject_full or used() < 5:
                put(k, n)
        else:
            # The deliberately wrong full-bag rule may leave too few parts.
            # Such a path cannot meet the positive bill after this removal.
            if reject_full and sum(bins[k]) <= n:
                assert k in ("pin", "ring")
                return (), 0
            assert sum(bins[k]) > n
            for _ in range(n):
                if bins[k][-1] == 1:
                    bins[k].pop()
                else:
                    bins[k][-1] -= 1
        states.append(snapshot())
    ok = now <= due and all(have >= want for have, want in zip(states[-1][:2], need, strict=True))
    return tuple(states), int(ok)


def signature(c):
    """Drop names, dates, filler counts, absolute stack limits and release timing."""
    return tuple(sorted((c.stock[i] + c.lots[i] - c.limit,
                         c.need[i] + c.discard[i] - c.limit) for i in range(2)))


def check_pairs(kind, group, labels):
    assert len(set(group)) == len(group) and 2 * sum(labels) == len(group)
    assert len({(sum(c.stock), sum(c.lots), sum(c.removals), sum(c.need), sum(c.discard))
                for c in group}) == 1
    if kind == "timing":
        assert len(group) == 12
        assert len({sum(list(orders.history(c))[-1]) for c in group}) == 1
        flips = Counter()
        for (a, x), (b, y) in combinations(zip(group, labels), 2):
            fields = [key for key in vars(a) if getattr(a, key) != getattr(b, key)]
            if len(fields) == 1:
                flips[fields[0], int(x != y)] += 1
        assert flips == {("first", 1): 6, ("removals", 1): 2, ("removals", 0): 4,
                         ("wrap_limit", 1): 8, ("wrap_limit", 0): 4}
    else:
        assert len(group) == 4
        assert labels[0] != labels[1] and labels[2] != labels[3]
        if kind == "merge":
            assert labels[0] == labels[3] and labels[1] == labels[2]
        elif kind == "transfer":
            assert labels == [1, 0, 1, 0]
            assert replace(group[0], lots=group[1].lots) == group[1]
            assert replace(group[1], wrap_limit=group[2].wrap_limit) == group[2]
            assert replace(group[2], late_cut=True) == group[3]
        else:
            assert group[0].lots == group[1].lots and group[2].stock == group[3].stock


class CheckCSV:
    """Consume the CSV writer one record at a time, with no temporary files."""

    def __init__(self, split, expected):
        self.labeled = split == "train"
        self.expected = expected
        self.header = True

    def write(self, line):
        row, = csv.reader(StringIO(line))
        if self.header:
            assert row == (["question", "answer"] if self.labeled else ["question"])
            self.header = False
        else:
            assert len(row) == (2 if self.labeled else 1)
            label = self.expected.pop(sha256(row[0].encode("ascii")).digest())
            if self.labeled:
                assert row[1] == str(label)
        return len(line)


def shortcuts(c):
    offered = all(c.stock[j] + c.lots[j] >= c.need[j] + c.discard[j] for j in range(2))
    early = c.stock[2] - c.removals[0] <= c.wrap_limit
    winner = int(c.first == "ring") ^ int(not early)
    enough = all(c.need[j] + c.discard[j] <= c.limit or j == winner for j in range(2))
    return offered, enough


def features(text):
    """Read five comparisons and an expiry flag without reading the ordinary limit."""
    limits, start, need, gate, *events = text.splitlines()[-11:]
    wrap = int(limits.split()[3])

    def amounts(line, skip):
        fields = line.split()[skip:]
        return dict(zip(fields[::2], map(int, fields[1::2]), strict=True))

    stock, bill = amounts(start, 1), amounts(need, 2)
    offer, loss, cuts = [], {}, []
    for row in events:
        t, verb, part, units = row.split()
        if part == "wrap":
            cuts.append((int(t), int(units)))
        elif part in bill:
            if verb == "add":
                offer.append((int(t), part, int(units)))
            else:
                loss[part] = int(units)
    (_, i, a), (last, j, b) = sorted(offer)
    (_, first_cut), (cut_time, _) = sorted(cuts)

    def sign(x):
        return (x > 0) - (x < 0)

    key = (stock["wrap"] - first_cut <= wrap, cut_time > last,
           sign(stock[i] + a - stock[j] - b), sign(bill[i] + loss[i] - bill[j] - loss[j]),
           abs(a - b) > abs(bill[i] - bill[j]))
    _, _, due, _, now = gate.split()
    return key, int(now) > int(due)


CORE = {"timing": 32, "merge": 48, "surplus": 48, "transfer": 16}
PAIRS = {"train": 320, "dev": 224}
SWEEPS = {"stable_zero": 144, "stable_one": 144, "triplet": 256}
SHAPES = {(0, 0, 1): 112, (0, 1, 1): 112, (0, 0, 0): 16, (1, 1, 1): 16}


class OrderTests(unittest.TestCase):
    def test_frozen_csv(self):
        from score_orders import score

        buf = StringIO(newline="")
        rows = csv.writer(buf)
        rows.writerow(["question", "answer"])
        for question, case in orders.questions("dev"):
            rows.writerow([question, orders.answer(case)])
        buf.seek(0)
        result = score(buf)
        self.assertEqual(result["minimum_complete_fraction"], 1.0)
        self.assertEqual((result["correct"], result["missing"], result["invalid"]), (6720, 0, 0))
        expected = {"000": 16, "001": 112, "011": 112, "111": 16}
        for pattern, n in expected.items():
            self.assertEqual(result["by_triplet_pattern"][pattern], {"complete": n, "families": n})

        buf = StringIO(newline="")
        rows = csv.writer(buf)
        rows.writerow(["question", "answer"])
        question, _ = next(iter(orders.questions("dev")))
        rows.writerow([question, "yes"])
        buf.seek(0)
        result = score(buf)
        self.assertEqual((result["correct"], result["missing"], result["invalid"]), (0, 6719, 1))
        self.assertEqual(result["minimum_complete_fraction"], 0.0)
        rows.writerow([question, "1"])
        buf.seek(0)
        with self.assertRaises(ValueError):
            score(buf)

    def test_release_tables(self):
        root = Path(__file__).resolve().parent
        for split, count in (("train", 7200), ("dev", 6720)):
            expected = StringIO(newline="")
            orders.write_table(split, expected)
            raw = (root / (split + ".csv")).read_bytes()
            self.assertEqual(raw, expected.getvalue().encode("utf-8"))
            rows = csv.reader(StringIO(raw.decode("utf-8"), newline=""))
            self.assertEqual(next(rows), ["question", "answer"] if split == "train" else ["question"])
            self.assertEqual(sum(1 for _ in rows), count)

    def test_core_controls(self):
        for split in PAIRS:
            groups, scores = Counter(), Counter()
            for kind, group in orders.core_families(split):
                groups[kind] += 1
                labels = []
                for c in group:
                    text = orders.render(c)
                    y = replay(text)[1]
                    labels.append(y)
                    scores[kind] += int(all(shortcuts(c))) == y
                    scores["full", kind] += replay(text, True)[1] == y
                check_pairs(kind, group, labels)
            self.assertEqual(groups, CORE)
            self.assertEqual([scores[k] for k in CORE], [384, 192, 192, 32])
            timing = 228 if split == "train" else 216
            self.assertEqual([scores["full", k] for k in CORE], [timing, 144, 96, 48])

    def test_exhaustive_capacity_selection(self):
        # Infer memberships from printed jobs, using the unit simulator for every label.
        for split, size in PAIRS.items():
            expected, shifts, shapes = Counter(), Counter(), Counter()
            core = {c: kind for kind, group in orders.core_families(split) for c in group}
            self.assertEqual(len(core), 832)
            for base, kind in core.items():
                before = orders.render(base)
                y = replay(before)[1]
                low = replace(base, limit=base.limit - 1)
                high = replace(base, limit=base.limit + 1)
                stable = []
                labels = []
                for other in (low, high):
                    self.assertNotIn(other, core)
                    after = orders.render(other)
                    self.assertEqual(before.replace(f"others {base.limit:02d}", f"others {other.limit:02d}"), after)
                    self.assertEqual(features(before), features(after))
                    states, result = replay(after)
                    self.assertTrue(all(n >= q for n, q in zip(states[-3][:2], other.need, strict=True)))
                    self.assertEqual(states, tuple(orders.history(other)))
                    labels.append(result)
                    if y != result:
                        shifts[other.limit - base.limit, y, result] += 1
                        expected["capacity", (base, other)] += 1
                    else:
                        stable.append(other)

                pattern = (labels[0], y, labels[1])
                self.assertIn(pattern, SHAPES)
                if kind == "transfer" or (kind == "timing" and labels[0] != labels[1]):
                    shapes[pattern] += 1
                    expected["triplet", (low, base, high)] += 1
                    for c in stable:
                        expected["stable_one" if y else "stable_zero", (base, c)] += 1

            actual = Counter((k, g) for k, g in orders.families(split) if k not in CORE)
            self.assertEqual(actual, expected)
            self.assertEqual(shapes, SHAPES)
            self.assertEqual(shifts, {(-1, 1, 0): size - 112, (1, 0, 1): 112})
            pairs = list(orders.capacity_pairs(split))
            self.assertEqual(Counter(pairs), Counter(g for k, g in expected if k == "capacity"))
            self.assertEqual(len({c for pair in pairs for c in pair}), 2 * size)
            sides = Counter((k, g[1].limit - g[0].limit) for k, g in actual if k.startswith("stable_"))
            self.assertEqual(sides, {("stable_zero", -1): 128, ("stable_zero", 1): 16,
                                     ("stable_one", -1): 16, ("stable_one", 1): 128})

    def test_rendered_tables_and_signatures(self):
        texts, signatures = {}, {}
        for split, size in PAIRS.items():
            keys, sigs, lengths = {}, set(), set()
            core = {signature(c) for _, g in orders.core_families(split) for c in g}
            changed = {signature(v) for _, v in orders.capacity_pairs(split)}
            self.assertTrue(core.isdisjoint(changed))
            self.assertEqual((len(core), len(changed)), (23, 13) if split == "train" else (21, 12))
            bases = {c for _, group in orders.families(split) for c in group}
            self.assertEqual(len(bases), 832 + size + 288)
            for base in bases:
                labels = []
                for c, layout in orders.views(base):
                    text = orders.render(c, layout)
                    states, y = replay(text)
                    candidate = tuple(orders.history(c))
                    # Compare at time boundaries. The final simultaneous losses commute.
                    self.assertEqual(states[:-2], candidate[:-2])
                    self.assertEqual(states[-1], candidate[-1])
                    self.assertEqual(orders.answer(c), y)
                    self.assertTrue(all(n >= q for n, q in zip(states[-3][:2], c.need, strict=True)))
                    digest = sha256(text.encode("ascii")).digest()
                    self.assertNotIn(digest, keys)
                    keys[digest] = y
                    sigs.add(signature(c))
                    labels.append(y)
                    lengths.add(len(text))
                self.assertEqual(labels, [labels[0]] * 4 + [0])
            self.assertEqual(lengths, {856})
            self.assertEqual((len(keys), sum(keys.values())), (5 * (832 + size + 288), 2688))
            texts[split], signatures[split] = set(keys), sigs
            sink = CheckCSV(split, keys)
            orders.write_table(split, sink)
            self.assertFalse(sink.header)
            self.assertFalse(keys)
        self.assertTrue(texts["train"].isdisjoint(texts["dev"]))
        self.assertTrue(signatures["train"].isdisjoint(signatures["dev"]))
        self.assertEqual((len(signatures["train"]), len(signatures["dev"])), (42, 39))

    def test_limit_blind_lookup(self):
        # Freeze one label per key from live training references only.
        book = {}
        for _, group in orders.core_families("train"):
            for c in group:
                key, expired = features(orders.render(c))
                self.assertFalse(expired)
                y = orders.answer(c)
                self.assertEqual(book.setdefault(key, y), y)
        self.assertEqual(len(book), 17)

        def predict(text, lookup):
            key, expired = features(text)
            return 0 if expired else lookup[key]

        for split, size in PAIRS.items():
            guesses = ((t, predict(t, book)) for t, _ in orders.questions(split))
            report = orders.grade(split, guesses)
            for kind, count in CORE.items():
                self.assertEqual(report[kind]["families"], count)
                self.assertEqual(report[kind]["complete"], count)
            for kind, count in SWEEPS.items():
                self.assertEqual(report[kind]["families"], count)
                self.assertEqual(report[kind]["complete"], 32 if kind == "triplet" else count)
            row = report["capacity"]
            self.assertEqual((row["complete"], row["families"]), (0, size))
            self.assertEqual(row["per_view"], 2 * size)
            for name in orders.VIEW_NAMES:
                self.assertEqual(row[name + "_correct"], 2 * size if name == "expired" else size)

        # Resolving conflicting training keys by majority cannot separate the pair either.
        votes = defaultdict(Counter)
        for text, c in orders.questions("train"):
            key, expired = features(text)
            if not expired:
                votes[key][orders.answer(c)] += 1
        self.assertEqual(set(votes), set(book))
        majority = {key: int(v[1] > v[0]) for key, v in votes.items()}
        guesses = ((t, predict(t, majority)) for t, _ in orders.questions("dev"))
        self.assertEqual(orders.grade_dev(guesses)["capacity"]["complete"], 0)

    def test_modal_shortcuts(self):
        """Learn a default limit by presentation time and compare two ways to exploit it."""
        counts = defaultdict(Counter)
        for _, c in orders.questions("train"):
            counts[c.present][c.limit] += 1
        typical = {time: freq.most_common(1)[0][0] for time, freq in counts.items()}
        table = {}
        for text, c in orders.questions("train"):
            key, expired = features(text)
            if not expired and c.limit == typical[c.present]:
                y = orders.answer(c)
                self.assertEqual(table.setdefault(key, y), y)
        self.assertEqual(len(table), 17)

        def guess(text, invert):
            key, expired = features(text)
            limits, _, _, gate = text.splitlines()[-11:-7]
            limit = int(limits.split()[-1])
            middle = typical[int(gate.split()[-1])]
            if expired:
                return 0
            if limit == middle:
                return table[key]
            return 1 - table[key] if invert else int(limit > middle)

        for split, size in PAIRS.items():
            panel = {text: replay(text)[1] for text, _ in orders.questions(split)}
            for invert in (True, False):
                replies = {text: guess(text, invert) for text in panel}
                errors = sum(value != panel[text] for text, value in replies.items())
                self.assertEqual(errors, 4 * (288 if invert else 32))
                report = orders.grade(split, replies.items())
                wanted = {**CORE, "capacity": size, "stable_zero": 0, "stable_one": 0, "triplet": 0}
                if not invert:
                    wanted.update(stable_zero=128, stable_one=128, triplet=224)
                self.assertEqual({k: v["complete"] for k, v in report.items()}, wanted)

    def test_worked_example(self):
        job = orders.Case(9, 11, (5, 5, 14, 2), (6, 5), (3, 5), "ring", (7, 5), (4, 3), 10, 10)
        trio = tuple(replace(job, limit=k) for k in (8, 9, 10))
        groups = set(orders.families("dev"))
        self.assertIn(("triplet", trio), groups)
        self.assertIn(("stable_zero", (job, trio[0])), groups)
        self.assertIn(("capacity", (job, trio[2])), groups)
        for c, expected, final in zip(trio, (0, 0, 1), ((4, 7), (5, 7), (7, 7)), strict=True):
            states, y = replay(orders.render(c))
            self.assertEqual((y, states[-1][:2]), (expected, final))

    def test_complete_and_partial_panels(self):
        widths = {"timing": 12, "merge": 4, "surplus": 4, "transfer": 4,
                  "capacity": 2, "stable_zero": 2, "stable_one": 2, "triplet": 3}
        for split, size in PAIRS.items():
            answers = {t: replay(t)[1] for t, _ in orders.questions(split)}
            self.assertEqual(len(answers), 5 * (832 + size + 288))
            report = orders.grade(split, answers.items())
            counts = {**CORE, "capacity": size, **SWEEPS}
            self.assertEqual(set(report), set(counts))
            for kind, count in counts.items():
                row = report[kind]
                self.assertEqual((row["complete"], row["families"]), (count, count))
                self.assertEqual(row["per_view"], count * widths[kind])
                for name in orders.VIEW_NAMES:
                    self.assertEqual(row[name + "_correct"], row["per_view"])

            # Keep just the core and flip jobs, then just the stable neighbors.
            shared = {orders.render(v, a) for k, g in orders.families(split)
                      if k in CORE or k == "capacity" for c in g for v, a in orders.views(c)}
            added = answers.keys() - shared
            self.assertEqual((len(shared), len(added)), (5 * (832 + size), 1440))
            for keys, keep_core in ((shared, True), (added, False)):
                partial = orders.grade(split, ((q, answers[q]) for q in keys))
                for kind, count in counts.items():
                    row = partial[kind]
                    self.assertEqual(row["families"], count)
                    self.assertEqual(row["complete"], count if keep_core and kind not in SWEEPS else 0)

    def test_shared_answers_and_failures(self):
        def missed(replies, split="dev"):
            scores = orders.grade_dev(replies) if split == "dev" else orders.grade(split, replies)
            return {k: row["families"] - row["complete"] for k, row in scores.items()
                    if row["complete"] != row["families"]}

        merge = {c for k, group in orders.core_families("train") if k == "merge" for c in group}
        center = next(b for b, _ in orders.capacity_pairs("train") if b in merge)
        omitted = orders.render(center)
        rest = ((t, replay(t)[1]) for t, _ in orders.questions("train") if t != omitted)
        self.assertEqual(missed(rest, "train"), {"merge": 1, "capacity": 1})

        answers = {t: replay(t)[1] for t, _ in orders.questions("dev")}

        def without(*missing, invalid=None):
            replies = answers.copy()
            for key in missing:
                del replies[key]
            if invalid is not None:
                replies[invalid] = bool(answers[invalid])
            return missed(replies.items())

        trios = [g for k, g in orders.families("dev") if k == "triplet"]
        timing = {c for k, g in orders.core_families("dev") if k == "timing" for c in g}
        low, mid, high = next(g for g in trios if g[1] in timing and
                              tuple(answers[orders.render(c)] for c in g) == (0, 0, 1))
        key = orders.render(mid)
        self.assertEqual(without(key), {"timing": 1, "capacity": 1, "stable_zero": 1, "triplet": 1})
        stable = orders.render(low, True)
        changed = orders.render(replace(high, deadline=high.present - 1))
        self.assertEqual(without(stable), {"stable_zero": 1, "triplet": 1})
        self.assertEqual(without(invalid=changed), {"capacity": 1, "triplet": 1})
        self.assertEqual(without(stable, changed), {"capacity": 1, "stable_zero": 1, "triplet": 1})
        flat = next(g for g in trios if all(answers[orders.render(c)] for c in g))
        self.assertEqual(without(orders.render(replace(flat[1], tags=2))),
                         {"transfer": 1, "stable_one": 2, "triplet": 1})
        with self.assertRaises(ValueError):
            orders.grade_dev([(key, 1), (key.replace("\n", "\r\n"), 1)])
        with self.assertRaises(ValueError):
            orders.grade_dev([("unknown", 1)])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    unittest.main(verbosity=2)
