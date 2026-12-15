"""生成、发布前穷举审计和程序对照。全部输入为本地自编规则。"""
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from itertools import permutations, product
from statistics import median

import cards
import independent as second
from horizon import certify
from f4 import EDITIONS
from route import replay, solve
from scenes import FAMILIES, SEED, generate, rng


def require(condition, note):
    if not condition:
        raise ValueError(note)


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def jsonl(rows):
    return ''.join(dump(row) + '\n' for row in rows).encode('utf-8')


def identifier(*parts):
    return hashlib.sha256(dump([SEED, *parts]).encode('utf-8')).hexdigest()[:24]


def pilot():
    count = Counter()
    for a, b, c, d in product(range(1, 5), repeat=4):
        left, right = a + 1 + c, b + 1 + d
        count['flip' if left < right else 'stable' if right < left else 'tie'] += 1
    return dict(count)


def schedule(edition):
    """三轮，每个事件每轮只出现一次。六种臂次序各32次。"""
    orders = list(permutations('ABC')) * 32
    r = rng('order', edition)
    r.shuffle(orders)
    result, last = [], {}
    for t in range(3):
        for _ in range(10000):
            wave = r.sample(range(192), 192)
            if all(len(result) + j - last.get(g, -576) >= 40 for j, g in enumerate(wave)):
                break
        else:
            raise ValueError('题序未达间隔')
        for g in wave:
            last[g] = len(result)
            result.append((g, orders[g][t]))
    return result


def effects(case, pair):
    (s, paths, a), (twin, other, b) = pair
    board = case.board
    node = s.node
    crosses = 0
    for step in paths[a][2]:
        if step < 3:
            node, cost = board.roads[node][step]
            crosses += int(cost == 0)
    first = sorted(row[0] for row in paths)
    work = int(not s.held and bool(s.live >> s.node & 1))
    log = case.history
    visited = []
    for p in range(1, len(log) + 1):
        visited.append(replay(board, case.start, log[:p])[0].node)
    require(s != twin, '单笔对照未改变可见状态')
    require(len(log) == len(case.twin()) and sum(x != y for x, y in zip(log, case.twin())) == 1,
            '单笔对照不唯一')
    if case.family == 'site':
        require(log[case.edit][1] in visited, '未到过目标')
    return dict(flip=int(a != b), side=case.side, held=s.held, work=work, wait=int(a == 3),
                idle_win=int(a == 3 and not work), service_win=int(a == 3 and work),
                leave_live=int(a != 3 and work), cross=int(crosses > 0),
                actual_rate_change=int(s.fast != board.after), gap=first[1] - first[0],
                best=first[0], steps=len(paths[a][2]), history=len(log),
                moved=replay(board, case.start, log)[1], back=replay(board, case.start, log)[2],
                twin_loss=paths[b][0] - paths[a][0], inverse_loss=other[a][0] - other[b][0],
                same_origin=int(s.node == case.start.node), paid=s.paid)


def controls(case, pair):
    """诊断用的确定性信息消融，均在原图上以真实首步代价评价。"""
    (s, result, a), (_, _, b) = pair
    board = case.board
    ref = [r[0] for r in result]
    observed = {}

    def record(tag, available):
        if available is None:
            observed[tag] = dict(available=0, unique=0, strict=0, optimistic=0)
            return
        choices = [i for i, d in enumerate(available) if d == min(available)]
        observed[tag] = dict(available=1, unique=int(len(choices) == 1),
                             strict=int(choices == [a]), optimistic=int(a in choices),
                             low=min(ref[i] - ref[a] for i in choices),
                             high=max(ref[i] - ref[a] for i in choices))

    def infer(tag, position, net=board):
        if (position.node == net.end and position.held) or (not position.held and not position.live):
            record(tag, None)
        else:
            record(tag, [r[0] for r in solve(net, position)])

    record('full', ref)
    record('twin', [int(i != b) for i in range(4)])
    record('myopic', [w or (1 if s.fast else 6) for _, w in board.roads[s.node]] + [1])
    infer('reset_position', replace(s, node=case.start.node, paid=0 if s.node != case.start.node else s.paid))
    infer('reset_item', replace(s, held=0))
    infer('reset_credit', replace(s, paid=0))
    infer('all_open', replace(s, live=sum(1 << i for i, j in enumerate(board.jobs) if j)))
    infer('freeze_rate', s, replace(board, after=s.fast))
    infer('use_future_now', replace(s, fast=board.after))
    guessed = [({'ask': 'go', 'pend': 'rest'}.get(op, op), v) for op, v in case.history]
    try:
        wrong, _, _ = replay(board, case.start, guessed)
    except ValueError:
        record('accepted_is_done', None)
    else:
        infer('accepted_is_done', wrong)
    return observed


