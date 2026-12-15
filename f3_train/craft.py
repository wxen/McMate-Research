"""独立的课程构造。每组只有一个可解释的条件变化，必须产生严格的决策翻转。"""
from dataclasses import replace
from hashlib import sha256
import random

from ledger import Op, Task, ZERO, solve, unique

VERSION = 'keep-or-use-v1'
AXES = ('order', 'posting', 'freeze', 'arrival', 'branch', 'finish', 'budget', 'effort')


def random_for(*parts):
    source = '|'.join(map(str, (VERSION, *parts)))
    return random.Random(int.from_bytes(sha256(source.encode()).digest(), 'big'))


def add_x(row, amount):
    return row[0] + amount, row[1], row[2]


def design(ordinal, split):
    # 每 32 组各 4 个因素实例。16 组不可达、12 组可达但昂贵、4 组需撤回。
    block, index = divmod(ordinal, 32)
    strata = []
    for i, axis in enumerate(AXES):
        if axis == 'budget':
            roles = ['blocked'] * 4
        elif axis == 'effort':
            roles = ['cost'] * 4
        else:
            roles = ['cost', 'blocked', 'blocked', 'cost' if (i + block) % 3 == 0 else 'cancel']
        strata.extend((axis, role) for role in roles)
    random_for('strata', split, block).shuffle(strata)
    return strata[index]


