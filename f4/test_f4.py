"""不使用外部记录的可证伪单元及全量集成检查。"""
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from collections import Counter
from dataclasses import replace
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit
import build
import cards
import f4
import horizon
import independent
import route
import scenes
import score


class Rules(unittest.TestCase):
    def setUp(self):
        # 0号点的第二个出口跨层。1号点为交付处，0号点可取，需连续停三次。
        roads = (((1, 3), (4, 0), (2, 2)), ((2, 1), (0, 2), (3, 2)),
                 ((0, 1), (1, 3), (3, 2)), ((0, 2), (1, 3), (2, 1)),
                 ((0, 0), (5, 2), (6, 2)), ((4, 1), (6, 2), (7, 1)),
                 ((4, 1), (5, 2), (7, 1)), ((4, 1), (5, 2), (6, 1)))
        self.b = route.Map(roads, (3, 0, 0, 1, 0, 0, 0, 1), 1, 2, 1)
        self.s = route.State(0, 137, 0, 0, 0)

    def apply(self, *log):
        return route.replay(self.b, self.s, log)[0]

    def test_receipt_only(self):
        x = self.apply(('rest', 2), ('pend', 1), ('ask', 1))
        self.assertEqual((x.node, x.held, x.paid), (0, 0, 2))
        self.assertEqual(route.solve(self.b, x)[3][0], 4)

    def test_move_breaks_partial(self):
        s = self.apply(('rest', 2), ('go', 1), ('go', 0), ('rest', 1))
        self.assertEqual((s.node, s.held, s.paid), (0, 0, 1))

    def test_return_with_packet(self):
        s = self.apply(('rest', 3), ('go', 1), ('go', 0))
        self.assertEqual((s.node, s.held, s.paid, s.live & 1), (0, 1, 0, 0))
        self.assertEqual(route.winner(route.solve(self.b, s)), 0)

    def test_expire_and_renew(self):
        s = self.apply(('rest', 2), ('dry', 0), ('rest', 5), ('open', 0), ('rest', 1))
        self.assertEqual((s.paid, s.held), (1, 0))
        self.assertEqual(self.apply(('rest', 2), ('open', 0)).paid, 0)
        self.assertEqual(self.apply(('rest', 2), ('dry', 7)).paid, 2)

    def test_departure_exactly_at_shift(self):
        b = replace(self.b, end=4)
        s = replace(self.s, held=1)
        res = route.solve(b, s)
        self.assertEqual(res[1][0], 6)
        self.assertEqual(res[3], (3, 1, (3, 3, 1)))
        self.assertEqual(route.winner(res), 3)
        self.assertEqual(route.winner(route.solve(replace(b, after=0), s)), 1)
        self.assertEqual(route.solve(replace(b, after=0), replace(s, fast=1))[1][0], 1)

    def test_terminal_empty_and_premature_delivery(self):
        self.assertEqual(self.apply(('go', 0)).node, self.b.end)
        with self.assertRaises(ValueError):
            self.apply(('rest', 3), ('go', 0))
        with self.assertRaises(ValueError):
            route.solve(self.b, replace(self.s, node=self.b.end, held=1))

    def test_tie_even_if_first_unique(self):
        self.assertIsNone(route.winner([(3, 2, ()), (4, 1, ()), (5, 1, ()), (6, 1, ())]))
        self.assertIsNone(route.winner([(3, 1, ()), (3, 1, ()), (6, 1, ()), (6, 1, ())]))
        b = replace(self.b, end=4, shift=5)
        s = replace(self.s, held=1)
        self.assertIsNone(route.winner(route.solve(b, s)))

    def test_wrong_proof_rejected(self):
        res = list(route.solve(self.b, self.s))
        d, n, path = res[3]
        for bad in ((d + 1, n, path), (d - 1, n, path), (d, n + 1, path)):
            res[3] = bad
            with self.assertRaises(ArithmeticError):
                horizon.certify(self.b, self.s, res)


