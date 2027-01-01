"""Small deterministic character automata with one default transition per state."""

from collections.abc import Callable
from types import MappingProxyType


_KEYS = frozenset({"model", "alphabet", "initial", "transitions", "accepting"})


def valid(spec: object) -> bool:
    """Check exact built-in types and a total, zero-based transition table."""
    if type(spec) is not dict or len(spec) != len(_KEYS):
        return False
    if any(type(k) is not str or k not in _KEYS for k in spec):
        return False
    if type(spec["model"]) is not str or spec["model"] != "dfa":
        return False
    alphabet = spec["alphabet"]
    if type(alphabet) is not str or not 1 <= len(alphabet) <= 16:
        return False
    if len(set(alphabet)) != len(alphabet) or any(0xD800 <= ord(c) <= 0xDFFF for c in alphabet):
        return False
    table = spec["transitions"]
    if type(table) is not list or not 1 <= len(table) <= 16:
        return False
    size = len(table)
    initial = spec["initial"]
    if type(initial) is not int or not 0 <= initial < size:
        return False
    accepting = spec["accepting"]
    if type(accepting) is not str or len(accepting) != size or any(c not in "01" for c in accepting):
        return False
    width = len(alphabet) + 1
    for row in table:
        if type(row) is not list or len(row) != width:
            return False
        if any(type(target) is not int or not 0 <= target < size for target in row):
            return False
    return True


def copy_spec(spec: dict) -> dict:
    """Return an independent mutable copy of a valid specification."""
    if not valid(spec):
        raise ValueError("invalid character automaton")
    return {**spec, "transitions": [row.copy() for row in spec["transitions"]]}


def predicate(spec: dict) -> Callable[[str], bool]:
    """Freeze one automaton and scan each input once, without normalization."""
    if not valid(spec):
        raise ValueError("invalid character automaton")
    columns = MappingProxyType({c: i for i, c in enumerate(spec["alphabet"])})
    fallback = len(columns)
    table = tuple(tuple(row) for row in spec["transitions"])
    initial = spec["initial"]
    accepting = spec["accepting"]

    def accepts(text: str) -> bool:
        state = initial
        for char in text:
            state = table[state][columns.get(char, fallback)]
        return accepting[state] == "1"

    return accepts