def draw(r, axis, role, inverted=False):
    n, pick = r.randint, r.choice
    cancel = role == 'cancel'
    buy = axis in ('budget', 'effort')
    x0 = n(5, 10)
    x1 = n(2, min(4, x0 - 2)) if cancel else n(0, min(4, x0 - 3))
    shortage = x0 - 1 if cancel else n(1, min(4, x0 - x1))
    slack = n(0, 3)
    shift = shortage + slack
    early = (n(0, 2), n(0, 3), n(0, 3))
    late = (n(0, 2), n(0, 4), n(0, 4))
    floor = (n(0, late[0]), n(0, 2), n(0, 2))
    due = (n(5, 10), n(2, 7), n(2, 7))
    if axis == 'finish':
        late = (floor[0], *late[1:])
    if axis in ('posting', 'freeze'):
        due = (n(3, 7) + shortage, *due[1:])
    a = Op((x0, n(0, 4), n(0, 5)), n(0, 3), n(0, 4))
    b = Op((x1, n(3, 10), n(0, 6)), n(1, 5), n(2, 7))
    if buy:
        b = replace(b, fee=n(0, 3), effort=n(5, 10))
    c = Op((n(2 if cancel else 0, 10), n(0, 7), n(3, 10)), n(0, 6), n(0, 8),
           available=n(0, 4) != 0, allowed=n(0, 5) != 0)
    d = Op((n(0, 1), n(0, 4), n(0, 3)), n(0, 4), n(0, 6), True,
           available=cancel or n(0, 3) != 0, allowed=cancel or n(0, 5) != 0)
    # 低压时第一条路线可在承诺窗后剩余 slack，或有可补的短缺。
    central = x0 + due[0] - early[0] + (-shortage if buy else slack)
    stock = (central,
             due[1] + max(a.use[1], b.use[1]) + n(-1, 5),
             due[2] + max(a.use[2], b.use[2]) + n(-1, 5))
    frozen = tuple(n(0, 4) for _ in range(3))
    correction = tuple(n(-3, min(3, v)) for v in stock)
    settled = tuple(n(0, 5) for _ in range(3))
    book = tuple(stock[k] + frozen[k] - correction[k] for k in range(3))
    branches = ((0, n(0, 3), n(0, 3)),)
    if n(0, 1) or axis == 'branch':
        branches += ((n(1, 4), n(0, 3), n(0, 3)),)
    # 每段都给三种调整，可能需换料或付费。最后一段的三条路线互不等价。
    unit = shortage + n(0, 3)
    if cancel:
        replenishment = (0, -n(1, 6), n(0, 2))
    elif role == 'cost' or buy:
        replenishment = (-unit, n(0, 2), n(0, 2))
    else:
        replenishment = (-n(0, shortage - 1), -n(1, 4), n(0, 2))
    m = Op(replenishment, n(1, 5), n(3, 10))
    if axis == 'budget':
        m = replace(m, fee=n(5, 8), effort=n(0, 1))
        a = replace(a, fee=n(0, 1), effort=n(0, 1))
        b = replace(b, effort=n(8, 13))
    elif axis == 'effort':
        m = replace(m, fee=n(0, 3), effort=n(0, 1))
    second = (n(0, 3), -n(1, 6), n(0, 3)) if n(0, 1) else (n(0, 3), n(0, 3), -n(1, 6))
    middle = (Op(ZERO, 0, 0), m, Op(second, n(0, 4), n(0, 4)))
    if inverted:
        # 节省第一项的路线会导致第二项紧缺。低压下花更多首步代价可免去这次补给。
        gap = n(1, min(3, due[1]))
        b = replace(b, use=(x1, n(6, 10), b.use[2]), fee=n(0, 1), effort=n(0, 1))
        a = replace(a, fee=n(1, 2), effort=n(2, 4))
        early = early[0], n(0, due[1] - gap), early[2]
        branches = tuple((v[0], 0, v[2]) for v in branches)
        stock = stock[0], due[1] + b.use[1] - gap - early[1], stock[2]
        book = tuple(stock[k] + frozen[k] - correction[k] for k in range(3))
        extra = Op((n(0, 1), -n(gap + 1, gap + 6), n(0, 2)), n(0, 2),
                   n(10, 17) if buy else n(5, 11))
        middle = (middle[0], m, extra)
    if not cancel and n(1, 6) == 1:
        # 允许撤回、有能力付首笔，但后续未必能交齐。
        d = replace(d, use=(d.use[0], stock[1], n(0, 2)), fee=n(0, 4), available=True, allowed=True)
    final = (Op((0, n(0, 3), n(1, 3)), n(0, 3), n(0, 4)),
             Op((n(1, 6), n(0, 3), n(0, 3)), n(0, 5), n(0, 4)),
             Op((n(0, 3), n(1, 6), n(0, 3)), n(0, 4), n(0, 5)))
    budget = n(8, 16) if axis != 'budget' else n(13, 17)
    t = Task(book, correction, frozen, settled, early, due, late, floor, budget,
             branches, (a, b, c, d), middle, final)
    if axis == 'order':
        return t, replace(t, due=add_x(t.due, shift))
    if axis == 'posting':
        return t, replace(t, correction=add_x(t.correction, -shift))
    if axis == 'freeze':
        return t, replace(t, frozen=add_x(t.frozen, shift))
    if axis == 'arrival':
        t = replace(t, due=add_x(t.due, shift))
        return replace(t, early=add_x(t.early, shift)), replace(t, late=add_x(t.late, shift))
    if axis == 'branch':
        t = replace(t, due=add_x(t.due, shift))
        fixed = add_x(t.branches[1], shift)
        return (replace(t, branches=(add_x(t.branches[0], shift), fixed)),
                replace(t, branches=(t.branches[0], fixed)))
    if axis == 'finish':
        return t, replace(t, floor=add_x(t.floor, shift))
    if axis == 'budget':
        return t, replace(t, budget=m.fee + a.fee - 1)
    if axis == 'effort':
        return t, replace(t, middle=(middle[0], replace(m, effort=m.effort + n(5, 12)), middle[2]))
    raise ValueError('未知因素')


def assess(pair, role, inverted=False):
    low, high = pair
    first, keep = low.options[:2]
    price = first.fee + first.effort - keep.fee - keep.effort
    if (price > 0) != inverted:
        return None
    low_rows = solve(low)
    if unique(low_rows) != 0 or low_rows[1].rank is None:
        return None
    high_rows = solve(high)
    target = 3 if role == 'cancel' else 1
    if unique(high_rows) != target or high_rows[0].block or high_rows[1].block:
        return None
    if (high_rows[0].rank is not None) != (role == 'cost'):
        return None
    if role == 'cancel' and any(x.rank is not None for x in high_rows[:3]):
        return None
    return low_rows, high_rows
