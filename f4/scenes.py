"""原创事件抽样。除标准库外仅依赖本目录的图规则。"""
import hashlib
import random
from collections import deque
from dataclasses import replace
from route import Case, Map, State, replay, solve, winner

SEED = 'r24-f4-graph-01'
FAMILIES = ('site', 'lift', 'circuit', 'credit', 'mode', 'step')


def rng(*keys):
    key = '/'.join(map(str, (SEED, *keys))).encode('utf-8')
    return random.Random(int.from_bytes(hashlib.sha256(key).digest(), 'big'))


def layout(r):
    gates = [r.randrange(4), r.randrange(4, 8)]
    roads = []
    for x in range(8):
        targets = [y for y in range(8) if y != x and y // 4 == x // 4]
        r.shuffle(targets)
        if x in gates:
            targets[r.randrange(3)] = x ^ 4
        roads.append(tuple((y, r.randint(1, 6) if y // 4 == x // 4 else 0) for y in targets))
    return tuple(roads), gates


def path(roads, origin, target):
    q = deque([(origin, [])])
    seen = {origin}
    while q:
        x, p = q.popleft()
        if x == target:
            return p
        for i, (y, _) in enumerate(roads[x]):
            if y not in seen:
                seen.add(y)
                q.append((y, p + [('go', i)]))
    raise ValueError('图未连通')


def sample(r, family, side):
    roads, gates = layout(r)
    root = r.choice(gates) if family in ('lift', 'mode') else r.randrange(8)
    preload = family in ('lift', 'step', 'mode') and r.randrange(3) == 0
    if family == 'site' and r.randrange(2):
        target = root
    elif family == 'site' or preload:
        target = r.choice([x for x in range(8) if x != root])
    elif family == 'circuit':
        target = r.choice([x for x, _ in roads[root]])
    else:
        target = root if family == 'credit' else r.randrange(8)
    other = [x for x in range(8) if x != target and (family != 'circuit' or x != root)]
    s1, s2 = r.sample(other, 2)
    stations = [target, s1, s2]
    end = r.choice([v for v in range(8) if v not in stations and v != root])
    jobs = [0] * 8
    for v in stations:
        jobs[v] = r.randint(1, 5)
    if family == 'credit':
        jobs[target] = r.randint(4, 6)
    board = Map(roads, tuple(jobs), end, r.randint(1, 5), r.randrange(2))
    initial = State(root, sum(1 << v for v in stations if r.randrange(2)), 0, 0, r.randrange(2))
    # 一个已结算的闭环。另插入不改状态的未结算记录及可覆写的公告。
    visit = family == 'circuit' or preload or (family == 'site' and target != root)
    via = target if visit else r.choice([v for v in range(8) if v != root])
    leg = path(roads, root, via)
    home = path(roads, via, root)
    log = [('mode', r.randrange(2)), ('open', s1),
           (r.choice(('open', 'dry')), s2),
           ('open' if preload or family in ('credit', 'circuit') else r.choice(('open', 'dry')), target)]
    r.shuffle(log)
    for op in leg:
        log.insert(r.randint(0, len(log)), ('ask', r.randrange(3)))
        log.append(op)
    if preload:
        log.append(('rest', jobs[target]))
    if family != 'circuit':
        log += home
    tail = []
    if family == 'site':
        pair = (('dry', target), ('open', target))
    elif family in ('step', 'lift'):
        a = r.choice([i for i, (_, cost) in enumerate(roads[root]) if (cost == 0) == (family == 'lift')])
        pair = (('ask', a), ('go', a))
    elif family == 'mode':
        pair = (('mode', 0), ('mode', 1))
    elif family in ('credit', 'circuit'):
        n = jobs[target] - (r.randint(1, jobs[target] - 2) if family == 'credit' else 0)
        block = r.randint(2 if family == 'credit' else 1, n)
        if n > block:
            log.append(('rest', n - block))
        pair = (('pend', block), ('rest', block))
        if family == 'circuit':
            tail.extend(home)
    else:
        raise ValueError('无此分层')
    if r.randrange(2):
        tail.append(('open', s1))
    if family != 'mode' and r.randrange(2):
        tail.append(('mode', r.randrange(2)))
    tail.insert(r.randint(0, len(tail)), r.choice([('ask', r.randrange(3)), ('pend', r.randint(1, 3))]))
    return Case(board, initial, tuple(log + [pair[side]] + tail), len(log), pair[1 - side], family, side)


def evaluate(case):
    if case is None:
        return None
    pairs = []
    for log in (case.history, case.twin()):
        try:
            state, _, _ = replay(case.board, case.start, log)
        except ValueError:
            return None
        result = solve(case.board, state)
        a = winner(result)
        if a is None:
            return None
        pairs.append((state, result, a))
    return tuple(pairs)


# 在每个 8 例小格内预定最优首步为停留的个数。次序为稳0、稳1、翻0、翻1。
STAYS = dict(site=(2, 2, 2, 2), lift=(2, 2, 2, 1), circuit=(1, 1, 1, 0),
             credit=(4, 4, 0, 8), mode=(1, 1, 4, 0), step=(2, 2, 3, 1))


def vary_returns(rows):
    """改写无业务的移动前缀。当前状态及影子状态都须保持不变。"""
    family = rows[0][0].family
    skip = None
    if family != 'circuit':
        skip = next(i for i, (c, pair, _) in enumerate(rows)
                    if not pair[0][0].held and (family != 'site' or c.history[c.edit][1] == c.start.node))
    extra = 2
    for i, (c, pair, attempt) in enumerate(rows):
        root = c.start.node
        roads = c.board.roads
        if i == skip:
            # 单向抵达，起始点不同于两种结局，删除旧绕行而保留非移动记录。
            prior = [a for a in c.history[:c.edit] if a[0] != 'go']
            avoid = {root, pair[0][0].node, pair[1][0].node, c.board.end}
            x, a = next((x, j) for x, row in enumerate(roads) for j, (y, _) in enumerate(row)
                        if x not in avoid and y == root)
            log = (('go', a), *prior)
            c = replace(c, start=replace(c.start, node=x), history=log + c.history[c.edit:], edit=len(log))
        elif extra and max(sum(op == 'go' for op, _ in z) for z in (c.history, c.twin())) <= 7:
            a, b = next((i, j) for i, (y, _) in enumerate(roads[root])
                        for j, (z, _) in enumerate(roads[y]) if z == root)
            c = replace(c, history=(('go', a), ('go', b)) + c.history, edit=c.edit + 2)
            extra -= 1
        for original, log in zip(pair, (c.history, c.twin())):
            if replay(c.board, c.start, log)[0] != original[0]:
                raise ArithmeticError('历史变体改变了业务状态')
        yield c, pair, attempt
    if extra:
        raise ArithmeticError('二次回返配额不足')


def generate():
    """每格独立随机流，按固定配额保留首批合格事件，不随被测者改变。"""
    for f in FAMILIES:
        for cell in range(4):
            flip, side = divmod(cell, 2)
            r = rng('scene', f, cell)
            holds = STAYS[f][cell]
            needed = [8 - holds, holds]
            local = 0
            picked = []
            for attempt in range(1, 100001):
                case = sample(r, f, side)
                got = evaluate(case)
                if got is None:
                    continue
                (here, result, a), (alt, other, b) = got
                hold = int(a == 3)
                if int(a != b) != flip or not needed[hold]:
                    continue
                if f == 'site':
                    at_site = here.node == case.history[case.edit][1]
                    if at_site and (local == 2 or hold != (cell == 3)):
                        continue
                    if not at_site and needed[1 if cell == 3 else 0] <= 2 - local and hold == (cell == 3):
                        continue
                    local += at_site
                needed[hold] -= 1
                picked.append((case, got, attempt))
                if len(picked) == 8:
                    break
            if len(picked) != 8:
                raise ArithmeticError((f, cell, needed))
            rng('mix', f, cell).shuffle(picked)
            yield from vary_returns(picked)
