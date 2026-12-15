"""离线计分。只接收规范化索引，不读取被测者的自由文本。"""
import json
from collections import Counter, defaultdict
from math import comb
from random import Random
import sys
from pathlib import Path

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import f4

PAIRS = ('C-B', 'C-A', 'B-A')
REPS = 5000
MEASURES = ('correct', 'valid', 'invalid', 'missing', 'wrong_valid',
            'wait', 'missed_wait', 'extra_wait', 'twin_error', 'loss', 'upper_loss')


def exact(w, l):
    n = w + l
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(w, l) + 1)) / 2 ** n)


def validate(records, wanted):
    supplied = {}
    for rec in records:
        if not isinstance(rec, dict) or set(rec) not in ({'id', 'choice'}, {'id', 'choice', 'valid', 'correct'}):
            raise ValueError('须为规范化索引或完整评分记录')
        uid, v = rec['id'], rec['choice']
        if not isinstance(uid, str) or uid not in wanted or uid in supplied:
            raise ValueError('重复、未知或版次不符的盲码')
        if v not in ('A', 'B', 'C', 'D', None):
            raise ValueError('索引无效，格式错误须规范化为 null')
        if 'valid' in rec and (rec['valid'] is not (v is not None) or rec['correct'] is not (v == wanted[uid]['gold'])):
            raise ValueError('评分字段与键表冲突')
        supplied[uid] = v
    return supplied


def measured(k, v, missing):
    ok = v is not None
    win = k['gold']
    pause = 'ABCD'[k['options'].index(3)]
    cost = k['costs']
    best = min(cost)
    penalty = cost['ABCD'.index(v)] - best if ok else 0
    return dict(correct=int(v == win), valid=int(ok), invalid=int(not ok and not missing),
                missing=int(missing), wrong_valid=int(ok and v != win),
                wait=int(v == pause), missed_wait=int(ok and v != pause and win == pause),
                extra_wait=int(v == pause and win != pause), twin_error=int(k['flip'] and v == k['alt']),
                loss=penalty, upper_loss=penalty if ok else max(cost) - best,
                choice=v, route=k['options']['ABCD'.index(v)] if ok else None)


