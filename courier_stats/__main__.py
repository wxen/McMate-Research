"""Small stdin/stdout front end. All numerical work also has a bytes API."""

import argparse
import json
import os
import sys

from importlib import import_module

name = __spec__.parent if __spec__ is not None else ""
if not name:
    root = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.dirname(root))
    name = os.path.basename(root)

api = import_module(name)
LIMIT, collapse, demo, report, training = api.LIMIT, api.collapse, api.demo, api.report, api.training


def _deliver(stream, data):
    """Finish a binary write or report the interruption to the caller."""
    pending = memoryview(data)
    while pending:
        written = stream.write(pending)
        if type(written) is not int or not 0 < written <= len(pending):
            raise OSError("incomplete output")
        pending = pending[written:]
    stream.flush()


def main():
    parser = argparse.ArgumentParser(description="Recount paired Courier choices from one UTF-8 stream.")
    modes = parser.add_subparsers(dest="mode", required=True)
    for name in ("demo", "sample", "training", "report", "collapse"):
        child = modes.add_parser(name)
        if name in ("demo", "sample", "training"):
            child.add_argument("--seed", type=int, default=7)
        if name in ("demo", "sample"):
            child.add_argument("--blocks", type=int, choices=range(1, 9), default=1)
    args = parser.parse_args()
    try:
        if args.mode in ("demo", "sample"):
            data = demo(args.seed, args.blocks)
        else:
            data = sys.stdin.buffer.read(LIMIT + 1)
        if args.mode == "sample":
            output = data
        elif args.mode == "collapse":
            output = collapse(data)
        else:
            result = training(data, args.seed) if args.mode == "training" else report(data)
            if args.mode == "demo":
                result["simulation"] = dict(policy="unfitted_linear", seed=args.seed)
            output = (json.dumps(result, allow_nan=False, separators=(",", ":")) + "\n").encode()
    except ValueError as exc:
        print(f"Refused input ({exc})", file=sys.stderr)
        return 2
    try:
        _deliver(sys.stdout.buffer, output)
    except OSError:
        print("Cannot complete output.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
