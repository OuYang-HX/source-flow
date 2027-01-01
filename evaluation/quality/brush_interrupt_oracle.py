"""Enumerate concrete brush inputs and whole-channel interruptions."""
from itertools import product


_ALIASES = {"dab": "write", "see": "read", "quiet": "pause", "openup": "resume"}


class _Unknown(Exception):
    pass


def _path(steps, v, active):
    pending = list(reversed(steps))
    events, gaps, spans = [], [], []
    masked, opened = set(), {}
    while pending:
        step = pending.pop()
        if isinstance(step, tuple):
            test, yes, no = step
            if test not in ("v0", "v1"):
                raise ValueError(test)
            pending.extend(reversed(yes if (v == 0) == (test == "v0") else no))
            continue
        if step == "return":
            break
        name, arg = step.split()
        op = _ALIASES.get(name, name)
        if arg != "v" and arg not in tuple("0123456789"):
            raise ValueError(arg)
        key = v if arg == "v" else int(arg)
        index = len(events)
        events.append((op, key))
        if op == "fog":
            raise _Unknown
        if op == "pause":
            masked.add(key)
        elif op == "resume":
            masked.discard(key)
        elif op == "read":
            if active and key in opened:
                raise _Unknown
            opened[key] = index
        elif op == "write":
            if key in opened:
                spans.append((opened.pop(key), index, key))
            elif active:
                raise _Unknown
        else:
            raise ValueError(op)
        if 9 not in masked:
            gaps.append(index)
    if active and opened:
        raise _Unknown
    return events, gaps, spans


def oracle(left, right, mode):
    """Return four row labels, event pairs and insertion windows in 00..11 order."""
    if mode not in ("update", "active"):
        raise ValueError(mode)
    # Keys 10 and 11 represent equal or distinct inputs outside the literal set.
    try:
        a, b = [[_path(steps, v, mode == "active") for v in range(12)]
                for steps in (left, right)]
    except _Unknown:
        return "?", [], []

    match = "read" if mode == "active" else "write"
    best = [None] * 4
    for x, y in product(range(12), repeat=2):
        row = 2 * (x != 0) + (y != 0)
        _, gaps, spans = a[x]
        events = b[y][0]
        for gap in gaps:
            for i, last, key in spans:
                if i <= gap < last:
                    for j, event in enumerate(events):
                        if event == (match, key):
                            candidate = (i, j, gap, last)
                            if best[row] is None or candidate < best[row]:
                                best[row] = candidate
    trace = "".join("1" if witness else "0" for witness in best)
    pairs = [list(w[:2]) if w else None for w in best]
    windows = [list(w[2:]) if w else None for w in best]
    return trace, pairs, windows
