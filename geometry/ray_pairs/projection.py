"""第一种判定。投影截短的长方体，在有理数平面检验凸包包含关系。"""
from fractions import Fraction
from itertools import product

from .schema import Box, Decision, Observation


def _turn(o, a, b):
    return (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0])


def _outline(box: Box, depth: int) -> tuple:
    if box[2] > depth:
        return ()
    # 透视坐标用 x/z、y/z 表示。即便正好接触标记平面，也保留近面四角。
    points = sorted({(Fraction(a, c), Fraction(b, c))
                     for a, b, c in product((box[0], box[3]), (box[1], box[4]),
                                            (box[2], min(depth, box[5])))})
    chains = []
    for ordered in (points, reversed(points)):
        side = []
        for point in ordered:
            while len(side) > 1 and _turn(side[-2], side[-1], point) <= 0:
                side.pop()
            side.append(point)
        chains.extend(side[:-1])
    return tuple(chains)


def _inside(p, poly):
    return bool(poly) and all(_turn(poly[j-1], poly[j], p) >= 0 for j in range(len(poly)))


def project(obs: Observation) -> Decision:
    near, far, h, v = obs.camera
    x, y, z, rx, ry = obs.marker
    if not near <= z <= far:
        return Decision("N", "*****")
    shadows = [_outline(b, z) for b in obs.boxes]
    horizontal, vertical = Fraction(h, 16), Fraction(v, 16)
    state = []
    for u, w in ((x, y), (x-rx, y), (x+rx, y), (x, y-ry), (x, y+ry)):
        p = Fraction(u, z), Fraction(w, z)
        if abs(p[0]) > horizontal or abs(p[1]) > vertical:
            state.append("*")
        elif any(_inside(p, outline) for outline in shadows):
            state.append("-")
        else:
            state.append("+")
    label = "N"
    if state.count("+") >= 3:
        center = Fraction(x, z)
        label = "L" if center < -horizontal/3 else "R" if center > horizontal/3 else "C"
    return Decision(label, "".join(state))
