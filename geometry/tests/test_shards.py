"""内存往返、分区隔离及来源负控。"""
from collections import Counter, defaultdict
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from itertools import combinations
import json
import unittest
from unittest.mock import patch

from ray_pairs import Observation, audit_all, get_shard, project, trace, verify_bundle, score_shard
from ray_pairs.__main__ import main
from ray_pairs.audit import Isolation, intervention, layout_key, ray_key
from ray_pairs.bundle import FILES, line, verify_directory, write_directory
from ray_pairs.design import Pair, candidate


def rotated(s):
    x, y, z, rx, ry = s.marker
    n, f, h, v = s.camera
    boxes = tuple((-2*d, 2*a, 2*c, -2*b, 2*u, 2*w)
                  for a, b, c, u, d, w in reversed(s.boxes))
    return Observation((2*n, 2*f, v, h), (-2*y, 2*x, 2*z, 2*ry, 2*rx), boxes)


class IsolationTests(unittest.TestCase):
    def test_transformed_reuse_rejected(self):
        p = candidate("train", 0, 0, "LC", 0)
        seen = Isolation()
        seen.record(p, "train")
        a, b = rotated(p.a), rotated(p.b)
        self.assertEqual(ray_key(a), ray_key(p.a))
        self.assertEqual(layout_key(b), layout_key(p.b))
        with self.assertRaises(ValueError):
            seen.record(Pair("LC", a, b), "train")
        # 分别替换背景和目标，验证单项复用也会被拒绝。
        near = replace(a, boxes=tuple((x, y, z, u+1, v, w) for x, y, z, u, v, w in a.boxes))
        fresh = replace(a, marker=(7, 9, 401, 8, 6))
        self.assertNotEqual(layout_key(near), layout_key(a))
        self.assertNotEqual(ray_key(fresh), ray_key(a))
        self.assertTrue(seen.overlaps(Pair("LC", near, near)))
        self.assertTrue(seen.overlaps(Pair("LC", fresh, fresh)))

    def test_declared_name_cannot_change_profile(self):
        p = candidate("train", 0, 3, "union", 0)
        self.assertEqual(intervention(p.b, replace(p.a, boxes=p.a.boxes[::-1])), "shift_xy")
        with self.assertRaises(ValueError):
            Isolation().record(Pair("depth", p.a, p.b), "holdout")
        with self.assertRaises(ValueError):
            intervention(p.a, replace(p.b, marker=(4, 10, 324, 12, 12)))

    def test_independent_rebuild_and_exported_rows(self):
        labels = Counter()
        per_group = defaultdict(list)
        pairs = defaultdict(list)
        keys = {"train": set(), "holdout": set()}
        for split, count in (("holdout", 2), ("train", 4)):
            for i in reversed(range(count)):
                data = get_shard(split, i)
                manifest = json.loads(data["manifest.json"])
                self.assertEqual((manifest["split"], manifest["shard"]), (split, i))
                self.assertEqual(set(manifest["sha256"]), set(FILES[:3]))
                for name, checksum in manifest["sha256"].items():
                    self.assertEqual(sha256(data[name]).hexdigest(), checksum)
                streams = [BytesIO(data[k]) for k in FILES[:3]]
                for raw, lab, info in zip(*streams, strict=True):
                    obs = Observation.parse(json.loads(raw))
                    self.assertEqual(raw, line(obs.public()))
                    label, meta = json.loads(lab), json.loads(info)
                    self.assertEqual(label, {"label": trace(obs).label})
                    self.assertEqual(project(obs), trace(obs))
                    self.assertEqual(sha256(raw).hexdigest(), meta["observation_sha256"])
                    labels[split, label["label"]] += 1
                    per_group[meta["group"]].append((split, i, meta["pair"], label["label"]))
                    pairs[meta["pair"]].append((split, meta, obs))
                    keys[split].add(meta["operation"])
        self.assertEqual(len(per_group), 144)
        self.assertEqual(len(pairs), 864)
        self.assertEqual(keys["train"], {"lateral", "slide_depth", "shift_xy"})
        self.assertEqual(keys["holdout"], {"field", "range", "lateral_range", "front", "shift_one"})
        self.assertTrue(keys["train"].isdisjoint(keys["holdout"]))
        for letter in "LCRN":
            self.assertEqual((labels["train", letter], labels["holdout", letter]), (288, 144))
        for members in per_group.values():
            self.assertEqual(len({(s, i) for s, i, _, _ in members}), 1)
            tasks = defaultdict(list)
            for _, _, key, label in members:
                tasks[key].append(label)
            self.assertEqual({frozenset(v) for v in tasks.values()},
                             {frozenset(v) for v in combinations("LCRN", 2)})
        rays, contexts, exact = set(), set(), set()
        for entries in pairs.values():
            (s1, m, a), (s2, n, b) = entries
            self.assertEqual((s1, m["group"]), (s2, n["group"]))
            self.assertEqual(intervention(a, b), m["operation"])
            self.assertEqual(m["operation"], n["operation"])
            for store, additions in ((rays, {ray_key(a), ray_key(b)}),
                                     (contexts, {layout_key(a), layout_key(b)})):
                self.assertTrue(store.isdisjoint(additions))
                store.update(additions)
            exact.update((a, b))
        self.assertEqual((len(exact), len(rays), len(contexts)), (1728, 1338, 1152))


