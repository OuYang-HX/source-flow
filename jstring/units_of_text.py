"""Counts of a small scalar-only literal and the unit of a direct length operation.

No normalization, segmentation or display width is inferred. A comparison is
made only for an explicitly supplied unit anchored at this exact operation.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

from tree_sitter import Node

from .direct_calls import Unresolved, _require
from .model import children
from .predicates import parts
from .structure import enclosing, position


@dataclass(frozen=True, slots=True)
class TextRequirement:
    """A desired counting unit for one operation in this syntax tree."""
    file: str
    expression: Node
    unit: str


_SCALARS = "unicode-scalars"
_BYTES = "utf8-bytes"
_UTF16 = "utf16-units"
_ECMA = {"javascript", "typescript", "tsx", "arkts"}
_LITERALS = {
    "java": "string_literal", "go": "interpreted_string_literal", "rust": "string_literal",
    "python": "string", **{lang: "string" for lang in _ECMA},
}
_CODING = re.compile(rb"^[ \t\f]*#.*?coding[:=][ \t]*([-_.a-zA-Z0-9]+)")
_ESCAPES = re.compile(rb'\\[\\"nrt]')
_KIND = "text-units"


def _unknown(reason):
    return dict(kind=_KIND, complete=False, status="unknown", reasons=[reason],
                expression=None, operand=None, operation=None, basis=None, unit=None,
                counts=None, count=None, comparison=None)


def _direct(node, body):
    """Only a single expression or return, with no preceding statements."""
    wrappers = {"return_statement", "return_expression", "expression_statement",
                "parenthesized_expression", "statement_list", "expression_list"}
    for _ in range(12):
        parent = node.parent
        if not parent or children(parent) != [node]:
            return False
        if parent == body:
            return True
        if parent.type not in wrappers:
            return False
        node = parent
    return False


def _builtin(flow, file, root, node, unit):
    """Prove a plain len reference without guessing the receiver's type."""
    lang, scope = unit.lang, unit.node
    _require(flow.names.builtin(file, scope, "len"), "unconfirmed builtin length operation")
    if lang == "python":
        if scope == root:
            _require(_direct(node, root), "expected a standalone length expression")
        else:
            params = scope.child_by_field_name("parameters")
            _require(children(root) == [scope] and scope.type == "function_definition"
                     and params and all(c.type == "identifier" for c in children(params))
                     and not scope.child_by_field_name("return_type")
                     and _direct(node, scope.child_by_field_name("body")),
                     "unsupported Python binding context")
    else:
        _require(flow.ev.files() == (file,) and scope.type == "function_declaration"
                 and all(c.type in {"package_clause", "function_declaration"} for c in children(root))
                 and _direct(node, scope.child_by_field_name("body")), "uncertain Go package context")


def _operation(flow, file, root, node, unit):
    """Return operand, syntax, language basis and its unit for a proven text."""
    lang = unit.lang
    if node.type in {_LITERALS[lang], "parenthesized_expression", "binary_expression", "binary_operator"}:
        return node, None, None, None
    items = parts(node)
    if lang in _ECMA:
        _require(node.type == "member_expression" and len(items) == 3 and items[1].type == "."
                 and items[2].type == "property_identifier" and items[2].text == b"length",
                 "expected the direct string length property")
        return items[0], ".length", _UTF16, _UTF16
    if lang == "java":
        _require(node.type == "method_invocation" and len(items) == 4 and items[1].type == "."
                 and items[2].type == "identifier" and items[2].text == b"length"
                 and items[3].type == "argument_list" and not children(items[3]),
                 "expected the zero-argument Java length method")
        return items[0], ".length()", _UTF16, _UTF16
    if lang == "rust":
        _require(node.type == "call_expression" and len(items) == 2 and items[0].type == "field_expression"
                 and items[1].type == "arguments" and not children(items[1])
                 and children(root) == [unit.node] and unit.node.type == "function_item"
                 and _direct(node, unit.node.child_by_field_name("body")), "unsupported Rust method context")
        field = parts(items[0])
        _require(len(field) == 3 and field[1].type == "." and field[2].type == "field_identifier"
                 and field[2].text == b"len", "expected the Rust string slice length method")
        return field[0], ".len()", "bytes", _BYTES
    kind = "call" if lang == "python" else "call_expression"
    _require(node.type == kind and len(items) == 2 and items[0].type == "identifier"
             and items[0].text == b"len" and items[1].type == "argument_list",
             "expected a direct length call")
    args = children(items[1])
    _require(len(args) == 1, "expected a single length argument")
    _builtin(flow, file, root, node, unit)
    if lang == "python":
        return args[0], "len()", "code-points", _SCALARS
    return args[0], "len()", "bytes", _BYTES


