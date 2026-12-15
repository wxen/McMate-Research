"""重新读入最终用户文本，核查精确路径、成对损益、跨集合排除和可复现摘要。"""
import argparse
from collections import Counter
from dataclasses import fields
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus import DEFAULT, stream, random_for
from craft import VERSION, AXES
from feedback import explain
from invariants import KEYS, all_keys
from ledger import ABC, solve, unique, certify
from reference import load, PIN
from sheets import training, calibration, read_card, parse
from teach import encoded

ROOT = Path(__file__).resolve().parent
EFFECT = {'order': {'due'}, 'posting': {'correction'}, 'freeze': {'frozen'},
          'arrival': {'early', 'late'}, 'branch': {'branches'}, 'finish': {'floor'},
          'budget': {'budget'}, 'effort': {'middle'}}


def require(ok, message):
    if not ok:
        raise ArithmeticError(message)


def verify_pair(lo, hi):
    t, u = lo.task, hi.task
    delta = {f.name for f in fields(t) if getattr(t, f.name) != getattr(u, f.name)}
    require(delta == EFFECT[lo.axis], '改变了其他事实')
    require(lo.target != hi.target and lo.material == hi.material and lo.reserve == hi.reserve, '组内标记不符')
    i = lo.material
    for name in delta & {'early', 'late', 'due', 'frozen', 'correction', 'floor'}:
        a, b = getattr(t, name), getattr(u, name)
        require([k for k in range(3) if a[k] != b[k]] == [i], '多材料同时变化')
    if lo.axis == 'arrival':
        require(t.early[i] + t.late[i] == u.early[i] + u.late[i] and t.early[i] > u.early[i], '批次未守恒')
    if lo.axis == 'branch':
        require(len(t.branches) == 2 and
                sum(p != q for a, b in zip(t.branches, u.branches) for p, q in zip(a, b)) == 1, '分支改变超过一项')
    if lo.axis == 'effort':
        require(sum(a.effort < b.effort for a, b in zip(t.middle, u.middle)) == 1
                and sum(a != b for a, b in zip(t.middle, u.middle)) == 1
                and all((a.use, a.fee) == (b.use, b.fee) for a, b in zip(t.middle, u.middle)), '非纯工时变化')
    spend, keep = lo.target, lo.reserve
    require(not t.options[spend].cancel and not t.options[keep].cancel and
            t.options[spend].use[i] > t.options[keep].use[i], '没有实质性的两种留料动作')
    require(all(not w.rows[j].block for w in (lo, hi) for j in (spend, keep)), '首步不可支付')
    require(lo.rows[keep].rank is not None and lo.rows[keep].rank > lo.rows[spend].rank, '过度预留无代价')
    if lo.role == 'cancel':
        require(u.options[hi.target].cancel and all(a.cancel or d.rank is None for a, d in zip(u.options, hi.rows)),
                '撤回时仍有常规方案')
    else:
        require(keep == hi.target, '受压未选择保留方案')
        require((hi.rows[spend].rank is None) == (lo.role == 'blocked'), '损失类别不符')


