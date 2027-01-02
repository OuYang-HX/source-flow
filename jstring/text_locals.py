"""One immutable primitive binding per statement, before a helper's final return."""
from __future__ import annotations

from .component_locals import _initializer
from .decision_errors import Exhausted
from .guard_values import expect
from .name_checks import _ECMA, _TS, _name
from .model import children
from .scalar import _parts as parts
from .ticket_returns import _binding, _one

_SHAPE = "expected a fresh Boolean or text local with one initializer"


def _declaration(row, lang):
    if lang == "go":
        slot, value = _initializer(row, lang)
        return slot, value, None
    if lang == "python":
        expect(row.type == "expression_statement", _SHAPE)
        stmt = _one(row)
        expect(stmt.type == "assignment", _SHAPE)
        tokens = parts(stmt)
        if len(tokens) == 3 and tokens[1].type == "=":
            return tokens[0], tokens[2], None
        expect(len(tokens) == 5 and tokens[1].type == ":" and tokens[3].type == "=", _SHAPE)
        return tokens[0], tokens[-1], tokens[2]
    tokens = parts(row)
    if tokens and tokens[-1].type == ";":
        tokens.pop()
    annotation = None
    if lang in _ECMA:
        expect(row.type == "lexical_declaration" and len(tokens) == 2
               and tokens[0].type in {"const", "let"}, _SHAPE)
    else:
        expect(lang == "java" and row.type == "local_variable_declaration", _SHAPE)
        if len(tokens) == 3 and tokens[0].type == "modifiers" and tokens[0].text == b"final":
            tokens.pop(0)
        expect(len(tokens) == 2, _SHAPE)
        annotation = tokens[0]
    expect(tokens[1].type == "variable_declarator", _SHAPE)
    binding = parts(tokens[1])
    if lang in _TS and len(binding) == 4 and binding[1].type == "type_annotation":
        annotation = binding.pop(1)
    expect(len(binding) == 3 and binding[1].type == "=", _SHAPE)
    return binding[0], binding[2], annotation


def statements(target, lang, hint):
    """Do not make a declaration visible to its own initializer."""
    block = target.unit.child_by_field_name("body")
    rows = children(_one(block) if lang == "go" else block)
    expect(rows and rows[-1].type == "return_statement", _SHAPE)
    return rows[-1], initializers(target, lang, hint, rows[:-1])


def initializers(target, lang, hint, rows):
    if len(rows) > 8:
        raise Exhausted("text helper initializer limit exceeded")
    seen = {param.text for param in target.params}
    prefix = []
    for row in rows:
        slot, value, annotation = _declaration(row, lang)
        name = _name(slot)
        _binding(name, lang)
        expect(name not in seen and name != target.unit.child_by_field_name("name").text, _SHAPE)
        seen.add(name)
        prefix.append((slot, value, hint(annotation, lang) if lang != "go" else None))
    return prefix
