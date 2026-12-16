"""Exact allocation of non-reusable resources to simultaneous batch slots."""

from collections import deque

__all__ = ["solve"]


def _check_integer(value: object, low: int, high: int, name: str) -> None:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in [{low}, {high}]")


def _check_tuple(value: object, low: int, high: int, name: str) -> None:
    if type(value) is not tuple or not low <= len(value) <= high:
        raise ValueError(f"{name} must be a tuple with length in [{low}, {high}]")


def _max_flow(
    available: tuple[int, ...], slots: tuple[tuple[int, ...], ...], batches: int
) -> int:
    """Return the most slot units that existing supplies can cover."""
    source = 0
    first_slot = 1 + len(available)
    sink = first_slot + len(slots)
    size = sink + 1
    residual = [[0] * size for _ in range(size)]
    residual[source][1:first_slot] = available
    for node, options in enumerate(slots, start=first_slot):
        for resource in options:
            residual[1 + resource][node] = batches
        residual[node][sink] = batches

    demand = batches * len(slots)
    flow = 0
    while flow < demand:
        # Edmonds-Karp finds a shortest augmenting path, including reverse arcs.
        parent = [-1] * size
        parent[source] = source
        queue = deque([source])
        while queue and parent[sink] == -1:
            node = queue.popleft()
            for neighbor, spare in enumerate(residual[node]):
                if spare > 0 and parent[neighbor] == -1:
                    parent[neighbor] = node
                    queue.append(neighbor)
        if parent[sink] == -1:
            break

        amount = demand - flow
        node = sink
        while node != source:
            previous = parent[node]
            amount = min(amount, residual[previous][node])
            node = previous

        node = sink
        while node != source:
            previous = parent[node]
            residual[previous][node] -= amount
            residual[node][previous] += amount
            node = previous
        flow += amount
    return flow


def solve(
    stock: tuple[int, ...],
    protected: tuple[int, ...],
    slots: tuple[tuple[int, ...], ...],
    yield_per_batch: int,
    target: int,
    held: int,
) -> dict:
    """Return batch capacity, required batches, feasibility and minimum extra units.

    Extra units are immediately usable after reservations. Invalid inputs raise
    ValueError even when the target is already met.
    """
    _check_tuple(stock, 1, 8, "stock")
    count = len(stock)
    _check_tuple(protected, count, count, "protected")
    for total, reserved in zip(stock, protected):
        _check_integer(total, 0, 64, "stock entry")
        _check_integer(reserved, 0, 64, "protected entry")

    _check_tuple(slots, 1, 8, "slots")
    for options in slots:
        _check_tuple(options, 1, count, "slot")
        for resource in options:
            _check_integer(resource, 0, count - 1, "resource index")
        if len(set(options)) != len(options):
            raise ValueError("resource indices within a slot must be distinct")

    _check_integer(yield_per_batch, 1, 16, "yield_per_batch")
    _check_integer(target, 0, 128, "target")
    _check_integer(held, 0, 128, "held")

    available = tuple(
        max(0, total - reserved) for total, reserved in zip(stock, protected)
    )
    needed = (max(0, target - held) + yield_per_batch - 1) // yield_per_batch
    width = len(slots)

    # Dropping a whole batch preserves feasibility, so feasible counts form a prefix.
    low, high = 0, sum(available) // width
    while low < high:
        middle = (low + high + 1) // 2
        if _max_flow(available, slots, middle) == middle * width:
            low = middle
        else:
            high = middle - 1

    capacity = low
    feasible = needed <= capacity
    # Each unfilled slot unit accepts one fresh unit of any listed type.
    min_extra = 0 if feasible else needed * width - _max_flow(available, slots, needed)
    return {
        "capacity": capacity,
        "needed": needed,
        "feasible": feasible,
        "min_extra": min_extra,
    }
