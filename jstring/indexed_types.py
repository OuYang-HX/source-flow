"""Exact Java declarations for the small indexed-reference model."""
from __future__ import annotations

from dataclasses import dataclass
import re

from .direct_calls import _require
from .model import children, text
from .object_paths import _field
from .symbols import Owner


_SEQUENCES = frozenset({"ArrayList", "LinkedList"})
_IMPLEMENTATIONS = _SEQUENCES | {"HashMap"}
_DECLARED = _IMPLEMENTATIONS | {"List", "Map"}
_TYPE = "expected an exact indexed storage type"
_INDEX = "expected a fixed nonnegative index"


@dataclass(frozen=True, slots=True)
class Storage:
    kind: str
    element: Owner

    def compatible(self, declared):
        return (isinstance(declared, Storage) and declared.element == self.element
                and (self.kind == declared.kind or self.kind in _SEQUENCES and declared.kind == "List"
                     or self.kind == "HashMap" and declared.kind == "Map"))


def _spelling(node):
    _require(node.type in {"type_identifier", "scoped_type_identifier"} and not node.has_error
             and node.end_byte - node.start_byte <= 256 and text(node) == node.text.decode(), _TYPE)
    return text(node)


def _element(index, owner, hint, resolve):
    spelling = _spelling(hint)
    element = resolve(owner, hint) if resolve else index.declared_type(owner, spelling)
    _require(isinstance(element, Owner), "expected a declared object element type")
    return element


def _util(index, owner, hint, *, created=False, resolve=None):
    parts = children(hint)
    _require(hint.type == "generic_type" and len(parts) == 2 and parts[1].type == "type_arguments", _TYPE)
    spelling = _spelling(parts[0])
    _require(index.is_util_type(owner, spelling, _IMPLEMENTATIONS if created else _DECLARED), _TYPE)
    kind = spelling.rpartition(".")[2]
    args = children(parts[1])
    if not args and created:
        # Infer a diamond only from an explicit matching local declaration.
        expr = hint.parent
        parent = expr.parent
        _require(parent.type == "variable_declarator" and parent.parent.type == "local_variable_declaration"
                 and not parent.child_by_field_name("dimensions"), _TYPE)
        declared = _util(index, owner, _field(parent.parent, "type"), resolve=resolve)
        result = Storage(kind, declared.element)
        _require(result.compatible(declared), _TYPE)
        return result
    mapping = kind in {"Map", "HashMap"}
    _require(len(args) == (2 if mapping else 1), _TYPE)
    if mapping:
        _require(index.declared_type(owner, _spelling(args[0])) == "java.lang.String",
                 "expected an unambiguous String map key type")
    return Storage(kind, _element(index, owner, args[-1], resolve))


def declared(index, file, hint, *, created=False, resolve=None):
    owner = index.owner(file, hint)
    _require(isinstance(owner, Owner) and len(hint.text) <= 512, _TYPE)
    if hint.type == "array_type":
        _require(_field(hint, "dimensions").text == b"[]", _TYPE)
        return Storage("array", _element(index, owner, _field(hint, "element"), resolve))
    if hint.parent.type == "array_creation_expression":
        return Storage("array", _element(index, owner, hint, resolve))
    return _util(index, owner, hint, created=created, resolve=resolve)


def declaration_type(decl):
    parent = decl.parent
    _require(not parent.child_by_field_name("dimensions"), _TYPE)
    if parent.type == "variable_declarator":
        parent = parent.parent
    return _field(parent, "type")


def number(node):
    _require(node.type == "decimal_integer_literal" and node.end_byte - node.start_byte <= 5
             and re.fullmatch(rb"0|[1-9][0-9]*", node.text), _INDEX)
    return int(node.text)


def key(node):
    _require(node.type == "string_literal" and node.end_byte - node.start_byte <= 130
             and re.fullmatch(rb'"[^"\\\r\n]*"', node.text), "expected an unescaped literal map key")
    return node.text[1:-1]
