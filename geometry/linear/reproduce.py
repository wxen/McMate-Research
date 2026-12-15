"""研究 31 的离线入口。拟合、逐条预测和硬标签冻结全部在内存完成。"""

import sys

sys.dont_write_bytecode = True

import argparse
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / "center"), str(ROOT)]

try:
    import counter
    import probe
    import ray_pairs
    from ray_pairs.limits import MIB, guard
except ImportError:
    if __name__ == "__main__":
        sys.exit("请确认固定版 ray_pairs、center 和 linear 中的配套源码齐全。")
    raise

ROOT_DIGEST = "2f909d317887562a03623ef1a61ef281d75236bcc424491c4f93307432e90bbc"
CENTER_DIGEST = "7699c0f320f19274e991f47ac3cd64b652a94a38b4f4421ef3eff6288226cd9d"
PROBE_DIGEST = "e9364c7eb1e060dabbee636c26be786d11949bf511f12176ef6af15e4d1b3c79"
SHARDS = tuple((split, i) for split, n in (("train", 4), ("holdout", 2)) for i in range(n))
OBS, LABELS, PAIRS, MANIFEST = ("observations.jsonl", "labels.jsonl", "pairs.jsonl", "manifest.json")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def pack(obj):
    return (json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True,
                       indent=2) + "\n").encode("utf-8")


class Shards:
    """默认只读发布文件。内存自检用相同的规范字节替代文件，不做自动回退。"""

    def __init__(self, memory):
        self.generated = {} if memory else None
        manifests = []
        for key in SHARDS:
            if memory:
                self.generated[key] = ray_pairs.get_shard(*key)
            manifests.append(self.read(key, MANIFEST))
        root = digest("".join(map(digest, manifests)).encode("ascii"))
        require(root == ROOT_DIGEST, "六份清单与固定版不符")
        self.hashes = {}
        for key, raw in zip(SHARDS, manifests, strict=True):
            meta = json.loads(raw)
            require((meta["split"], meta["shard"]) == key and meta["rows"] == 288,
                    "分片地址或行数不符")
            self.hashes[key] = {**meta["sha256"], MANIFEST: digest(raw)}

    def read(self, key, name):
        require(key in SHARDS and name in (OBS, LABELS, PAIRS, MANIFEST), "分片请求不合法")
        if self.generated is not None:
            return self.generated[key][name]
        split, i = key
        path = ROOT / "data" / f"{split}-{i:02d}" / name
        with path.open("rb") as stream:
            raw = stream.read(512 * 1024 + 1)
        require(len(raw) <= 512 * 1024, "文件超过固定版单文件大小上限")
        return raw

    def checked(self, key, name):
        raw = self.read(key, name)
        require(digest(raw) == self.hashes[key][name], "分片内容与清单不符")
        return raw

    def inputs(self):
        """只解码训练观测、训练监督和留出观测，配对与留出监督未进入此接口。"""
        train, holdout = [], []
        for key in SHARDS:
            scenes = [ray_pairs.Observation.parse(json.loads(b)).public()
                      for b in self.checked(key, OBS).splitlines()]
            require(len(scenes) == 288, "观测行数错误")
            if key[0] == "train":
                targets = [json.loads(b)["label"] for b in self.checked(key, LABELS).splitlines()]
                train.extend(zip(scenes, targets, strict=True))
            else:
                holdout.extend(scenes)
        require((len(train), len(holdout)) == (1152, 576), "分区行数错误")
        return train, holdout

    def verified_holdout(self):
        """仅在预测冻结后执行。重新读取并逐片与本地重建的全部文件逐字节核对。"""
        for key in SHARDS:
            data = {name: self.checked(key, name) for name in (OBS, LABELS, PAIRS, MANIFEST)}
            ray_pairs.verify_bundle(*key, data)
            if key[0] == "holdout":
                yield data


def predict(models, holdout):
    """只有两个输入。每次分类只传一个已拟合的读出及一个三字段观测。"""
    base = {}
    for arm in probe.ARMS:
        model = models[arm]
        base[arm] = {
            view: "".join(probe.predict(model, probe.change(scene, view)) for scene in holdout)
            for view in probe.VIEWS
        }

    control = {arm: [] for arm in probe.ARMS}
    order = sha256()
    for item in counter.observations():
        scene = ray_pairs.Observation.parse(item).public()
        order.update(counter.content_key(scene))
        for arm in probe.ARMS:
            control[arm].append(probe.predict(models[arm], scene))
    require(order.hexdigest() == CENTER_DIGEST, "四格原样观测序列不符")
    return pack(base), pack({arm: "".join(values) for arm, values in control.items()})