class Accumulator:
    def __init__(self, split):
        self.split = split
        self.hashes = {k: set() for k in (*KEYS, 'text')}
        self.effect = Counter()
        self.counts = Counter()
        self.labels = [Counter(), Counter()]
        self.prices = {'overkeep': [], 'overspend': []}
        self.max_bytes = 0
        self.sha = hashlib.sha256()
        self.buffer = []
        self.batch = 0

    def flush(self):
        if not self.buffer:
            return
        random_for('batch', self.split, self.batch).shuffle(self.buffer)
        for data in self.buffer:
            self.sha.update(data)
        self.batch += 1
        self.buffer.clear()

    def row(self, ex):
        line = encoded(training(ex) if self.split == 'train' else calibration(ex))
        obj = json.loads(line)
        if self.split == 'train':
            require(set(obj) == {'messages'} and [m['role'] for m in obj['messages']] == ['user', 'assistant'],
                    '训练字段不符')
            user = obj['messages'][0]['content']
            require(parse(obj['messages'][1]['content']) == ABC[ex.target], '训练索引错误')
        else:
            require(set(obj) == {'id', 'user'} and obj['id'] == ex.uid, '校准输入泄露答案或字段错误')
            user = obj['user']
        self.buffer.append(line)
        if len(self.buffer) == 64:
            self.flush()
        task = read_card(user)
        require(task == ex.task, '题面没有还原原物理任务')
        rows = solve(task)
        self.counts['policies'] += certify(task, rows)
        require(rows == ex.rows and unique(rows) == ex.target, '回读与目标不符')
        self.counts['rows'] += 1
        self.counts['first_actions'] += 4
        self.counts['branch_route_slots'] += 4 * 9 * len(task.branches)
        self.counts['two_branches'] += len(task.branches) == 2
        self.counts['changed_followup'] += len({p[0][2:] for p in rows[ex.target].paths}) > 1
        self.counts['approved_exit_fails'] += any(a.cancel and not q.block and not q.rank
                                                   for a, q in zip(task.options, rows))
        self.counts['exit_not_payable'] += any(a.cancel and bool(q.block) for a, q in zip(task.options, rows))
        self.counts['exit_wins'] += task.options[ex.target].cancel
        self.counts['permission_limited'] += any(not a.allowed for a in task.options)
        self.counts['late_shortage'] += any(not q.block and q.rank is None for q in rows)
        self.counts['terminal_stock_positive'] += any(task.floor)
        expenses = {j: a.fee + a.effort for j, (a, q) in enumerate(zip(task.options, rows))
                    if not q.block and not a.cancel}
        cheapest = {j for j in expenses if expenses[j] == min(expenses.values())}
        self.counts['myopic_unique_hit'] += cheapest == {ex.target}
        self.counts['myopic_including_ties'] += ex.target in cheapest
        self.counts['myopic_unique_choice'] += len(cheapest) == 1
        self.labels[ex.side][ABC[ex.target]] += 1
        self.max_bytes = max(self.max_bytes, len(user.encode('utf-8')))
        # 对所有选项，包括不会导出的错误项，核验失败证明和可行证据。
        for j, name in enumerate(ABC):
            note = explain(ex, name)
            require(note['正确'] == (j == ex.target) and note['最优首步'] == ABC[ex.target], '反馈不一致')
            if not rows[j].block and rows[j].rank is None:
                require(sum(note['所选证据']['全部九种续行的首个失败点'].values()) == 9, '失败证明缺项')
        ids = all_keys(task, rows)
        ids['text'] = hashlib.sha256(user.encode()).hexdigest()
        return ids

    def pair(self, pair):
        lo, hi = pair
        verify_pair(lo, hi)
        self.counts['pairs'] += 1
        self.counts[lo.role] += 1
        self.effect[lo.axis] += 1
        self.prices['overkeep'].append(lo.rows[lo.reserve].rank[1] - lo.rows[lo.target].rank[1])
        if lo.role == 'cost':
            self.prices['overspend'].append(hi.rows[lo.target].rank[1] - hi.rows[hi.target].rank[1])
        s, r = lo.task.options[lo.target], lo.task.options[lo.reserve]
        self.counts['expensive_now_better'] += s.fee + s.effort > r.fee + r.effort
        base, pressure = self.row(lo), self.row(hi)
        for name in self.hashes:
            require((base[name] == pressure[name]) == (name in ('menu', 'future')), '组内对照键不符')
            for h in {base[name], pressure[name]}:
                require(h not in self.hashes[name], '组间指纹重复')
                self.hashes[name].add(h)

    def finish(self):
        self.flush()
        n = self.counts['pairs']
        if n % 32 == 0:
            require(all(self.effect[k] == n // 8 for k in AXES), '分层错误')
            require(all(row[c] == n // 4 for row in self.labels for c in ABC), '字母不均衡')
            require([self.counts[k] for k in ('blocked', 'cost', 'cancel', 'expensive_now_better')] ==
                    [n // 2, 3 * n // 8, n // 8, n // 4], '配额不符')
        result = dict(counts=dict(self.counts), by_factor=dict(self.effect), label_by_side=list(map(dict, self.labels)),
                      max_user_bytes=self.max_bytes, sha256=self.sha.hexdigest(),
                      distinct={k: len(v) for k, v in self.hashes.items()})
        for key, charges in self.prices.items():
            if charges:
                require(min(charges) > 0, '未产生严格损失')
                result[key] = dict(n=len(charges), min=min(charges), median=median(charges),
                                   max=max(charges), total=sum(charges))
        return result


def audit(train=DEFAULT['train'], calibration=DEFAULT['calibration']):
    accum = {s: Accumulator(s) for s in DEFAULT}
    reserve = load()
    stats = Counter()
    identifiers = set()
    for pair in stream(train, calibration, stats):
        for row in pair:
            require(row.uid not in identifiers, '标识重复')
            identifiers.add(row.uid)
        accum[pair[0].split].pair(pair)
    checks = {k: a.finish() for k, a in accum.items()}
    require(checks['train']['counts']['pairs'] == train and checks['calibration']['counts']['pairs'] == calibration,
            '行数不完整')
    x, y = accum['train'].hashes, accum['calibration'].hashes
    overlap = {'train_calibration': {k: len(x[k] & y[k]) for k in x}}
    for split, values in (('train', x), ('calibration', y)):
        overlap[split + '_reference'] = {k: len(values[k] & reserve[k]) for k in KEYS}
    require(not any(v for a in overlap.values() for v in a.values()), '跨集合重合')
    return dict(version=VERSION, protected_digest=PIN, protected_events=192,
                protected_distinct={k: len(v) for k, v in reserve.items()},
                sets=checks, overlap=overlap, generation=dict(stats))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='全量独立性、物理路径和标签校验')
    parser.add_argument('--max-size', action='store_true', help='检查当前版本可生成的最长前缀')
    args = parser.parse_args()
    if args.max_size:
        from corpus import LIMIT
        result = audit(**LIMIT)
        snapshot = ROOT / 'verification-max.json'
    else:
        result = audit()
        snapshot = ROOT / 'verification.json'
    require(json.loads(snapshot.read_bytes()) == result, '与冻结统计有差异')
    print(json.dumps(result, sort_keys=True, indent=2))