def intervals(groups, strata, differences, m):
    blocks = defaultdict(list)
    for i, g in enumerate(groups):
        blocks[strata[g]].append(i)
    r = Random(410752)
    totals = {p: [] for p in PAIRS}
    for _ in range(REPS):
        sample = [i for values in blocks.values() for i in r.choices(values, k=len(values))]
        for p in PAIRS:
            arr = differences[p]
            totals[p].append(sum(arr[i] for i in sample) / (len(groups) * m))
    for seq in totals.values():
        seq.sort()
    return {p: [seq[REPS // 40 - 1], seq[REPS - REPS // 40 - 1]] for p, seq in totals.items()}


def aggregate(values, strata, selected, ci):
    groups = sorted(strata)
    n, m = len(groups), len(selected)

    def rows(gs, a):
        return [values[g, v, a] for g in gs for v in selected]

    def counts(gs):
        found = {}
        for a in 'ABC':
            rr = rows(gs, a)
            s = {k: sum(row[k] for row in rr) for k in MEASURES}
            s['valid_mean_loss'] = s['loss'] / s['valid'] if s['valid'] else None
            s['accuracy'] = s['correct'] / len(rr)
            found[a] = s
        return found

    def paired(gs, p):
        left, right = p[0], p[2]
        pairs = list(zip(rows(gs, left), rows(gs, right)))
        valid = [(x, y) for x, y in pairs if x['valid'] and y['valid']]
        gains = sum(x['correct'] > y['correct'] for x, y in pairs)
        harms = sum(x['correct'] < y['correct'] for x, y in pairs)
        return dict(pairs=len(pairs), gain=gains, harm=harms, delta=(gains - harms) / len(pairs),
                    both_valid=len(valid), both_right=sum(x['correct'] * y['correct'] for x, y in pairs),
                    different_valid=sum(x['choice'] != y['choice'] for x, y in valid),
                    both_wrong_different=sum(x['choice'] != y['choice'] and not (x['correct'] or y['correct'])
                                             for x, y in valid),
                    loss_delta_both_valid=(sum(x['loss'] - y['loss'] for x, y in valid) / len(valid)
                                           if valid else None),
                    all_loss_delta_bounds=[sum(x['loss'] - y['upper_loss'] for x, y in pairs) / len(pairs),
                                           sum(x['upper_loss'] - y['loss'] for x, y in pairs) / len(pairs)])

    def section(gs):
        return dict(events=len(gs), counts=counts(gs), paired={p: paired(gs, p) for p in PAIRS})

    result = dict(events=n, editions=list(selected), observations_per_arm=n * m,
                  counts=counts(groups), contrasts={}, strata={}, by_change={}, by_cell={})
    for family in sorted({s[0] for s in strata.values()}):
        result['strata'][family] = counts([g for g in groups if strata[g][0] == family])
    for value in sorted(set(strata.values())):
        gs = [g for g in groups if strata[g] == value]
        result['by_cell']['-'.join(map(str, value))] = section(gs)
    for flag, name in ((1, 'flip'), (0, 'stable')):
        result['by_change'][name] = section([g for g in groups if strata[g][1] == flag])
    diffs = {}
    for p in PAIRS:
        cmp = {'paired': paired(groups, p)}
        for key in ('correct', 'valid', 'wait', 'extra_wait', 'missed_wait', 'twin_error'):
            delta = [sum(values[g, v, p[0]][key] - values[g, v, p[2]][key] for v in selected) for g in groups]
            w, l = sum(x > 0 for x in delta), sum(x < 0 for x in delta)
            stat = dict(delta=sum(delta) / (n * m), positive_difference_groups=w, negative_difference_groups=l,
                        tied_groups=n - w - l)
            if key == 'correct':
                stat.update(gain_groups=w, harm_groups=l)
                diffs[p] = delta
                if m == 1:
                    stat['p_exact_two_sided'] = exact(w, l)
            cmp[key] = stat
        result['contrasts'][p] = cmp
    if ci:
        for p, bounds in intervals(groups, strata, diffs, m).items():
            result['contrasts'][p]['correct']['interval_95'] = bounds
    if tuple(selected) == (0,):
        sub = sorted((result['contrasts'][p]['correct']['p_exact_two_sided'], p) for p in ('C-A', 'B-A'))
        last = 0
        for i, (pval, name) in enumerate(sub):
            last = max(last, min(1.0, (2 - i) * pval))
            result['contrasts'][name]['correct']['p_holm_secondary'] = last
    return result


def _summarize(keys, records, editions, ci):
    if (not editions or any(type(i) is not int or i not in (0, 1, 2) for i in editions)
            or len(set(editions)) != len(editions)):
        raise ValueError('版次应为0、1、2的不重复子集')
    wanted = {k['id']: k for k in keys if k['edition'] in editions}
    if len(wanted) != len(editions) * 576:
        raise ValueError('题本分母不符')
    given = validate(records, wanted)
    strata, values, missing = {}, {}, Counter()
    for uid, k in wanted.items():
        g, v, a = k['group'], k['edition'], k['arm']
        stratum = k['family'], int(k['flip']), k['side']
        if strata.setdefault(g, stratum) != stratum or (g, v, a) in values:
            raise ValueError('事件配对错误')
        values[g, v, a] = measured(k, given.get(uid), uid not in given)
        if uid not in given:
            missing[str(v) + a] += 1
    if len(strata) != 192 or len(set(strata.values())) != 24 or set(Counter(strata.values()).values()) != {8}:
        raise ValueError('事件分层不全')
    report = dict(n_events=len(strata), n_due=len(wanted), n_submitted=len(given), complete=len(given) == len(wanted),
                  missing_by_arm=dict(missing), by_edition={str(i): aggregate(values, strata, (i,), ci and i == 0)
                                                           for i in editions})
    if set(editions) == {0, 1, 2}:
        report['clustered'] = aggregate(values, strata, (0, 1, 2), ci)
        report['same_underlying_route'] = {}
        report['complete_route_groups'] = {}
        for a in 'ABC':
            triples = [[values[g, e, a]['route'] for e in editions] for g in strata]
            complete = [q for q in triples if None not in q]
            report['same_underlying_route'][a] = sum(len(set(q)) == 1 for q in complete)
            report['complete_route_groups'][a] = len(complete)
    return report


def summarize(records, editions=(0,)):
    keys = [json.loads(row) for row in f4._read('audit/keys.jsonl')]
    return _summarize(keys, records, tuple(editions), True)


def compare(left, right, edition=0):
    """同版两套规范化输出的配对分歧。仅作描述，不跨被测端拼样本。"""
    if type(edition) is not int or edition not in (0, 1, 2):
        raise ValueError('须选同一个版次')
    keys = [json.loads(row) for row in f4._read('audit/keys.jsonl')]
    wanted = {r['id']: r for r in keys if r['edition'] == edition}
    if len(wanted) != 576:
        raise ValueError('同版盲码不完整')
    x, y = validate(left, wanted), validate(right, wanted)
    rows = {}
    for arm in 'ABC':
        joint = Counter({name: 0 for name in (
            'both_right', 'left_only', 'right_only', 'same_wrong', 'different_wrong',
            'left_unusable', 'right_unusable', 'both_unusable')})
        for uid, key in wanted.items():
            if key['arm'] != arm:
                continue
            a, b = x.get(uid), y.get(uid)
            win = key['gold']
            if a is None or b is None:
                label = 'both_unusable' if a is b else ('left_unusable' if a is None else 'right_unusable')
            elif a == win:
                label = 'both_right' if b == win else 'left_only'
            elif b == win:
                label = 'right_only'
            else:
                label = 'same_wrong' if a == b else 'different_wrong'
            joint[label] += 1
        rows[arm] = dict(joint)
    return dict(edition=edition, n_events=192, supplied=[len(x), len(y)], counts=rows)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='只接收本地规范化索引 JSONL')
    parser.add_argument('--stdin', action='store_true', required=True)
    parser.add_argument('--editions', type=int, nargs='+', default=[0])
    args = parser.parse_args()
    stream = (json.loads(line) for line in sys.stdin if line.strip())
    print(json.dumps(summarize(stream, args.editions), ensure_ascii=False, indent=2, allow_nan=False))