def confirm(case, log, expected, style, text):
    """从可见文本复原并逐项核对，不向第二套求解器传隐藏状态。"""
    state, paths, best = expected
    public = second.read(text)
    result = second.exhaust(public)
    names = style.nodes
    symbols = cards.SYMBOLS[style.version]
    require(public.place == names[state.node] and public.count == state.paid and
            public.item == state.held and public.rate == state.fast and
            public.opened == {names[v]: state.live >> v & 1 for v in style.stations},
            '题面与内部状态不符')
    board = case.board
    require((public.change, public.new, public.end) == (board.shift, board.after, names[board.end])
            and public.jobs == {names[v]: board.jobs[v] for v in style.stations}, '站或档不一致')
    for x, row in enumerate(board.roads):
        for i, (y, w) in enumerate(row):
            label = symbols[style.cols.index(i)]
            require(public.edges[names[x]][label] == (names[y], w or '*'), '边投影不一致')
    require(public.menu == ''.join(symbols[style.cols.index(a)] for a in style.menu), '菜单不一致')
    require(result['paths'] == 1 and result['gold'] == 'ABCD'[style.menu.index(best)], '最优性冲突')
    require(result['costs'] == [paths[a][0] for a in style.menu], '首步费用冲突')
    require(result['ways'] == [paths[a][1] for a in style.menu], '最短序列条数冲突')
    require(result['trace'] == ''.join(symbols[style.cols.index(a)] for a in paths[best][2]),
            '最优序列冲突')
    require((public.moved, public.back) == replay(board, case.start, log)[1:], '位移统计不符')
    return result


def card_set(case, pair, group, style):
    content = {a: cards.render(case, style, a) for a in 'ABC'}
    a0, b0, c0 = [content[a] for a in 'ABC']
    require(len(b0.encode()) == len(c0.encode()) and len(b0) == len(c0), '两附行长度不一致')
    refs = []
    for arm, user in content.items():
        require(len(user.encode()) < 3300 and '\r' not in user, '长度或行尾违规')
        lines = user.splitlines()
        if arm != 'A':
            require(lines[:19] + lines[20:] == a0.splitlines(), '附行外存在差别')
            if arm == 'C':
                require(not any(x in lines[19] for x in 'ABCD' + cards.SYMBOLS[style.version]),
                        '摘要包含选项符号')
        refs.append(confirm(case, case.history, pair[0], style, user))
    require(refs[0] == refs[1] == refs[2], '干预改变了图或动作')
    changed = case.twin()
    alt_text = cards.render(case, style, 'C', changed)
    require([i for i, (x, y) in enumerate(zip(c0.splitlines(), alt_text.splitlines())) if x != y]
            == [18, 19], '影子题改变了其他行')
    alter = confirm(case, changed, pair[1], style, alt_text)
    base = refs[0]
    sample = dict(group=group, edition=style.version, options=list(style.menu), family=case.family,
                  gold=base['gold'], alt=alter['gold'], side=case.side, flip=base['gold'] != alter['gold'],
                  costs=base['costs'])
    return content, sample, dict(style=asdict(style), primary=base, twin=alter)


def statistics(events):
    fields = ('flip', 'held', 'wait', 'service_win', 'idle_win', 'work', 'leave_live',
              'cross', 'actual_rate_change', 'same_origin', 'twin_loss', 'inverse_loss')
    res = {'pilot': pilot(), 'strata': {}, 'programs': {}, 'n': len(events)}
    for f in (*FAMILIES, 'all'):
        rows = [e for e in events if f == 'all' or e['case']['family'] == f]
        z = [e['facts'] for e in rows]
        res['strata'][f] = dict(n=len(rows), **{k: sum(v[k] for v in z) for k in fields})
        for tag in rows[0]['ablations']:
            vals = [e['ablations'][tag] for e in rows]
            cols = ('available', 'unique', 'strict', 'optimistic', 'low', 'high')
            res['programs'].setdefault(tag, {})[f] = {k: sum(v.get(k, 0) for v in vals) for k in cols}
    for k in ('gap', 'best', 'steps', 'history', 'back', 'moved', 'paid'):
        values = [e['facts'][k] for e in events]
        res[k] = dict(min=min(values), median=median(values), max=max(values), hist=dict(Counter(values)))
    res['attempts'] = sum(max(e['draw'] for e in events[g:g + 8]) for g in range(0, 192, 8))
    res['referee'] = {}
    for kind in ('primary', 'twin'):
        # 不将三种外观或三臂相加，取每个事件的主版图。
        rows = [e['checks'][0][kind] for e in events]
        res['referee'][kind] = dict(states=sum(x['states'] for x in rows), edges=sum(x['edges'] for x in rows),
                                    max_rounds=max(x['rounds'] for x in rows), max_states=max(x['states'] for x in rows))
    return res


