"""End-to-end checks of serialized records, letter files and safe exports."""
from contextlib import redirect_stderr
from io import StringIO
from dataclasses import replace
import copy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, main

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batchlib import dataset as d
from batchlib.score import compare, score
from tool import baseline_scores, equivalence, parser, stable_details, write_new


class Panels(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train, cls.sha, cls.guard = d.bundled()
        cls.row = cls.train[0].record()
        cls.truth = [[c.action() for c in f.cards] for f in cls.train]
        cls.archive, _ = d.read(d.REFERENCE)
        cls.sample = d.fresh("Batches-v1-example", 4, cls.guard)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "file.jsonl"

    def test_training(self):
        self.assertEqual(self.sha, d.SHA256)
        self.assertEqual(len(self.train), 768)
        self.assertEqual(len(self.guard), 2742)
        self.assertEqual(len(d.keys(self.train)), 1536)
        self.assertEqual(sum(a == b for a, b in self.truth), 192)
        self.assertEqual(len({k for f in d.FORMS for k in d.questions(self.train, f)}), 18432)

    def test_draw_and_exclusion(self):
        write_new(self.path, self.sample)
        fresh, digest = d.read(self.path, blocked=self.guard)
        self.assertEqual(digest, "90ae8ddf8fcd364afe104d28353104c406ebe41e34e74cce7055e040675edb90")
        self.assertEqual(len(fresh), 256)
        self.assertFalse(self.guard.intersection(d.keys(fresh)))
        with self.assertRaisesRegex(ValueError, "repeated"):
            d.read(self.path, blocked=d.keys(fresh))

    def test_order_and_size_checked(self):
        write_new(self.path, self.sample[::-1])
        with self.assertRaisesRegex(ValueError, "ascending"):
            d.read(self.path)
        other = self.path.with_suffix(".other")
        write_new(other, self.sample[:1])
        with self.assertRaisesRegex(ValueError, "family count"):
            d.read(other)

    def test_exact_fields_and_types(self):
        changes = {
            "family": "abc", "intervention": "made-up", "menu": [0, 0, 0, 0],
            "extra": 0, "deficits": [[[0, 1]]], "actions": [0, 4], "cards": [],
        }
        for k, v in changes.items():
            with self.subTest(k=k), self.assertRaises(ValueError):
                d.Family.parse({**self.row, k: v})
        for field in ("menu", "actions"):
            row = copy.deepcopy(self.row)
            row[field][0] = float(row[field][0])
            with self.assertRaises(ValueError):
                d.Family.parse(row)
        row = copy.deepcopy(self.row)
        row["cards"][0]["output"] = True
        with self.assertRaises(ValueError):
            d.Family.parse(row)

    def test_wrong_design(self):
        rows = copy.deepcopy(self.sample)
        for row in rows:
            row["menu"] = [1, 2, 3, 0]
        write_new(self.path, rows)
        with self.assertRaisesRegex(ValueError, "menu frequencies"):
            d.read(self.path)

    def test_reject_bad_jsonl(self):
        for blob in (b'{"x":2,"x":3}', b'{"a":{"k":1,"k":1}}', b'[]', b'\n',
                     b'{"x":"' + b'a' * 4096 + b'"}', b'\xff'):
            self.path.write_bytes(blob)
            with self.assertRaises(ValueError):
                list(d.lines(self.path, 2))
        self.path.write_bytes(b"{}\n{}\n{}")
        with self.assertRaisesRegex(ValueError, "oversized"):
            list(d.lines(self.path, 2))

    def test_prompt_export(self):
        q = d.questions(self.train[:2], "T")
        blind = list(d.examples(q, training=False))
        full = list(d.examples(q, training=True))
        self.assertEqual(blind, [{k: v for k, v in r.items() if k != "answer"} for r in full])
        self.assertEqual(len(blind), 16)
        self.assertTrue(all(set(r) == {"id", "prompt"} for r in blind))
        self.assertEqual([r["id"] for r in blind], sorted(q))
        write_new(self.path, blind)
        self.assertEqual([json.loads(r) for r in self.path.read_bytes().splitlines()], blind)
        with self.assertRaises(FileExistsError):
            write_new(self.path, [])
        self.assertEqual(len(self.path.read_bytes().splitlines()), 16)

    def test_perfect_vs_abstentions(self):
        lookup = d.questions(self.train, "B")
        answers = [{"id": k, "answer": lookup[k][-1]} for k in reversed(lookup)]
        write_new(self.path, answers)
        a = d.predictions(self.train, lookup, self.path)
        self.assertEqual(score(self.truth, a)["all"]["strict_joint"], 768)
        missing = self.path.with_suffix(".null")
        write_new(missing, (dict(r, answer=None) for r in answers))
        b = d.predictions(self.train, lookup, missing)
        values = score(self.truth, b)
        self.assertEqual(values["views"]["missing"], 6144)
        self.assertEqual(values["states"]["consistent"], 0)
        self.assertEqual(compare(self.truth, a, b)["first_joint"]["primary_only"], 768)

    def test_answer_contract(self):
        panel = self.train[:1]
        lookup = d.questions(panel, "N")
        good = {"id": next(iter(lookup)), "answer": "A"}
        for i, rows in enumerate(([], [good] * 2, [dict(good, answer="Z")], [dict(good, answer=0)],
                                  [dict(good, extra=0)], [dict(good, id="x")], [good])):
            path = self.path.with_suffix(f".{i}")
            write_new(path, rows)
            with self.assertRaises(ValueError):
                d.predictions(panel, lookup, path)

    def test_control_counts(self):
        rows = baseline_scores(self.train, self.truth)
        self.assertEqual(rows["greedy"]["all"]["strict_joint"], 553)
        self.assertEqual(rows["total_stock"]["all"]["strict_joint"], 255)
        for i, letter in enumerate("ABCD"):
            for name in (f"constant_{i}", "letter_" + letter, f"row_{i+1}"):
                self.assertEqual(rows[name]["correct_views"], 1536)
                self.assertEqual(rows[name]["all"]["strict_joint"], 48 if name.startswith("constant") else 0)

    def test_effective_key(self):
        card = d.Order((3, 0, 0, 2), (4, 0, 1, 5), (1, 0, 0, 0),
                       ((0, 1), (0, 2)), 1, 1, 0)
        # First material only needs two units, last is unused, second is always absent.
        same = replace(card, upper=(8, 0, 1, 7), slots=((0,), (0, 2)))
        self.assertNotEqual(d.normalized(card), d.normalized(same))
        self.assertEqual(d.effective(card), d.effective(same))
        self.assertNotEqual(d.effective(card), d.effective(replace(card, lower=(2, 0, 0, 2))))

    def test_rebuild(self):
        self.assertEqual(d.reproduce(), d.SHA256)

    def test_evaluation_requires_selection(self):
        for argv in (["score", "--form", "B", "a"], ["questions", "--form", "N", "--out", "q"]):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                parser().parse_args(argv)
        args = parser().parse_args(["score", "--training-check", "--form", "N", "a"])
        self.assertTrue(args.training_check)

    def test_archive_overlap(self):
        self.assertEqual(len(d.keys(self.archive)), 1206)
        self.assertFalse(d.keys(self.archive) & d.keys(self.train))
        self.assertFalse(any(equivalence(self.train)))
        self.assertEqual(sum(equivalence(self.archive)), 60)
        with self.assertRaises(ValueError):
            d.read(d.REFERENCE, blocked=self.guard)

    def test_stable_groups(self):
        truth = [[c.action() for c in f.cards] for f in self.archive]
        answers = [[[label] * 4 for label in pair] for pair in truth]
        counts = stable_details(truth, answers, equivalence(self.archive))
        self.assertEqual(counts["equivalent"], dict(n=60, first_joint=60, strict_joint=60))
        self.assertEqual(counts["distinct"], dict(n=132, first_joint=132, strict_joint=132))

    def test_cli_paths(self):
        args = parser().parse_args(["score", "--form", "T", "--panel", "p", "a", "--control", "b"])
        self.assertEqual((args.panel, args.answers, args.control), tuple(map(Path, ("p", "a", "b"))))


if __name__ == "__main__":
    main()
