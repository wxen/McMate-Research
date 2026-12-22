"""Independently validate two splits of planar route-clearance families."""

import argparse
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple, NoReturn


TRAIN_SIZE = 512
DEV_SIZE = 128
PATH_LIMIT_SQUARED = 4**2
TERMINAL_LIMIT_SQUARED = 24**2
FIELDS = {"family", "origin", "near", "routes", "far", "answers"}
ANSWERS = {"A", "B", "AB", "NONE"}

Point = tuple[int, int]
Route = tuple[Point, ...]
Layout = tuple[Route, Route]


class FamilyCheck(NamedTuple):
    family: str
    layout: Layout
    category: str
    accepted_at_4: int
    accepted_at_24: int


def _distance2(a: Point, b: Point) -> int:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def _sign(value: int) -> int:
    return (value > 0) - (value < 0)


def segment_sign(start: Point, end: Point, threat: Point) -> int:
    """Return -1, 0 or 1 for a closed segment's minimum distance below, at or above 4."""
    # Squared distance minus 16 is q(t) = a*t^2 + b*t + c on [0, 1].
    # Recover b from the two endpoint values and the squared segment length.
    a = _distance2(start, end)
    c = _distance2(start, threat) - PATH_LIMIT_SQUARED
    last = _distance2(end, threat) - PATH_LIMIT_SQUARED
    b = last - c - a
    if b >= 0 or b + 2 * a <= 0:
        return _sign(min(c, last))
    # At an interior minimum, 4*a*q(t) is the negative discriminant.
    return _sign(4 * a * c - b * b)


def _clearance(route: Route, threat: Point) -> tuple[int, int]:
    path = min(segment_sign(p, q, threat) for p, q in zip(route, route[1:]))
    terminal = _sign(_distance2(route[-1], threat) - TERMINAL_LIMIT_SQUARED)
    return path, terminal


def _layout(origin: Point, routes: Layout) -> Layout:
    """Canonicalize the two ordered walks under a shared square symmetry."""
    ox, oz = origin
    relative = [tuple((x - ox, z - oz) for x, z in route[1:]) for route in routes]
    variants = []
    for i, j in ((0, 1), (1, 0)):
        for sx in (-1, 1):
            for sz in (-1, 1):
                a, b = (tuple((sx * p[i], sz * p[j]) for p in r) for r in relative)
                variants.append((a, b) if a <= b else (b, a))
    return min(variants)


def _array(value, size: int, name: str) -> list:
    if type(value) is not list or len(value) != size:
        raise ValueError(f"{name} must be an array of length {size}")
    return value


def _point(value, name: str) -> Point:
    x, z = _array(value, 2, name)
    if not all(type(n) is int and -128 <= n <= 128 for n in (x, z)):
        raise ValueError(f"{name} requires integer coordinates in [-128, 128]")
    return x, z


def _route(value, origin: Point, name: str) -> Route:
    if type(value) is not list or not 2 <= len(value) <= 5:
        raise ValueError(f"{name} must list 2 to 5 waypoints")
    points = [origin]
    for i, raw in enumerate(value):
        point = _point(raw, f"{name}[{i}]")
        if point == origin:
            raise ValueError(f"{name} must exclude the shared origin")
        if point == points[-1]:
            raise ValueError(f"{name} has consecutive equal points")
        points.append(point)
    return tuple(points)


