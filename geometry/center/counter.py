"""四格遮挡反事实。只在内存构造，不读文件，不导入其他实验。

模型侧唯一入口 observations()。groups()、index() 和签名只给离线核对方。
同组仅改变两个盒子的平面位置，每条对比边只移动其中一个盒子。
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256
from itertools import permutations, product
from math import gcd

VERSION = "center-cross/1"
SIDES = "LRDU"
LANES = "LCR"
PRIMES = (37, 41, 43, 47, 53, 59)
ORDERS = tuple(permutations(range(3)))
CELLS = tuple(product((2, 3), (False, True)))  # 遮挡点数、是否挡住中央 O
SIZE = 24 * 3 * 6
Box = tuple[int, int, int, int, int, int]


@dataclass(frozen=True, slots=True)
class Scene:
    camera: tuple[int, int, int, int]
    marker: tuple[int, int, int, int, int]
    boxes: tuple[Box, Box, Box]

    def public(self) -> dict:
        # 每次返回纯整数的新列表，不复用可变对象，不附带排列、组号或条件。
        return {"camera": list(self.camera), "marker": list(self.marker),
                "boxes": [list(box) for box in self.boxes]}


@dataclass(frozen=True, slots=True)
class Group:
    lane: str
    sides: str  # a 固定，b 替换中央，c 增加第三点，d 未用
    depths: tuple[int, int, int]  # 按角色给出 0、1、2，分别在标记深度的 1/4、2/4、3/4
    order: tuple[int, int, int]   # 各输入槽对应的角色
    scenes: tuple[Scene, ...]

    def at(self, count: int, center: bool) -> Scene:
        return self.scenes[CELLS.index((count, center))]


def ray_key(marker):
    """去掉整体系数、横纵符号和轴交换，供跨组排重。"""
    x, y, z = marker[:3]
    g = gcd(x, y, z)
    return (*sorted((abs(x)//g, abs(y)//g)), z//g)


def screen_key(camera, marker):
    """把 x/(h*z) 和 y/(v*z) 通分后排重，兼顾不同视角下的相同投影。"""
    h, v = camera[2:]
    x, y, z = marker[:3]
    return ray_key((x*v, y*h, z*h*v))


def _draw(key: str, name: str, low: int, high: int) -> int:
    """固定字段各自取值。此处只扰动整数几何，因素配额由穷举决定。"""
    block = sha256(f"{VERSION}/{key}/{name}".encode("ascii")).digest()
    return low + int.from_bytes(block, "big") % (high-low+1)


def _pose(key, lane, prime, signs, rays, projections):
    # 旧算法 z=16*k，k<=34。新 z=8*p，且 0<|y|<p，约分后分母仍有 p。
    z = 8*prime
    h = _draw(key, "h", 12, 20)
    camera = (_draw(key, "near", 8, 32), _draw(key, "far", 700, 880),
              h, _draw(key, "v", 10, 17))
    span = h*z//16
    lo, hi = ((1, span//24) if lane == "C"
              else ((span+7)//8, 62*span//400))
    sx = {"L": -1, "R": 1, "C": signs[0]}[lane]
    sy = signs[1]
    # 横纵坐标和半径均为 4 的倍数，四分之一深度处无需像素舍入。
    rmin = max(7, (prime+19)//8)
    rx = 4*_draw(key, "rx", rmin, prime//4)
    ry = 4*_draw(key, "ry", rmin, prime//4)
    for trial in range(128):
        x = 4*sx*_draw(key, f"x/{trial}", lo, hi)
        y = 4*sy*_draw(key, f"y/{trial}", 1, (prime-1)//4)
        marker = x, y, z, rx, ry
        ray = ray_key(marker)
        projection = screen_key(camera, marker)
        if ray not in rays and projection not in projections:
            rays.add(ray)
            projections.add(projection)
            return camera, marker
    raise RuntimeError("无法分配独立中心射线")


def _build(key, camera, marker, sides, depths, order):
    x, y, z, rx, ry = marker
    points = {"O": (x, y), "L": (x-rx, y), "R": (x+rx, y),
              "D": (x, y-ry), "U": (x, y+ry)}

    def place(role, point):
        # 尺寸、非零偏心和深度只由组和角色决定。每个盒只挡一个点。
        base = f"{key}/box/{role}"
        u, v = points[point]
        quarter = depths[role]+1
        cx = u*quarter//4 + (-1, 1)[_draw(base, "dx", 0, 1)]
        cy = v*quarter//4 + (-1, 1)[_draw(base, "dy", 0, 1)]
        cz = z*quarter//4
        w, h, t = (_draw(base, name, low, high)
                   for name, low, high in (("w", 2, 3), ("h", 2, 3), ("t", 1, 2)))
        return cx-w, cy-h, cz-t, cx+w, cy+h, cz+t

    a, b, c, _ = sides
    anchor = place(0, a)
    switch = {True: place(1, "O"), False: place(1, b)}
    extra = {2: place(2, a), 3: place(2, c)}
    for count, center in CELLS:
        roles = anchor, switch[center], extra[count]
        yield Scene(camera, marker, tuple(roles[i] for i in order))


def groups():
    """24 个有序侧点布置 × 3 个屏幕方位 × 6 种角色深度，共 432 个四元组。"""
    rays, projections = set(), set()
    for block, rest in enumerate(permutations((1, 2, 3))):
        for shift in range(4):
            sides = "".join(SIDES[i ^ shift] for i in (0, *rest))
            for lane_index, lane in enumerate(LANES):
                for depth_index, depths in enumerate(ORDERS):
                    # 每个侧点排列和方位都用尽六档标记深度及六个盒序。
                    slot = (block + depth_index + lane_index) % 6
                    band = (block - depth_index + 2*lane_index + shift) % 6
                    order = ORDERS[slot]
                    key = f"{sides}/{lane}/{depth_index}"
                    # 每个侧点排列在上、下半区各三次，中道的左右符号也各三次。
                    signs = ((-1, 1)[(shift//2 + depth_index) % 2],
                             (-1, 1)[(shift//2 + shift + (depth_index >= 3)) % 2])
                    camera, marker = _pose(key, lane, PRIMES[band], signs, rays, projections)
                    scenes = tuple(_build(key, camera, marker, sides, depths, order))
                    yield Group(lane, sides, depths, order, scenes)


def content_key(observation: dict) -> bytes:
    raw = json.dumps(observation, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(raw.encode("ascii")).digest()


def index():
    """按观测内容打散。哈希及后两个字段仅供核对方复原配对。"""
    rows = []
    for number, group in enumerate(groups()):
        for cell, scene in zip(CELLS, group.scenes, strict=True):
            rows.append((content_key(scene.public()), scene, number, cell))
    rows.sort(key=lambda row: row[0])
    if len(rows) != SIZE*4 or any(a[0] == b[0] for a, b in zip(rows, rows[1:])):
        raise ValueError("观测数不符或出现重复观测")
    return rows


def fingerprint(rows) -> str:
    """依次拼接 32 字节内容摘要再取 SHA-256，不含标签或组号。"""
    check = sha256()
    for digest, *_ in rows:
        check.update(digest)
    return check.hexdigest()


def observations():
    """仅向既定读出提供独立观测。调用方不得利用行号、其他行或分组。"""
    for _, scene, _, _ in index():
        yield scene.public()
