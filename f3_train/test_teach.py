"""离线可证伪测试，使用手工小账和自产校准索引，不加载任何评测题。"""
from dataclasses import replace
from itertools import permutations
from pathlib import Path
import sys
import json
import hashlib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import corpus
import reference
import teach
import verify
from feedback import explain
from invariants import all_keys
from ledger import ABC, ZERO, Op, Task, solve, free, unique, certify
from sheets import training, calibration, parse, user_card, read_card


def hand():
    a = Op((4, 0, 0), 1, 0)
    b = Op((1, 3, 0), 1, 2)
    c = Op((0, 0, 1), 0, 0, available=False)
    d = Op(ZERO, 0, 0, cancel=True)
    mid = (Op(ZERO, 0, 0), Op((-2, 0, 0), 2, 2), Op((0, -1, 1), 0, 2))
    end = (Op((0, 0, 1), 0, 1), Op((10, 0, 0), 0, 0), Op((0, 11, 0), 0, 0))
    return Task((6, 5, 1), ZERO, ZERO, (1, 0, 0), ZERO, (2, 1, 0), ZERO, ZERO,
                5, (ZERO,), (a, b, c, d), mid, end)


def keys(t):
    return all_keys(t, solve(t))


def shift(op, df, de):
    return replace(op, fee=op.fee + df, effort=op.effort + de)


class ExactRules(unittest.TestCase):
    def test_both_directions_cost_real_money_or_time(self):
        x = hand()
        y = replace(x, due=(4, 1, 0))
        self.assertEqual([q.rank for q in solve(x)], [(0, 2), (0, 4), None, (1, 1)])
        self.assertEqual([q.rank for q in solve(y)], [(0, 6), (0, 4), None, (1, 1)])
        self.assertEqual((unique(solve(x)), unique(solve(y))), (0, 1))
        self.assertGreater(certify(y, solve(y)), 0)

    def test_settled_vs_frozen(self):
        t = hand()
        self.assertEqual(solve(t), solve(replace(t, settled=(10, 50, 700))))
        v = replace(t, frozen=(2, 0, 0))
        self.assertEqual(free(v), (4, 5, 1))
        self.assertEqual(unique(solve(v)), 1)
        self.assertEqual(unique(solve(replace(v, correction=(2, 0, 0)))), 0)

    def test_late_arrival_does_not_pay_due(self):
        base = replace(hand(), due=(4, 1, 0), budget=1)
        late = replace(base, late=(2, 0, 0))
        early = replace(base, early=(2, 0, 0))
        self.assertIsNone(solve(late)[0].rank)
        self.assertEqual(unique(solve(early)), 0)
        self.assertEqual(unique(solve(late)), 1)
        self.assertIsNone(solve(replace(early, floor=(0, 0, 1)))[0].rank)

    def test_no_borrowing_or_unapproved_exit(self):
        t = replace(hand(), correction=(-3, 0, 0), early=(10, 0, 0))
        self.assertEqual(solve(t)[0].block, 'material')
        t = replace(hand(), due=(6, 1, 0), budget=1)
        self.assertEqual(unique(solve(t)), 3)
        for field in ('allowed', 'available'):
            exit_action = replace(t.options[-1], **{field: False})
            self.assertIsNone(unique(solve(replace(t, options=(*t.options[:3], exit_action)))))
        self.assertIsNone(unique(solve(replace(t, due=(9, 1, 0)))))

    def test_worst_branch_and_adaptive_recourse(self):
        t = replace(hand(), due=(4, 1, 0), branches=((2, 0, 0), ZERO))
        rows = solve(t)
        self.assertEqual([p[0][2] for p in rows[0].paths], [0, 1])
        self.assertEqual([rows[0].rank, rows[1].rank], [(0, 6), (0, 4)])
        self.assertEqual(unique(rows), 1)
        self.assertEqual(unique(solve(replace(t, branches=(t.branches[0],)))), 0)
        certify(t, rows)

    def test_tie_and_corruption_rejected(self):
        t = hand()
        y = replace(t, options=(t.options[0], replace(t.options[1], effort=0), *t.options[2:]))
        self.assertIsNone(unique(solve(y)))
        z = replace(t, middle=(t.middle[0], t.middle[0], t.middle[2]))
        self.assertIsNone(unique(solve(z)))
        rows = solve(t)
        for bad in (replace(rows[0], rank=(0, 1)), replace(rows[0], paths=((),)), replace(rows[0], block='fee')):
            with self.assertRaises(ArithmeticError):
                certify(t, (bad, *rows[1:]))


