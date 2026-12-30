"""Recognize a direct positional projection on an already resolved target."""
from unicodedata import normalize

from .direct_calls import Target, Unresolved, parameters
from .languages import canonical
from .model import children


def _check(ok):
    if not ok:
        raise Unresolved("unsupported parameter return")


def _identifier(node):
    _check(node and node.type == "identifier" and 0 < node.end_byte - node.start_byte <= 256
           and b"\\" not in node.text)
    return node.text


def _java(unit, parts):
    _check(unit.type == "method_declaration" and unit.parent.type == "class_body")
    modifiers = unit.child(0)
    _check(modifiers.type == "modifiers" and any(c.type == "static" for c in modifiers.children))
    for decl in (unit, *parts):
        typ = decl.child_by_field_name("type")
        _check(typ and typ.type in {"type_identifier", "scoped_type_identifier", "generic_type"}
               and not decl.child_by_field_name("dimensions"))
        for child in children(decl):
            if child.type == "modifiers":
                _check(not children(child))  # No annotations.


def project(target: Target, lang: str) -> int:
    """Return a zero-based parameter index. DirectCalls owns name resolution."""
    try:
        lang = canonical(lang)
    except ValueError:
        raise Unresolved("unsupported projection language") from None
    unit = target.unit
    _check(unit.descendant_count <= 1024 and unit.end_byte - unit.start_byte <= 32768)
    _check(0 < len(target.params) == len(target.arguments) <= 64 and unit.parent)
    _check(lang in {"java", "python", "javascript", "typescript", "tsx", "arkts"})
    _check(parameters(unit, lang) == target.params)
    for actual in target.arguments:
        _identifier(actual)
    _identifier(unit.child_by_field_name("name"))
    parts = children(unit.child_by_field_name("parameters"))
    if lang == "java":
        _java(unit, parts)
    elif lang == "python":
        _check(unit.type == "function_definition" and unit.parent.type == "module")
    else:
        _check(unit.type == "function_declaration")
        parent = unit.parent
        if parent.type == "export_statement":
            _check(parent.child_by_field_name("declaration") == unit and parent.child_count <= 16
                   and not any(c.type == "decorator" for c in parent.children))
            parent = parent.parent
        _check(parent and parent.type == "program")
        for part in parts:
            if part.type == "required_parameter":
                _check(all(c.type in {"identifier", "type_annotation"} for c in children(part)))

    body = children(unit.child_by_field_name("body"))
    _check(len(body) == 1 and body[0].type == "return_statement")
    statement = body[0]
    values = children(statement)
    _check(len(values) == 1)
    value = _identifier(values[0])
    if lang not in {"java", "python"}:
        gap = statement.text[:values[0].start_byte - statement.start_byte]
        _check(not any(mark in gap for mark in (b"\n", b"\r", b"\xe2\x80\xa8", b"\xe2\x80\xa9")))

    def key(raw):
        return normalize("NFKC", raw.decode()) if lang == "python" else raw

    try:
        return tuple(key(p.text) for p in target.params).index(key(value))
    except ValueError:
        raise Unresolved("return does not identify a parameter") from None
