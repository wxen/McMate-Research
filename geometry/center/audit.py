"""全量整数复核。入口只输出计数和内容指纹，不回显几何观测。"""
from __future__ import annotations

import sys
from collections import Counter
from fractions import Fraction
from itertools import combinations, permutations, product
from math import gcd
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from counter import (CELLS, LANES, ORDERS, PRIMES, SIDES, SIZE, Scene,
                     fingerprint, groups, index, ray_key)

REFLECTIONS = ((1, 1), (-1, 1), (1, -1), (-1, -1))


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def intersects(point, box):
    """线段 [原点, point] 与闭盒的分离轴判定，坐标统一放大两倍。

    两中心之差 m，盒半长 e，线段半向量 point。
    检查三个坐标轴，再检查线段方向与三个坐标轴的叉积。仅严格分离才排除。
    """
    m = tuple(point[i]-box[i]-box[i+3] for i in range(3))
    e = tuple(box[i+3]-box[i] for i in range(3))
    for i in range(3):
        if abs(m[i]) > e[i]+abs(point[i]):
            return False
    for i, j in ((0, 1), (1, 2), (2, 0)):
        if abs(m[i]*point[j]-m[j]*point[i]) > e[i]*abs(point[j])+e[j]*abs(point[i]):
            return False
    return True


def solve(scene):
    """只看观测，返回真实类别、五点遮挡集合和各输入槽的命中集合。"""
    n, f, h, v = scene.camera
    x, y, z, rx, ry = scene.marker
    pts = {"O": (x, y, z), "L": (x-rx, y, z), "R": (x+rx, y, z),
           "D": (x, y-ry, z), "U": (x, y+ry, z)}
    require(n > 0 and n < z < f and min(h, v, rx, ry) > 0, "相机或标记无效")
    require(all(16*abs(u) < h*z and 16*abs(w) < v*z for u, w, _ in pts.values()),
            "五点必须严格在视锥内")
    hits = tuple(frozenset(name for name, pt in pts.items() if intersects(pt, box))
                 for box in scene.boxes)
    blocked = frozenset().union(*hits)
    lane = "L" if 48*x < -h*z else "R" if 48*x > h*z else "C"
    return (lane if 5-len(blocked) >= 3 else "N"), blocked, hits


def transform(scene, signs, order):
    sx, sy = signs
    x, y, z, rx, ry = scene.marker

    def reflect(b):
        x0, y0, z0, x1, y1, z1 = b
        if sx < 0:
            x0, x1 = -x1, -x0
        if sy < 0:
            y0, y1 = -y1, -y0
        return x0, y0, z0, x1, y1, z1

    return Scene(scene.camera, (sx*x, sy*y, z, rx, ry),
                 tuple(reflect(scene.boxes[i]) for i in order))


def _check_shape(scene):
    fields = (scene.camera, scene.marker, *scene.boxes)
    require(tuple(map(len, fields)) == (4, 5, 6, 6, 6), "观测结构无效")
    require(all(type(x) is int and abs(x) <= 1_000_000 for seq in fields for x in seq),
            "数值必须是规定范围的普通整数")
    prev = scene.camera[0]
    for b in sorted(scene.boxes, key=lambda box: box[2]):
        require(prev < b[2] < b[5] < scene.marker[2] and b[0] < b[3] and b[1] < b[4],
                "盒子退化、深度相交或不在相机与标记之间")
        prev = b[5]


def _check_edges(group):
    """四条边均只发生一次纯平移，另外两盒保持逐项相同。"""
    for cell, other in combinations(CELLS, 2):
        if cell[0] != other[0] and cell[1] != other[1]:
            continue
        src, dst = group.at(*cell), group.at(*other)
        role = 1 if cell[0] == other[0] else 2
        for slot, (a, b) in enumerate(zip(src.boxes, dst.boxes, strict=True)):
            if group.order[slot] != role:
                require(a == b, "对照边改动了其他盒子")
            else:
                delta = tuple(j-i for i, j in zip(a, b))
                require(delta[:3] == delta[3:] and delta[2] == 0 and any(delta),
                        "对照边必须只平移指定盒子且保持深度")


