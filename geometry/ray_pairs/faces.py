"""第二种判定。按六个面分别枚举线段参数，全程只使用整数。"""
from .schema import Box, Decision, Observation


def meets_face(endpoint: tuple[int, int, int], box: Box) -> bool:
    # 观察点在所有盒外。若有相交，必存在首次接触的边界面。
    for axis, delta in enumerate(endpoint):
        if delta == 0:
            continue
        denominator = abs(delta)
        for bound in (box[axis], box[axis+3]):
            numerator = bound if delta > 0 else -bound
            if 0 <= numerator <= denominator:
                for k, coordinate in enumerate(endpoint):
                    value = coordinate*numerator
                    if value < box[k]*denominator or value > box[k+3]*denominator:
                        break
                else:
                    return True
    return False


def trace(obs: Observation) -> Decision:
    n, f, width, height = obs.camera
    a, b, c, dx, dy = obs.marker
    states = ""
    hits = 0
    for du, dv in ((0, 0), (-dx, 0), (dx, 0), (0, -dy), (0, dy)):
        xx, yy = a+du, b+dv
        gaps = (c-n, f-c, width*c-16*xx, width*c+16*xx, height*c-16*yy, height*c+16*yy)
        if min(gaps) < 0:
            states += "*"
        elif any(meets_face((xx, yy, c), box) for box in obs.boxes):
            states += "-"
        else:
            states += "+"
            hits += 1
    if hits < 3:
        return Decision("N", states)
    if 48*a+width*c < 0:
        return Decision("L", states)
    if width*c-48*a < 0:
        return Decision("R", states)
    return Decision("C", states)
