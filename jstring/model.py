"""A finite set of candidate strings or a reason why no set is known."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal
from unicodedata import category

from tree_sitter import Node

from .proof import Evidence, cache_arg, combine, step, traced

__all__ = ["Value", "unknown", "literal", "join", "concat", "text", "children",
           "MAX_VALUES", "MAX_LENGTH", "cache_arg", "step", "traced"]

MAX_VALUES = 8
MAX_LENGTH = 4096  # Unicode code points, not encoded bytes


@dataclass(frozen=True, slots=True)
class Value:
    values: tuple[str, ...]
    reason: str | None = None
    _proof: Evidence | None = field(default=None, compare=False, repr=False)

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


def join(a: Value, b: Value) -> Value:
    """Join two reachable paths. Losing even one alternative loses the proof."""
    return combine("join", a, b, _join(a, b))


def _join(a: Value, b: Value) -> Value:
    if a.reason is not None:
        return a
    if b.reason is not None:
        return b
    values = tuple(dict.fromkeys(a.values + b.values))
    if len(values) > MAX_VALUES:
        return unknown("candidate count limit exceeded")
    return Value(values)


def concat(a: Value, b: Value) -> Value:
    return combine("concat", a, b, _concat(a, b))


def _concat(a: Value, b: Value) -> Value:
    if a.reason is not None:
        return a
    if b.reason is not None:
        return b
    strings: dict[str, None] = {}
    for left in a.values:
        for right in b.values:
            if len(left) + len(right) > MAX_LENGTH:
                return unknown("string length limit exceeded")
            strings[left + right] = None
            if len(strings) > MAX_VALUES:
                return unknown("candidate count limit exceeded")
    return Value(tuple(strings))


def text(node: Node) -> str:
    raw = node.text.decode("utf-8")
    if node.type in ("identifier", "type_identifier") and not raw.isascii():
        # Java identifiers ignore format characters. String values do not.
        return "".join(c for c in raw if category(c) != "Cf" and not "\x7f" <= c <= "\x9f")
    return raw


def children(node: Node) -> list[Node]:
    return [child for child in node.named_children if not child.is_extra]