def check_group(group):
    first = group.scenes[0]
    a, b, c, _ = group.sides
    require(group.depths in ORDERS and group.order in ORDERS, "深度或槽位分配无效")
    readings = {}
    for (count, center), scene in zip(CELLS, group.scenes, strict=True):
        _check_shape(scene)
        require(scene.camera == first.camera and scene.marker == first.marker, "组内视角变化")
        intended = (a, "O" if center else b, c if count == 3 else a)
        for slot, role in enumerate(group.order):
            box = scene.boxes[slot]
            require(2*(box[2]+box[5]) == scene.marker[2]*(group.depths[role]+1),
                    "盒子深度分配不符")
        label, blocked, hits = solve(scene)
        require(label == (group.lane if count == 2 else "N"), "实际标签与设计不符")
        require(len(blocked) == count and ("O" in blocked) == center, "遮挡数或中央状态错误")
        require(hits == tuple(frozenset([intended[r]]) for r in group.order),
                "每个盒子必须仅命中分配的一个点")
        readings[count, center] = (label, blocked)

        for signs in REFLECTIONS:
            table = str.maketrans("LRDU", ("RL" if signs[0] < 0 else "LR")
                                  + ("UD" if signs[1] < 0 else "DU"))
            mirrored = tuple(frozenset(t.translate(table) for t in hit) for hit in hits)
            mask = frozenset(t.translate(table) for t in blocked)
            for order in ORDERS:
                changed = transform(scene, signs, order)
                expected = label.translate(table), mask, tuple(mirrored[i] for i in order)
                require(solve(changed) == expected, "镜像或换序后的标签、点集或逐盒命中错误")
    _check_edges(group)
    return readings


def audit():
    """核对独立组、旧算法深度隔离、输入交叉配额及每格实际遮挡子集。"""
    rays, layout, masks, labels = set(), Counter(), Counter(), Counter()
    projections, triples = set(), set()
    factors = [Counter() for _ in range(3)]
    signs = Counter()
    for group in groups():
        lane, sides = group.lane, group.sides
        marker = group.scenes[0].marker
        x, y, z = marker[:3]
        ray = ray_key(marker)
        require(ray not in rays, "跨组复用了归一化中心射线")
        rays.add(ray)
        h, v = group.scenes[0].camera[2:]
        projected = tuple(sorted((Fraction(abs(x), h*z), Fraction(abs(y), v*z))))
        require(projected not in projections, "跨组复用了视锥内的归一化中心投影")
        projections.add(projected)
        triples.add((lane, group.depths, group.order, z))
        # 对旧算法每个可能的标记深度，用约分后分母检验能否表示同一中心射线。
        denom = z//gcd(x, y, z)
        require(z % 8 == 0 and z//8 in PRIMES and all((16*k) % denom for k in range(16, 35)),
                "标记深度不能保证隔离")
        for i, pair in enumerate(combinations((group.depths, group.order, z), 2)):
            factors[i][lane, *pair] += 1
        for name, value in (("y", y), ("x", x)):
            if name == "y" or lane == "C":
                signs[lane, sides, name, value > 0] += 1
        for name, value in (("角色深度", group.depths), ("输入槽", group.order), ("标记深度", z)):
            layout[lane, sides, name, value] += 1
        for cell, (label, blocked) in check_group(group).items():
            labels[label] += 1
            masks[lane, cell, blocked] += 1

    require(len(rays) == SIZE, "独立几何组数量不符")
    require(len(triples) == SIZE, "同方位出现重复的角色深度、槽序、标记深度组合")
    require(len(signs) == 4*24*2 and set(signs.values()) == {3}, "上下或中道左右失衡")
    for lane, seq in product(LANES, permutations(SIDES)):
        sides = "".join(seq)
        for name, domain in (("角色深度", ORDERS), ("输入槽", ORDERS),
                             ("标记深度", [8*p for p in PRIMES])):
            require(all(layout[lane, sides, name, item] == 1 for item in domain),
                    "侧点、方位及深度或槽位未完全交叉")
    for entries in factors:
        require(len(entries) == 3*6*6 and set(entries.values()) == {4}, "两因素频数不平衡")
    subset_counts = {}
    for lane, (count, center) in product(LANES, CELLS):
        subsets = list(combinations(SIDES, count-int(center)))
        for subset in subsets:
            mask = frozenset(subset) | ({"O"} if center else set())
            n = masks[lane, (count, center), mask]
            require(n == 144//len(subsets), "实际侧点组合频数不平衡")
            subset_counts[count, center] = n
    require(labels == Counter(L=288, C=288, R=288, N=864), "标签分布异常")
    rows = index()
    return {"groups": len(rays), "observations": len(rows), "labels": dict(sorted(labels.items())),
            "subset_counts": subset_counts,
            "checks": len(rows)*len(ORDERS)*len(REFLECTIONS), "digest": fingerprint(rows)}


if __name__ == "__main__":
    result = audit()
    print(f"通过 {result['groups']} 组，{result['observations']} 条组内配对观测，"
          f"含原样共检查 {result['checks']} 种变换实例。")
    print("实际标签", "，".join(f"{k}={v}" for k, v in result["labels"].items()))
    for (count, center), n in result["subset_counts"].items():
        print(f"遮挡 {count} 点，{'含' if center else '不含'}中央，每方位每种侧点子集 {n} 组。")
    print("观测序列 SHA-256", result["digest"])
