"""Recover named Go parameter groups without modifying the syntax tree."""
from __future__ import annotations

from tree_sitter import Node

from .decision_errors import Unsupported, is_strict


_KEYWORDS = frozenset(b"""
    break default func interface select case defer go map struct chan else
    goto package switch const fallthrough if range type continue for import
    return var
""".split())


def _require(ok):
    if not ok:
        raise (Unsupported if is_strict() else ValueError)("unsupported Go named parameter list")


def _tokens(node):
    """Check gaps too: Go inserts semicolons after names and complete types."""
    _require(node.child_count <= 1024)
    source = node.text
    pos = 0
    can_break = True
    tokens = []
    for child in node.children:
        start = child.start_byte - node.start_byte
        end = child.end_byte - node.start_byte
        _require(pos <= start < end <= len(source) and not child.is_missing)
        gap = source[pos:start]
        _require(not gap.strip(b" \t\r\n") and (can_break or b"\n" not in gap))
        pos = end
        if child.type == "comment":
            _require(can_break or b"\n" not in child.text)
            continue
        _require(not child.is_extra)
        if not child.is_named:
            _require(child.type in {"(", ")", ","} and child.text == child.type.encode())
        tokens.append(child)
        can_break = child.type in {"(", ","}
    _require(pos == len(source))
    return tokens


def _check_name(node, seen):
    raw = node.text
    _require(not node.child_count and 0 < len(raw) <= 256 and raw != b"_"
             and raw not in seen and raw not in _KEYWORDS and len(seen) < 256)
    name = raw.decode("utf-8")
    _require(all(c == "_" or c.isalpha() or (i and c.isdecimal())
                 for i, c in enumerate(name)))
    seen.add(raw)


def named_groups(params: Node) -> tuple[tuple[tuple[Node, ...], Node], ...]:
    """Return original name and type nodes for one nonempty named list.

    Go requires names on every parameter or none (go.dev/ref/spec#Function_types).
    Thus a bare identifier before a named declaration can only extend its
    IdentifierList. Never guess a type for an unfinished suffix.
    """
    _require(isinstance(params, Node) and params.type == "parameter_list"
             and not params.has_error and 0 < params.end_byte - params.start_byte <= 65536
             and params.text is not None)
    tokens = _tokens(params)
    _require(len(tokens) >= 3 and tokens[0].type == "(" and tokens[-1].type == ")")
    pending, groups, seen = [], [], set()
    for i, part in enumerate(tokens[1:-1]):
        if i % 2:
            _require(part.type == ",")
            continue
        _require(part.type == "parameter_declaration")
        pieces = _tokens(part)
        typ = part.child_by_field_name("type")
        _require(pieces and pieces[-1] == typ and typ.is_named and typ.text != b"_")
        if len(pieces) == 1:
            _require(typ.type == "type_identifier")
            _check_name(typ, seen)
            pending.append(typ)
            continue
        _require(len(pieces) % 2 == 0)
        names = pieces[:-1:2]
        _require(names == part.children_by_field_name("name")
                 and all(c.type == "," for c in pieces[1:-1:2]))
        for name in names:
            _require(name.type == "identifier")
            _check_name(name, seen)
        groups.append((tuple(pending + names), typ))
        pending.clear()
    _require(groups and not pending)
    return tuple(groups)
