"""Family-level scoring and exact paired comparisons for balanced 4x4 designs."""

from decimal import Context

__all__ = ["score", "compare"]


def _is_action(value):
    return type(value) is int and 0 <= value <= 3


def _validate_truth(truth):
    if type(truth) is not list or not 16 <= len(truth) <= 4096 or len(truth) % 16:
        raise ValueError("truth must be a built-in list of 16*k families, 1 <= k <= 256")
    k = len(truth) // 16
    counts = [0] * 16
    for i, pair in enumerate(truth):
        if type(pair) is not list or len(pair) != 2 or not all(map(_is_action, pair)):
            raise ValueError(f"truth[{i}] must be a list of two built-in integers in 0..3")
        counts[4 * pair[0] + pair[1]] += 1
    if any(count != k for count in counts):
        raise ValueError("each ordered truth pair must occur exactly k times")
    return k


def _validate_arm(arm, n, name):
    if type(arm) is not list or len(arm) != n:
        raise ValueError(f"{name} must be a built-in list with one row per family")
    for i, row in enumerate(arm):
        if type(row) is not list or len(row) != 2:
            raise ValueError(f"{name}[{i}] must be a list of two states")
        for s, views in enumerate(row):
            if type(views) is not list or len(views) != 4:
                raise ValueError(f"{name}[{i}][{s}] must be a list of four views")
            for v, value in enumerate(views):
                if value is not None and not _is_action(value):
                    raise ValueError(
                        f"{name}[{i}][{s}][{v}] must be None or a built-in integer in 0..3"
                    )


def _joint(pair, row):
    first = row[0][0] == pair[0] and row[1][0] == pair[1]
    strict = first and row[0].count(pair[0]) == 4 and row[1].count(pair[1]) == 4
    return first, strict


def _counts():
    return {"n": 0, "first_joint": 0, "strict_joint": 0}


def _matrix(rows, columns):
    return [[0] * columns for _ in range(rows)]


def score(truth: list, predictions: list) -> dict:
    """Count joint successes per family and diagnostics per state and view."""
    k = _validate_truth(truth)
    n = len(truth)
    _validate_arm(predictions, n, "predictions")

    overall, changed, stable = _counts(), _counts(), _counts()
    directions = [[_counts() for _ in range(4)] for _ in range(4)]
    correct = _matrix(2, 4)
    missing = _matrix(2, 4)
    consistent = [0, 0]
    confusion = _matrix(4, 5)
    by_state = [_matrix(4, 5) for _ in range(2)]

    for pair, row in zip(truth, predictions, strict=True):
        start, end = pair
        first, strict = _joint(pair, row)
        group = stable if start == end else changed
        for counts in (overall, group, directions[start][end]):
            counts["n"] += 1
            counts["first_joint"] += first
            counts["strict_joint"] += strict

        for s, (label, views) in enumerate(zip(pair, row, strict=True)):
            for v, value in enumerate(views):
                correct[s][v] += value == label
                missing[s][v] += value is None
            action = views[0]
            column = 4 if action is None else action
            confusion[label][column] += 1
            by_state[s][label][column] += 1
            consistent[s] += action is not None and views.count(action) == 4

    return {
        "k": k,
        "all": overall,
        "changed": changed,
        "stable": stable,
        "by_direction": directions,
        "views": {
            "n": 8 * n,
            "correct": sum(map(sum, correct)),
            "missing": sum(map(sum, missing)),
            "correct_by_state_view": correct,
            "missing_by_state_view": missing,
        },
        "states": {
            "n": 2 * n,
            "consistent": sum(consistent),
            "consistent_by_state": consistent,
            "first_confusion": confusion,
            "first_confusion_by_state": by_state,
        },
    }


def _sign_test(wins, losses):
    """Return exact two-sided and upper-tail probabilities as decimal strings."""
    m = wins + losses
    outcomes = 1 << m
    # Sum the shorter inclusive tail using successive binomial coefficients.
    boundary = tail = 1
    for i in range(1, min(wins, losses) + 1):
        boundary = boundary * (m - i + 1) // i
        tail += boundary

    two_sided = min(outcomes, 2 * tail)
    # For fewer wins than losses, complement only the mass strictly below wins.
    greater = tail if wins >= losses else outcomes - tail + boundary

    # Every count / 2**m terminates within m places, including near-one tails.
    context = Context(prec=m + 1)
    return (
        format(context.divide(two_sided, outcomes), "f"),
        format(context.divide(greater, outcomes), "f"),
    )


def _comparison(table, n):
    (neither, losses), (wins, both) = table
    two_sided, greater = _sign_test(wins, losses)
    return {
        "both_correct": both,
        "primary_only": wins,
        "control_only": losses,
        "neither_correct": neither,
        "discordant": wins + losses,
        "rate_difference": (wins - losses) / n,
        "p_two_sided": two_sided,
        "p_primary_greater": greater,
    }


def compare(truth: list, primary: list, control: list) -> dict:
    """Compare aligned arms on both family outcomes, preserving every tie."""
    k = _validate_truth(truth)
    n = len(truth)
    _validate_arm(primary, n, "primary")
    _validate_arm(control, n, "control")

    # Tables are indexed by primary success, then control success (False, True).
    first, strict = _matrix(2, 2), _matrix(2, 2)
    for pair, p_row, c_row in zip(truth, primary, control, strict=True):
        p_first, p_strict = _joint(pair, p_row)
        c_first, c_strict = _joint(pair, c_row)
        first[p_first][c_first] += 1
        strict[p_strict][c_strict] += 1

    return {
        "n": n,
        "k": k,
        "first_joint": _comparison(first, n),
        "strict_joint": _comparison(strict, n),
    }
