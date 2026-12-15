"""第二套求解器。输入为公开题面字符串。无出题器、题库、索引或答案依赖。"""
import re
from collections import deque
from dataclasses import dataclass


@dataclass
class View:
    edges: dict
    jobs: dict
    end: str
    change: int
    new: int
    place: str
    item: int
    count: int
    opened: dict
    rate: int
    moved: int
    back: int
    ports: str
    menu: str


def check(cond, msg='题面不一致'):
    if not cond:
        raise ValueError(msg)


def read(user):
    """读图、核对结构、逐笔展开回执。额外摘要仅供验算，不参与推导。"""
    line = user.splitlines()
    check(len(line) in (21, 22))
    ver = ['双层投递图', '巡回取件单', '两层中转网'].index(line[0].split('｜')[0])
    ports = ['圆方菱驻', '弧纹环停', '星月日留'][ver]
    verbs = ['到拟计挂开空档', '移报实候补尽速', '行申结缓启闭调'][ver]
    cols = line[5].split('｜')[1].split()
    check(''.join(cols) == ports[:3])
    graph = {}
    for entry in line[6:14]:
        source, data = entry.split('>')
        check(source not in graph and len(source) == 2 and source[1] in '01')
        arms = []
        for link in data.split():
            dest, cost = link.split('/')
            check((source[-1] != dest[-1]) == (cost == '*'))
            check(cost == '*' or 1 <= int(cost) <= 6)
            arms.append((dest, cost if cost == '*' else int(cost)))
        check(len(arms) == len(set(v for v, _ in arms)) == 3)
        graph[source] = dict(zip(cols, arms))
    check(all(y in graph and x != y for x, edges in graph.items() for y, _ in edges.values()))
    for level in '01':
        check(sum(x[-1] == level for x in graph) == 4)
        check(sum(c == '*' for x in graph if x[-1] == level for _, c in graph[x].values()) == 1)
    for origin in graph:
        accessible = {origin}
        for _ in range(7):
            accessible |= {y for x in accessible for y, _ in graph[x].values()}
        check(len(accessible) == 8)
    params = dict(s.split('｜') for s in line[14:17])
    sites = params[['站表', '服务处', '供给点'][ver]].split()
    jobs = {x: int(n) for x, n in (row.split('/') for row in sites)}
    end = params[['终点', '收件处', '交付处'][ver]]
    change, new = map(int, params[['换档', '定时', '公告'][ver]].split('/'))
    check(len(jobs) == len(sites) == 3 and jobs.keys() <= graph.keys())
    check(all(1 <= n <= 6 for n in jobs.values()))
    check(end in graph and end not in jobs and 1 <= change <= 5 and new in (0, 1))
    initial = re.fullmatch(r'[^｜]+｜(..) 站态([01]{3}) 档([01]) 空手 累计0', line[17])
    check(initial is not None)
    start, bits, old = initial.groups()
    check(start in graph)
    place, rate = start, int(old)
    avail = dict(zip(jobs, map(int, bits)))
    item = count = moved = back = 0
    for receipt in line[18].split('｜')[1].split():
        kind = verbs.index(receipt[0])
        arg = receipt[1:]
        if kind in (0, 1):
            check(arg in cols)
            if kind == 0:
                place = graph[place][arg][0]
                count = 0
                moved += 1
                if place == start:
                    back += 1
        elif kind in (2, 3):
            check(1 <= int(arg) <= 6)
            if kind == 2:
                for _ in range(int(arg)):
                    if avail.get(place, 0) and not item:
                        count += 1
                        if count == jobs[place]:
                            avail[place] = count = 0
                            item = 1
        elif kind in (4, 5):
            check(arg in avail)
            avail[arg] = int(kind == 4)
            if place == arg:
                count = 0
        else:
            check(arg in ('0', '1'))
            rate = int(arg)
        check(place != end or not item, '回执已完成交付')
    if len(line) == 22:
        extra = line[19]
        if not extra.startswith('复核建议｜'):
            patterns = [
                r'回执汇总｜当前位置(?P<p>..)，持件(?P<i>\d)，本次累计(?P<c>\d)，按表站态(?P<s>\d{3})，当前档(?P<r>\d)，实移(?P<d>\d)，返起点(?P<b>\d)。',
                r'记录速览｜站态按序(?P<s>\d{3})，现档(?P<r>\d)，所处(?P<p>..)，持件(?P<i>\d)，驻留积数(?P<c>\d)，已移(?P<d>\d)，返起点(?P<b>\d)。',
                r'状态摘录｜持件(?P<i>\d)，位置(?P<p>..)，原地已计(?P<c>\d)，站态依序(?P<s>\d{3})，当前档(?P<r>\d)，返起点(?P<b>\d)，实移(?P<d>\d)。']
            match = re.fullmatch(patterns[ver], extra)
            check(match is not None, '摘要语法错误')
            check(match.groupdict() == dict(p=place, i=str(item), c=str(count),
                                             s=''.join(map(str, avail.values())), r=str(rate),
                                             d=str(moved), b=str(back)), '摘要与回执冲突')
    menu = line[-2].split('｜')[1].split()
    check(len(menu) == 4 and all(len(w) == 3 and w[:2] == a + '.' for w, a in zip(menu, 'ABCD')))
    actions = ''.join(w[2] for w in menu)
    check(set(actions) == set(ports))
    return View(graph, jobs, end, change, new, place, item, count, avail, rate,
                moved, back, ports, actions)


