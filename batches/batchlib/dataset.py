"""Read and validate a complete panel before turning it into individual questions."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from .cuts import summarize
from .design import effective, normalized, overlapping, quotas, sample
from .flow import solve
from .rules import FORMS, Order, bounds, changed
from .surface import LETTERS, MAPS, SHIFTS, decode, menus, validate_menu, views

TRAIN = Path(__file__).resolve().parent.parent / "train.jsonl"
REFERENCE = TRAIN.with_name("reference.jsonl")
TRAINING_SEED = "Batches-v1-public-training"
SHA256 = "2c534e241ebd5be7bd14558173bfd920b599faaca87f3bcaa4c283bd92f9b891"
REFERENCE_SHA256 = "0a248342468f89c2ad03f108f701d310e42b08f34a54cfac70980457cef6c188"


def encode(record):
    return json.dumps(record, ensure_ascii=True, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("ascii")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _unique(pairs):
    obj = dict(pairs)
    require(len(pairs) == len(obj), "duplicate JSON field")
    return obj


def lines(path, limit):
    with Path(path).open("rb") as stream:
        for line in range(1, limit + 2):
            raw = stream.readline(4097)
            if not raw:
                break
            require(line <= limit and len(raw) <= 4096, "oversized file or row")
            try:
                row = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
                require(type(row) is dict, "expected object")
            except (ValueError, RecursionError) as exc:
                raise ValueError(f"invalid JSON object on line {line}") from exc
            yield raw, row


def certified(card):
    """Compute all four rows at both supply endpoints by two independent methods."""
    require(len(card.lower) in (3, 4) and len(card.slots) <= 4
            and all(len(row) <= 3 for row in card.slots) and overlapping(card.slots),
            "expected overlapping choices within the public panel dimensions")
    table = []
    for q in range(1, 5):
        pair = []
        for stock in (card.upper, card.lower):
            inputs = stock, card.reserved, card.slots, card.output, card.output * q, 0
            exact = solve(*inputs)
            require(exact == summarize(*inputs), "flow and subset methods disagree")
            pair.append(exact["min_extra"])
        table.append(tuple(pair))
    require(tuple(table) == card.curve(), "table disagreement")
    require(bounds(*table[card.batches - 1]) == card.action(), "label disagreement")


@dataclass(frozen=True)
class Family:
    cards: tuple[Order, Order]
    menu: tuple[int, int, int, int]

    def __post_init__(self):
        validate_menu(self.menu)
        require(type(self.cards) is tuple and len(self.cards) == 2
                and all(type(c) is Order for c in self.cards), "expected two orders")
        changed(*self.cards)

    def record(self):
        raw = [card.record() for card in self.cards]
        return {
            "family": sha256(encode(raw)).hexdigest(),
            "intervention": changed(*self.cards),
            "cards": raw,
            "menu": list(self.menu),
            "actions": [card.action() for card in self.cards],
            "deficits": [[list(pair) for pair in card.curve()] for card in self.cards],
        }

    @classmethod
    def parse(cls, row):
        cards = row.get("cards")
        menu = row.get("menu")
        require(type(cards) is list and len(cards) == 2 and type(menu) is list, "malformed pair")
        item = cls(tuple(map(Order.parse, cards)), tuple(menu))
        require(encode(item.record()) == encode(row), "record does not match derived fields")
        return item


def read(path=TRAIN, *, blocked=()):
    panel = []
    archive = Path(path).samefile(REFERENCE)
    if archive:
        require(not blocked, "the reference archive cannot be used for evaluation")
    seen = set(blocked)
    design, permutations = Counter(), Counter()
    digest = sha256()
    previous = ""
    for raw, row in lines(path, 24 * 64):
        digest.update(raw)
        family = Family.parse(row)
        require(row["family"] > previous, "family IDs must be in ascending order")
        previous = row["family"]
        for card in family.cards:
            certified(card)
            key = normalized(card) if archive else effective(card)
            require(key not in seen, "repeated order after supply normalization")
            seen.add(key)
        design[row["intervention"], *row["actions"]] += 1
        permutations[family.menu] += 1
        panel.append(family)
    n = len(panel)
    require(n and n % 64 == 0, "invalid family count")
    expected = {(k, *ij): count for k, table in quotas(n // 64).items()
                for ij, count in table.items()}
    require(design == expected, "incorrect transition quotas")
    margins = Counter(tuple(c.action() for c in f.cards) for f in panel)
    require(all(margins[i, j] == n // 16 for i, j in product(range(4), repeat=2)),
            "unbalanced transition table")
    require(all(n // 24 <= permutations[m] <= (n + 23) // 24 for m in MAPS),
            "unbalanced base menu frequencies")
    sha = digest.hexdigest()
    if Path(path).samefile(TRAIN):
        require(sha == SHA256, "bundled training checksum mismatch")
    if archive:
        require(sha == REFERENCE_SHA256, "bundled reference checksum mismatch")
    return panel, sha


def keys(panel):
    return {effective(c) for f in panel for c in f.cards}


def bundled():
    reference, _ = read(REFERENCE)
    previous = keys(reference)
    train, sha = read(blocked=previous)
    return train, sha, previous | keys(train)


def reproduce():
    """Rebuild the public training panel using the reference as a frozen exclusion list."""
    previous, _ = read(REFERENCE)
    rows = fresh(TRAINING_SEED, 12, keys(previous))
    raw = b"".join(encode(row) + b"\n" for row in rows)
    require(sha256(raw).hexdigest() == SHA256 and TRAIN.read_bytes() == raw,
            "public training reproduction failed")
    return SHA256


def fresh(seed, repeats, blocked):
    """A reproducible new panel for the same task, excluding known net orders."""
    require(type(seed) is str and 1 <= len(seed) <= 128, "use a seed of 1 to 128 characters")
    def derive(purpose):
        return sha256(encode(["Batches-1", seed, purpose])).digest()
    pairs, _, _ = sample(derive("stock"), repeats, blocked)
    choices = menus(derive("menu"), len(pairs))
    rows = [Family(pair, menu).record() for pair, menu in zip(pairs, choices, strict=True)]
    return sorted(rows, key=lambda row: row["family"])


def questions(panel, form):
    """Keep family, semantic class and menu metadata outside model inputs."""
    require(type(form) is str and form in FORMS, "invalid form")
    lookup = {}
    for index, family in enumerate(panel):
        menu = family.menu
        for side, card in enumerate(family.cards):
            action = card.action()
            for view, prompt in enumerate(views(card, form, menu)):
                key = sha256(prompt.encode("utf-8")).hexdigest()
                require(key not in lookup, "duplicate question")
                letter = LETTERS[menu.index(action) ^ SHIFTS[view]]
                require(decode(menu, view, letter) == action, "letter mismatch")
                lookup[key] = (index, side, view, prompt, letter)
    return lookup


def examples(lookup, *, training):
    for key in sorted(lookup):
        _, _, _, prompt, answer = lookup[key]
        row = {"id": key, "prompt": prompt}
        if training:
            row["answer"] = answer
        yield row


def predictions(panel, lookup, path):
    """Accept any order of rows, with a literal null for an abstention."""
    results = [[[None] * 4 for _ in range(2)] for _ in panel]
    seen = set()
    for _, row in lines(path, len(lookup)):
        require(set(row) == {"id", "answer"}, "expected only id and answer")
        key, answer = row["id"], row["answer"]
        require(type(key) is str and key in lookup and key not in seen, "unknown or repeated ID")
        seen.add(key)
        i, s, v = lookup[key][:3]
        if answer is not None:
            results[i][s][v] = decode(panel[i].menu, v, answer)
    require(len(seen) == len(lookup), "missing predictions")
    return results
