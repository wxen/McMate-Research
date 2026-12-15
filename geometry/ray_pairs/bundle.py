"""按固定顺序重建。观测、监督、配对索引与内容清单永远分流。"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from .audit import Isolation, PROFILES, certify, folded_key
from .design import GROUPS, KINDS, SHARDS, VERSION, candidate
from .limits import guard
from .schema import ensure

DATA_FILES = ("observations.jsonl", "labels.jsonl", "pairs.jsonl")
FILES = (*DATA_FILES, "manifest.json")

# 固定版规范字节的已知摘要，只作可复现性锚点，不是签名。
PINS = {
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


def line(obj):
    return (json.dumps(obj, ensure_ascii=True, separators=(",", ":"), sort_keys=True,
                       allow_nan=False)+"\n").encode("ascii")


def digest(data):
    return sha256(data).hexdigest()


def _group(split, index, number, registry):
    tasks, balance = [], Counter()
    for name in KINDS:
        for attempt in range(256):
            pair = candidate(split, index, number, name, attempt)
            if not registry.overlaps(pair):
                break
        else:
            raise ValueError("去重尝试用尽，拒绝输出部分分片")
        tag = registry.record(pair, split)
        labels = certify(pair, split)
        balance.update(labels)
        tasks.append((pair, labels, tag))
    ensure(balance == dict.fromkeys("LCRN", 3), "组内标签失衡")
    ensure(len({frozenset(answer) for _, answer, _ in tasks}) == 6, "组内类别对不完整")
    return tasks


def _assemble(split, index, registry):
    rows, collisions, tags = [], Counter(), Counter()
    for number in range(GROUPS):
        guard()
        tasks = _group(split, index, number, registry)
        group_key = digest(f"{VERSION}/{split}/{index}/{number}".encode("ascii"))
        for pair, labels, tag in tasks:
            folded = folded_key(pair.a) == folded_key(pair.b)
            if folded:
                collisions[pair.kind] += 1
            tags[tag] += 1
            inputs = [line(obs.public()) for obs in (pair.a, pair.b)]
            keys = [digest(x) for x in inputs]
            relation = digest("".join(sorted(keys)).encode("ascii"))
            for raw, key, label in zip(inputs, keys, labels, strict=True):
                task = "direction" if pair.kind in KINDS[:3] else pair.kind
                meta = {"group": group_key, "pair": relation, "operation": tag,
                        "task": task, "observation_sha256": key}
                rows.append((key, raw, line({"label": label}), line(meta)))
    # 内容排序与标签、分区编号、原始端点顺序无关。
    rows.sort(key=lambda t: t[0])
    ensure(len({r[0] for r in rows}) == len(rows) == GROUPS*12, "分片观测重复或缺失")
    ensure(set(tags) == PROFILES[split], "干预覆盖不完整")
    data = {name: b"".join(r[j] for r in rows) for j, name in enumerate(DATA_FILES, 1)}
    data["manifest.json"] = line({
        "generator": VERSION, "origin": "synthetic-integer-geometry",
        "split": split, "shard": index, "groups": GROUPS, "rows": len(rows),
        "labels": dict.fromkeys("LCRN", GROUPS*3),
        "sha256": {name: digest(content) for name, content in data.items()},
        "interventions": dict(tags), "folded_collisions": dict(collisions),
    })
    ensure(digest(data["manifest.json"]) == PINS[split][index], "清单偏离固定版摘要，拒绝输出")
    return data


def _address(split, index):
    ensure(type(split) is str and split in SHARDS and type(index) is int
           and 0 <= index < SHARDS[split], "分片地址不属于固定版本")


def _walk(registry):
    for split, amount in SHARDS.items():
        for index in range(amount):
            yield split, index, _assemble(split, index, registry)


def get_shard(split: str, index: int) -> dict[str, bytes]:
    """单个分片的四个字节串。只重演目标及其前缀，不需要预先生成文件。"""
    _address(split, index)
    for where, part, result in _walk(Isolation()):
        if (where, part) == (split, index):
            guard()
            return result
    raise ValueError("缺少目标分片")


def verify_bundle(split: str, index: int, bundle: dict[str, bytes]) -> None:
    """失败则抛 ValueError。外部清单的任何值都不用来控制生成器。"""
    ensure(type(bundle) is dict and set(bundle) == set(FILES), "文件集合错误")
    expected = get_shard(split, index)
    for name in FILES:
        ensure(type(bundle[name]) is bytes and bundle[name] == expected[name],
               f"{name} 与本地重建结果不同，拒收")


def verify_directory(split, index, folder):
    """仅核对显式给定的四个普通文件，固定文件名与预期长度。"""
    _address(split, index)
    base = Path(folder)
    ensure(not base.is_symlink() and base.is_dir(), "需要普通分片目录")
    paths = [base/name for name in FILES]
    for path in paths:
        ensure(not path.is_symlink() and path.is_file(), "只接受完整的普通文件集合")
    for i, path in enumerate(base.iterdir()):
        ensure(i < len(FILES) and path.name in FILES, "目录含未登记文件")
    expected = get_shard(split, index)
    for path in reversed(paths):
        data = expected[path.name]
        ensure(path.stat().st_size == len(data), "分片字节数不符")
        with path.open("rb") as stream:
            ensure(stream.read(len(data)+1) == data, "来源不明或分片被改动，拒收")


def write_directory(split, index, folder):
    """仅显式 build 请求触发。目录必须不存在，清单最后写。"""
    data = get_shard(split, index)
    base = Path(folder)
    base.mkdir(exist_ok=False)
    for name in FILES:
        with (base/name).open("xb") as stream:
            stream.write(data[name])
    return digest(data["manifest.json"])


def _pass():
    registry = Isolation()
    manifests = []
    collisions = Counter()
    for split, index, data in _walk(registry):
        meta = json.loads(data["manifest.json"])
        collisions[split] += sum(meta["folded_collisions"].values())
        manifests.append(digest(data["manifest.json"]))
    train, holdout = (set(registry.events[k]) for k in ("train", "holdout"))
    ensure(train.isdisjoint(holdout), "训练与留出干预发生重叠")
    ensure(len(registry.samples) == GROUPS*12*sum(SHARDS.values()), "总数异常")
    guard()
    return {"version": VERSION, "root_sha256": digest("".join(manifests).encode("ascii")),
            "manifest_sha256": manifests, "rows": len(registry.samples),
            "ray_keys": len(registry.rays), "layout_keys": len(registry.layouts),
            "interventions": {k: dict(v) for k, v in registry.events.items()},
            "folded_collisions": dict(collisions)}


def audit_all():
    """用两个独立的空登记表重建全体分片，核对全部文件摘要及结构计数。"""
    first = _pass()
    ensure(first == _pass(), "两轮重建不一致")
    return first
