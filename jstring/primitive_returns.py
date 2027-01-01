"""Primitive signatures and return expressions shared by finite and structural queries."""
from .guard_values import expect
from .name_checks import _ECMA, _name
from .scalar import _parts as parts
from .ticket_returns import _binding, _one

_SHAPE = "expected a unique same-file primitive return with plain positional arguments"
_TYPES = {"java": {b"boolean": bool, b"String": str, b"java.lang.String": str},
          "python": {b"bool": bool, b"str": str},
          **dict.fromkeys(_ECMA, {b"boolean": bool, b"string": str})}


def _hint(annotation, lang):
    if annotation is None:
        expect(lang != "java", _SHAPE)
        return None
    token = annotation.text.strip().lstrip(b":").strip()
    expect(token in _TYPES[lang], _SHAPE)
    return _TYPES[lang][token]


def _body(target, lang, statement=None):
    if lang == "go":
        from .go_composed import body
        return body(target, statement)
    fn = target.unit
    _binding(_name(fn.child_by_field_name("name")), lang)
    if lang == "java":
        mods = fn.child(0)
        if mods.type == "modifiers":
            expect(all(c.type in {"private", "public", "protected", "final", "static"}
                       for c in parts(mods)), _SHAPE)
        expect(not fn.child_by_field_name("dimensions"), _SHAPE)
    if statement is None:
        statement = _one(fn.child_by_field_name("body"))
    expect(statement.type == "return_statement", _SHAPE)
    value = _one(statement)
    if lang in _ECMA:
        gap = statement.text[:value.start_byte - statement.start_byte]
        expect(not any(c in gap for c in (b"\n", b"\r", b"\xe2\x80\xa8", b"\xe2\x80\xa9")), _SHAPE)
    hints = []
    for slot in target.params:
        _binding(_name(slot), lang)
        parent = slot.parent
        expect(not parent.child_by_field_name("dimensions"), _SHAPE)
        hints.append(_hint(parent.child_by_field_name("type"), lang))
    result = fn.child_by_field_name("type" if lang == "java" else "return_type")
    return value, hints, _hint(result, lang)
