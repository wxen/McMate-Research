"""纯内存回归。用字节流模拟发布目录，测试不依赖已导出的数值分片。"""

from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reproduce as run


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = {}
        for split, index in run.SHARDS:
            folder = run.ROOT / "data" / f"{split}-{index:02d}"
            for name, raw in run.ray_pairs.get_shard(split, index).items():
                cls.files[folder / name] = raw

    def sources(self, observe=None):
        original = Path.open

        def virtual(path, mode="r", *args, **kwargs):
            if path.is_relative_to(run.ROOT / "data"):
                self.assertEqual(mode, "rb")
                if observe:
                    observe(path)
                return BytesIO(self.files[path])
            return original(path, mode, *args, **kwargs)

        return patch.object(Path, "open", virtual)

    def test_complete_release_path(self):
        frozen = False
        reads = set()
        calls = 0
        freeze, predict = run.freeze, run.probe.predict

        def observe(path):
            if not frozen:
                self.assertNotEqual(path.name, run.PAIRS)
                if path.parent.name.startswith("holdout"):
                    self.assertNotEqual(path.name, run.LABELS)
            reads.add(path)

        def monitored(model, obs):
            nonlocal calls
            self.assertFalse(frozen)
            self.assertEqual(run.ray_pairs.Observation.parse(obs).public(), obs)
            calls += 1
            return predict(model, obs)

        def lock(training, observations):
            nonlocal frozen
            self.assertEqual(len(reads), 6+6+4)
            self.assertEqual((len(training), len(observations)), (1152, 576))
            result = freeze(training, observations)
            frozen = True
            return result

        output = StringIO()
        with (self.sources(observe), patch.object(run.probe, "predict", monitored),
              patch.object(run, "freeze", lock), patch.object(sys, "argv", ["reproduce.py", "--json"]),
              redirect_stdout(output)):
            self.assertEqual(run.main(), 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["source"], "published")
        self.assertEqual(reads, set(self.files))
        self.assertEqual(calls, 2*3*(4*576+1728))
        self.assertEqual(result["differences"], [])
        self.assertEqual(result["center_checks"], 41472)
        self.assertEqual([result["base"][k]["joint"]["pairs"] for k in "RPV"], [32, 81, 223])
        self.assertTrue(all(result["center"][k]["all"]["all_four"] == 0 for k in "RPV"))

    def test_changed_manifest_or_payload(self):
        folder = run.ROOT / "data" / "train-00"
        for name in (run.MANIFEST, run.OBS, run.LABELS):
            path = folder / name
            with (self.subTest(name=name), self.sources(),
                  patch.dict(self.files, {path: self.files[path] + b" "}),
                  self.assertRaises(ValueError)):
                run.Shards(False).inputs()

    def test_freeze_rejects_replacement_and_short_answers(self):
        import metrics31

        base = run.pack({arm: {view: "C"*576 for view in run.probe.VIEWS} for arm in "RPV"})
        controls = run.pack({arm: "N"*1728 for arm in "RPV"})
        seals = (run.digest(base), run.digest(controls))
        with self.assertRaisesRegex(ValueError, "冻结"):
            metrics31.evaluate((base+b" ", controls), seals, (), run.CENTER_DIGEST)
        short = run.pack({arm: "N"*1727 for arm in "RPV"})
        with self.assertRaisesRegex(ValueError, "四格答案"):
            metrics31.evaluate((base, short), (seals[0], run.digest(short)), (), run.CENTER_DIGEST)

    def test_joint_requires_the_same_pair(self):
        import metrics31

        votes = dict(original="LCRC", permutation="NCRC", mirror="RCLN", size="LCRC")
        positions = {("a", "p", "direction"): (0, 1), ("b", "q", "direction"): (2, 3)}
        item, _ = metrics31._summarize(votes, "LCRC", positions, False)
        self.assertEqual(item["mirror"]["pairs"], 1)
        self.assertEqual(item["permutation"]["pairs"], 1)
        self.assertEqual(item["joint"]["pairs"], 0)


if __name__ == "__main__":
    unittest.main()
