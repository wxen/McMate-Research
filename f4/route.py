"""小型动态有向图。第一套求解器按首步分开，用带截断时钟的正权 Dijkstra。"""
from dataclasses import dataclass
from heapq import heappush, heappop


@dataclass(frozen=True)
class Map:
    # 下标 0..3、4..7 分别为两层。跨层边的静态费用记 0。
    roads: tuple
    jobs: tuple              # 0 表示无站
    end: int
    shift: int               # 达此刻按新档出发
    after: int               # 0 为慢，1 为快


@dataclass(frozen=True)
class State:
    node: int
    live: int                # 按节点号编码
    held: int
    paid: int
    fast: int


@dataclass(frozen=True)
class Case:
    board: Map
    start: State
    history: tuple
    edit: int
    alt: tuple
    family: str
    side: int

    def twin(self):
        log = list(self.history)
        log[self.edit] = self.alt
        return tuple(log)


def replay(board, start, log):
    x, mask, held, work, fast = (start.node, start.live, start.held, start.paid, start.fast)
    moved = back = 0
    for op, v in log:
        if op == 'go':
            x = board.roads[x][v][0]
            moved += 1
            back += (x == start.node)
            work = 0
        elif op == 'rest':
            if not held and mask & (1 << x):
                work += v
                if work >= board.jobs[x]:
                    held, work, mask = 1, 0, mask & ~(1 << x)
        elif op in ('open', 'dry'):
            mask = mask | (1 << v) if op == 'open' else mask & ~(1 << v)
            if x == v:
                work = 0
        elif op == 'mode':
            fast = v
        elif op not in ('ask', 'pend'):
            raise ValueError('未知历史操作')
        if held and x == board.end:
            raise ValueError('决策前已经交付')
    return State(x, mask, held, work, fast), moved, back


def solve(board, state):
    """返回四个首步各自的完成时间、最短序列数、其中一条最短序列。
    以后没有注销或补站，得件后不再需要站态，未得件前掩码不变。
    """
    def step(pos, a):
        x, item, work, t = pos
        if a == 3:
            if not item and state.live >> x & 1:
                work += 1
                if work == board.jobs[x]:
                    work, item = 0, 1
            return (x, item, work, min(board.shift, t + 1)), 1
        y, w = board.roads[x][a]
        if w == 0:
            w = 1 if (board.after if t == board.shift else state.fast) else 6
        return (y, item, 0, min(board.shift, t + w)), w

    def from_action(first):
        root, initial = step((state.node, state.held, state.paid, 0), first)
        heap = [(initial, root)]
        costs, ways, prev = {root: initial}, {root: 1}, {}
        best, count, last = None, 0, None
        while heap:
            d, pos = heappop(heap)
            if d != costs[pos]:
                continue
            if best is not None and d > best:
                break
            if pos[0] == board.end and pos[1]:
                best, last = d, pos
                count += ways[pos]
                continue
            for a in range(4):
                nxt, w = step(pos, a)
                nd = d + w
                if nd < costs.get(nxt, 10**9):
                    costs[nxt], ways[nxt], prev[nxt] = nd, ways[pos], (pos, a)
                    heappush(heap, (nd, nxt))
                elif nd == costs[nxt]:
                    ways[nxt] += ways[pos]
        if best is None:
            raise ValueError('无解')
        seq = []
        while last != root:
            last, a = prev[last]
            seq.append(a)
        return best, count, (first, *reversed(seq))

    if state.node == board.end and state.held:
        raise ValueError('已经完成')
    return tuple(from_action(a) for a in range(4))


def winner(outcomes):
    m = min(row[0] for row in outcomes)
    if sum(n for d, n, _ in outcomes if d == m) != 1:
        return None
    return next(i for i, row in enumerate(outcomes) if row[0] == m)
