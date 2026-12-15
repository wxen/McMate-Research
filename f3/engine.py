"""有限任务的确定性主求解器。只使用当前可见字段，枚举每个动作的所有后续。"""
from dataclasses import dataclass
from itertools import product

ZERO = (0, 0, 0)
ROUTES = range(4)


def plus(*rows):
    return tuple(map(sum, zip(*rows, strict=True)))


def minus(a, b):
    return tuple(x-y for x, y in zip(a, b, strict=True))


def free(e):
    return minus(plus(e["old"], e["delta"]), e["hold"])


def margin(e):
    return minus(plus(free(e), e["early"]), e["due"])


def allowed(e, j):
    if e["locked"] and j != 0:
        return "locked"
    if j not in e["user"]:
        return "instruction"
    if not e["can"][j]:
        return "withdrawal" if j == 3 else "unavailable"
    return ""


def first(e, j):
    block = allowed(e, j)
    q = e["now"][j]
    left = minus(free(e), q[:3])
    if block:
        return block, left
    if min(left) < 0:
        return "material", left
    if q[3] > e["cash"]:
        return "cash", left
    return "", left


def original(e):
    """只依硬约束和当前支付能力依次绑定，撤单候选排最后。"""
    return next((j for j in ROUTES if not first(e, j)[0]), None)


@dataclass(frozen=True)
class Outcome:
    legal: bool
    reason: str
    # 每个情形下可行的 (总分, 费用, 补给序, 末项序)，不含任何未宣布的额外需求
    paths: tuple
    rank: tuple | None

    @property
    def feasible(self):
        return self.rank is not None


def evaluate(e, j, *, extra=ZERO, no_effort=False):
    reason, remainder = first(e, j)
    if reason:
        return Outcome(False, reason, (), None)
    q = e["now"][j]
    all_routes = []
    failed = ""
    for arrival in e["branches"]:
        before = plus(remainder, e["early"], arrival)
        reached_next = False
        routes = []
        for b, c in product(range(len(e["supply"])), range(len(e["close"]))):
            supply, ending = e["supply"][b], e["close"][c]
            coins = q[3] + supply[3]
            if coins > e["cash"]:
                continue
            # 补给的负分量为入库，承诺、额外压力全是非负扣款。
            after = minus(minus(minus(before, supply[:3]), e["due"]), extra)
            if min(after) < 0:
                continue
            reached_next = True
            coins += ending[3]
            if coins > e["cash"]:
                continue
            final = minus(plus(after, e["late"]), ending[:3])
            if min(minus(final, e["floor"])) < 0:
                continue
            total = coins + (0 if no_effort else q[4]+supply[4]+ending[4])
            routes.append((total, coins, b, c))
        routes.sort()
        all_routes.append(tuple(routes))
        if not routes and not failed:
            failed = "close" if reached_next else "due"
    if failed:
        return Outcome(True, failed, tuple(all_routes), None)
    return Outcome(True, "ok", tuple(all_routes), (int(j == 3), max(v[0][0] for v in all_routes)))


def solve(e, *, extra=ZERO, no_effort=False):
    return tuple(evaluate(e, j, extra=extra, no_effort=no_effort) for j in ROUTES)


def best(outcomes):
    ranked = sorted((o.rank,j) for j,o in enumerate(outcomes) if o.feasible)
    if not ranked or (len(ranked) > 1 and ranked[0][0] == ranked[1][0]):
        return None
    return ranked[0][1]


def unique_paths(o):
    return o.feasible and all(len(p) == 1 or p[0][0] != p[1][0] for p in o.paths)


def serve(o, j):
    return bool(j is not None and j < 3 and o.feasible)


def due_only(e, j):
    """对照启发式，只检验承诺窗，不考虑尾窗。"""
    reason, remain = first(e,j)
    if reason:
        return False
    return all(any(e["now"][j][3]+q[3] <= e["cash"] and
                   min(minus(minus(plus(remain,e["early"],a), q[:3]),e["due"])) >= 0
                   for q in e["supply"]) for a in e["branches"])
