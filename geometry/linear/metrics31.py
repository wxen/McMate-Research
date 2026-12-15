"""研究 31 的评分与参考值核对。只在两项预测都已冻结后加载。"""

from collections import Counter, defaultdict
from hashlib import sha256
import json
import random

import audit
import compare
import counter
from probe import change, features
from ray_pairs import Observation, project, score_shard, trace
from ray_pairs.limits import guard

ARMS = ("R", "P", "V")
VIEWS = ("original", "permutation", "mirror", "size")
TASKS = ("direction", "depth", "union", "border")
MIRROR = str.maketrans("LR", "RL")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _valid(text, size):
    return type(text) is str and len(text) == size and set(text) <= set("LCRN")


def _unpack(frozen, seals):
    require(len(frozen) == len(seals) == 2 and all(type(b) is bytes for b in frozen), "冻结格式错误")
    require(tuple(sha256(b).hexdigest() for b in frozen) == seals, "预测在冻结后改变")
    votes, controls = map(json.loads, frozen)
    require(set(votes) == set(controls) == set(ARMS), "读出集合不完整")
    for arm in ARMS:
        require(set(votes[arm]) == set(VIEWS)
                and all(_valid(v, 576) for v in votes[arm].values()), "四视图答案错误")
        require(_valid(controls[arm], 1728), "四格答案错误")
    return votes, controls


def _reference(holdout):
    """核对每一行和每种视图，两套几何解必须连同点状态一起吻合。"""
    labels = []
    positions = defaultdict(list)
    analytic = {view: [] for view in VIEWS}
    for data in holdout:
        streams = [data[name + ".jsonl"].splitlines() for name in ("observations", "labels", "pairs")]
        for raw, label, meta in zip(*streams, strict=True):
            scene = json.loads(raw)
            target = json.loads(label)["label"]
            row = json.loads(meta)
            positions[row["group"], row["pair"], row["task"]].append(len(labels))
            labels.append(target)
            states = trace(Observation.parse(scene)).states
            for view in VIEWS:
                obs = Observation.parse(change(scene, view))
                result = project(obs)
                expected = target.translate(MIRROR) if view == "mirror" else target
                points = states[0] + states[2] + states[1] + states[3:] if view == "mirror" else states
                require(result == trace(obs) and (result.label, result.states) == (expected, points),
                        "变换后的几何真值不符")
                analytic[view].append(result.label)
    require(len(labels) == 576 and len(positions) == 288, "留出规模不符")
    groups = Counter()
    for (group, _, _), ids in positions.items():
        require(len(ids) == 2 and labels[ids[0]] != labels[ids[1]], "反事实端点不符")
        groups[group] += 1
    require(len(groups) == 48 and set(groups.values()) == {6}, "组配额错误")
    require(Counter(t for _, _, t in positions) == dict(zip(TASKS, (144, 48, 48, 48))),
            "任务配额错误")
    return "".join(labels), positions, {v: "".join(seq) for v, seq in analytic.items()}


def _pairs(hits, positions):
    by_task, by_group = Counter(), Counter()
    for (group, _, task), (i, j) in positions.items():
        both = hits[i] and hits[j]
        by_task[task] += both
        by_group[group] += both
    return {"correct": sum(hits), "pairs": sum(by_task.values()), "by_task": dict(by_task)}, by_group


def _summarize(guesses, labels, positions, verify):
    report, masks = {}, []
    for view in VIEWS:
        pred = guesses[view].translate(MIRROR) if view == "mirror" else guesses[view]
        hits = [p == y for p, y in zip(pred, labels, strict=True)]
        masks.append(hits)
        item, groups = _pairs(hits, positions)
        item["equivariant"] = sum(p == q for p, q in zip(pred, guesses["original"], strict=True))
        report[view] = item
        if view == "original":
            original = groups
            if verify:
                # 再走一次原包独立的分片评分，核对每组及每个任务的双中。
                reference = [score_shard("holdout", i, list(pred[288*i:288*(i+1)])) for i in (0, 1)]
                require(sum(x["correct"] for x in reference) == item["correct"]
                        and sum(x["both_correct"] for x in reference) == item["pairs"]
                        and {g: n for x in reference for g, n in x["both_per_group"].items()} == groups
                        and all(sum(x["both_by_task"][t] for x in reference) == item["by_task"][t]
                                for t in TASKS), "原样独立计分不符")
    joint = [all(row) for row in zip(*masks, strict=True)]
    report["joint"], _ = _pairs(joint, positions)
    return report, original


def _difference(v, p):
    require(v.keys() == p.keys() and len(v) == 48, "组别无法对齐")
    deltas = [v[key] - p[key] for key in sorted(v)]
    rng = random.Random(2026121631)
    sample = sorted(sum(rng.choice(deltas) for _ in range(48)) for _ in range(5000))
    bounds = [sample[124], sample[4874]]
    return dict(pairs=sum(deltas), delta=sum(deltas)/288,
                positive_groups=sum(d > 0 for d in deltas),
                negative_groups=sum(d < 0 for d in deltas),
                interval_pairs=bounds, descriptive_interval=[n/288 for n in bounds])


