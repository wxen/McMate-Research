"""八种视图与独立的有理数闭区间判定。"""

from fractions import Fraction
from itertools import permutations

from ray_pairs import Observation

# 恒等排列 012 就是原样，只计一次。
_ORDERS = tuple(permutations(range(3)))[1:]
VIEWS = ("original", "mirror", "scale2") + tuple(
    "boxes_" + "".join(map(str, order)) for order in _ORDERS
)
_REFLECT = {"L": "R", "C": "C", "R": "L", "N": "N"}


def transform(obs: Observation, view: int) -> Observation:
    """下标来自 VIEWS。视角正切、排列下标和变换次数均无长度量纲。"""
    if type(view) is not int or not 0 <= view < len(VIEWS):
        raise ValueError("未知视图下标")
    if view == 0:
        return obs
    if view == 1:
        x, y, z, rx, ry = obs.marker
        boxes = tuple(
            (-x1, y0, z0, -x0, y1, z1) for x0, y0, z0, x1, y1, z1 in obs.boxes
        )
        return Observation(obs.camera, (-x, y, z, rx, ry), boxes)
    if view == 2:
        n, f, h, v = obs.camera
        return Observation(
            (2*n, 2*f, h, v),
            tuple(2*a for a in obs.marker),
            tuple(tuple(2*a for a in box) for box in obs.boxes),
        )
    return Observation(obs.camera, obs.marker, tuple(obs.boxes[i] for i in _ORDERS[view-3]))


def normalize(label: str, view: int) -> str:
    """把预测或重算类别还原到原始坐标系，镜像为自身的逆。"""
    return _REFLECT[label] if view == 1 else label


def _intersects(point: tuple[int, int, int], box: tuple[int, ...]) -> bool:
    """沿各轴求线段 t·point 在闭盒内的参数区间，再与 [0,1] 取交。"""
    low, high = Fraction(0), Fraction(1)
    for delta, start, stop in zip(point, box[:3], box[3:], strict=True):
        if delta == 0:
            if not start <= 0 <= stop:
                return False
            continue
        enter, leave = Fraction(start, delta), Fraction(stop, delta)
        if enter > leave:
            enter, leave = leave, enter
        low, high = max(low, enter), min(high, leave)
        if low > high:
            return False
    return True


def decide(obs: Observation) -> tuple[str, str]:
    """独立计算类别和按中、左、右、下、上排列的状态，保留相切和分界。"""
    n, f, h, v = obs.camera
    x, y, z, rx, ry = obs.marker
    if not n <= z <= f:
        return "N", "*****"

    states = []
    for a, b in ((x, y), (x-rx, y), (x+rx, y), (x, y-ry), (x, y+ry)):
        if 16*abs(a) > h*z or 16*abs(b) > v*z:
            states.append("*")
        elif any(_intersects((a, b, z), box) for box in obs.boxes):
            states.append("-")
        else:
            states.append("+")
    label = "N"
    if states.count("+") >= 3:
        screen = Fraction(1, 2) + Fraction(8*x, h*z)
        label = "L" if screen < Fraction(1, 3) else "R" if screen > Fraction(2, 3) else "C"
    return label, "".join(states)
