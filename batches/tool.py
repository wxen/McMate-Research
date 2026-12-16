"""Verify Batches, create data, and score letter predictions without external packages."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batchlib import dataset as data
from batchlib.controls import as_views, controls
from batchlib.rules import FORMS, NAMES
from batchlib.score import compare, score
from batchlib.surface import LETTERS, decode


def parser():
    root = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = root.add_subparsers(dest="mode", required=True)

    def operation(name, help_text, *, form=False, output=False):
        p = sub.add_parser(name, help=help_text, allow_abbrev=False)
        if name != "draw":
            test = name in ("score", "questions")
            group = p.add_mutually_exclusive_group(required=test)
            group.add_argument("--panel", type=Path, help="new panel, checked against both bundled files")
            group.add_argument("--reference", action="store_true", help="inspect the older training archive")
            if test:
                group.add_argument("--training-check", action="store_true", help="self-check on training")
        p.add_argument("--exclude", type=Path, action="append", default=[],
                       help="additional earlier panel to exclude, repeatable")
        if form:
            p.add_argument("--form", choices=FORMS, required=True)
        if output:
            p.add_argument("--out", type=Path, required=True, help="new UTF-8 JSONL file")
        return p

    sub.add_parser("rebuild", help="regenerate the training panel and compare its bytes")
    operation("verify", "certify a full panel with two solvers")
    operation("controls", "score fixed allocation and menu strategies")
    draw = operation("draw", "sample another panel excluding training", output=True)
    draw.add_argument("--seed", required=True, help="public reproducibility string")
    draw.add_argument("--repeats", choices=range(4, 25, 2), type=int, default=4,
                      help="number of families divided by 64")
    operation("questions", "export unlabeled questions", form=True, output=True)
    operation("supervised", "export prompts and single-letter targets", form=True, output=True)
    test = operation("score", "score answers against a complete panel", form=True)
    test.add_argument("answers", type=Path)
    test.add_argument("--control", type=Path, help="second answer file on the same questions")
    return root


def write_new(path, rows):
    with path.open("xb") as stream:
        for row in rows:
            raw = json.dumps(row, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("utf-8")
            stream.write(raw + b"\n")


def baseline_scores(panel, truth):
    pairs = [family.cards for family in panel]
    arms = {name: as_views(rows) for name, rows in controls(pairs).items()}
    for k, letter in enumerate(LETTERS):
        fixed = [[decode(f.menu, v, letter) for v in range(4)] for f in panel]
        row = [[f.menu[k ^ v] for v in range(4)] for f in panel]
        arms["letter_" + letter] = [[a, a] for a in fixed]
        arms["row_" + str(k + 1)] = [[a, a] for a in row]
    result = {}
    for name, arm in arms.items():
        values = score(truth, arm)
        result[name] = {k: values[k] for k in ("all", "stable", "changed")}
        result[name]["correct_views"] = values["views"]["correct"]
    return result


def equivalence(panel):
    return [data.effective(a) == data.effective(b) for a, b in (f.cards for f in panel)]


def stable_details(truth, results, same):
    """Report joint counts for the two groups of stable answers."""
    out = {}
    for group, group_name in ((True, "equivalent"), (False, "distinct")):
        n = first = strict = 0
        for pair, answers, alike in zip(truth, results, same, strict=True):
            if pair[0] != pair[1] or alike != group:
                continue
            n += 1
            first += all(s[0] == pair[0] for s in answers)
            strict += all(x == pair[0] for s in answers for x in s)
        out[group_name] = dict(n=n, first_joint=first, strict_joint=strict)
    return out


def report(args):
    if args.mode == "rebuild":
        return {"training_sha256": data.reproduce(), "seed": data.TRAINING_SEED}
    panel, fingerprint, blocked = data.bundled()
    kind = "training"
    if args.mode != "draw" and args.panel is None:
        data.require(not args.exclude, "exclusions apply only to fresh panels")
        if args.reference:
            panel, fingerprint = data.read(data.REFERENCE)
            kind = "reference-training"
    for path in args.exclude:
        excluded, _ = data.read(path, blocked=blocked)
        blocked.update(data.keys(excluded))
    if args.mode == "draw":
        rows = data.fresh(args.seed, args.repeats, blocked)
        write_new(args.out, rows)
        panel, fingerprint = data.read(args.out, blocked=blocked)
        kind = "fresh"
    elif args.panel is not None:
        panel, fingerprint = data.read(args.panel, blocked=blocked)
        kind = "fresh"

    truth = [[c.action() for c in f.cards] for f in panel]
    same = equivalence(panel)
    result = {"panel_sha256": fingerprint, "families": len(panel), "source": kind,
              "equivalent_pairs": sum(same), "distinct_effective_orders": len(data.keys(panel))}
    if args.mode in ("verify", "draw"):
        index = set()
        for form in FORMS:
            index.update(data.questions(panel, form))
        data.require(len(index) == 24 * len(panel), "cross-form repetition")
        result.update({
            "distinct_prompts": len(index),
            "distinct_net_orders": len({data.normalized(c) for f in panel for c in f.cards}),
            "stable": sum(i == j for i, j in truth),
            "flow_checks": 16 * len(panel),
            "endpoints": [dict(Counter(NAMES[t[s]] for t in truth)) for s in (0, 1)],
            "interventions": dict(Counter(f.record()["intervention"] for f in panel)),
        })
    elif args.mode == "controls":
        result["controls"] = baseline_scores(panel, truth)
    else:
        lookup = data.questions(panel, args.form)
        result.update(form=args.form, displays=len(lookup))
        if args.mode == "score":
            arm = data.predictions(panel, lookup, args.answers)
            result["primary"] = score(truth, arm)
            result["primary"]["stable_by_equivalence"] = stable_details(truth, arm, same)
            if args.control:
                control = data.predictions(panel, lookup, args.control)
                result["control"] = score(truth, control)
                result["control"]["stable_by_equivalence"] = stable_details(truth, control, same)
                result["paired"] = compare(truth, arm, control)
        else:
            write_new(args.out, data.examples(lookup, training=args.mode == "supervised"))
    return result


def main():
    command = parser()
    args = command.parse_args()
    try:
        print(json.dumps(report(args), ensure_ascii=True, sort_keys=True, indent=2))
    except (ValueError, OSError) as exc:
        command.error(str(exc))


if __name__ == "__main__":
    main()