def _center(votes, center_digest):
    """四格只评原样。独立重算每格的真实遮挡点、所属组和组内全对数。"""
    checked = audit.audit()
    require(checked["groups"] == 432 and checked["observations"] == 1728
            and checked["checks"] == 41472, "四格几何核验数量不符")
    rows = counter.index()
    require(counter.fingerprint(rows) == checked["digest"] == center_digest,
            "四格索引、冻结输入和核验指纹不符")
    expected = []
    for _, scene, group, (count, center) in rows:
        obs = scene.public()
        label, blocked, _ = audit.solve(scene)
        flags = features(obs, "V")[-5:]
        require(flags == [int(name in blocked) for name in "OLRDU"]
                and sum(flags) == count and flags[0] == int(center)
                and label == trace(Observation.parse(obs)).label, "四格点集或真值不符")
        expected.append((group, label))
    totals = {}
    for arm in ARMS:
        guesses = votes[arm]
        # 用通过指纹核验的同一份索引对齐，避免重新枚举时发生顺序漂移。
        scenes = (scene.public() for _, scene, _, _ in rows)
        report = compare.paired_counts(zip(scenes, guesses, strict=True))
        for name, counts in report.items():
            require(counts["groups"] == (432 if name == "all" else 144), "四格分层配额错误")
            counts["correct"] = sum(counts[f"{s}_correct_{n}"] for s in ("off", "on") for n in (2, 3))
            counts["rows"] = 4*counts["groups"]
        total = report["all"]
        for strata in (("L", "C", "R"), ("near", "middle", "far")):
            require(all(n == sum(report[s][key] for s in strata) for key, n in total.items()),
                    "四格分层无法合计")
        hits = Counter()
        for (group, label), pred in zip(expected, guesses, strict=True):
            hits[group] += label == pred
        require(len(hits) == 432 and sum(hits.values()) == total["correct"]
                and sum(v == 4 for v in hits.values()) == total["all_four"], "四格独立计数不符")
        totals[arm] = report
    return totals, checked


def evaluate(frozen, seals, holdout, center_digest):
    votes, controls = _unpack(frozen, seals)
    labels, pairs, geometry = _reference(holdout)
    votes["geometry"] = geometry
    votes["constant"] = {view: "C"*len(labels) for view in VIEWS}
    base, groups = {}, {}
    for arm, predictions in votes.items():
        base[arm], groups[arm] = _summarize(predictions, labels, pairs, arm in ARMS)
    gap = _difference(groups["V"], groups["P"])
    guard()
    center, checks = _center(controls, center_digest)
    return dict(base=base, difference=gap, center=center, center_checks=checks["checks"],
                center_sha256=checks["digest"], differences=_differences(base, gap, center, seals))


def _differences(base, gap, center, seals):
    """独立重算结束才调用。参考常量只用于回归比较，任何差异保留实测值并报错。"""
    differences = []

    def check(name, observed, expected):
        if observed != expected:
            differences.append(name)

    check("基准硬标签摘要", seals[0], "339e21cc881da73e0735eb059dcfd6dee1ccc0883eb87a1bf6c4e3633d1c9564")
    check("四格硬标签摘要", seals[1], "6c8873c2e4ec714e9847fe08cdfdfddb4e785350c7d847c258630c97cb9da7b6")
    # 每行依次为正确行、双中、方向、深度、并集、边界、等变行。最后一行是联合。
    reference = {
        "R": ((367, 90, 89, 0, 1, 0, 576), (365, 90, 89, 0, 1, 0, 509),
              (355, 81, 81, 0, 0, 0, 524), (289, 33, 32, 0, 1, 0, 360),
              (210, 32, 32, 0, 0, 0, None)),
        "P": ((300, 84, 48, 0, 0, 36, 576), (300, 84, 48, 0, 0, 36, 576),
              (298, 82, 48, 0, 0, 34, 572), (300, 84, 48, 0, 0, 36, 576),
              (297, 81, 48, 0, 0, 33, None)),
        "V": ((514, 226, 144, 48, 0, 34, 576), (514, 226, 144, 48, 0, 34, 576),
              (515, 227, 144, 48, 0, 35, 569), (514, 226, 144, 48, 0, 34, 576),
              (511, 223, 144, 48, 0, 31, None)),
    }
    for arm in ARMS:
        for name, expected in zip((*VIEWS, "joint"), reference[arm], strict=True):
            item = base[arm][name]
            actual = (item["correct"], item["pairs"], *(item["by_task"][t] for t in TASKS),
                      item.get("equivariant"))
            check(f"基准 {arm} {name}", actual, expected)
    for name in (*VIEWS, "joint"):
        for arm, expected in (("geometry", (576, 288)), ("constant", (144, 0))):
            item = base[arm][name]
            check(f"对照 {arm} {name}", (item["correct"], item["pairs"]), expected)
    check("V−P", (gap["pairs"], gap["positive_groups"], gap["negative_groups"],
                  gap["interval_pairs"]), (142, 48, 0, [136, 147]))

    # 先核对总正确数，再核对每个固定点数下的中央切换，最后是两条点数边及整组。
    keys = ["correct"]
    for n in (2, 3):
        fields = ("off_correct", "on_correct", "same", "both", "enter_N", "exit_N")
        keys.extend(f"{s}_{n}" for s in fields)
    keys.extend(("count_pair_off", "count_pair_on", "all_four"))
    controls = {
        "R": (859, 276, 275, 425, 272, 4, 3, 154, 154, 430, 153, 1, 1, 2, 0, 0),
        "P": (864, 432, 432, 432, 432, 0, 0, 0, 0, 432, 0, 0, 0, 0, 0, 0),
        "V": (1296, 0, 432, 0, 0, 0, 432, 432, 432, 432, 432, 0, 0, 0, 432, 0),
    }
    for arm, expected in controls.items():
        check(f"四格 {arm}", tuple(center[arm]["all"][key] for key in keys), expected)
    return differences