def exhaust(v):
    """显式枚举所有可达状态和动作，包括每次原地空等。按步数同步松弛至不动点。"""
    initial = v.place, v.count, v.item, 0

    def transitions(q):
        x, paid, has, clock = q
        if has and x == v.end:
            return {}
        cost = (6, 1)[v.rate if clock < v.change else v.new]
        choices = {}
        for label, (to, amount) in v.edges[x].items():
            dt = cost if amount == '*' else amount
            choices[label] = dt, (to, 0, has, min(clock + dt, v.change))
        earn = int(not has and bool(v.opened.get(x)))
        work = paid + earn
        if earn and work >= v.jobs[x]:
            has, work = 1, 0
        choices[v.ports[-1]] = 1, (x, work, has, min(clock + 1, v.change))
        return choices

    todo = deque([initial])
    arcs = {}
    while todo:
        here = todo.popleft()
        if here in arcs:
            continue
        arcs[here] = transitions(here)
        todo.extend(x for _, x in arcs[here].values() if x not in arcs)
    inf = float('inf')
    times = {x: inf if moves else 0 for x, moves in arcs.items()}
    for iterations in range(1, len(arcs) + 1):
        updated = {x: min((d + times[y] for d, y in moves.values()), default=0)
                   for x, moves in arcs.items()}
        if times == updated:
            break
        times = updated
    else:
        raise ArithmeticError('穷举未收敛')
    check(all(d != inf for d in times.values()), '存在不可交付的可达状态')
    ways, traces = {}, {}
    for x in sorted(times, key=times.get):
        optimum = [(a, y) for a, (w, y) in arcs[x].items() if times[x] == times[y] + w]
        ways[x] = sum(ways[y] for _, y in optimum) if optimum else 1
        traces[x] = optimum[0][0] + traces[optimum[0][1]] if optimum else ''
    delays, multiplicity = [], []
    for name in v.menu:
        dt, reached = arcs[initial][name]
        delays.append(dt + times[reached])
        multiplicity.append(ways[reached])
    return dict(costs=delays, ways=multiplicity, paths=ways[initial], trace=traces[initial],
                states=len(arcs), edges=sum(map(len, arcs.values())), rounds=iterations,
                gold='ABCD'[delays.index(min(delays))] if ways[initial] == 1 else None)


def solve_user(user):
    return exhaust(read(user))


def program_choice(user):
    """可作为纯程序基准。实际解题时去掉附行，从公开底稿求解。"""
    lines = user.splitlines()
    if len(lines) == 22:
        del lines[19]
    key = solve_user('\n'.join(lines))['gold']
    check(key is not None, '答案不唯一')
    return '{"choice":"' + key + '"}'
