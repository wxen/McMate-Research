"""Check the renderer, matched comparison, malformed replies and missing records."""
from collections import Counter, defaultdict
from hashlib import sha256
from io import BytesIO
import importlib.util
import json
from pathlib import Path
import re
import sys
import unittest


spec = importlib.util.spec_from_file_location("rendezvous_reader", Path(__file__).with_name("tool.py"))
bench = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = bench
spec.loader.exec_module(bench)


def encode(obj):
    return (bench.serialize(obj) + "\n").encode("utf-8")


class TestRendezvous(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = bench.cases()
        cls.truth = list(bench.demo(cls.tasks, "oracle"))

    def score(self, results):
        stream = BytesIO(b"".join(map(encode, results)))
        return bench.report(self.tasks, bench.read_responses(stream, self.tasks))

    def test_export_fingerprint(self):
        joined = b"".join(encode({"id": q.uid, "prompt": q.prompt}) for q in self.tasks)
        self.assertEqual(len(joined), 123556)
        self.assertEqual(sha256(joined).hexdigest(), "4e58bc9b0ea40191eb4ff726d598bd34bc71f4bd59a6eb85807e904d7e7e5579")

    def test_reference_from_displayed_positions(self):
        moves = {"北": (0, -3), "东": (3, 0), "南": (0, 3), "西": (-3, 0)}
        pair = re.compile(r"\((-?[0-9]+),(-?[0-9]+)\)")
        for q in self.tasks:
            text, a, b, _ = q.prompt.splitlines()
            origin, marker, delta = [[int(i), int(j)] for i, j in pair.findall(text)]
            target = [marker[0] + delta[0], marker[1] + delta[1]]
            coords = []
            for option in (a, b):
                match = re.search("朝([北东南西])沿", option)
                dx, dz = moves[match[1]] if match else (0, 0)
                dst = [origin[0] + dx, origin[1] + dz]
                self.assertEqual(pair.findall(option), [(str(dst[0]), str(dst[1]))] if q.note else [])
                coords.append(dst)
            self.assertEqual(coords.count(target), 1)
            answer = {"choice": "AB"[coords.index(target)], "meeting": target, "end": target}
            self.assertEqual(q.answer, answer)
            self.assertEqual([list(p) for p in q.endpoints], coords)

    def test_balance(self):
        self.assertEqual(Counter(q.profile for q in self.tasks), dict.fromkeys(bench.FLOORS, 32))
        groups = defaultdict(list)
        for q in self.tasks:
            groups[q.family, q.note].append(q)
        self.assertEqual(len(groups), 32)
        for rows in groups.values():
            self.assertEqual(Counter(q.answer["choice"] for q in rows), {"A": 2, "B": 2})
            self.assertEqual(len({(q.walk, q.reversed) for q in rows}), 4)

    def test_same_prompt_except_endpoint_information(self):
        observed = Counter(re.sub("。若完成，水平落点约为\\(-?\\d+,-?\\d+\\)", "", q.prompt) for q in self.tasks)
        self.assertEqual(len(observed), 64)
        self.assertEqual(set(observed.values()), {2})

    def test_oracle_order_independent(self):
        source = self.score(self.truth)
        self.assertEqual(source, self.score(reversed(self.truth)))
        self.assertEqual(source["paired"]["both"], 16)
        for arm in ("native", "endpoints"):
            self.assertEqual(source[arm]["complete_families"], 16)
            self.assertEqual(source[arm]["joint"], 64)
            self.assertEqual(source[arm]["missing"], 0)

    def test_controls_cannot_pass_full_family(self):
        for k in ("wait", "walk", "first", "second"):
            result = self.score(bench.demo(self.tasks, k))
            for name in ("native", "endpoints"):
                self.assertEqual(result[name]["right_coordinates"], 64)
                self.assertEqual(result[name]["joint"], 32)
                self.assertEqual(result[name]["complete_families"], 0)

    def test_right_action_is_insufficient(self):
        result = self.score(bench.demo(self.tasks, "bad-end"))
        self.assertEqual(result["paired"]["neither"], 16)
        self.assertEqual(result["native"]["right_action"], 64)
        self.assertEqual(result["native"]["right_coordinates"], 0)

    def test_missing_cases_count(self):
        result = self.score([])
        for name in ("native", "endpoints"):
            self.assertEqual(result[name]["missing"], 64)
            self.assertEqual(result[name]["joint"], 0)
        self.assertEqual(result["paired"]["neither"], 16)
        result = self.score(r for q, r in zip(self.tasks, self.truth) if q.note)
        self.assertEqual(result["paired"]["gains"], 16)
        self.assertEqual(result["native"]["rows"], 64)
        self.assertEqual(result["native"]["missing"], 64)

    def test_discordance(self):
        rows = []
        for q, r in zip(self.tasks, self.truth, strict=True):
            if not q.walk and not q.reversed:
                if (q.profile == "last" and not q.note) or (q.family == "both-east" and q.note):
                    continue
            rows.append(r)
        result = self.score(rows)
        self.assertEqual(result["paired"]["gains"], 4)
        self.assertEqual(result["paired"]["losses"], 1)
        self.assertEqual(result["paired"]["both"], 11)
        self.assertEqual(result["paired"]["sign_two_sided"], 0.375)
        self.assertEqual(bench.sign_test(0, 0), 1)
        self.assertEqual(bench.sign_test(0, 5), 0.0625)
        self.assertEqual(bench.sign_test(5, 0), 0.0625)

    def test_status_overrides_answer(self):
        for status in ("cut", "timeout", "error"):
            result = self.score(dict(r, status=status) for r in self.truth)
            self.assertEqual(result["paired"]["neither"], 16)
            self.assertEqual(result["endpoints"][status], 64)
            self.assertEqual(result["endpoints"]["parsed"], 0)

    def test_invalid_text_scores_zero(self):
        source = self.truth[0]
        valid = json.loads(source["text"])
        for text in (
            "???", '{"choice":"A",' + source["text"][1:], "[]" * 1000,
            bench.serialize(dict(valid, meeting=[True, 3])),
            bench.serialize(dict(valid, end=[1.0, 2])),
            bench.serialize(dict(valid, end=[1001, 0])),
            bench.serialize(dict(valid, end=[1])),
            bench.serialize(dict(valid, choice=["B"])),
            bench.serialize(dict(valid, extra=42)),
            bench.serialize(dict(valid, meeting="(1,3)")),
        ):
            self.assertIsNone(bench.parse_reply(text))
            stats = self.score([dict(source, text=text)])
            self.assertEqual(stats["native"]["invalid"] + stats["endpoints"]["invalid"], 1)
            self.assertEqual(stats["paired"]["neither"], 16)

    def test_log_contract(self):
        sample = self.truth[0]
        for chunk in (
            encode(sample) * 2,
            encode(dict(sample, id="unknown")),
            encode(dict(sample, status="okay")),
            encode(dict(sample, text={})),
            encode(dict(sample, note="x")),
            b'{"text":"",' + encode(sample)[1:],
            b"\xff", b"\n", b" " * 65536 + b"\n",
        ):
            with self.assertRaisesRegex(ValueError, "record at line"):
                bench.read_responses(BytesIO(chunk), self.tasks)


if __name__ == "__main__":
    unittest.main()
