"""Bounded lexical hints for pairing already selected nodes across snapshots."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256

from tree_sitter import Node


@dataclass(frozen=True, slots=True)
class Scope:
    # Names are display and grouping hints, not resolved symbols or unique IDs.
    names: tuple[str, ...]
    digest: str | None


_CONTAINERS = {
    "class_declaration", "class_definition", "class", "struct_declaration",
    "interface_declaration", "enum_declaration", "record_declaration",
    "class_specifier", "struct_specifier", "namespace_definition",
    "internal_module", "mod_item", "trait_item", "impl_item",
}
_FUNCTIONS = {
    "function_declaration", "function_definition", "function_item",
    "method_definition", "method_declaration", "constructor_declaration",
    "compact_constructor_declaration", "generator_function_declaration",
    "function_expression", "generator_function", "arrow_function",
}
_IDENTIFIERS = {
    "identifier", "type_identifier", "property_identifier", "field_identifier",
    "private_property_identifier", "namespace_identifier",
}


def _c_names(node: Node) -> list[Node]:
    # Follow declarator fields only. A parameter's name is not the function's.
    parts = []
    for _ in range(24):
        if node.type in _IDENTIFIERS:
            return parts + [node]
        if node.type == "qualified_identifier":
            scope = node.child_by_field_name("scope")
            if scope is None or scope.type not in _IDENTIFIERS:
                return []
            parts.append(scope)
            node = node.child_by_field_name("name")
        else:
            node = node.child_by_field_name("declarator")
        if node is None:
            break
    return []


def _names(node: Node, lang: str) -> list[Node]:
    if node.type == "function_definition" and lang in {"c", "cpp"}:
        return _c_names(node)
    name = node.child_by_field_name("name")
    if name is None and node.type in {"arrow_function", "function_expression", "class"}:
        parent = node.parent
        if parent is not None and parent.type == "variable_declarator":
            name = parent.child_by_field_name("name")
    owner = None
    if node.type == "impl_item":
        owner = node.child_by_field_name("type")
    elif lang == "go" and node.type == "method_declaration":
        receiver = node.child_by_field_name("receiver")
        param = receiver.named_child(0) if receiver is not None else None
        owner = param.child_by_field_name("type") if param is not None else None
        if owner is not None and owner.type == "pointer_type":
            owner = owner.named_child(0)
    if owner is not None and owner.type == "generic_type":
        owner = owner.child_by_field_name("type")
    # In particular, never expose a JS computed property expression as a name.
    return [n for n in (owner, name) if n is not None and n.type in _IDENTIFIERS]


class ScopeIndex:
    """Cache complete local bodies and enclosing declaration headers per review."""

    def __init__(self, *, max_bytes: int = 32 * 1024 * 1024):
        self._remaining = max_bytes
        self._digests: dict[tuple[Node, Node | None], bytes | None] = {}

    def _digest(self, node: Node, stop: Node | None) -> bytes | None:
        key = node, stop
        if key in self._digests:
            return self._digests[key]
        size = (stop.start_byte if stop is not None else node.end_byte) - node.start_byte
        if size > self._remaining:
            return None
        self._remaining -= size
        if stop is None:
            digest = sha256(node.text).digest()
        else:
            # node.text would copy the whole class. Hash only direct header
            # children, retaining their boundaries and relative byte offsets.
            header = sha256()
            digest = None
            for i in range(min(node.child_count, 128)):
                child = node.child(i)
                if child == stop:
                    digest = header.digest()
                    break
                header.update((child.start_byte - node.start_byte).to_bytes(8))
                header.update((child.end_byte - child.start_byte).to_bytes(8))
                header.update(child.text)
        self._digests[key] = digest
        return digest

    def describe(self, node: Node, lang: str) -> Scope:
        context = []
        names = []
        remaining = 1024
        for _ in range(128):
            parent = node.parent
            if node.type in _CONTAINERS or node.type in _FUNCTIONS:
                parts = _names(node, lang)
                for part in reversed(parts):
                    remaining -= part.end_byte - part.start_byte
                    if remaining < 0:
                        return Scope((), None)
                    names.append(part.text.decode("utf-8"))
                # For anonymous callbacks keep the enclosing named context.
                if context or (parts and node.type in _FUNCTIONS):
                    body = node.child_by_field_name("body") if context else None
                    context.append((node, body))
                    if parent is not None and parent.type == "decorated_definition":
                        context.append((parent, node))
            if parent is None:
                break
            node = parent
        else:
            return Scope((), None)
        digest = sha256()
        for part, stop in context or [(node, None)]:
            component = self._digest(part, stop)
            if component is None:
                return Scope(tuple(reversed(names)), None)
            digest.update(component)
        return Scope(tuple(reversed(names)), digest.hexdigest())