def freeze(train, holdout):
    """训练一次，用同一批参数完成两项预测。往返重放通过后只返回不可变的硬标签字节。"""
    models = {}
    for arm, width in zip(probe.ARMS, (27, 17, 22), strict=True):
        models[arm] = probe.fit(train, arm)
        require(len(models[arm]["mean"]) == width, "特征维度不符")
        guard()
    saved = pack(models)
    outputs = predict(models, holdout)
    require(pack(models) == saved, "预测改变了参数")
    require(predict(json.loads(saved), holdout) == outputs, "固定参数重放不一致")
    return outputs


def run(memory=False, announce=False):
    guard()
    require(ray_pairs.VERSION == "ray-pairs/1" and counter.VERSION == "center-cross/1",
            "需要固定版合成题及四格控制")
    source = Path(probe.__file__).read_bytes().replace(b"\r\n", b"\n")
    require(digest(source) == PROBE_DIGEST, "线性读出源码不符")
    require(probe.ARMS == ("R", "P", "V") and probe.CLASSES == "LCRN"
            and probe.VIEWS == ("original", "permutation", "mirror", "size"),
            "读出或视图定义不符")
    shards = Shards(memory)
    frozen = freeze(*shards.inputs())
    seals = tuple(map(digest, frozen))
    if announce:
        print("基准预测 SHA-256", seals[0], flush=True)
        print("四格预测 SHA-256", seals[1], flush=True)

    # 此后拟合数据和参数均已离开作用域。评分端不接收读出、调用方真值或行号。
    import metrics31

    guard()
    result = metrics31.evaluate(frozen, seals, shards.verified_holdout(), CENTER_DIGEST)
    result.update(source="memory" if memory else "published",
                  root_sha256=ROOT_DIGEST, probe_sha256=PROBE_DIGEST,
                  prediction_sha256={"base": seals[0], "center": seals[1]},
                  peak_mib=round(guard() / MIB, 3))
    return result


def show(result):
    print("输入来源", "内存重建" if result["source"] == "memory" else "六份发布分片")
    for arm in (*probe.ARMS, "geometry", "constant"):
        item = result["base"][arm]
        raw, joint = item["original"], item["joint"]
        print(f"{arm:<8} 原样 {raw['correct']}/576 行，双中 {raw['pairs']}/288 对，"
              f"并集 {raw['by_task']['union']}/48 对，四视图联合 "
              f"{joint['correct']}/576 行、{joint['pairs']}/288 对")
    gap = result["difference"]
    print("V−P 原样双中差", gap["pairs"], "/ 288，正差组", gap["positive_groups"],
          "/ 48，描述区间分子", gap["interval_pairs"])
    for arm in probe.ARMS:
        r = result["center"][arm]["all"]
        print(f"{arm} 正确 {r['correct']}/1728 行，中央未挡双中 {r['count_pair_off']}/432，"
              f"中央被挡双中 {r['count_pair_on']}/432，四格全对 {r['all_four']}/432")
    print("四格几何核验", result["center_checks"], "次，进程峰值", result["peak_mib"], "MiB")
    print("复核通过" if not result["differences"] else "与参考结果不符")
    for name in result["differences"]:
        print("请核对", name)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--memory", action="store_true", help="内存生成六份分片，执行同一套复核")
    parser.add_argument("--json", action="store_true", help="只向标准输出发送汇总 JSON")
    options = parser.parse_args()
    try:
        result = run(options.memory, not options.json)
    except OSError:
        sys.exit("无法读取发布文件，请核对布局和读权限。可用 --memory 自检。")
    except ImportError:
        sys.exit("请确认 center 的核验源码和 linear 的评分源码齐全。")
    except (ValueError, RuntimeError) as exc:
        sys.exit(f"复核中止，{exc}")
    if options.json:
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2))
    else:
        show(result)
    return int(bool(result["differences"]))


if __name__ == "__main__":
    sys.exit(main())
