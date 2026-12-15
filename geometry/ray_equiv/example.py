"""可运行的绝对尺度反例。仅使用单行几何，无需文件输入。"""

from ray_pairs import Observation

from ._geometry import decide, transform
from ._schedule import iter_observations
from .scoring import score


def absolute_template(obs: Observation) -> str:
    """特意依赖固定宽度和薄片厚度的规则，不计算射线交点。"""
    _, _, h, v = obs.camera
    x, y, z, _, ry = obs.marker
    if (abs(y)+ry)*16 > v*z:
        return "N"
    if any(b[3]-b[0] > 24 and b[2] <= z for b in obs.boxes):
        return "N"

    def direction(k):
        for x0, y0, z0, x1, y1, z1 in obs.boxes:
            if z1-z0 == 2 and k*(z0+z1) == 2*z:
                offset = (k*(x0+x1)-2*x, k*(y0+y1)-2*y)
                axis = int(abs(offset[1]) > abs(offset[0]))
                return axis, offset[axis] > 0
        return None

    thin = sum(b[5]-b[2] == 2 and min(b[3]-b[0], b[4]-b[1]) == 4 for b in obs.boxes)
    if thin >= 2:
        first, second = direction(4), direction(2)
        if first is not None and second is not None and first != second:
            return "N"
    return "L" if 48*x < -h*z else "R" if 48*x > h*z else "C"


def witness() -> tuple[Observation, Observation]:
    """第一盒高于全部视线，另两盒在标记之后。宽度从 20 到 40 跨过阈值 24。"""
    obs = Observation(
        (1, 200, 16, 16), (0, 0, 96, 12, 8),
        ((-10, 30, 40, 10, 34, 45), (1, 2, 110, 2, 3, 123), (5, 1, 130, 8, 3, 140)),
    )
    return obs, transform(obs, 2)


def main() -> None:
    a, b = witness()
    if not (decide(a) == decide(b) == ("C", "+++++")
            and absolute_template(a) == "C" and absolute_template(b) == "N"):
        raise RuntimeError("手算反例与预期不符")
    print("手算反例的五点均清晰。正确类别保持 C，绝对尺度模板从 C 变为 N。")

    answers = (absolute_template(obs) for obs in iter_observations("holdout"))
    result = score("holdout", enumerate(answers))
    original = result["views"]["original"]
    scaled = result["views"]["scale2"]
    joint = result["all_views"]
    measured = (original["correct"], original["both_correct"],
                scaled["correct"], scaled["both_correct"], joint["both_correct"])
    if measured != (576, 288, 281, 87, 87):
        raise RuntimeError("固定版合成反例未复现")
    for name, item in (("原样", original), ("长度乘二", scaled), ("八视图联合", joint)):
        print(f"{name}正确 {item['correct']}/{item['rows']} 行，双中 "
              f"{item['both_correct']}/{item['pairs']} 对，四任务双中宏平均 "
              f"{item['macro_pair_rate']:.2%}")
    print(f"七个变体同时满足等变关系的原始行占 {joint['equivariance']:.2%}。")


if __name__ == "__main__":
    main()