def material():
    picked = list(generate())
    require(len(picked) == len(set(c.board for c, _, _ in picked)) == 192, '重复图')
    layout = list(cards.assignment(picked))
    events = []
    answers, pool, block, menu = {}, {}, Counter(), [Counter() for _ in range(3)]
    for g, ((case, pair, draw), styles) in enumerate(zip(picked, layout)):
        group = identifier('group', g)
        facts = effects(case, pair)
        block[case.family, facts['flip'], case.side] += 1
        checks = []
        labels = set()
        for ed, s in enumerate(styles):
            content, key, checked = card_set(case, pair, group, s)
            pool[g, ed] = content
            answers[g, ed] = key
            labels.add(key['gold'])
            order = tuple(s.cols.index(a) for a in s.menu)
            menu[ed][order, key['gold']] += 1
            checks.append(checked)
        require(len(labels) == 3, '复测字母重复')
        exact_clock = [certify(case.board, s, result) for s, result, _ in pair]
        events.append(dict(case=asdict(case), group=group, draw=draw, facts=facts, checks=checks, absolute=exact_clock,
                           ablations=controls(case, pair), here=asdict(pair[0][0]), twin=asdict(pair[1][0])))
    require(len(block) == 24 and set(block.values()) == {8}, '分层失衡')
    require(all(len(x) == 96 and set(x.values()) == {2} for x in menu), '菜单泄漏')
    require(Counter(e['facts']['back'] for e in events) == {0: 20, 1: 124, 2: 48}, '回返次数错误')
    report = statistics(events)
    report['editions'] = []
    files, keys, all_ids, all_text = {}, [], set(), set()
    for ed in range(3):
        order = schedule(ed)
        counts, positions, lens, rows = Counter(), defaultdict(list), defaultdict(list), []
        for i, (g, arm) in enumerate(order):
            uid = identifier('row', ed, g, arm)
            card = pool[g, ed][arm]
            require(uid not in all_ids and card not in all_text, '重复题或盲码')
            all_ids.add(uid)
            all_text.add(card)
            key = answers[g, ed]
            counts[arm, key['gold']] += 1
            positions[g].append((i, arm))
            lens[arm].append(len(card.encode('utf-8')))
            keys.append(dict(key, id=uid, arm=arm))
            rows.append(dict(id=uid, user=card))
        require(len(counts) == 12 and set(counts.values()) == {48}, '字母失衡')
        for cell in range(24):
            hist = Counter(answers[g, ed]['gold'] for g in range(cell * 8, cell * 8 + 8))
            require(len(hist) == 4 and set(hist.values()) == {2}, '小格内答案失衡')
        orders = Counter(''.join(a for _, a in p) for p in positions.values())
        require(len(orders) == 6 and set(orders.values()) == {32}, '臂次序失衡')
        gap = min(y[0] - x[0] for p in positions.values() for x, y in zip(p, p[1:]))
        require(gap >= 40, '同事件间隔过短')
        bounds = {a: [min(lens[a]), median(lens[a]), max(lens[a])] for a in 'ABC'}
        report['editions'].append(dict(edition=ed, bytes=bounds, gap=gap, arm_order=dict(orders),
                                       by_answer={a + k: n for (a, k), n in counts.items()},
                                       menu_answer_cells=len(menu[ed]), per_cell=2))
        files[EDITIONS[ed]] = jsonl(rows)
    require(len(all_ids) == len(keys) == 1728, '总量错误')
    report['checks'] = dict(published=1728, shadow_views=576, pairs=192, menu_cells_per_version=96,
                            horizon_instances=384, absolute_buckets=sum(sum(e['absolute']) for e in events),
                            each_menu_answer=2, option_cost_checks=4 * (1728 + 576),
                            full_path_counts=1728 + 576, disagreements=0)
    files['audit/keys.jsonl'] = jsonl(keys)
    files['audit/events.jsonl'] = jsonl(events)
    files['audit/checks.json'] = (json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode()
    return files, report