class Offline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build.build()
        cls.keys = [json.loads(b) for b in cls.data['audit/keys.jsonl'].splitlines()]
        cls.events = [json.loads(b) for b in cls.data['audit/events.jsonl'].splitlines()]
        cls.fixture = patch.object(f4, '_read', side_effect=lambda name: cls.data[name].splitlines())
        cls.fixture.start()
        f4._answers.cache_clear()

    @classmethod
    def tearDownClass(cls):
        cls.fixture.stop()
        f4._answers.cache_clear()

    def test_preflight(self):
        self.assertEqual(audit.pilot(), {'flip': 106, 'stable': 106, 'tie': 44})
        self.assertEqual(len(self.events), 192)
        self.assertEqual(len(self.keys), 1728)
        self.assertEqual(sum(e['facts']['wait'] for e in self.events), 48)

    def test_single_change(self):
        for ev in self.events:
            c = ev['case']
            self.assertNotEqual(c['history'][c['edit']], c['alt'])
            self.assertNotEqual(ev['here'], ev['twin'])
            for test in ev['checks']:
                p, q = test['primary'], test['twin']
                self.assertEqual(p['paths'], 1)
                self.assertEqual(q['paths'], 1)
                self.assertEqual(p['gold'] != q['gold'], bool(ev['facts']['flip']))

    def test_held_state_balance_and_repetition(self):
        hist = Counter((k['family'], k['side'], k['flip']) for k in self.keys if k['edition'] == 0 and k['arm'] == 'C')
        self.assertEqual(len(hist), 24)
        self.assertEqual(set(hist.values()), {8})
        self.assertEqual(Counter(e['facts']['back'] for e in self.events), {0: 20, 1: 124, 2: 48})
        idle = [e for e in self.events if e['facts']['idle_win']]
        self.assertEqual(len(idle), 12)
        self.assertTrue(all(e['here']['fast'] == 0 and e['case']['board']['after'] == 1 for e in idle))

    def test_interface_limits(self):
        for invalid in (-1, 3, True, 1.0, '0', None):
            with self.assertRaises(ValueError):
                list(f4.iter_requests(invalid))
        with self.assertRaises(KeyError):
            f4.grade('f' * 24, '{"choice":"A"}')
        for bad in (None, 12, {}, 'A', '[]', '{"choice":"a"}', '{"choice":"AA"}',
                    '{"choice":"A","choice":"A"}', '{"choice":"A","other":1}', '{"choice":"A"}!',
                    '{"choice":"\\u0041"}', '```{"choice":"A"}```', '\u00a0{"choice":"A"}'):
            self.assertIsNone(f4.parse(bad))
        for c in 'ABCD':
            self.assertEqual(f4.parse('\r\n{ "choice" : "' + c + '" }\t'), c)

    def test_intervention_and_menu_blindness(self):
        for ed in range(3):
            triplets, counts = {}, Counter()
            index = {k['id']: k for k in self.keys if k['edition'] == ed}
            for req in f4.iter_requests(ed):
                self.assertEqual(set(req), {'id', 'user'})
                key = index[req['id']]
                self.assertLess(len(req['user'].encode()), 3300)
                triplets.setdefault(key['group'], {})[key['arm']] = req['user']
                if key['arm'] == 'A':
                    counts[req['user'].splitlines()[-2], key['gold']] += 1
            self.assertEqual(len(counts), 96)
            self.assertEqual(set(counts.values()), {2})
            for group, items in triplets.items():
                self.assertEqual(len(items['B']), len(items['C']))
                self.assertEqual(len(items['B'].encode()), len(items['C'].encode()))
                for arm in 'BC':
                    lines = items[arm].splitlines()
                    self.assertEqual(items['A'].splitlines(), lines[:19] + lines[20:])
                self.assertTrue(all(group not in u for u in items.values()))

    def test_bad_summary_and_graph(self):
        case, pair, _ = next(scenes.generate())
        win = pair[0][2]
        style = cards.make_style(case, 0, 0, win, win, (0, 1, 2, 3))
        user = cards.render(case, style, 'C')
        bad = user.splitlines()
        a = bad[19].index('持件') + 2
        bad[19] = bad[19][:a] + str(1 - int(bad[19][a])) + bad[19][a + 1:]
        with self.assertRaises(ValueError):
            independent.read('\n'.join(bad))
        self.assertEqual(independent.program_choice(user), independent.program_choice('\n'.join(bad)))
        with self.assertRaises(ValueError):
            independent.read(user.replace('/*', '/1', 1))

    def test_strict_disagreement(self):
        k = self.keys[0]
        correct = f4.grade(k['id'], '{"choice":"' + k['gold'] + '"}')
        self.assertTrue(correct['correct'])
        bad = f4.grade(k['id'], 'bad')
        self.assertEqual(bad, dict(id=k['id'], valid=False, choice=None, correct=False))
        report = score._summarize(self.keys, [bad], (0,), False)
        group = report['by_edition']['0']['counts'][k['arm']]
        self.assertEqual((group['invalid'], group['missing'], group['correct']), (1, 191, 0))
        self.assertFalse(report['complete'])
        self.assertEqual(sum(report['missing_by_arm'].values()), 575)
        for wrong in ([correct, correct], [dict(correct, correct=False)],
                      [dict(id=k['id'], choice='a')], [dict(id=k['id'], choice=None, extra=1)]):
            with self.assertRaises(ValueError):
                score._summarize(self.keys, wrong, (0,), False)
        for eds in ((False,), (1,), (0, 0), (3,), ()):
            with self.assertRaises(ValueError):
                score._summarize(self.keys, [correct], eds, False)

    def test_program_recovers_every_key(self):
        records = (f4.grade(q['id'], independent.program_choice(q['user']))
                   for ed in range(3) for q in f4.iter_requests(ed))
        summary = score.summarize(records, (0, 1, 2))
        self.assertTrue(summary['complete'])
        self.assertEqual(summary['n_events'], 192)
        self.assertEqual(summary['n_due'], 1728)
        self.assertEqual(summary['same_underlying_route'], dict(A=192, B=192, C=192))
        self.assertEqual(summary['clustered']['counts']['A']['correct'], 576)
        self.assertNotIn('p_exact_two_sided', summary['clustered']['contrasts']['C-B']['correct'])
        self.assertEqual(summary['by_edition']['0']['contrasts']['C-B']['correct']['p_exact_two_sided'], 1)

    def test_known_disagreement_and_harm(self):
        for wrong, sign in [('B', 1), ('C', -1)]:
            records = ({'id': k['id'], 'choice': k['alt'] if k['arm'] == wrong else k['gold']}
                       for k in self.keys if k['edition'] == 0)
            summary = score.summarize(records)['by_edition']['0']
            cmp = summary['contrasts']['C-B']['correct']
            self.assertEqual(cmp['delta'], sign * .5)
            self.assertEqual(cmp['interval_95'], [sign * .5] * 2)
            self.assertEqual(cmp['p_exact_two_sided'], 2 ** -95)
            self.assertEqual(summary['counts'][wrong]['loss'], 320)
            self.assertEqual(summary['by_change']['stable']['paired']['C-B']['different_valid'], 0)
        self.assertAlmostEqual(score.exact(3, 1), 0.625)
        self.assertEqual(score.exact(0, 0), 1)

    def test_disagreements_between_two_sets(self):
        rows = [k for k in self.keys if k['edition'] == 0]
        def run(use_alt):
            return [dict(id=k['id'], choice=k['alt'] if use_alt else k['gold']) for k in rows]
        found = score.compare(run(False), run(True))
        for stats in found['counts'].values():
            self.assertEqual(sum(stats.values()), 192)
            self.assertEqual((stats['left_only'], stats['both_right']), (96, 96))
        self.assertEqual(score.compare([], [])['counts']['A']['both_unusable'], 192)
        with self.assertRaises(ValueError):
            score.compare(run(False), run(True), 2)

    def test_archive_and_integrity(self):
        manifest = json.loads(self.data['manifest.json'])
        for name, meta in manifest['files'].items():
            self.assertEqual(meta['sha256'], hashlib.sha256(self.data[name]).hexdigest())
        content = build.package(self.data)
        self.assertEqual(content, build.package(dict(reversed(list(self.data.items())))))
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            self.assertIsNone(z.testzip())
            self.assertNotIn('f4/result_dir.txt', z.namelist())
            self.assertTrue(all(q.startswith('f4/') and '..' not in q for q in z.namelist()))

    def test_manifest_refuses_corruption(self):
        name = f4.EDITIONS[0]
        read = f4._read
        with patch.object(f4, '_read', audit_read), patch.object(Path, 'read_bytes',
                          side_effect=[self.data['manifest.json'], self.data[name][:-1] + b'x']):
            with self.assertRaises(ValueError):
                list(f4.iter_requests())
        self.assertIs(f4._read, read)


audit_read = f4._read

if __name__ == '__main__':
    unittest.main(verbosity=2)
