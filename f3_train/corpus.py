"""确定性的跨集排除流。固定交织，记录数不同也不会改变同一组的归属。"""
from collections import Counter
from dataclasses import dataclass, replace
from functools import lru_cache

from craft import VERSION, design, draw, assess, random_for
from invariants import KEYS, digest, balance, structures, routes, reorder
from ledger import Task, solve, unique, certify
from reference import load

DEFAULT = {'train': 4096, 'calibration': 512}
LIMIT = {'train': 8192, 'calibration': 1024}


@dataclass(frozen=True)
class Example:
    split: str
    uid: str
    group: str
    side: int
    axis: str
    role: str
    task: Task
    rows: tuple
    target: int
    decisions: int
    # 单因素对照的最优动作，用于错答教学，不进入训练输入
    other: int
    reserve: int
    material: int


def check_size(split, n):
    if split not in LIMIT or type(n) is not int or not 0 <= n <= LIMIT[split]:
        raise ValueError('集合或组数超出版本范围')


@lru_cache(maxsize=4)
def placement(split, block):
    slots = [None] * 32
    for role in ('cost', 'blocked', 'cancel'):
        indices = [k for k in range(32) if design(32 * block + k, split)[1] == role]
        r = random_for('letters', split, block, role)
        choices = []
        for _ in range(len(indices) // 4):
            labels = r.sample(range(4), 4)
            d = r.randint(1, 3)
            choices.extend((labels[i], labels[(i + d) % 4]) for i in range(4))
        r.shuffle(choices)
        for k, pair in zip(indices, choices):
            slots[k] = pair
    return slots


@lru_cache(maxsize=4)
def reversals(split, block):
    out = set()
    for role in ('cost', 'blocked', 'cancel'):
        positions = [i for i in range(32) if design(32 * block + i, split)[1] == role]
        r = random_for('reverse', split, block, role)
        out.update(r.sample(positions, len(positions) // 4))
    return out


def permute(t, axes, now, mid, last, env):
    def vec(v):
        return reorder(v, axes)

    def ops(q, order):
        return tuple(replace(q[j], use=vec(q[j].use)) for j in order)

    fields = {key: vec(getattr(t, key)) for key in
              ('book', 'correction', 'frozen', 'settled', 'early', 'due', 'late', 'floor')}
    return replace(t, **fields, options=ops(t.options, now), middle=ops(t.middle, mid),
                   final=ops(t.final, last), branches=tuple(vec(t.branches[j]) for j in env))


def expose(split, index, axis, role, pair):
    r = random_for('permutation', split, index)
    letters = placement(split, index // 32)[index % 32]
    order = [None] * 4
    order[letters[0]] = 0
    order[letters[1]] = 3 if role == 'cancel' else 1
    remain = r.sample([x for x in range(4) if x not in order], 2)
    order = [remain.pop() if x is None else x for x in order]
    def perm(size):
        return r.sample(range(size), size)
    args = (perm(3), order, perm(3), perm(3), perm(len(pair[0].branches)))
    group = digest([VERSION, 'pair', split, index])[:24]
    items = []
    for side, original in enumerate(pair):
        task = permute(original, *args)
        rows = solve(task)
        decisions = certify(task, rows)
        if unique(rows) != letters[side]:
            raise ArithmeticError('置换破坏了最优解')
        uid = digest([VERSION, 'uid', split, index, side])[:24]
        items.append(Example(split, uid, group, side, axis, role, task, rows,
                             letters[side], decisions, letters[1 - side],
                             order.index(1), args[0].index(0)))
    return tuple(items)


def stream(train=0, calibration=0, stats=None):
    """输出固定序列的两个前缀。跳过输出时仍执行另一集合的防重登记。"""
    limits = dict(train=train, calibration=calibration)
    for name, n in limits.items():
        check_size(name, n)
    protected = load()
    seen = {name: set() for name in KEYS}
    counts = stats if stats is not None else Counter()
    rounds = max((train + 7) // 8, calibration)
    for ordinal in range(rounds * 9):
        block, k = divmod(ordinal, 9)
        split, ix = ('calibration', block) if not k else ('train', block * 8 + k - 1)
        axis, role = design(ix, split)
        inverted = ix % 32 in reversals(split, ix // 32)
        r = random_for('problem', split, ix)
        for _ in range(20000):
            counts['draws'] += 1
            pair = draw(r, axis, role, inverted)
            result = assess(pair, role, inverted)
            if result is None:
                counts['invalid_contrast'] += 1
                continue
            # 同组仅切换一个事实，菜单和后续材料结构共享。跨组连这两种粗键也禁止重复。
            menu, future = structures(pair[0])
            current = dict(menu={menu}, future={future})
            current['routes'] = {routes(t, rows) for t, rows in zip(pair, result)}
            current['balance'] = {balance(t) for t in pair}
            if len(current['balance']) != 2 or len(current['routes']) != 2:
                counts['equivalent'] += 1
                continue
            hit = False
            for name in KEYS:
                if current[name] & protected[name]:
                    counts['reference_' + name] += 1
                    hit = True
                if current[name] & seen[name]:
                    counts['synthetic_' + name] += 1
                    hit = True
            if hit:
                counts['rejected_duplicate'] += 1
                continue
            for name in KEYS:
                seen[name].update(current[name])
            counts['admitted'] += 1
            if ix < limits[split]:
                yield expose(split, ix, axis, role, pair)
            break
        else:
            raise RuntimeError('未能达到防重与严格翻转要求，已停止')


def examples(split, pairs=None):
    """每32组混排一次，按组截取。训练和校准均不拆对。"""
    n = DEFAULT.get(split) if pairs is None else pairs
    check_size(split, n)
    buffer = []
    for i, group in enumerate(stream(**{split: n})):
        buffer.extend(group)
        if len(buffer) == 64 or i == n - 1:
            random_for('batch', split, i // 32).shuffle(buffer)
            yield from buffer
            buffer.clear()
