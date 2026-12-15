"""三种原料的有限决策。原料向量中正数表示支付，负数表示入账。"""
from dataclasses import dataclass
from itertools import product

ZERO = (0, 0, 0)
ABC = 'ABCD'


@dataclass(frozen=True)
class Op:
    use: tuple
    fee: int
    effort: int
    cancel: bool = False
    available: bool = True
    allowed: bool = True


@dataclass(frozen=True)
class Task:
    book: tuple
    correction: tuple
    frozen: tuple
    settled: tuple
    early: tuple
    due: tuple
    late: tuple
    floor: tuple
    budget: int
    branches: tuple
    options: tuple
    middle: tuple
    final: tuple


def free(t):
    return tuple(x + y - z for x, y, z in zip(t.book, t.correction, t.frozen))


def validate(t):
    if (len(t.options), len(t.middle), len(t.final)) != (4, 3, 3) or len(t.branches) not in (1, 2):
        raise ValueError('窗口大小错误')
    if sum(x.cancel for x in t.options) != 1:
        raise ValueError('应有一个撤回动作')
    if type(t.budget) is not int or t.budget < 0:
        raise ValueError('预算非法')
    for v in (t.book, t.correction, t.frozen, t.settled, t.early, t.due, t.late, t.floor, *t.branches,
              *(a.use for a in t.options + t.middle + t.final)):
        if len(v) != 3 or not all(type(x) is int for x in v):
            raise ValueError('原料向量错误')
    if any(min(v) < 0 for v in (t.book, t.frozen, t.settled, t.early, t.due, t.late, t.floor,
                                  *t.branches, free(t), *(a.use for a in t.options + t.final))):
        raise ValueError('库存、入账或支付为负')
    if min(x - y for x, y in zip(t.book, t.frozen)) < 0:
        raise ValueError('冻结超出账面')
    for a in t.options + t.middle + t.final:
        if any(type(v) is not int or v < 0 for v in (a.fee, a.effort)):
            raise ValueError('费用或工时非法')
        if any(type(v) is not bool for v in (a.cancel, a.available, a.allowed)):
            raise ValueError('动作标志错误')
    if any(a.cancel or not a.available or not a.allowed for a in t.middle + t.final):
        raise ValueError('后续行不能修改首步权限')


def immediate(t, a):
    if not a.allowed:
        return 'instruction'
    if not a.available:
        return 'unavailable'
    if any(x < y for x, y in zip(free(t), a.use)):
        return 'material'
    if a.fee > t.budget:
        return 'fee'
    return ''


@dataclass(frozen=True)
class Decision:
    block: str
    # 每个分支下的全部可行续行，按 (总代价, 费用, 中段下标, 收尾下标) 排序
    paths: tuple
    rank: tuple | None


def inspect(t, a):
    bad = immediate(t, a)
    if bad:
        return Decision(bad, (), None)
    x, y, z = (have - need + arrived - owed for have, need, arrived, owed in
               zip(free(t), a.use, t.early, t.due))
    fx, fy, fz = (p - q for p, q in zip(t.late, t.floor))
    bags = []
    for dx, dy, dz in t.branches:
        candidates = []
        for i, m in enumerate(t.middle):
            paid = a.fee + m.fee
            if paid > t.budget:
                continue
            u = x + dx - m.use[0]
            v = y + dy - m.use[1]
            w = z + dz - m.use[2]
            if min(u, v, w) < 0:
                continue
            for j, c in enumerate(t.final):
                total = paid + c.fee
                if total > t.budget or u + fx < c.use[0] or v + fy < c.use[1] or w + fz < c.use[2]:
                    continue
                candidates.append((total + a.effort + m.effort + c.effort, total, i, j))
        bags.append(tuple(sorted(candidates)))
    rank = (int(a.cancel), max(q[0][0] for q in bags)) if all(bags) else None
    return Decision('', tuple(bags), rank)


def solve(t):
    return tuple(inspect(t, a) for a in t.options)


def unique(rows):
    order = sorted((r.rank, i) for i, r in enumerate(rows) if r.rank is not None)
    if not order or (len(order) > 1 and order[0][0] == order[1][0]):
        return None
    _, first = order[0]
    # 分支各自的最低代价也需唯一。只比较总代价，不用收费或行号破同分。
    if any(len(q) > 1 and q[0][0] == q[1][0] for q in rows[first].paths):
        return None
    return first


def certify(t, rows):
    """独立反推每条续行的入场门槛，枚举按分支选不同后续的所有策略。"""
    validate(t)
    stock = tuple(t.book[k] - t.frozen[k] + t.correction[k] for k in range(3))
    plans = 0
    costs = []
    if len(rows) != 4:
        raise ArithmeticError('首步个数不对')
    for a, ref in zip(t.options, rows):
        possible = (a.available and a.allowed and a.fee <= t.budget and
                    all(a.use[k] <= stock[k] for k in range(3)))
        if possible == bool(ref.block):
            raise ArithmeticError('首步合法性不符')
        branches = []
        if possible:
            for incoming in t.branches:
                solutions = []
                for i, j in product(range(3), repeat=2):
                    support, end = t.middle[i], t.final[j]
                    fee = sum(op.fee for op in (end, support, a))
                    requirements = []
                    for k in range(3):
                        final_need = max(0, end.use[k] + t.floor[k] - t.late[k])
                        before_mid = max(0, support.use[k] + t.due[k] + final_need)
                        required = max(0, before_mid - t.early[k] - incoming[k]) + a.use[k]
                        requirements.append(required)
                    if fee <= t.budget and all(required <= have for required, have in zip(requirements, stock)):
                        solutions.append((fee + a.effort + end.effort + support.effort, fee, i, j))
                branches.append(tuple(sorted(solutions)))
        if tuple(branches) != ref.paths:
            raise ArithmeticError('可行续行或成本不符')
        ranked = None
        if branches and all(branches):
            values = []
            for policy in product(*branches):
                values.append(max(p[0] for p in policy))
                plans += 1
            ranked = int(a.cancel), min(values)
        if ranked != ref.rank:
            raise ArithmeticError('最坏分支目标不符')
        costs.append(ranked)
    best = min((x for x in costs if x is not None), default=None)
    if best is None or costs.count(best) != 1 or unique(rows) != costs.index(best):
        raise ArithmeticError('没有唯一标准解')
    return plans