class Firewall(unittest.TestCase):
    def test_all_resource_and_option_permutations(self):
        t = replace(hand(), branches=(ZERO, (0, 1, 3)))
        expected = keys(t)
        for columns in permutations(range(3)):
            for menu in permutations(range(4)):
                v = corpus.permute(t, columns, menu, [2, 0, 1], [1, 2, 0], [1, 0])
                self.assertEqual(keys(v), expected)
                self.assertEqual(menu[unique(solve(v))], 0)

    def test_bookkeeping_and_shared_offsets(self):
        t = hand()
        x = replace(t, book=(9, 7, 6), frozen=(3, 2, 5), settled=(80, 30, 0),
                    early=(1, 1, 2), due=(3, 2, 2), late=(4, 4, 4), floor=(4, 4, 4))
        self.assertEqual(keys(x), keys(t))
        y = replace(t, budget=t.budget + 6,
                    options=tuple(shift(q, 1, 9) for q in t.options),
                    middle=tuple(shift(q, 2, 5) for q in t.middle),
                    final=tuple(shift(q, 3, 2) for q in t.final))
        self.assertEqual(keys(t), keys(y))
        opts = tuple(replace(q, use=tuple(v + 2 for v in q.use)) for q in t.options)
        self.assertEqual(keys(t), keys(replace(t, options=opts, book=(8, 7, 3))))

    def test_irrelevant_rows_and_rescaling(self):
        t = hand()
        opts = list(t.options)
        opts[2] = replace(opts[2], fee=99, effort=101, use=(8, 8, 8))
        changed = replace(t, options=tuple(opts))
        self.assertEqual(keys(t)['routes'], keys(changed)['routes'])
        self.assertNotEqual(keys(t)['balance'], keys(changed)['balance'])
        scaled = tuple(replace(a, use=tuple(x * v for x, v in zip((3, 4, 2), a.use))) for a in t.options)
        self.assertEqual(keys(t)['menu'], keys(replace(t, options=scaled))['menu'])
        self.assertNotEqual(keys(t)['routes'], keys(replace(t, due=(4, 1, 0)))['routes'])

    def test_corrupt_reference_fails_closed(self):
        with patch.object(reference, 'PIN', '0' * 64):
            with self.assertRaises(ValueError):
                next(teach.iter_train(1))

    def test_no_old_source_needed(self):
        with patch.object(reference, 'original_cases', side_effect=AssertionError('不应读原题')):
            self.assertEqual(len(list(teach.iter_calibration(2))), 4)
            self.assertEqual(len(list(teach.iter_train(2))), 4)

    def test_reject_injected_reference_collision(self):
        first, _ = next(corpus.stream(calibration=1))
        for k in ('balance', 'menu', 'future', 'routes'):
            protected = reference.load()
            protected[k].add(keys(first.task)[k])
            with patch.object(corpus, 'load', return_value=protected):
                candidate, _ = next(corpus.stream(calibration=1))
                self.assertNotEqual(keys(candidate.task)[k], keys(first.task)[k])

    def test_extension_never_reassigns_a_pair(self):
        def collect(t, c):
            return {v.uid: (v.split, keys(v.task)) for pair in corpus.stream(t, c) for v in pair}
        full = collect(40, 7)
        for part in [collect(0, 7), collect(13, 0), collect(40, 2)]:
            self.assertTrue(all(full[k] == v for k, v in part.items()))
        left = [v for name, v in full.values() if name == 'train']
        right = [v for name, v in full.values() if name == 'calibration']
        for key in left[0]:
            self.assertFalse({v[key] for v in left} & {v[key] for v in right})


