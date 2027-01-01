"""Independent finite schedule reference for the two classroom brushes."""

from collections import deque
from itertools import product


_ALIASES = {"dab": "write", "see": "read", "hold": "take", "freepen": "drop"}
_ACCESS = ("read", "write")


def _path(steps, value):
    held = set()
    events = []

    def walk(block):
        if not isinstance(block, (list, tuple)):
            raise ValueError
        for item in block:
            if isinstance(item, tuple):
                guard, yes, no = item
                if guard not in ("v0", "v1"):
                    raise ValueError
                if walk(yes if (value == 0) == (guard == "v0") else no):
                    return True
            elif item == "return":
                return True
            else:
                if not isinstance(item, str):
                    raise ValueError
                action, arg = item.split()
                op = _ALIASES.get(action, action)
                if arg == "v" and op in _ACCESS:
                    key = value
                elif len(arg) == 1 and arg in "0123456789":
                    key = int(arg)
                else:
                    raise ValueError
                events.append((op, key, frozenset(held)))
                if op == "take" and key not in held:
                    held.add(key)
                elif op == "drop" and key in held:
                    held.remove(key)
                elif op not in _ACCESS:
                    raise ValueError
        return False

    walk(steps)
    if held:
        raise ValueError
    return tuple(events)


def _witness(left, right, query):
    # Each brush's own prefix determines all its held locks. Thus two schedules
    # reaching the same pair of indices have identical possible continuations.
    queue = deque([(0, 0)])
    seen = {(0, 0)}
    best = None
    while queue:
        i, j = queue.popleft()
        if i == len(left) or j == len(right):
            continue  # Neither question can hold after a brush has finished.
        a, x, first = left[i]
        b, y, second = right[j]
        wait_a = a == "take" and x in second
        wait_b = b == "take" and y in first
        if query == "blocked":
            match = wait_a and wait_b
        else:
            match = a in _ACCESS and b in _ACCESS and x == y and "write" in (a, b)
        if match and (best is None or (i, j) < best):
            best = (i, j)
        for waiting, step in ((wait_a, (i + 1, j)), (wait_b, (i, j + 1))):
            if not waiting and step not in seen:
                seen.add(step)
                queue.append(step)
    return best


def _groups(steps):
    # Ten and eleven also represent distinct nonzero keys outside the literals.
    return [{_path(steps, v) for v in values} for values in ((0,), range(1, 12))]


def oracle(left, right, query):
    """Return trace and first event pairs in zero/nonzero order 00, 01, 10, 11."""
    if query not in ("blocked", "access"):
        return "?", []
    try:
        first, second = _groups(left), _groups(right)
    except ValueError:
        return "?", []
    pairs = []
    for xs, ys in product(first, second):
        hits = (_witness(x, y, query) for x, y in product(xs, ys))
        best = min((pair for pair in hits if pair is not None), default=None)
        pairs.append(list(best) if best is not None else None)
    return "".join("1" if pair is not None else "0" for pair in pairs), pairs
