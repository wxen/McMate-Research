"""Score a frozen two-column CSV without exposing answers or question text."""
import csv
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import orders


def score(stream):
    rows = csv.reader(stream, strict=True)
    if next(rows, None) != ["question", "answer"]:
        raise ValueError("Expected a question,answer header")
    replies = {}
    invalid = 0
    for row in rows:
        if len(row) != 2:
            raise ValueError(f"Expected two fields near line {rows.line_num}")
        question, value = row
        question = question.replace("\r\n", "\n")
        if question in replies:
            raise ValueError(f"Duplicate near line {rows.line_num}")
        if value in ("1", "0"):
            replies[question] = int(value)
        else:
            invalid += 1
            replies[question] = None

    report = orders.grade_dev(replies.items())
    subsets = {}
    for name, cases in orders.families("dev"):
        if name != "triplet":
            continue
        pattern = "".join(str(orders.answer(case)) for case in cases)
        table = subsets.setdefault(pattern, {"complete": 0, "families": 0})
        table["families"] += 1
        table["complete"] += all(
            replies.get(orders.render(view, layout)) == orders.answer(view)
            for case in cases
            for view, layout in orders.views(case)
        )
    if any(sum(s[field] for s in subsets.values()) != report["triplet"][field]
           for field in ("complete", "families")):
        raise ValueError("Triplet counts disagree")
    truth = dict(orders.questions("dev"))
    return {
        "questions": len(truth),
        "correct": sum(replies.get(q) == orders.answer(case) for q, case in truth.items()),
        "missing": len(truth) - len(replies),
        "invalid": invalid,
        "minimum_complete_fraction": min(s["complete"] / s["families"] for s in report.values()),
        "families": report,
        "by_triplet_pattern": subsets,
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Supply the path of the frozen development CSV")
    try:
        with Path(sys.argv[1]).open("r", encoding="utf-8-sig", newline="") as stream:
            print(json.dumps(score(stream), indent=2, sort_keys=True))
    except (ValueError, csv.Error) as err:
        raise SystemExit(str(err)) from err
