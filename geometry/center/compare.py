"""可选的内存配对计数。只接受调用方已决定的四类硬判，不处理分数或选择读出。"""
from collections import Counter

from counter import CELLS, LANES, content_key, groups, index


def paired_counts(results):
    """results 逐项给出 (原始观测字典, 单个 L/C/R/N)，乱序也可。

    返回总计、按标记方位、按中央切换盒深度的三个视角。每个统计量分母是
    相应视角的 groups，进出 N 的方向约定为从中央未挡到中央被挡。
    """
    alignment = {key: (number, cell) for key, _, number, cell in index()}
    predictions = {}
    for observation, decision in results:
        if type(decision) is not str or decision not in ("L", "C", "R", "N"):
            raise ValueError("仅接受 L、C、R、N 单标签，不替调用方处理拒答或阈值")
        addr = alignment.pop(content_key(observation), None)
        if addr is None:
            raise ValueError("观测重复或不属于原样输入")
        predictions[addr] = decision
    if alignment:
        raise ValueError("存在未配对的原样观测")

    totals = {"all": Counter(), **{lane: Counter() for lane in LANES},
              **{depth: Counter() for depth in ("near", "middle", "far")}}
    for number, group in enumerate(groups()):
        lane = group.lane
        depth = ("near", "middle", "far")[group.depths[1]]
        pred = {cell: predictions[number, cell] for cell in CELLS}
        stats = {"groups": 1}
        for count, expected in ((2, lane), (3, "N")):
            off, on = pred[count, False], pred[count, True]
            stats[f"same_{count}"] = off == on
            stats[f"both_{count}"] = off == on == expected
            stats[f"enter_N_{count}"] = off != "N" and on == "N"
            stats[f"exit_N_{count}"] = off == "N" and on != "N"
            stats[f"off_correct_{count}"] = off == expected
            stats[f"on_correct_{count}"] = on == expected
        for center, name in ((False, "off"), (True, "on")):
            stats[f"count_pair_{name}"] = pred[2, center] == lane and pred[3, center] == "N"
        stats["all_four"] = stats["both_2"] and stats["both_3"]
        for view in ("all", lane, depth):
            totals[view].update(stats)
    return totals