def _literal(flow, file, node, lang):
    _require(node.type == _LITERALS[lang] and node.parent and node.parent.type not in {
        "jsx_attribute", "literal_type", "token_tree", "import_spec", "import_statement", "export_statement"},
        "expected an ordinary text literal")
    raw = node.text
    quotes = b"\"'" if lang in _ECMA or lang == "python" else b'"'
    _require(len(raw) >= 2 and raw[0] in quotes and raw[-1] == raw[0],
             "unsupported literal delimiter or prefix")
    body = raw[1:-1]
    # Exclude interpolation, multi-line forms, octal and arbitrary byte
    # escapes. Never silently reinterpret Go bytes as Unicode text.
    plain = _ESCAPES.sub(b"", body)
    _require(raw[0] not in plain and b"\\" not in plain and not any(c in body for c in (b"\0", b"\r", b"\n")),
             "unsupported text escape or spelling")
    if plain == body:
        value = flow.constant(node, lang)
        _require(value.exact and value.kind == "string", "unconfirmed literal value")
    else:
        value = flow.ev.at(file, *node.byte_range)
        _require(value.kind == "constant", "unconfirmed string escape")
    return value.values[0]


def _text(flow, file, node, lang):
    pending, fragments = [(node, 0)], []
    while pending:
        part, depth = pending.pop()
        _require(depth <= 8 and len(fragments) < 8, "text expression limit exceeded")
        if part.type == "parenthesized_expression":
            grouped = children(part)
            _require(len(grouped) == 1, "unsupported grouping")
            pending.append((grouped[0], depth + 1))
        elif lang != "rust" and part.type in {"binary_expression", "binary_operator"}:
            items = parts(part)
            _require(len(items) == 3 and items[1].type == "+", "unsupported text operator")
            pending.extend(((items[2], depth + 1), (items[0], depth + 1)))
        else:
            fragments.append(_literal(flow, file, part, lang))
    text = "".join(fragments)
    _require(len(text) <= 256, "text length limit exceeded")
    return text


def _comparison(file, node, native, counts, requirement):
    if requirement is None:
        return None
    _require(native and isinstance(requirement, TextRequirement) and type(requirement.file) is str
             and requirement.file == file
             and isinstance(requirement.expression, Node) and requirement.expression == node
             and type(requirement.unit) is str and requirement.unit in counts,
             "expected a unit requirement for this exact length expression")
    desired = requirement.unit
    same_unit = native == desired
    same_count = counts[native] == counts[desired]
    status = "same-unit" if same_unit else "equal-count" if same_count else "different-count"
    return dict(unit=desired, count=counts[desired], sameUnit=same_unit, sameCount=same_count, status=status)


def measure(view, file, start, end, required_unit):
    """Take the observation and its exact anchor from one immutable snapshot."""
    result = view.at(file, start, end, facts="text_units")
    fact = result["facts"]["text_units"]
    if not fact["complete"]:
        return result
    node = view.evaluator.exact_node(file, start, end)
    requirement = TextRequirement(file, node, required_unit)
    try:
        fact["comparison"] = _comparison(file, node, fact["unit"], fact["counts"], requirement)
    except Unresolved as exc:
        result["facts"]["text_units"] = _unknown(str(exc))
    return result


def _header(root):
    for line in root.text.split(b"\n", 2)[:2]:
        cookie = b"coding" in line and _CODING.match(line)
        if cookie and cookie[1].lower() not in {b"utf-8", b"utf8"}:
            return False
    return True


def _encoding(flow, root):
    checked = flow.text_encodings
    if root not in checked:
        checked[root] = _header(root)
        if len(checked) > 16:
            checked.popitem(last=False)
    else:
        checked.move_to_end(root)
    return checked[root]


def describe(flow, file: str, node: Node, unit, *, requirement: TextRequirement | None = None) -> dict:
    """Select a text constant or the entire direct length operation.

    The normalized counting unit applies only to the confirmed text, e.g.
    Python's code points coincide with scalars here because encoding is strict.
    A bare constant has no implied measurement or required unit.
    """
    if getattr(unit, "lang", None) in {"c", "cpp"}:
        from .portable_text import describe as portable
        return portable(flow, file, node, unit, requirement=requirement)
    try:
        _require(isinstance(file, str) and isinstance(node, Node) and unit, "expected a text expression")
        ev = flow.ev
        root, lang = ev.root_of(file), ev.language_of(file)
        _require(lang in _LITERALS and root and not root.has_error and unit.lang == lang
                 and ev.exact_node(file, *node.byte_range) == node and enclosing(node) == unit.node,
                 "unsupported text scope or snapshot")
        _require(root.end_byte <= 512 * 1024 and root.descendant_count <= 4096
                 and node.end_byte - node.start_byte <= 4096 and node.descendant_count <= 128,
                 "text inspection limit exceeded")
        if lang == "python":
            _require(_encoding(flow, root), "unsupported Python source encoding")
        operand, operation, basis, native = _operation(flow, file, root, node, unit)
        text = _text(flow, file, operand, lang)
        # Strict encoders reject surrogate code points. Explicit endianness
        # avoids a byte order mark and makes the host's endianness irrelevant.
        counts = {_SCALARS: len(text), _BYTES: len(text.encode("utf-8")),
                  _UTF16: len(text.encode("utf-16-le")) // 2}
        comparison = _comparison(file, node, native, counts, requirement)
        return dict(kind=_KIND, complete=True, status="known", reasons=[], operation=operation,
                    expression=dict(file=file, **position(node)), operand=dict(file=file, **position(operand)),
                    basis=basis, unit=native, count=counts.get(native), counts=counts, comparison=comparison)
    except Unresolved as exc:
        return _unknown(str(exc))
    except (ValueError, RecursionError, OverflowError):
        return _unknown("unsupported Unicode text or expression")
