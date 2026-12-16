"""Offline Courier statistics for caller-supplied records and generated CPU examples."""

import json
from math import isfinite

from ._scores import rank_yn, reduce_rows
from ._stats import BLOCK, require, summarize

__all__ = ["report", "collapse", "demo", "training", "rank_yn"]
FORMAT = "courier-stats/1"
LIMIT = 16 << 20


def _object(pairs):
    obj = dict(pairs)
    require(len(pairs) == len(obj), "duplicate JSON field")
    return obj


def _float(literal):
    value = float(literal)
    significand = literal.lower().split("e", 1)[0]
    if not isfinite(value) or (value == 0 and any(d in significand for d in "123456789")):
        raise ValueError("outside binary64 range")
    return value


def _lines(data):
    require(type(data) is bytes and 0 < len(data) <= LIMIT and data.endswith(b"\n")
            and b"\r" not in data and data.count(b"\n") <= 769, "JSONL framing")
    for number, line in enumerate(data[:-1].split(b"\n"), 1):
        require(0 < len(line) <= 65536, "JSONL line size")
        try:
            row = json.loads(line.decode("utf-8"), object_pairs_hook=_object, parse_float=_float)
        except (ValueError, RecursionError):
            raise ValueError(f"invalid JSON at line {number}") from None
        require(type(row) is dict, "JSON objects required")
        yield row


def _encode(kind, stage, n, rows):
    header = dict(format=FORMAT, kind=kind, stage=stage, families=n)
    return b"".join((json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n").encode()
                    for row in [header, *rows])


def _parse(data):
    records = _lines(data)
    head = next(records)
    require(set(head) == {"format", "kind", "stage", "families"}
            and head["format"] == FORMAT, "invalid header")
    kind, stage, n = head["kind"], head["stage"], head["families"]
    require(kind in ("scores", "picks", "totals") and type(n) is int and 1 <= n <= 768,
            "kind or family count")
    require(stage == "exploratory" or (stage == "demo" and n % BLOCK == 0)
            or (stage == "training" and n == 768)
            or (stage in ("validation", "sealed") and n == 384), "stage or size")
    rows = list(records)
    require(rows and (kind == "totals" or len(rows) == n), "incomplete input")
    if kind == "totals":
        return head, rows, None
    totals, details = reduce_rows(rows, kind == "scores", stage != "exploratory")
    return head, totals, details


def _identities(identities, n, *, raw):
    """Keep opaque local handles out of reports and all exchange records."""
    if identities is None:
        return False
    require(raw, "totals cannot bind family identities")
    require(type(identities) in (list, tuple) and len(identities) == n
            and all(type(x) is bytes and len(x) == 32 for x in identities),
            "expected one local 32-byte family handle per row")
    require(len(set(identities)) == n, "reused family handle")
    return True


def report(data: bytes, *, family_ids=None) -> dict:
    """Compute conditional arithmetic. The caller owns provenance and independence."""
    head, totals, details = _parse(data)
    distinct = _identities(family_ids, head["families"], raw=details is not None)
    result = summarize(head["stage"], totals, head["families"])
    result.update(kind=head["kind"], details=details,
                  quotas_checked=details is not None and head["stage"] != "exploratory",
                  distinct_handles_checked=distinct,
                  family_identity_verified=False, independence_verified=False,
                  decision_basis="caller_declared_panel", disclosure_reviewed=False)
    if result["decision"] is not None:
        result["decision"]["arithmetic_only"] = True
        if head["stage"] == "sealed":
            result["decision"].update(interaction_tested=False,
                                      interaction_basis="sign_of_difference_in_net_counts")
    return result


def collapse(data: bytes, *, allow_partial=False, family_ids=None) -> bytes:
    """Private block counts can disclose individual decisions, including hidden labels."""
    head, totals, details = _parse(data)
    require(details is not None, "need family records")
    _identities(family_ids, head["families"], raw=True)
    require(type(allow_partial) is bool and (allow_partial or head["families"] % BLOCK == 0),
            "partial blocks require explicit private opt-in")
    return _encode("totals", head["stage"], head["families"], totals)


def demo(seed=7, blocks=1) -> bytes:
    """Return artificial, text-free scores. No reader is trained or queried."""
    from ._demo import generate, score
    require(type(blocks) is int and 1 <= blocks <= 8 and type(seed) is int, "demo arguments")
    return _encode("scores", "demo", blocks * BLOCK, score(generate(seed, blocks), seed))


def training(data: bytes, seed=7) -> dict:
    """Exercise the same code on caller-supplied v0.4 training families in memory."""
    from ._demo import score
    require(type(seed) is int, "seed")
    require(type(data) is bytes and data.count(b"\n") == 768, "need all training rows")
    result = report(_encode("scores", "training", 768, score(_lines(data), seed)))
    result["simulation"] = dict(policy="unfitted_linear", seed=seed)
    return result
