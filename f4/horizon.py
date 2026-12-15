"""第三条核查路径。按未截断的绝对时刻累计所有动作串，保留实际站态。"""
from collections import defaultdict


def certify(board, state, predicted):
    # 每个首步已有具体可行序列。若存在更短或并列者，必在相应的见证时间内。
    cap = [row[0] for row in predicted]
    bins = [defaultdict(int) for _ in range(max(cap) + 1)]
    bins[0][state.node, state.live, state.held, state.paid, -1] = 1
    best, ways = [None] * 4, [0] * 4
    seen = 0
    for t, bucket in enumerate(bins):
        for (x, stations, owns, paid, first), number in bucket.items():
            seen += 1
            if x == board.end and owns:
                if best[first] is None:
                    best[first] = t
                if best[first] == t:
                    ways[first] += number
                continue
            # 该首步已有更早的完成方案，其余路径不可能更短或同长。
            if first >= 0 and best[first] is not None:
                continue
            for button in range(4):
                origin = button if first < 0 else first
                y, flag, item, credit = x, stations, owns, paid
                if button == 3:
                    dt = 1
                    if item == 0 and (1 << x) & flag:
                        credit += 1
                        if credit == board.jobs[x]:
                            item, credit = 1, 0
                            flag ^= 1 << x
                else:
                    credit = 0
                    y, dt = board.roads[x][button]
                    if x // 4 != y // 4:
                        dt = 6 - 5 * (board.after if t >= board.shift else state.fast)
                if t + dt <= cap[origin]:
                    bins[t + dt][y, flag, item, credit, origin] += number
        bucket.clear()
    if list(zip(best, ways)) != [(d, n) for d, n, _ in predicted]:
        raise ArithmeticError('绝对时刻枚举与最短路结果冲突')
    return seen
