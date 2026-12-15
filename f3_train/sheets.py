"""原创教学文本与表格回读。只把可见任务和目标索引放入训练行。"""
import json
import re

from ledger import ABC, Task, Op, validate

NAMES = ('纸条 棉绳 胶粒', '花片 绒线 布扣', '色卡 细带 印签', '薄帘 线轴 贴片')
HEAD = (
    '给小作坊选下一步。四个项目只能先选一个，决定后不能换。按材料表从左至右读取三项数量。',
    '请替配料台确定这一次的作业。只能选一项，先定后看补货。三个材料数都按表头顺序。',
    '一张加工单等你确定首步。先选一个项目，随后按到货情况处理。材料向量按第一行表头排列。',
    '完成一项物料排程选择。当前四选一且选后不得更改。所有材料数都使用表中相同的列序。')
RULES = (
    '账前结清量已在账面之前扣过。可用量为账面加修订再减封存，封存全程不动。',
    '每行操作的三个数是用料，负数表示入库。后两数是费用和工时。费用累计不能超过预算，工时只计入代价。',
    '项目同时要求可办且获准。先立即支付项目用料和费用。每一步都不能欠料或超支，不可借后面的到货。',
    '然后早到入库，分支中恰有一行到货并揭晓。任选一行调配，再付必交量。接着晚到入库，任选一行完工，余量逐项至少达到留底。',
    '调配和完工都必须选，每种分支可以各自选。只有每个分支都能完成的项目才合格。撤回也要执行全部后续。',
    '合格常规项目优先于撤回。类别相同时，各分支先把全程费用与工时之和降到最低，再选其中最坏分支代价最小的项目。',
    '只答一个JSON对象，唯一键为"choice"，值为选项字母A、B、C、D之一。')
FIELDS = (('账面', 'book'), ('修订', 'correction'), ('封存', 'frozen'), ('账前结清', 'settled'),
          ('早到', 'early'), ('必交', 'due'), ('晚到', 'late'), ('留底', 'floor'))


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def nums(values):
    return ' '.join(map(str, values))


def user_card(ex):
    t = ex.task
    style = int(ex.group[-2:], 16) % len(NAMES)
    lines = [HEAD[style], '材料 ' + NAMES[style], *RULES[:-1]]
    lines += [label + ' ' + nums(getattr(t, k)) for label, k in FIELDS]
    lines.append('预算 ' + str(t.budget))
    for j, v in enumerate(t.branches, 1):
        lines.append('分支' + str(j) + ' ' + nums(v))
    for name, a in zip(ABC, t.options):
        flags = ('撤回' if a.cancel else '常规', '可办' if a.available else '停办', '获准' if a.allowed else '禁止')
        lines.append(' '.join((name, *flags, nums(a.use), str(a.fee), str(a.effort))))
    for label, ops in (('调配', t.middle), ('完工', t.final)):
        for j, op in enumerate(ops, 1):
            lines.append(f'{label}{j} {nums(op.use)} {op.fee} {op.effort}')
    lines.append(RULES[-1])
    return '\n'.join(lines)


def read_card(user):
    """从最终教学输入回读可见数据，不使用组号或答案。对结构不一致的文本拒绝求解。"""
    lines = user.splitlines()
    if len(lines) not in (29, 30) or lines[0] not in HEAD:
        raise ValueError('题目格式错误')
    i = HEAD.index(lines[0])
    if lines[1] != '材料 ' + NAMES[i] or tuple(lines[2:8]) != RULES[:-1] or lines[-1] != RULES[-1]:
        raise ValueError('规则或表头改变')
    p = 8

    def take(tag, size):
        nonlocal p
        words = lines[p].split()
        p += 1
        if words[0] != tag or len(words) != size + 1:
            raise ValueError('表格标签或宽度错误')
        return words[1:]

    def q3(label):
        return tuple(map(int, take(label, 3)))

    vectors = [q3(name) for name in ('账面', '修订', '封存', '账前结清', '早到', '必交', '晚到', '留底')]
    cash = int(take('预算', 1)[0])
    cases = [q3('分支1')]
    if lines[p].startswith('分支2 '):
        cases.append(q3('分支2'))
    actions = []
    for button in 'ABCD':
        cat, avail, permission, *values = take(button, 8)
        if cat not in ('常规', '撤回') or avail not in ('可办', '停办') or permission not in ('获准', '禁止'):
            raise ValueError('未知类别或限制')
        actions.append(Op(tuple(map(int, values[:3])), int(values[3]), int(values[4]),
                          cat == '撤回', avail == '可办', permission == '获准'))

    def table(name):
        entries = []
        for k in (1, 2, 3):
            x, y, z, fee, minutes = map(int, take(name + str(k), 5))
            entries.append(Op((x, y, z), fee, minutes))
        return tuple(entries)

    t = Task(*vectors, cash, tuple(cases), tuple(actions), table('调配'), table('完工'))
    if p != len(lines) - 1:
        raise ValueError('多余的表格行')
    validate(t)
    return t


def training(ex):
    if ex.split != 'train':
        raise ValueError('校准题不得导出训练标签')
    return {'messages': [{'role': 'user', 'content': user_card(ex)},
                         {'role': 'assistant', 'content': compact({'choice': ABC[ex.target]})}]}


def calibration(ex):
    if ex.split != 'calibration':
        raise ValueError('只能导出校准题')
    return {'id': ex.uid, 'user': user_card(ex)}


def parse(raw):
    if isinstance(raw, str):
        m = re.fullmatch(r'[ \t\r\n]*\{[ \t\r\n]*"choice"[ \t\r\n]*:[ \t\r\n]*"([A-D])"[ \t\r\n]*\}[ \t\r\n]*', raw)
        if m:
            return m[1]
    return None