class MemoryDirectory:
    """最小内存文件夹，只用于模拟公开读写入口。"""
    def __init__(self):
        self.content = {}
        self.exists = False

    def mkdir(self, exist_ok):
        if self.exists and not exist_ok:
            raise FileExistsError
        self.exists = True

    def is_dir(self):
        return self.exists

    def is_symlink(self):
        return False

    def __truediv__(self, name):
        return MemoryFile(name, self.content)

    def iterdir(self):
        return (self/k for k in self.content)


class MemoryFile:
    def __init__(self, name, content):
        self.name, self.content = name, content

    def is_symlink(self):
        return False

    def is_file(self):
        return self.name in self.content

    def stat(self):
        self.st_size = len(self.content[self.name])
        return self

    def open(self, mode):
        if mode == "rb":
            return BytesIO(self.content[self.name])
        if mode != "xb" or self.is_file():
            raise FileExistsError
        content, name = self.content, self.name

        class NewFile(BytesIO):
            def close(self):
                if not self.closed:
                    content[name] = self.getvalue()
                super().close()

        return NewFile()


class ProvenanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = get_shard("train", 0)

    def test_full_double_rebuild(self):
        result = audit_all()
        self.assertEqual(result["folded_collisions"], {"train": 0, "holdout": 48})
        self.assertEqual(result["root_sha256"],
                         "2f909d317887562a03623ef1a61ef281d75236bcc424491c4f93307432e90bbc")

    def test_unknown_seed_file_or_address(self):
        for split, part in (("other", 0), ("train", 4), ("holdout", -1), ("train", True)):
            with self.assertRaises(ValueError):
                get_shard(split, part)
        with self.assertRaises(ValueError):
            verify_bundle("train", 0, {**self.reference, "extra": b""})
        with self.assertRaises(ValueError):
            verify_bundle("train", 0, {})
        with self.assertRaises(ValueError):
            verify_bundle("train", 1, self.reference)

    def test_no_trust_in_self_declared_digest(self):
        verify_bundle("train", 0, self.reference)
        for name in FILES:
            bad = dict(self.reference)
            manifest = json.loads(bad["manifest.json"])
            if name == "manifest.json":
                manifest["origin"] = "unknown"
            else:
                content = bad[name].splitlines(keepends=True)
                content[0], content[1] = content[1], content[0]
                bad[name] = b"".join(content[:-1])
                manifest["sha256"][name] = sha256(bad[name]).hexdigest()
            bad["manifest.json"] = line(manifest)
            with self.assertRaises(ValueError):
                verify_bundle("train", 0, bad)

    def test_build_and_verify_in_memory(self):
        folder = MemoryDirectory()
        with patch("ray_pairs.bundle.Path", return_value=folder):
            write_directory("train", 0, "memory")
            self.assertEqual(folder.content, self.reference)
            verify_directory("train", 0, "memory")
            with self.assertRaises(FileExistsError):
                write_directory("train", 0, "memory")
            folder.content["labels.jsonl"] = b"X"+folder.content["labels.jsonl"][1:]
            with self.assertRaises(ValueError):
                verify_directory("train", 0, "memory")

    def test_emit_is_byte_exact(self):
        with patch("sys.stdout") as output:
            output.buffer = BytesIO()
            main(["emit", "train", "0", "observations.jsonl"])
            self.assertEqual(output.buffer.getvalue(), self.reference["observations.jsonl"])

    def test_paired_scoring(self):
        guesses = ["N"]*288
        fixed = score_shard("train", 0, guesses)
        self.assertEqual((fixed["correct"], fixed["both_correct"]), (72, 0))
        self.assertEqual(len(fixed["both_per_group"]), 24)
        reference = [trace(Observation.parse(json.loads(raw))).label
                     for raw in self.reference["observations.jsonl"].splitlines()]
        result = score_shard("train", 0, reference)
        self.assertEqual((result["correct"], result["both_correct"]), (288, 144))
        self.assertEqual(set(result["both_per_group"].values()), {6})
        for invalid in (guesses[:-1], guesses+["C"], ["X"]+guesses[1:], "N"*288):
            with self.assertRaises(ValueError):
                score_shard("train", 0, invalid)