class Interface(unittest.TestCase):
    def test_exact_sample_bytes(self):
        folder = ROOT / 'examples'
        for name, lines in (('train', teach.iter_train(2)), ('calibration', teach.iter_calibration(2))):
            raw = b''.join(teach.encoded(r) for r in lines)
            self.assertEqual(raw, (folder / (name + '.jsonl')).read_bytes())
        for row in (folder / 'feedback.jsonl').read_bytes().splitlines():
            obj = json.loads(row)
            i = obj.pop('row')
            self.assertEqual(teach.encoded(obj), teach.encoded(teach.feedback_at('train', i, obj['作答'], 2)))

    def test_no_labels_in_calibration(self):
        cal = next(corpus.examples('calibration', 1))
        train = next(corpus.examples('train', 1))
        self.assertEqual(set(calibration(cal)), {'id', 'user'})
        with self.assertRaises(ValueError):
            training(cal)
        with self.assertRaises(ValueError):
            calibration(train)
        self.assertNotIn(cal.group, user_card(cal))
        self.assertNotIn(cal.uid, user_card(cal))
        with self.assertRaises(ValueError):
            teach.feedback_at('f3', 1, 'A', 1)
        with self.assertRaises(ValueError):
            teach.feedback_at('train', 3, 'A', 1)

    def test_stable_export_prefixes_and_hashes(self):
        info = verify.audit(32, 32)
        for key, gen in [('train', teach.iter_train), ('calibration', teach.iter_calibration)]:
            raw = b''.join(teach.encoded(x) for x in gen(32))
            self.assertEqual(hashlib.sha256(raw).hexdigest(), info['sets'][key]['sha256'])
            self.assertTrue(b''.join(teach.encoded(x) for x in gen(33)).startswith(raw))
        for comparison in info['overlap'].values():
            self.assertFalse(any(comparison.values()))

    def test_no_unknown_input_or_nonpositive_scores(self):
        for k in (True, -1, 9000, '1', 1.0):
            with self.assertRaises(ValueError):
                next(teach.iter_train(k))
        for bad in ('A', '{"choice":"a"}', '{"choice":"A","choice":"A"}', '{"choice":"B","why":2}', None):
            self.assertIsNone(parse(bad))
        self.assertEqual(parse('\n {"choice": "C"} \t'), 'C')
        with self.assertRaises(ValueError):
            teach.evaluate([], 0)
        with self.assertRaises(ValueError):
            teach.evaluate([{'id': 'unknown', 'choice': 'A'}], 1)

    def test_roundtrip_and_followup(self):
        for pair in corpus.stream(32, 0):
            low, high = pair
            for ex in pair:
                task = read_card(user_card(ex))
                self.assertEqual(task, ex.task)
                self.assertEqual(unique(solve(task)), ex.target)
                self.assertTrue(explain(ex, ABC[ex.target])['正确'])
            self.assertGreater(explain(low, ABC[low.reserve])['多花代价'], 0)
            note = explain(high, ABC[low.target])
            if low.role == 'cost':
                self.assertGreater(note['多花代价'], 0)
            else:
                self.assertEqual(sum(note['所选证据']['全部九种续行的首个失败点'].values()), 9)
        with self.assertRaises(ValueError):
            read_card(user_card(low).replace('调配1 ', '调配0 '))

    def test_calibration_scoring(self):
        items = list(corpus.examples('calibration', 4))
        replies = [{'id': ex.uid, 'choice': ABC[ex.target]} for ex in items]
        good = teach.evaluate(replies, 4)
        self.assertEqual((good['both_correct'], good['correct']), (4, 8))
        bad = teach.evaluate([dict(replies[0], choice=None), *replies[1:-1]], 4)
        self.assertEqual((bad['missing'], bad['invalid'], bad['correct']), (1, 1, 6))
        for arr in [replies * 2, [dict(replies[0], extra=1)], [dict(replies[0], choice='X')]]:
            with self.assertRaises(ValueError):
                teach.evaluate(arr, 4)

    def test_truth_not_invariant_under_actual_factor(self):
        for a, b in corpus.stream(32, 0):
            fields = [x for x in a.task.__dataclass_fields__ if getattr(a.task, x) != getattr(b.task, x)]
            self.assertEqual(set(fields), verify.EFFECT[a.axis])
            self.assertNotEqual(a.target, b.target)
            self.assertEqual(a.task.options, b.task.options)
            self.assertEqual(a.task.final, b.task.final)
            self.assertNotEqual(keys(a.task)['balance'], keys(b.task)['balance'])
            self.assertNotEqual(keys(a.task)['routes'], keys(b.task)['routes'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
