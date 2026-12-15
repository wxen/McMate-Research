"""分片内按变换后的内容排序。预测端只迭代不可变的单条观测。"""

from collections.abc import Iterator
from hashlib import sha256
import json

from ray_pairs import Observation, VERSION, get_shard

from ._geometry import VIEWS, transform

# 固定版清单的 SHA-256，给定版本和分区只接受唯一内容。
_PINS = {
    "train": (
        "caa3afcffddecdfa62ad9345385b5a78171e532d0a2416355a2ba9c1d42199ab",
        "c536479517d5714f910fa5f53e2cab2d010275eddf471e9ee5aa6fd833dc6009",
        "42deab042083d61d42b068be3ce4b3380a223507395efb3da573039b781c90af",
        "2fe65297377128540e90104d44324da4b8d0148c3fe230914a96e60df6257531",
    ),
    "holdout": (
        "d335aa0db2dd7ac9ca1d43f3d1af8841622c973d8ff1f044546420de0ef3559f",
        "94fe826dce166298a79da996932559bfad9cf809b5e6c62057ef08d51598803c",
    ),
}
_OBS, _LABELS, _PAIRS, _MANIFEST = (
    "observations.jsonl", "labels.jsonl", "pairs.jsonl", "manifest.json"
)


def _indices(split: str) -> range:
    if type(split) is not str or split not in _PINS:
        raise ValueError("仅接受完整的 train 或 holdout 分区")
    if VERSION != "ray-pairs/1":
        raise ValueError("需要 ray-pairs/1")
    return range(len(_PINS[split]))


def _load(split: str, index: int) -> dict[str, bytes]:
    data = get_shard(split, index)
    if (type(data) is not dict or set(data) != {_OBS, _LABELS, _PAIRS, _MANIFEST}
            or any(type(b) is not bytes for b in data.values())):
        raise ValueError("重建分片的文件集合或类型错误")
    if sha256(data[_MANIFEST]).hexdigest() != _PINS[split][index]:
        raise ValueError("规范清单不符")
    pins = json.loads(data[_MANIFEST])["sha256"]
    for name in (_OBS, _LABELS, _PAIRS):
        if sha256(data[name]).hexdigest() != pins[name]:
            raise ValueError("重建内容与固定版不一致")
    return data


def _bases(data: dict[str, bytes]) -> list[Observation]:
    bases = [Observation.parse(json.loads(line)) for line in data[_OBS].splitlines()]
    if len(bases) != 288:
        raise ValueError("分片行数错误")
    return bases


def _key(obs: Observation) -> bytes:
    raw = json.dumps(obs.public(), sort_keys=True, separators=(",", ":")) + "\n"
    return sha256(raw.encode("ascii")).digest()


def _schedule(bases: list[Observation], seen: set[bytes]) -> Iterator[tuple[int, int, Observation]]:
    # 只排序一个分片的摘要与下标，不保留展开的视图。跨片仅保留去重摘要。
    order = []
    for row, base in enumerate(bases):
        for view in range(len(VIEWS)):
            key = _key(transform(base, view))
            if key in seen:
                raise ValueError("规范视图重复或摘要碰撞")
            seen.add(key)
            order.append((key, row, view))
    order.sort()
    for _, row, view in order:
        yield row, view, transform(bases[row], view)


def iter_observations(split: str) -> Iterator[Observation]:
    """按正式顺序每次给出一行。不给出视图、分片、配对、任务或答案。"""
    seen = set()
    for index in _indices(split):
        bases = _bases(_load(split, index))
        for _, _, obs in _schedule(bases, seen):
            yield obs
