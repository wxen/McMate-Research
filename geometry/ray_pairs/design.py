"""固定版几何设计。只用整数和 SHA-256 计数流，不依赖系统随机源。"""
from __future__ import annotations

from dataclasses import dataclass, replace
from hashlib import sha256

from .schema import Observation, ensure

VERSION = "ray-pairs/1"
SHARDS = {"train": 4, "holdout": 2}
GROUPS = 24
KINDS = ("LC", "CR", "LR", "depth", "union", "border")


class Stream:
    def __init__(self, name: str):
        self.key = (VERSION+"/"+name+"/").encode("ascii")
        self.index = 0

    def integer(self, low, high):
        width = high-low+1
        ensure(1 <= width <= 2**64, "整数抽样范围错误")
        ceiling = 2**64-(2**64 % width)
        while True:
            block = sha256(self.key+self.index.to_bytes(8, "big")).digest()
            self.index += 1
            value = int.from_bytes(block[:8], "big")
            if value < ceiling:
                return low+value % width

    def even(self, low, high):
        return 2*self.integer((low+1)//2, high//2)

    def sign(self):
        return 2*self.integer(0, 1)-1


@dataclass(frozen=True, slots=True)
class Pair:
    kind: str
    a: Observation
    b: Observation


def _place(rand, label, span):
    if label == "C":
        return rand.even(-(span//6), span//6)
    return (-1 if label == "L" else 1)*rand.even(span//2, span*62//100)


def _background(rand, side):
    z = rand.integer(120, 592)
    y = side*rand.integer(42*z//100, 53*z//100)
    x = rand.integer(-z//2, z//2)
    u, v = rand.integer(3, 12), rand.integer(2, z//24)
    return (x-u, y-v, z, x+u, y+v, z+rand.integer(1, 8))


def _point(mark, axis, sign):
    x, y, _, rx, ry = mark
    return (x+rx*sign, y) if axis == 0 else (x, y+ry*sign)


def _tile(mark, d, *points):
    """在深度 d 覆盖指定的一或两个方向。余量用整数单位给定。"""
    z = mark[2]
    x, y = zip(*[(a*d//z, b*d//z) for a, b in points])
    return (min(x)-2, min(y)-2, d-1, max(x)+2, max(y)+2, d+1)


def _directions(rand, s, kind, reserved, zoom):
    h = s.camera[2]
    _, y, z, rx, ry = s.marker
    k = z//16

    def pose(x, depth=z, width=h):
        n, f, _, v = s.camera
        return replace(s, camera=(n, f, width, v), marker=(x, y, depth, rx, ry))

    if not reserved or kind == "LR":
        end = k+rand.integer(2, 4) if reserved else k
        return pose(_place(rand, kind[0], h*k)), pose(_place(rand, kind[1], h*end), 16*end)
    sign = -1 if kind == "LC" else 1
    if zoom:
        x = sign*(11*k//2)
        outer = pose(x, width=rand.integer(12, 14))
        inner = pose(x, width=rand.integer(19, 21))
    else:
        x = sign*((k+2)*h//3)
        outer, inner = pose(x), pose(x, depth=16*(k+4))
    return (outer, inner) if kind == "LC" else (inner, outer)


def _visibility(rand, s, kind, reserved, side, tangent):
    n, f, h, v = s.camera
    x, y, z, rx, ry = s.marker
    k = z//16

    def swap(box):
        return replace(s, boxes=(box, *s.boxes[1:]))

    if kind == "depth":
        d = rand.integer(4, 12)
        def slab(l, r):
            return (x-rx-3*d, y-ry-3*d, l, x+rx+3*d, y+ry+3*d, r)
        rear = slab(z+d, z+2*d)
        if reserved:
            front = slab(z if tangent else z-d, z+2*d)
        else:
            front = slab(z-2*d, z-d)
        return swap(rear), swap(front)

    if kind == "border":
        if not reserved:
            return (replace(s, marker=(x, side*(v*k-ry-2), z, rx, ry)),
                    replace(s, marker=(x, side*(v*k+2), z, rx, ry)))
        mark = (x, side*(v*k-ry), z, rx, ry)
        plate = _tile(mark, z//2, mark[:2], _point(mark, 1, -side))
        a = replace(swap(plate), marker=mark)
        return a, replace(a, camera=(n, f, h, v-1))

    ensure(kind == "union", "未知几何操作")
    axis, sign = rand.integer(0, 1), rand.sign()
    p = _point(s.marker, axis, sign)
    q = _point(s.marker, 1-axis, rand.sign())
    r = _point(s.marker, axis, -sign)
    if reserved:
        fixed = _tile(s.marker, z//4, p), _tile(s.marker, 3*z//4, q)
        changed = r
    else:
        fixed = _tile(s.marker, z//4, s.marker[:2], p), s.boxes[2]
        changed = q

    def state(point):
        return replace(s, boxes=(_tile(s.marker, z//2, point), *fixed))

    return state(p), state(changed)


def candidate(split, part, group, kind, attempt):
    """只布置几何。原序在两端共享，导出时另按观测内容打散。"""
    rand = Stream(f"{split}/{part}/{group}/{kind}/{attempt}")
    reserved = split == "holdout"
    k = rand.integer(16, 30)
    h, v = rand.integer(12, 20), rand.integer(10, 17)
    side = rand.sign()
    n, f = rand.integer(8, 32), rand.integer(700, 880)
    rx, ry = rand.even(k+6, 2*k), rand.even(k+6, 2*k)
    # 每个可见性任务在一个分片中均匀覆盖三种方位。
    lane = "LCR"[(group+part+KINDS.index(kind)) % 3]
    mark = (_place(rand, lane, h*k), rand.even(-2*k, 2*k), 16*k, rx, ry)
    boxes = tuple(_background(rand, -side if kind == "border" else rand.sign()) for _ in range(3))
    s = Observation((n, f, h, v), mark, boxes)
    if kind in KINDS[:3]:
        first, second = _directions(rand, s, kind, reserved, (group % 2 == 0) == (kind == "LC"))
    else:
        first, second = _visibility(rand, s, kind, reserved, side, group % 2 == 0)
    order = [0, 1, 2]
    for j in (2, 1):
        i = rand.integer(0, j)
        order[i], order[j] = order[j], order[i]

    def arrange(scene):
        return replace(scene, boxes=tuple(scene.boxes[i] for i in order))

    return Pair(kind, arrange(first), arrange(second))
