"""Opt-in, bounded evidence carried by the values of the real evaluation."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import wraps
from typing import TYPE_CHECKING

from tree_sitter import Node

if TYPE_CHECKING:
    from .model import Value


MAX_STEPS = 64
_sources: ContextVar[dict[Node, str] | None] = ContextVar("jstring_sources", default=None)


@contextmanager
def collecting(sources: dict[Node, str]):
    token = _sources.set(sources)
    try:
        yield
    finally:
        _sources.reset(token)


@dataclass(frozen=True, slots=True)
class _Step:
    op: str
    kind: str
    file: str | None = None
    line: int = 0
    start: int = 0
    end: int = 0
    input_kinds: tuple[str, str] | None = None

    def to_dict(self) -> dict:
        item = {"op": self.op, "kind": self.kind}
        if self.file is not None:
            item.update(file=self.file, line=self.line, byteOffset={"start": self.start, "end": self.end})
        if self.input_kinds is not None:
            item["inputKinds"] = list(self.input_kinds)
        return item


@dataclass(frozen=True, slots=True)
class Evidence:
    steps: tuple[_Step, ...] = ()
    truncated: bool = False

    def to_dict(self) -> dict:
        return {"steps": [item.to_dict() for item in self.steps], "truncated": self.truncated}


def cache_arg(value: Value):
    """Equal strings can carry different evidence or branch constraints."""
    if value._proof is None and value._paths is None:
        return value
    return value, value._proof, value._paths


def _record(result: Value, inputs: tuple[Value, ...], event: _Step) -> Value:
    from .model import Value
    steps = []
    truncated = False
    for item in inputs:
        if isinstance(item, Value) and (proof := item._proof):
            truncated |= proof.truncated
            steps.extend(proof.steps)
    steps.append(event)
    # Keep the last operations (including the query) even for very long chains.
    proof = Evidence(tuple(steps[-MAX_STEPS:]), truncated or len(steps) > MAX_STEPS)
    return Value(result.values, result.reason, proof, result._paths)


def combine(op: str, a: Value, b: Value, result: Value) -> Value:
    if _sources.get() is None:
        return result
    if op == "concat" and a._proof is None and a.values == ("",) and b == result:
        return b
    # A partial branch is useful evidence, but never a complete list of
    # candidates. Report only the input categories, not their contents.
    kinds = (a.kind, b.kind) if op == "join" and result.reason is not None else None
    return _record(result, (a, b), _Step(op, result.kind, input_kinds=kinds))


def step(operation: str, node: Node, result: Value, *inputs: Value) -> Value:
    sources = _sources.get()
    if sources is None:
        return result
    from .model import Value
    if not isinstance(result, Value) or node is None:
        return result
    root = node
    while root.parent is not None:
        root = root.parent
    event = _Step(operation, result.kind, sources.get(root), node.start_point.row + 1,
                  node.start_byte, node.end_byte)
    return _record(result, (*inputs, result), event)


_OPS = {
    "string": "literal", "string_literal": "literal", "literal": "literal",
    "interpreted_string_literal": "literal", "raw_string_literal": "literal",
    "template_string": "template", "string_fragment": "literal",
    "identifier": "read", "scoped_identifier": "read", "field_access": "read",
    "member_expression": "read", "attribute": "read", "field": "read",
    "subscript": "lookup", "subscript_expression": "lookup",
    "call": "call", "call_expression": "call", "method_invocation": "call", "invocation": "call",
    "ternary_expression": "conditional", "conditional_expression": "conditional",
    "if_expression": "conditional", "case": "conditional",
    "binary_operator": "binary", "binary_expression": "binary", "concatenated_string": "binary",
}


def traced(position: int):
    """Attach the evaluated expression, retaining short circuits and skipped branches."""
    def decorate(fn):
        @wraps(fn)
        def evaluate(*args, **kwargs):
            result = fn(*args, **kwargs)
            if _sources.get() is None:
                return result
            node = args[position] if len(args) > position else kwargs.get("node", kwargs.get("n"))
            if node is None:
                return result
            op = _OPS.get(node.type, "expression")
            if node.type == "string" and any(n.type == "interpolation" for n in node.named_children):
                op = "template"
            return step(op, node, result)
        return evaluate
    return decorate
