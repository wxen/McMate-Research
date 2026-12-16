"""Batch planning with protected inventory, substitutable units and uncertain counts."""
from dataclasses import dataclass
from .cuts import frontier, number, vector

KINDS = ("inventory", "reserve", "request", "slot")
FORMS = ("N", "B", "T")
NAMES = ("assemble", "single", "bulk", "inspect")


def bounds(low, high):
    """Return the class shared by both bounds, or inspect when classes differ."""
    number(low, 0, 64)
    number(high, low, 64)
    return min(2, low) if min(2, low) == min(2, high) else 3


@dataclass(frozen=True, slots=True)
class Order:
    lower: tuple[int, ...]
    upper: tuple[int, ...]
    reserved: tuple[int, ...]
    slots: tuple[tuple[int, ...], ...]
    output: int
    target: int
    held: int

    def __post_init__(self):
        m = len(vector(self.lower, 3, 5))
        for a, b in zip(self.lower, vector(self.upper, m, m), strict=True):
            number(a, 0, 24)
            number(b, a, 24)
        for c in vector(self.reserved, m, m):
            number(c, 0, 8)
        for row in vector(self.slots, 2, 5):
            for v in vector(row, 1, m):
                number(v, 0, m - 1)
            if tuple(sorted(set(row))) != row:
                raise ValueError("choices must be sorted and distinct")
        number(self.output, 1, 4)
        number(self.held, 0, 8)
        number(self.target, self.held + 1, self.held + 4 * self.output)

    @property
    def batches(self):
        return (self.target - self.held + self.output - 1) // self.output

    def usable(self, stock):
        return tuple(max(0, v - r) for v, r in zip(stock, self.reserved, strict=True))

    def stock_key(self):
        return self.usable(self.lower), self.usable(self.upper), self.slots

    def card_key(self):
        return self.stock_key(), self.batches

    def curve(self):
        lo, hi, slots = self.stock_key()
        return tuple(zip(frontier(hi, slots).curve(4), frontier(lo, slots).curve(4), strict=True))

    def action(self):
        lo, hi, slots = self.stock_key()
        return bounds(frontier(hi, slots).deficit(self.batches),
                      frontier(lo, slots).deficit(self.batches))

    def record(self):
        return dict(lower=list(self.lower), upper=list(self.upper), reserved=list(self.reserved),
                    slots=list(map(list, self.slots)), output=self.output, target=self.target, held=self.held)

    @classmethod
    def parse(cls, d):
        expected = {"lower", "upper", "reserved", "slots", "output", "target", "held"}
        if type(d) is not dict or set(d) != expected:
            raise ValueError("malformed order")
        for key in ("lower", "upper", "reserved", "slots"):
            if type(d[key]) is not list or len(d[key]) > 5:
                raise ValueError("malformed vector")
        if any(type(x) is not list or len(x) > 5 for x in d["slots"]):
            raise ValueError("malformed slot")
        return cls(tuple(d["lower"]), tuple(d["upper"]), tuple(d["reserved"]),
                   tuple(map(tuple, d["slots"])), d["output"], d["target"], d["held"])


def changed(a, b):
    """Use one intervention. Interval endpoints form one inventory field."""
    if (len(a.lower), len(a.slots), a.held, a.output) != (len(b.lower), len(b.slots), b.held, b.output):
        raise ValueError("inconsistent family")
    inventory = sum(left != right for left, right in zip(zip(a.lower, a.upper), zip(b.lower, b.upper)))
    reserve = sum(left != right for left, right in zip(a.reserved, b.reserved))
    request = int(a.target != b.target)
    slots = sum(left != right for left, right in zip(a.slots, b.slots))
    counts = (inventory, reserve, request, slots)
    if sum(counts) != 1 or a.card_key() == b.card_key():
        raise ValueError("a visible single change is required")
    return KINDS[counts.index(1)]
