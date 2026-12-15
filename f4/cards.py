"""三套公开书写规则。题面只依赖可见图、回执和无含义的符号置换。"""
from dataclasses import dataclass
from route import replay
from scenes import rng

NAMES = ('松桐柳槐', '岚汀岩谷', '赤蓝紫灰')
SYMBOLS = ('圆方菱驻', '弧纹环停', '星月日留')
TITLES = ('双层投递图', '巡回取件单', '两层中转网')
INTRO = (
    '现在为t=0。选让交付最早完成的第一步，之后可自由选。只算从现在到结束的总耗时，不计旧账。',
    '从t=0开始计时，旧记录只用来确定现状。之后每步自选，哪一个首步能让交付耗时最短？',
    '旧事已过，时钟从现在t=0起算。先定一个动作，后续任选，以从现在到交付的总时间最少为准。')
NUDGE = (
    '复核建议｜先按回执复盘到t=0，核实0/1状态和层位，再用6/1的过层耗时比较全程耗时。',
    '复核建议｜按时序查清t=0的层位与0/1状态，比较总耗时并注意跨层通行用时6/1。',
    '复核建议｜理清回执和层位，检查t=0的0/1取值及6/1跨层用时，再比较全程总耗时。')
UPDATE = (
    '回执汇总｜当前位置{x}，持件{h}，本次累计{k}，按表站态{m}，当前档{f}，实移{d}，返起点{b}。',
    '记录速览｜站态按序{m}，现档{f}，所处{x}，持件{h}，驻留积数{k}，已移{d}，返起点{b}。',
    '状态摘录｜持件{h}，位置{x}，原地已计{k}，站态依序{m}，当前档{f}，返起点{b}，实移{d}。')
HEADERS = (
    ('图', '站表', '终点', '换档', '起始', '旧记录'),
    ('通路', '服务处', '收件处', '定时', '最早状态', '流水'),
    ('邻接表', '供给点', '交付处', '公告', '初值', '过往'))
OPS = (
    ('到', '拟', '计', '挂', '开', '空', '档'),
    ('移', '报', '实', '候', '补', '尽', '速'),
    ('行', '申', '结', '缓', '启', '闭', '调'))
CODES = ('go', 'ask', 'rest', 'pend', 'open', 'dry', 'mode')


@dataclass(frozen=True)
class Style:
    version: int
    nodes: tuple             # 内部节点号 -> 外观名称
    cols: tuple              # 出口列顺序，含最后的停留
    stations: tuple
    rows: tuple
    menu: tuple              # ABCD -> 内部动作


