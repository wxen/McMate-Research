"""从实际观测和判定结果复核干预、标签、互斥与表示碰撞。"""
from __future__ import annotations

from collections import Counter
from itertools import product
from math import gcd

from .design import Pair
from .faces import meets_face, trace
from .projection import project
from .schema import Observation, ensure

TRAIN = frozenset(("lateral", "slide_depth", "shift_xy"))
HOLDOUT = frozenset(("field", "range", "lateral_range", "front", "shift_one"))
PROFILES = {"train": TRAIN, "holdout": HOLDOUT}


def _reduce(coords):
    scale = gcd(*coords)
    return tuple(v//scale for v in coords)


def ray_key(obs: Observation):
    """故意丢弃标记大小、相机和障碍信息，合并缩放、镜像及横纵互换。"""
    x, y, z = obs.marker[:3]
    return _reduce((*sorted((abs(x), abs(y))), z))


def layout_key(obs: Observation):
    """忽略盒顺序，枚举横纵镜像和换轴，整体长度约到互素。"""
    def form(swap, sx, sy):
        changed = []
        for x, y, z, u, v, w in obs.boxes:
            if swap:
                x, y, u, v = y, x, v, u
            if sx:
                x, u = -u, -x
            if sy:
                y, v = -v, -y
            changed.append((x, y, z, u, v, w))
        return _reduce(tuple(c for b in sorted(changed) for c in b))
    return min(form(*op) for op in product((0, 1), repeat=3))


def folded_key(obs: Observation):
    """仅用于诊断。保留盒纵深和宽高，丢弃标记与盒中面投影偏移的符号。"""
    x, y, z, _, _ = obs.marker
    codes = sorted((l, r, u-a, v-b, abs((a+u)*z-x*(l+r)), abs((b+v)*z-y*(l+r)))
                   for a, b, l, u, v, r in obs.boxes)
    return obs.camera, obs.marker, tuple(codes)


def _changes(before, after):
    return tuple(i for i, (a, b) in enumerate(zip(before, after, strict=True)) if a != b)


def intervention(a: Observation, b: Observation) -> str:
    """只看两端改变的物理量。按无序盒求差集，不使用题名、组号或标签。"""
    cam, target = _changes(a.camera, b.camera), _changes(a.marker, b.marker)
    one = list((Counter(a.boxes)-Counter(b.boxes)).elements())
    two = list((Counter(b.boxes)-Counter(a.boxes)).elements())
    ensure(sum(map(bool, (cam, target, one))) == 1, "必须只干预一个实体")
    if cam:
        ensure(cam in ((2,), (3,)), "视角改变不单纯")
        return "field"
    if target:
        if target in ((0,), (1,)):
            return "lateral"
        if target == (2,):
            return "range"
        ensure(target in ((0, 2), (1, 2)), "位置变化不合规")
        return "lateral_range"
    ensure(len(one) == len(two) == 1, "每次只许一个盒变化")
    change = _changes(one[0], two[0])
    if change == (2,):
        return "front"
    ensure(all(one[0][i+3]-one[0][i] == two[0][i+3]-two[0][i] for i in range(3)),
           "平移时尺寸被改动")
    if change == (2, 5):
        return "slide_depth"
    if change in ((0, 3), (1, 4)):
        return "shift_one"
    ensure(change == (0, 1, 3, 4), "未登记的盒干预")
    return "shift_xy"


class Isolation:
    """键只能在同一反事实对内复用。训练和留出共用一份登记。"""
    def __init__(self):
        self.rays = set()
        self.layouts = set()
        self.samples = set()
        self.events = {"train": Counter(), "holdout": Counter()}

    def overlaps(self, pair):
        return any(ray_key(s) in self.rays or layout_key(s) in self.layouts
                   for s in (pair.a, pair.b))

    def record(self, pair: Pair, split: str) -> str:
        ensure(not self.overlaps(pair), "视线或盒布局跨对复用")
        tag = intervention(pair.a, pair.b)
        ensure(tag in PROFILES[split], "实际干预属于另一分区或未登记")
        for s in (pair.a, pair.b):
            key = s.camera, s.marker, tuple(sorted(s.boxes))
            ensure(key not in self.samples and len(set(s.boxes)) == 3, "重复观测或盒重合")
            self.samples.add(key)
            self.rays.add(ray_key(s))
            self.layouts.add(layout_key(s))
        self.events[split][tag] += 1
        return tag


def _necessary_boxes(obs):
    """仅用于五点全入锥的组合题。逐个删盒后，重新统计清晰点。"""
    x, y, z, u, v = obs.marker
    points = ((x, y, z), (x-u, y, z), (x+u, y, z), (x, y-v, z), (x, y+v, z))
    masks = [{i for i, p in enumerate(points) if meets_face(p, b)} for b in obs.boxes]
    ensure(all(len(mask) < 3 for mask in masks), "单个盒已能遮掉三点")
    return sum(len(set.union(*(m for k, m in enumerate(masks) if k != j))) < 3 for j in range(3))


def certify(pair, split):
    left, right = project(pair.a), project(pair.b)
    ensure(left == trace(pair.a) and right == trace(pair.b), "逐点或类别双解不符")
    ensure(left.label != right.label, "反事实的两端必须异类")
    if pair.kind in ("LC", "CR", "LR"):
        ensure(left.label+right.label == pair.kind and left.states == right.states == "+++++",
               "方向对未隔离遮挡或裁剪")
    else:
        ensure(left.label != "N" and right.label == "N", "可见性变化不符")
        if pair.kind == "depth":
            ensure(left.states == "+++++" and right.states == "-----", "深度对未翻转")
            if split == "holdout":
                changed = next(iter(set(pair.b.boxes)-set(pair.a.boxes)))
                ensure(changed[2] <= pair.b.marker[2] < (changed[2]+changed[5])/2,
                       "近面外推须保留目标后方的盒中心")
        elif pair.kind == "union":
            ensure(left.states.count("-") == 2 and right.states.count("-") == 3
                   and "*" not in left.states+right.states, "组合题触点异常")
            ensure(_necessary_boxes(pair.b) == (2 if split == "train" else 3),
                   "组合遮挡必要盒数不符")
        else:
            ensure(pair.kind == "border", "未登记的题型")
            if split == "train":
                ensure(left.states == "+++++" and right.states.count("*") == 4, "越界点数错误")
            else:
                ensure(left.states.count("+") == 3 and right.states.count("+") == 2
                       and right.states.count("*") == 1 and left.states.count("-") == 2,
                       "边缘与遮挡叠加失败")
    return left.label, right.label
