"""五点标记的整数观测。坐标和长度使用相同的任意单位。"""
from __future__ import annotations

from dataclasses import dataclass

Box = tuple[int, int, int, int, int, int]


def ensure(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _int_tuple(values: tuple, size: int) -> bool:
    return (type(values) is tuple and len(values) == size
            and all(type(v) is int and abs(v) <= 1_000_000 for v in values))


@dataclass(frozen=True, slots=True)
class Observation:
    camera: tuple[int, int, int, int]
    marker: tuple[int, int, int, int, int]
    boxes: tuple[Box, Box, Box]

    def __post_init__(self) -> None:
        ensure(_int_tuple(self.camera, 4), "相机规格不合法")
        near, far, h, v = self.camera
        ensure(0 < near < far and min(h, v) > 0, "近远面或视角无效")
        ensure(_int_tuple(self.marker, 5) and min(self.marker[3:]) > 0, "标记规格不合法")
        ensure(type(self.boxes) is tuple and len(self.boxes) == 3, "需要三个闭盒")
        for b in self.boxes:
            ensure(_int_tuple(b, 6) and all(b[i] < b[i+3] for i in range(3))
                   and near <= b[2] < b[5] <= far, "闭盒边界无效")

    def public(self) -> dict:
        return {"camera": list(self.camera), "marker": list(self.marker),
                "boxes": [list(b) for b in self.boxes]}

    @classmethod
    def parse(cls, obj: dict) -> Observation:
        """仅检验结构。分片的来源校验另由 verify_bundle 执行。"""
        ensure(type(obj) is dict and set(obj) == {"camera", "marker", "boxes"},
               "观测只能含相机、标记及闭盒")
        ensure(all(type(x) is list for x in obj.values())
               and all(type(b) is list for b in obj["boxes"]), "观测字段类型无效")
        return cls(tuple(obj["camera"]), tuple(obj["marker"]),
                   tuple(tuple(b) for b in obj["boxes"]))


@dataclass(frozen=True, slots=True)
class Decision:
    """状态按中心、左端、右端、下端、上端排列。+ 清晰，- 遮挡，* 锥外。"""
    label: str
    states: str