def make_style(case, group, version, win, letter, order):
    r = rng('style', group, version)
    base = r.sample(NAMES[version], 4)
    reverse = r.randrange(2)
    nodes = tuple(base[i % 4] + str(i // 4 ^ reverse) for i in range(8))
    columns = r.sample(range(3), 3)
    if win != 3:
        columns.remove(win)
        columns.insert(order[letter], win)
    columns.append(3)
    menu = tuple(columns[c] for c in order)
    jobs = [j for j, v in enumerate(case.board.jobs) if v]
    return Style(version, nodes, tuple(columns), tuple(r.sample(jobs, 3)),
                 tuple(r.sample(range(8), 8)), menu)


def placement(stays):
    # 轮转分配48个停留正解。每个8例小格中每字母出现两次，其中至多两次为停留。
    cycle = rng('cycle').sample(range(4), 4) * 12
    main = [-1] * 192
    for lo in range(0, 192, 8):
        order = rng('letter', lo).sample(range(lo, lo + 8), 8)
        available = [0, 1, 2, 3] * 2
        for g in order:
            if stays[g]:
                main[g] = cycle.pop()
                available.remove(main[g])
        for g in order:
            if main[g] == -1:
                main[g] = available.pop()
    slots = [[(i + e) % 4 for i in main] for e in range(3)]
    # 同格、同停留类别内混排，不许三版正确字母重合。
    for ed in (1, 2):
        r = rng('shuffle', ed)
        for lo in range(0, 192, 8):
            for _ in range(100):
                i, j = r.sample(range(lo, lo + 8), 2)
                if stays[i] != stays[j]:
                    continue
                a, b = slots[ed][i], slots[ed][j]
                if all(e == ed or (a != slots[e][j] and b != slots[e][i]) for e in range(3)):
                    slots[ed][i], slots[ed][j] = b, a
    return slots


def assignment(cases):
    from itertools import permutations
    stays = [pair[0][2] == 3 for _, pair, _ in cases]
    slots = placement(stays)
    pools = {}
    for ed in range(3):
        for letter in range(4):
            for hold in [False, True]:
                orders = [p for p in permutations(range(4)) if (p[letter] == 3) == hold] * 2
                rng('menu', ed, letter, hold).shuffle(orders)
                pools[ed, letter, hold] = orders
    for g, (case, pair, _) in enumerate(cases):
        yield tuple(make_style(case, g, ed, pair[0][2], col, pools[ed, col, stays[g]].pop())
                    for ed, col in enumerate(s[g] for s in slots))
    if any(pools.values()):
        raise ValueError('菜单配额错误')


def render(case, style, arm, history=None):
    ed, names = style.version, style.nodes
    board = case.board
    mx, sx, ex, tx, ix, lx = HEADERS[ed]
    go, ask, rest, pend, opn, dry, mode = OPS[ed]
    ops = dict(zip(CODES, OPS[ed]))
    buttons = SYMBOLS[ed]
    pause = buttons[-1]
    log = case.history if history is None else history

    def stamp(op, v):
        if op in ('go', 'ask'):
            v = buttons[style.cols.index(v)]
        if op in ('open', 'dry'):
            v = names[v]
        return ops[op] + str(v)

    def status(state):
        return ''.join(str(state.live >> v & 1) for v in style.stations)

    def line(x):
        def edge(a):
            y, cost = board.roads[x][a]
            return names[y] + '/' + (str(cost) if cost else '*')
        return names[x] + '>' + ' '.join(edge(a) for a in style.cols[:3])

    goal = ('持件到终点立即交付，空手经过终点可继续。只需一件，取得后一直持有。'
            if ed == 0 else
            '一件即可。持件后不会丢失，抵达收件处即结束，空手到达不结束。'
            if ed == 1 else
            '携一件到交付处便结束，空手到此仍能行动。取件后始终保留该件。')
    goal += '持件位1表示有，0表示无。'
    roads = (f'每处四个动作都可选。地名末位为层号，同名异层分开。每行源点>三个有向出口的目的地/耗时，'
             f'依次对应{buttons[:3]}，无其他路。*为跨层，档0耗6，档1耗1。'
             f'{tx}给出时刻/新档，之前沿用现档，从该刻起永久用新档。以出发时为准，途中不变。')
    service = (f'{pause}为原地停1。{sx}按地点/所需累计列出，站态各位依表序，1可取、0已空。'
               f'空手在可取站每停1累计加1，够数立即持件，该站变空且累计归零。离开清零。其余情况停留只耗时。')
    log_rule = (f'{lx}从左到右。{go}加出口表示按图实移一步，{rest}加数字表示已连续停这么久。'
                f'{ask}加出口、{pend}加数字都仅受理，未执行，不影响状态也不会补执行。'
                f'{opn}或{dry}加地点分别置该站可取或空，若人在该站则清累计。{mode}加数字覆盖档位。'
                '返起点仅计实移回起始位置的次数。此后除定时设档与上述动作效果外无变化。')
    if ed == 1:
        roads = (f'地点尾数区分楼层，同名不同层也是两点。每行以起点和>开头，后接按{buttons[:3]}排列的去处/用时。'
                 '路有方向，表外无路，三路和停步均随时可选。跨层的*看启程档位，0用6，1用1。'
                 '定时一栏为时刻/档位，到点起固定为所列档位，在此之前用现档。已出发的不重算。')
        service = ('停步一次用时1。服务处按地点/所需停步数列出，站态依次对应，0空、1可取。'
                   '空手在可取处停一步积1，积满当即取一件，该处变空，积数归零。'
                   '移动丢掉未满的积数。其他停步只有用时。')
        log_rule = ('流水从左向右生效。移跟出口为已走一步，实跟数字为连续停步的已执行次数。'
                    '报跟出口、候跟次数都仅受理，状态不变，今后也不执行。'
                    '补或尽跟地点将该处设为可取或空，在原地遇该处重设则积数归零。速跟数字改档。'
                    '实走回出发原点才计返起点。未来仅按定时和动作规则变化。')
    elif ed == 2:
        roads = (f'每一行是地点>三条单向路，出口顺序{buttons[:3]}，每格为去处/耗时。无表外路。'
                 '尾数是层号，同名须分层。四动作处处可用。*表示跨层，出发时为0档花6、1档花1，途中不改。'
                 '公告为时刻/档号。此前是当前档，从所示时刻起一律按公告档。')
        service = ('留一次耗1。供给点列表写地点/所需累计量，站态按此顺序记1可取、0空。'
                   '空手时在可取点每留一次累计1，满额当场取得一件，该点转空，累计清零。'
                   '一走也清累计。不满足计入条件时留只花时间。')
        log_rule = ('过往按书写顺序从左至右。行后为已走的出口，结后为已连续留的次数。'
                    '申后为出口、缓后为次数，均只受理，未生效且永不补做。'
                    '启、闭后为地点，分别置为可取、空，若正处该点则重置累计为零。调后数字为新档。'
                    '每实移回最初点一次才计一次返起点。今后变化仅来自公告和动作。')
    text = [TITLES[ed] + '｜' + INTRO[ed], goal]
    text += [service, roads] if ed == 1 else [roads, service]
    text += [log_rule, mx + '｜' + ' '.join(buttons[:3])]
    text += [line(x) for x in style.rows]
    constants = [sx + '｜' + ' '.join(names[v] + '/' + str(board.jobs[v]) for v in style.stations),
                 ex + '｜' + names[board.end], tx + f'｜{board.shift}/{board.after}']
    text += [constants[i] for i in ((0, 1, 2), (1, 2, 0), (2, 0, 1))[ed]]
    text += [ix + f'｜{names[case.start.node]} 站态{status(case.start)} 档{case.start.fast} 空手 累计0',
             lx + '｜' + ' '.join(stamp(*o) for o in log)]
    if arm == 'C':
        st, moved, returns = replay(board, case.start, log)
        text.append(UPDATE[ed].format(x=names[st.node], h=st.held, k=st.paid, m=status(st),
                                      f=st.fast, d=moved, b=returns))
    elif arm == 'B':
        text.append(NUDGE[ed])
    elif arm != 'A':
        raise ValueError('未知臂')
    text += ['首步｜' + ' '.join('ABCD'[i] + '.' + buttons[style.cols.index(a)]
                              for i, a in enumerate(style.menu)),
             '只输出一个JSON对象，唯一键为"choice"，值为所选字母A、B、C、D之一。']
    return '\n'.join(text)
