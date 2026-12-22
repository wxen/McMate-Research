"""Rebuild the two public Clearance splits using Python's standard library."""

import argparse
import hashlib
import itertools
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LABELS = ("NONE", "A", "B", "AB")


def distance2(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def clear(a, b, center):
    """Test an entire closed segment, including a tangent at distance four."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    x, z = center[0] - a[0], center[1] - a[1]
    length2 = dx * dx + dz * dz
    dot = dx * x + dz * z
    if dot <= 0:
        return distance2(a, center) >= 16
    if dot >= length2:
        return distance2(b, center) >= 16
    return (dx * z - dz * x) ** 2 >= 16 * length2


def qualifies(start, path, threats, rule="full"):
    if rule not in ("full", "end", "vertices", "segments"):
        raise ValueError("Unknown rule")
    points = [start, *path]
    for center in threats:
        if rule != "segments" and distance2(path[-1], center) < 576:
            return False
        if rule == "vertices" and any(distance2(p, center) < 16 for p in points):
            return False
        if rule in ("full", "segments") and not all(
            clear(p, q, center) for p, q in itertools.pairwise(points)
        ):
            return False
    return True


def answer(row, far, rule="full"):
    threats = [row["near"]]
    if rule == "nearest":
        rule = "full"
    else:
        threats.append(far)
    mask = sum(
        1 << i
        for i, path in enumerate(row["routes"])
        if qualifies(row["origin"], path, threats, rule)
    )
    return LABELS[mask]


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def key(*data):
    return hashlib.sha256(encode(["clearance-v1", *data])).hexdigest()


def pose(point, turn):
    x, z = point
    if turn >= 4:
        x = -x
    for _ in range(turn % 4):
        x, z = -z, x
    return x, z


def canonical(start, routes):
    """Route-only fingerprint independent of translation, square symmetries and order."""
    delta = [[(p[0] - start[0], p[1] - start[1]) for p in path] for path in routes]
    return min(
        tuple(sorted(tuple(pose(p, turn) for p in path) for path in delta))
        for turn in range(8)
    )


def geometry(kind, a, b, c, d):
    """Parametric layouts. Neither case uses a search or an outcome filter."""
    if kind == "end":
        r = 18 + d % 3
        touch = a == 2 and c == 0
        near = (-4, 9 + b) if touch else (-6 - (b + c) % 4, c - 2)
        routes = [
            [(0 if touch else 8 + d, 9 + b), (18 + a, 9 + b)],
            [(1 + b, -9 - d), (18 + c, -9 - d)],
        ]
    else:
        r = 16 + b
        near = (-6 - c, a - c)
        # Consecutive variants share endpoints and move the interior turns to
        # opposite sides. In both variants each corner clears both threats.
        side = 1 if d % 2 == 0 else -1
        ax, bx = r + 4 + a, r + 5 + c
        reach = r + 26 + d // 2
        routes = [
            [(ax, 0), (ax, side * (r - a % 2)),
             (-6 - d // 2, side * (r + b % 3 - 1)), (reach, 8 + c)],
            [(bx, side * (a % 3 - 1)), (bx, -side * (r - c % 2)),
             (-6 - (a + b) % 4, -side * (r + b % 2)), (reach + 1, -8 - a)],
        ]
    return near, routes, [(r, 0), (-r, 0), (0, r), (0, -r)]


def family(kind, params):
    near, routes, far = geometry(kind, *params)
    # The last parameter indexes a block of four related layouts. Keep these
    # together so that sharing an endpoint or pose never creates a new split.
    block = (kind, *params[:3])
    salt = key("pose", block)
    origin = [int(salt[i:i + 4], 16) % 81 - 40 for i in (0, 4)]
    turn = int(salt[8], 16) % 8

    def move(p):
        dx, dz = pose(p, turn)
        return [origin[0] + dx, origin[1] + dz]

    if int(salt[9], 16) % 2:
        routes.reverse()
    row = {
        "origin": origin,
        "near": move(near),
        "routes": [[move(p) for p in path] for path in routes],
        "far": [move(p) for p in sorted(far, key=lambda p: key("order", block, p))],
    }
    row["family"] = key("id", row)[:16]
    row["answers"] = [answer(row, p) for p in row["far"]]
    if set(row["answers"]) != set(LABELS):
        raise ValueError("Incomplete answer set")
    return row


def build():
    outputs = {"train": [], "dev": []}
    seen = set()
    for kind in ("end", "segment"):
        blocks = itertools.product(range(4), range(5), range(4))
        for index, block in enumerate(sorted(blocks, key=lambda p: key("split", kind, p))):
            for d in range(4):
                row = family(kind, (*block, d))
                signature = canonical(row["origin"], row["routes"])
                if signature in seen:
                    raise ValueError("Duplicate layout")
                seen.add(signature)
                outputs["dev" if index < 16 else "train"].append(row)
    for rows in outputs.values():
        rows.sort(key=lambda row: key("row", row["family"]))
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", type=Path, help="New output directory. Default checks the released files.")
    args = parser.parse_args()
    files = build()
    if args.write is not None:
        args.write.mkdir(parents=True, exist_ok=False)
    for name, rows in files.items():
        data = b"".join(encode(row) + b"\n" for row in rows)
        path = (args.write or ROOT) / (name + ".jsonl")
        if args.write is not None:
            with path.open("xb") as stream:
                stream.write(data)
        if path.read_bytes() != data:
            raise ValueError(f"Reconstruction failed for {path.name}")
        print(name, len(rows), hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
