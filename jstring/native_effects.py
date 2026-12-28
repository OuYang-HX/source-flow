"""Bounded same-file expansion and explicit native helper signatures."""
from __future__ import annotations

from dataclasses import dataclass

from tree_sitter import Node

from .aliases import _Budget
from .direct_calls import Unresolved, parameters


def check(ok, reason="unsupported native alias expression"):
    if not ok:
        raise Unresolved(reason)


def scalar_type(node: Node | None) -> bytes | None:
    if node and node.type == "primitive_type" and node.end_byte - node.start_byte <= 16:
        if node.text != b"void":
            return node.text
    return None


def _mutable(node: Node) -> bool:
    return any(c.type == "mutable_specifier" for c in node.named_children)


@dataclass(frozen=True, slots=True)
class Formal:
    decl: Node
    kind: str
    typ: bytes
    mutable: bool
    readonly: bool


def signature(root: Node, lang: str) -> tuple[Formal, ...]:
    """One level of indirection to a scalar. No typedefs, conversions or raw Rust pointers."""
    result = []
    for name in parameters(root, lang):
        parent = name.parent
        kind = "local"
        if lang == "rust":
            typ = parent.child_by_field_name("type")
            check(typ)
            mutable = _mutable(parent)
            if typ.type == "reference_type":
                check(not any(c.type == "lifetime" for c in typ.named_children))
                kind = "borrow_mut" if _mutable(typ) else "borrow"
                typ = typ.child_by_field_name("type")
            readonly = kind == "borrow" or (kind == "local" and not mutable)
        else:
            if parent.type in {"pointer_declarator", "reference_declarator"}:
                check(parent.named_child_count == 1)
                kind = "pointer" if parent.type == "pointer_declarator" else "reference"
                if kind == "reference":
                    check(lang == "cpp" and parent.child(0).type == "&")
                parent = parent.parent
            check(parent.type == "parameter_declaration", "unsupported native parameter indirection")
            typ = parent.child_by_field_name("type")
            qualifiers = [c for c in parent.named_children if c.type == "type_qualifier"]
            check(all(q.text == b"const" for q in qualifiers))
            readonly = bool(qualifiers)
            mutable = kind == "pointer" or not readonly
        token = scalar_type(typ)
        check(token, "expected primitive native parameter")
        result.append(Formal(name, kind, token, mutable, readonly))
    return tuple(result)


class Expansion:
    """A fresh budget per query. Cached subtrees pay the same cost as a cold visit."""

    def __init__(self, index, file, build):
        self.index, self.file, self.build = index, file, build
        self.budget = _Budget(index)
        self.stack = []

    def visit(self, unit):
        key = self.file, unit.node
        check(key not in self.stack, "recursive native alias call")
        depth = len(self.stack)
        check(depth <= self.index.max_depth, "native alias call depth exceeded")
        cache = self.index.native
        if key in cache:
            result = cache[key]
            check(depth + result.height <= self.index.max_depth, "native alias call depth exceeded")
            self.budget.charge(*result.cost)
            cache.move_to_end(key)
            return result
        start = self.budget.usage()
        self.budget.charge(nodes=unit.node.descendant_count)
        self.stack.append(key)
        try:
            result = self.build(unit, self)
        finally:
            self.stack.pop()
        result.cost = tuple(x - y for x, y in zip(self.budget.usage(), start, strict=True))
        cache[key] = result
        if len(cache) > 32:
            cache.popitem(last=False)
        return result

    def resolve(self, node, lang):
        self.budget.charge(calls=1)
        target = self.index.resolver.resolve(self.file, node)
        check(target.file == self.file, "expected same-file native helper")
        callee = self.visit(self.index.unit_for(target.unit, lang))
        check(callee.void, "expected void native helper")
        return target, callee