def check_family(row: dict) -> FamilyCheck:
    """Check the schema, stationary threats, four labels and family category."""
    if type(row) is not dict or row.keys() != FIELDS:
        raise ValueError("expected exactly family, origin, near, routes, far and answers")
    family = row["family"]
    if type(family) is not str or not re.fullmatch(r"[0-9a-f]{16}", family):
        raise ValueError("family must contain 16 lowercase hexadecimal characters")
    origin = _point(row["origin"], "origin")
    near = _point(row["near"], "near")
    a, b = _array(row["routes"], 2, "routes")
    routes = (_route(a, origin, "routes[0]"), _route(b, origin, "routes[1]"))
    far = [_point(p, f"far[{i}]") for i, p in enumerate(_array(row["far"], 4, "far"))]
    if len(set(far)) != 4:
        raise ValueError("far must contain four distinct points")
    radius2 = _distance2(origin, far[0])
    if any(_distance2(origin, p) != radius2 for p in far):
        raise ValueError("far points must have the same radius about the origin")
    if radius2 <= _distance2(origin, near):
        raise ValueError("near must be strictly closer to the origin than far")
    answers = _array(row["answers"], 4, "answers")
    if not all(type(s) is str for s in answers) or set(answers) != ANSWERS:
        raise ValueError("answers must contain A, B, AB and NONE exactly once")

    nearest = [_clearance(route, near) for route in routes]
    if any(path < 0 or terminal < 0 for path, terminal in nearest):
        raise ValueError("both routes must qualify against near alone")

    all_segments = all_terminals = True
    hidden_violation = False
    at_4 = at_24 = 0
    for i, threat in enumerate(far):
        qualified = ""
        for name, route, (near_path, near_end) in zip("AB", routes, nearest):
            far_path, far_end = _clearance(route, threat)
            path = min(near_path, far_path)
            terminal = min(near_end, far_end)
            if path < 0:
                all_segments = False
                # The nearest threat already clears the entire route.
                if all(_distance2(p, threat) >= PATH_LIMIT_SQUARED for p in route):
                    hidden_violation = True
            if terminal < 0:
                all_terminals = False
            if path >= 0 and terminal >= 0:
                qualified += name
                at_4 += int(path == 0)
                at_24 += int(terminal == 0)
        expected = qualified or "NONE"
        if answers[i] != expected:
            raise ValueError(f"answers[{i}] must be {expected} for far[{i}]")

    if all_segments:
        category = "terminal"
    elif not all_terminals:
        raise ValueError("a family cannot mix path and terminal failures")
    elif not hidden_violation:
        raise ValueError("a path family needs a violation missed by all vertex checks")
    else:
        category = "path"
    return FamilyCheck(family, _layout(origin, routes), category, at_4, at_24)


def _unique_object(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(token: str) -> NoReturn:
    raise ValueError(f"invalid JSON constant {token}")


def _read_line(raw: bytes) -> FamilyCheck:
    if not raw.endswith(b"\n") or b"\r" in raw:
        raise ValueError("each record must end with a single LF and contain no CR")
    row = json.loads(
        raw.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant
    )
    return check_family(row)


def _read_families(path: Path, split: str) -> Iterator[tuple[str, FamilyCheck]]:
    try:
        with path.open("rb") as stream:
            for line, raw in enumerate(stream, 1):
                location = f"{split} line {line}"
                try:
                    check = _read_line(raw)
                except (ValueError, RecursionError) as exc:
                    raise ValueError(f"{location}: {exc}") from exc
                yield location, check
    except OSError as exc:
        raise ValueError(f"{split}: cannot read input ({exc.strerror})") from exc


def _verify_split(path: Path, split: str, size: int, ids: dict, layouts: dict) -> dict:
    counts = {"families": 0, "terminal": 0, "path": 0, "accepted_at_4": 0, "accepted_at_24": 0}
    for location, check in _read_families(path, split):
        if check.family in ids:
            raise ValueError(f"{location}: duplicate family ID from {ids[check.family]}")
        if check.layout in layouts:
            raise ValueError(f"{location}: duplicate layout from {layouts[check.layout]}")
        ids[check.family] = location
        layouts[check.layout] = location
        counts["families"] += 1
        counts[check.category] += 1
        counts["accepted_at_4"] += check.accepted_at_4
        counts["accepted_at_24"] += check.accepted_at_24

    if counts["families"] != size:
        raise ValueError(f"{split}: expected {size} families, found {counts['families']}")
    if counts["terminal"] != counts["path"]:
        raise ValueError(f"{split}: terminal and path families must be equally numerous")
    for limit in (4, 24):
        if not counts[f"accepted_at_{limit}"]:
            raise ValueError(f"{split}: no accepted route at distance {limit}")
    return counts


def verify(train: Path, dev: Path) -> dict:
    """Validate both files, sharing the ID and layout registries across splits."""
    ids: dict[str, str] = {}
    layouts: dict[Layout, str] = {}
    return {
        "structure": (
            "Each family has four states with A, B, AB and NONE once each. "
            "Terminal families pass all segment checks. "
            "Path families pass all endpoint checks. "
            "Boundary counts measure accepted route-state pairs at exact equality."
        ),
        "train": _verify_split(train, "train", TRAIN_SIZE, ids, layouts),
        "dev": _verify_split(dev, "dev", DEV_SIZE, ids, layouts),
    }


def main(argv=None) -> None:
    directory = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    for split in ("train", "dev"):
        parser.add_argument(
            split, type=Path, nargs="?", default=directory / f"{split}.jsonl",
            help=f"Defaults to {split}.jsonl beside this script.",
        )
    args = parser.parse_args(argv)
    try:
        report = verify(args.train, args.dev)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
