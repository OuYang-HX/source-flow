"""A finite set of candidate strings or a reason why no set is known."""
from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass, field
from typing import Literal
from unicodedata import category

from tree_sitter import Node

from .proof import Evidence, cache_arg, combine, step, traced

__all__ = ["Value", "unknown", "literal", "join", "concat", "text", "children",
           "MAX_VALUES", "MAX_LENGTH", "cache_arg", "step", "traced"]

MAX_VALUES = 8
MAX_LENGTH = 4096  # Unicode code points, not encoded bytes

# A string can occur along several paths. A path records the decisions that
# took the left and right alternatives respectively. Neither set holds source
# text or ASTs. Only values participating in a shared choice need this detail.
_Path = tuple[str, frozenset[Hashable], frozenset[Hashable]]
_ANY = frozenset()
_MAX_PATHS = 16  # at most 16 x 16 pairs to inspect in a concatenation
_MAX_DECISIONS = 12


@dataclass(frozen=True, slots=True)
class Value:
    values: tuple[str, ...]
    reason: str | None = None
    _proof: Evidence | None = field(default=None, compare=False, repr=False)
    _paths: tuple[_Path, ...] | None = field(default=None, compare=False, repr=False)

    @property
    def kind(self) -> Literal["constant", "finite", "unknown"]:
        if self.reason is not None:
            return "unknown"
        return "constant" if len(self.values) == 1 else "finite"

    def to_dict(self, *, explain: bool | None = None) -> dict:
        obj = {"kind": self.kind, "values": list(self.values), "reason": self.reason}
        if explain or (explain is None and self._proof is not None):
            obj["explanation"] = (self._proof or Evidence()).to_dict()
        return obj


def unknown(reason: str) -> Value:
    return Value((), reason)


def literal(value: str) -> Value:
    if len(value) > MAX_LENGTH:
        return unknown("string length limit exceeded")
    return Value((value,))


def join(a: Value, b: Value, choice: Hashable | None = None) -> Value:
    """Use one fresh choice token across variables merged by the same branch."""
    if a is b:
        return a
    return combine("join", a, b, _join(a, b, choice))


def _paths(value: Value) -> tuple[_Path, ...]:
    return value._paths or tuple((s, _ANY, _ANY) for s in value.values)


def _join(a: Value, b: Value, choice: Hashable | None) -> Value:
    if a.reason is not None:
        return a
    if b.reason is not None:
        return b
    if a.values == b.values and a._paths == b._paths:
        return a
    if choice is not None and len(a.values) == len(b.values) == 1:
        token = frozenset((choice,))
        x, y = a.values[0], b.values[0]
        return Value((x, y), _paths=((x, token, _ANY), (y, _ANY, token)))
    values = tuple(dict.fromkeys(a.values + b.values))
    if len(values) > MAX_VALUES:
        return unknown("candidate count limit exceeded")
    if choice is None and a._paths is None and b._paths is None:
        return Value(values)

    first, second = _paths(a), _paths(b)
    # Widen by forgetting correlations, never by truncating the set of strings.
    if len(first) + len(second) > _MAX_PATHS:
        return Value(values)
    if choice is None:
        return Value(values, _paths=first + second)
    token = frozenset((choice,))
    paths = []
    for is_left, arm in ((True, first), (False, second)):
        for word, left, right in arm:
            if len(left) + len(right) >= _MAX_DECISIONS or choice in left or choice in right:
                return Value(values)
            if is_left:
                paths.append((word, left | token, right))
            else:
                paths.append((word, left, right | token))
    return Value(values, _paths=tuple(paths))


def concat(a: Value, b: Value) -> Value:
    return combine("concat", a, b, _concat(a, b))


def _concat(a: Value, b: Value) -> Value:
    if a.reason is not None:
        return a
    if b.reason is not None:
        return b
    if len(a.values) == len(b.values) == 1:
        # A single known string needs neither a map nor any choice metadata.
        x, y = a.values[0], b.values[0]
        if len(x) + len(y) > MAX_LENGTH:
            return unknown("string length limit exceeded")
        return Value((x + y,))
    if a._paths is not None or b._paths is not None:
        return _paired_concat(a, b)
    strings: dict[str, None] = {}
    for left in a.values:
        for right in b.values:
            if len(left) + len(right) > MAX_LENGTH:
                return unknown("string length limit exceeded")
            strings[left + right] = None
            if len(strings) > MAX_VALUES:
                return unknown("candidate count limit exceeded")
    return Value(tuple(strings))


def _paired_concat(a: Value, b: Value) -> Value:
    strings: dict[str, str] = {}
    paths: list[_Path] | None = []
    first, second = _paths(a), _paths(b)
    for x, ax, bx in first:
        for y, ay, by in second:
            if not ax.isdisjoint(by) or not bx.isdisjoint(ay):
                continue
            if len(x) + len(y) > MAX_LENGTH:
                return unknown("string length limit exceeded")
            word = x + y
            word = strings.setdefault(word, word)
            if len(strings) > MAX_VALUES:
                return unknown("candidate count limit exceeded")
            if paths is not None:
                left = (ax | ay) if ax and ay else ax or ay
                right = (bx | by) if bx and by else bx or by
                if len(paths) >= _MAX_PATHS or len(left) + len(right) > _MAX_DECISIONS:
                    paths = None  # Continue collecting every compatible string.
                else:
                    paths.append((word, left, right))
    if not strings:
        return unknown("incompatible string alternatives")
    return Value(tuple(strings), _paths=tuple(paths) if paths and len(strings) > 1 else None)


def text(node: Node) -> str:
    raw = node.text.decode("utf-8")
    if node.type in ("identifier", "type_identifier") and not raw.isascii():
        # Java identifiers ignore format characters. String values do not.
        return "".join(c for c in raw if category(c) != "Cf" and not "\x7f" <= c <= "\x9f")
    return raw


def children(node: Node) -> list[Node]:
    return [child for child in node.named_children if not child.is_extra]
