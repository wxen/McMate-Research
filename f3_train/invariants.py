"""无标签防重指纹。每种指纹独立比较，任一种碰撞均拒绝。"""
import hashlib
import json
from itertools import permutations
from math import gcd

AXES = tuple(permutations(range(3)))
KEYS = ('balance', 'menu', 'future', 'routes')


def digest(v):
    b = json.dumps(v, separators=(',', ':'), ensure_ascii=True, sort_keys=True).encode()
    return hashlib.sha256(b).hexdigest()


def reorder(v, idx):
    return tuple(v[i] for i in idx)


def centered(rows):
    lo = tuple(map(min, zip(*rows)))
    return tuple(tuple(v - m for v, m in zip(r, lo)) for r in rows), lo


def shape(*tables):
    # 分表去共同平移，逐材料约去正比例，再全局置换列、表内置换行。
    blocks = tuple(centered(tuple(a.use for a in ops))[0] for ops in tables)
    units = tuple(gcd(*col) or 1 for col in zip(*(r for b in blocks for r in b)))
    normalized = tuple(tuple(tuple(x // d for x, d in zip(row, units)) for row in block) for block in blocks)
    signature = min(tuple(tuple(sorted(reorder(row, idx) for row in block)) for block in normalized)
                    for idx in AXES)
    return digest(signature)


def structures(t):
    ordinary = tuple(a for a in t.options if not a.cancel)
    return shape(ordinary), shape(t.middle, t.final)


def balance(t):
    # 所有可行性不等式的常数项。已结清旧项不再参与，预算与负担分开。
    available = tuple(b + x - h for b, x, h in zip(t.book, t.correction, t.frozen))
    mid, mid_offset = centered(tuple(a.use for a in t.middle))
    end, end_offset = centered(tuple(a.use for a in t.final))
    env = tuple(tuple(t.early[i] + state[i] - t.due[i] - mid_offset[i] for i in range(3))
                for state in t.branches)
    last = tuple(t.late[i] - t.floor[i] - end_offset[i] for i in range(3))
    fees = [min(a.fee for a in q) for q in (t.middle, t.final)]
    priced = [min(a.fee + a.effort for a in q) for q in (t.options, t.middle, t.final)]
    now = [(tuple(v - d for v, d in zip(available, a.use)),
            (int(a.cancel), int(a.available and a.allowed), t.budget - a.fee - sum(fees),
             a.fee + a.effort - priced[0])) for a in t.options]
    supply = [(v, (a.fee - fees[0], a.fee + a.effort - priced[1])) for v, a in zip(mid, t.middle)]
    finish = [(v, (a.fee - fees[1], a.fee + a.effort - priced[2])) for v, a in zip(end, t.final)]

    def key(p):
        def table(rows):
            return tuple(sorted((reorder(q, p), extra) for q, extra in rows))
        return (table(now), tuple(sorted(reorder(v, p) for v in env)), table(supply),
                reorder(last, p), table(finish))
    return digest(min(map(key, AXES)))


def routes(t, results):
    # 更粗的行为等价。只保留各首步各分支所有可行续行的总成本谱。
    # 首步不可付与该步全无续行合并。各分支内去掉对所有动作共同的总成本常数。
    collections = []
    for j in range(len(t.branches)):
        costs = [tuple(x[0] for x in row.paths[j]) if row.paths else () for row in results]
        m = min((q for vals in costs for q in vals), default=0)
        collections.append(tuple(tuple(q - m for q in vals) for vals in costs))
    return digest(min(tuple(sorted((int(a.cancel), tuple(collections[k][i] for k in perm))
                                   for i, a in enumerate(t.options)))
                      for perm in permutations(range(len(collections)))))


def all_keys(t, results):
    menu, future = structures(t)
    return dict(balance=balance(t), menu=menu, future=future, routes=routes(t, results))
