"""仅针对自编教学行的数值证据。无外部题库入口。"""
from collections import Counter
from itertools import product

from ledger import ABC, free

REASONS = {
    'instruction': '不在获准范围内',
    'unavailable': '该项目停办',
    'material': '可用库存不足，后续到货不能垫付',
    'fee': '首步费用超预算',
}
REJECTS = {
    'mid_cash': '调配超支', 'due': '未能交足', 'last_cash': '完工超支', 'floor': '低于留底',
}


def deficit(t, a, branch, i, j):
    middle, final = t.middle[i], t.final[j]
    paid = a.fee + middle.fee
    if paid > t.budget:
        return 'mid_cash', paid - t.budget
    after = tuple(q - a.use[k] + t.early[k] + branch[k] - middle.use[k] - t.due[k]
                  for k, q in enumerate(free(t)))
    if min(after) < 0:
        return 'due', tuple(max(0, -q) for q in after)
    if paid + final.fee > t.budget:
        return 'last_cash', paid + final.fee - t.budget
    gap = tuple(max(0, t.floor[k] + final.use[k] - t.late[k] - q) for k, q in enumerate(after))
    if any(gap):
        return 'floor', gap
    return '', 0


def proof(ex, ix):
    t = ex.task
    a, row = t.options[ix], ex.rows[ix]
    if row.block:
        result = {'原因': REASONS[row.block]}
        if row.block == 'material':
            result['缺料'] = tuple(max(0, n - v) for n, v in zip(a.use, free(t)))
        if row.block == 'fee':
            result['超支'] = a.fee - t.budget
        return result
    if row.rank is None:
        k = row.paths.index(())
        record = {}
        hist = Counter()
        for i, j in product(range(3), repeat=2):
            failed, gap = deficit(t, a, t.branches[k], i, j)
            if not failed:
                raise ArithmeticError('失败证明存在反例')
            hist[REJECTS[failed]] += 1
            if failed not in record:
                record[failed] = {'调配': i + 1, '完工': j + 1, '首个失败点': REJECTS[failed], '缺口': gap}
        return {'失败分支': k + 1, '全部九种续行的首个失败点': dict(hist), '各类示例': list(record.values())}
    witness = []
    for k, paths in enumerate(row.paths):
        value, fees, middle, last = paths[0]
        if deficit(t, a, t.branches[k], middle, last)[0]:
            raise ArithmeticError('最优见证不可行')
        witness.append({'分支': k + 1, '调配': middle + 1, '完工': last + 1,
                        '累计费用': fees, '工时合计': value - fees, '代价': value, '可行续行数': len(paths)})
    return {'类别': '撤回' if a.cancel else '常规', '最坏分支代价': row.rank[1], '各分支最优见证': witness}


def explain(ex, choice):
    if ex.split not in ('train', 'calibration') or choice not in tuple(ABC):
        raise ValueError('仅支持教学集内的单个选项')
    ix = ABC.index(choice)
    t, best, chosen = ex.task, ex.rows[ex.target], ex.rows[ix]
    info = {'id': ex.uid, '作答': choice, '正确': ex.target == ix, '可用量': free(t),
            '最优首步': ABC[ex.target], '最优证明': proof(ex, ex.target)}
    if ex.target == ix:
        info['说明'] = '该首步在全部分支下可行，并且排序严格最优。'
        return info
    info['所选证据'] = proof(ex, ix)
    if chosen.block:
        info['说明'] = '当前就无法执行。先检查权限、库存与费用。'
    elif chosen.rank is None:
        info['说明'] = '当前能支付，但所列失败分支的九种后续组合都无法完成。'
    elif chosen.rank[0] != best.rank[0]:
        info['说明'] = '已有合格常规方案，撤回不会因代价较低而优先。'
    else:
        info['多花代价'] = chosen.rank[1] - best.rank[1]
        info['说明'] = '两项都能完成，差别在各自最坏分支的最低代价。'
    return info
