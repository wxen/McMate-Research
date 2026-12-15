"""仅在预测完成后按行对齐。评分不接收外部监督、配对关系或自报清单。"""
from collections import Counter
import json

from .bundle import get_shard
from .schema import ensure


def score_shard(split: str, index: int, predictions) -> dict:
    """按规范观测行序给出一个分片的 L/C/R/N 序列，返回整数计数。"""
    bundle = get_shard(split, index)
    labels = bundle["labels.jsonl"].splitlines()
    metadata = bundle["pairs.jsonl"].splitlines()
    ensure(type(predictions) in (list, tuple) and len(predictions) == len(labels),
           "需要与规范行数一致的预测列表")
    pending, groups = {}, Counter()
    totals, hits = Counter(), Counter()
    correct = 0
    for pred, target, info in zip(predictions, labels, metadata, strict=True):
        ensure(type(pred) is str and pred in ("L", "C", "R", "N"), "无效的类别预测")
        hit = pred == json.loads(target)["label"]
        correct += hit
        row = json.loads(info)
        pair, group, task = row["pair"], row["group"], row["task"]
        if pair not in pending:
            pending[pair] = (group, task, hit)
            continue
        other_group, other_task, first = pending.pop(pair)
        ensure(group == other_group and task == other_task, "配对元数据不一致")
        totals[task] += 1
        hits[task] += first and hit
        groups[group] += first and hit
    ensure(not pending and sum(totals.values())*2 == len(labels), "配对不完整")
    return {"rows": len(labels), "correct": correct,
            "pairs": sum(totals.values()), "both_correct": sum(hits.values()),
            "pairs_by_task": dict(totals), "both_by_task": dict(hits),
            "both_per_group": dict(groups)}
