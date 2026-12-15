"""导入进程内的规范计分。所有监督、配对和顺序均在本地重新取得。"""

from collections import Counter, defaultdict
from collections.abc import Iterator
import json
from math import fsum

from ray_pairs import Observation

from ._geometry import VIEWS, decide, normalize
from ._schedule import _LABELS, _PAIRS, _bases, _indices, _load, _schedule

_TASKS = ("direction", "depth", "union", "border")
_TESTS = {name: (i,) for i, name in enumerate(VIEWS)}
_TESTS["box_orders"] = (0, *range(3, len(VIEWS)))
_TESTS["all_views"] = tuple(range(len(VIEWS)))


def _reference(data: dict[str, bytes], bases: list[Observation]):
    """从固定版几何重新推导标签。只用已核对的管理表确定任务和两端关系。"""
    truth = []
    pairs = defaultdict(list)
    labels = data[_LABELS].splitlines()
    metadata = data[_PAIRS].splitlines()
    for i, (obs, label, meta) in enumerate(zip(bases, labels, metadata, strict=True)):
        answer, states = decide(obs)
        if json.loads(label) != {"label": answer}:
            raise ValueError("独立判定与固定版监督不一致")
        truth.append((answer, states))
        info = json.loads(meta)
        pairs[info["pair"]].append((i, info["task"], info["group"]))

    endpoints = []
    profile = Counter()
    for entries in pairs.values():
        if len(entries) != 2:
            raise ValueError("反事实对缺失端点或出现重复端点")
        (a, task, group), (b, other, group_b) = entries
        if task != other or group != group_b or truth[a][0] == truth[b][0]:
            raise ValueError("配对关系不符")
        endpoints.append((a, b, task))
        profile[task] += 1
    if profile != {"direction": 72, "depth": 24, "union": 24, "border": 24}:
        raise ValueError("任务计数不符")
    return truth, endpoints


def _verify_view(obs: Observation, view: int, original: tuple[str, str]) -> None:
    label, states = decide(obs)
    if view == 1:
        states = states[0] + states[2] + states[1] + states[3:]
    if (normalize(label, view), states) != original:
        raise ValueError("变换后的类别或点状态不符合等价关系")


def _answer(answers: Iterator[tuple[int, str]], expected: int) -> str:
    try:
        item = next(answers)
    except StopIteration:
        raise ValueError(f"缺少第 {expected} 行答案") from None
    if type(item) is not tuple or len(item) != 2:
        raise ValueError("每项必须是仅含行号与答案的二元组")
    i, label = item
    if type(i) is not int or i != expected:
        raise ValueError(f"行号重复、缺失或乱序，应为 {expected}")
    if type(label) is not str or label not in ("L", "C", "R", "N"):
        raise ValueError(f"第 {expected} 行须为 L、C、R、N 之一")
    return label


def _count_pair(totals, task, left, right, target_left, target_right):
    # 列表中的预测已还原到原始坐标系。先求同一端的交集，再要求两端都命中。
    for name, indices in _TESTS.items():
        a = all(left[i] == target_left for i in indices)
        b = all(right[i] == target_right for i in indices)
        counts = totals[name][task]
        counts["pairs"] += 1
        counts["correct"] += a + b
        counts["both_correct"] += a and b
        if name != "original":
            counts["equivariant_rows"] += all(left[i] == left[0] for i in indices)
            counts["equivariant_rows"] += all(right[i] == right[0] for i in indices)


def _rates(counts: Counter, compare: bool) -> dict:
    pairs = counts["pairs"]
    rows = pairs*2
    result = {
        "rows": rows, "correct": counts["correct"], "row_rate": counts["correct"]/rows,
        "pairs": pairs, "both_correct": counts["both_correct"],
        "pair_rate": counts["both_correct"]/pairs,
    }
    if compare:
        result["equivariant_rows"] = counts["equivariant_rows"]
        result["equivariance"] = counts["equivariant_rows"]/rows
    return result


def _report(tallies, compare: bool) -> dict:
    overall = Counter()
    tasks = {}
    for task, counts in tallies.items():
        overall.update(counts)
        tasks[task] = _rates(counts, compare)
    result = _rates(overall, compare)
    result["by_task"] = tasks
    for key in ("row_rate", "pair_rate", "equivariance"):
        if key in result:
            result["macro_" + key] = fsum(t[key] for t in tasks.values()) / len(_TASKS)
    return result


def score(split: str, answers: Iterator[tuple[int, str]]) -> dict:
    """严格按零基连续行号消费一次答案迭代器，全部核对通过才返回分区汇总。"""
    indices = _indices(split)
    if not isinstance(answers, Iterator):
        raise TypeError("需要逐行答案迭代器")
    totals = {name: {task: Counter() for task in _TASKS} for name in _TESTS}
    seen = set()
    expected = 0
    for index in indices:
        data = _load(split, index)
        bases = _bases(data)
        truth, endpoints = _reference(data, bases)
        del data
        guesses = [[""]*len(VIEWS) for _ in bases]
        for row, view, obs in _schedule(bases, seen):
            if guesses[row][view]:
                raise ValueError("规范行的同一视图重复")
            _verify_view(obs, view, truth[row])
            guesses[row][view] = normalize(_answer(answers, expected), view)
            expected += 1
        if any("" in group for group in guesses):
            raise ValueError("规范视图不完整")
        for a, b, task in endpoints:
            _count_pair(totals, task, guesses[a], guesses[b], truth[a][0], truth[b][0])

    try:
        next(answers)
    except StopIteration:
        pass
    else:
        raise ValueError("存在多余答案")

    views = {name: _report(totals[name], name != "original") for name in VIEWS}
    matches = sum(views[name]["equivariant_rows"] for name in VIEWS[1:])
    comparisons = views["original"]["rows"] * (len(VIEWS)-1)
    return {
        "protocol": "ray-equiv/1", "split": split, "predictions": expected,
        "views": views,
        "box_orders": _report(totals["box_orders"], True),
        "all_views": _report(totals["all_views"], True),
        "comparisons": {"matches": matches, "total": comparisons, "rate": matches/comparisons},
    }


def score_ordered(split: str, labels: Iterator[str]) -> dict:
    """只含类别的同步流。上游必须保证顺序，等长错位无法由类别恢复。"""
    if not isinstance(labels, Iterator):
        raise TypeError("需要逐行类别迭代器")
    return score(split, enumerate(labels))
