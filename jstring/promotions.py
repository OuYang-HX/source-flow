"""Integral operand conversions before an operation in a tiny source fragment.

This analysis never computes the operation, infers target-machine widths or
follows calls. Portable C and C++ conclusions require both stages to be known.
An explicit width model gives a conditional result and is echoed in the fact.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

from tree_sitter import Node

from .direct_calls import Unresolved, _require, parameters
from .model import children
from .predicates import parts
from .scalar import scalar
from .structure import enclosing, position
from .type_facts import _Inference
from .typed_calls import TypedCalls


_JAVA = {"byte": 8, "short": 16, "char": 16, "int": 32, "long": 64}
_MIN_BITS = {"char": 8, "short": 16, "int": 16, "long": 32, "long long": 64}
_RANK = {t: i for i, t in enumerate(_MIN_BITS)}
_MODELS = {
    "i16-l32-ll64": _MIN_BITS,
    "i32-l32-ll64": dict(_MIN_BITS, int=32),
    "i32-l64-ll64": dict(_MIN_BITS, int=32, long=64),
}
_COMPARISONS = {"<", "<=", ">", ">=", "==", "!="}
_OPERATORS = _COMPARISONS | {"+", "-", "*", "&", "|", "^"}
_KIND = "integer-promotions"
_NUMBER = re.compile(rb"(-?)(0|[1-9][0-9]{0,4})([uU](?:ll|LL|[lL])?|(?:ll|LL|[lL])[uU]?)?")


@dataclass(frozen=True, slots=True)
class _Operand:
    token: str
    value: int | None = None
    declaration: Node | None = None
    initializer: Node | None = None


def _model(lang, model):
    if lang == "java":
        _require(model is None, "Java integer widths are specified by the language")
        return "java", _JAVA.copy()
    if model is None:
        return "portable", None
    _require(type(model) is str and model in _MODELS, "unsupported integer width model")
    return model, _MODELS[model].copy()


def _unsigned(token):
    # Plain char is accepted only in Java.
    return token == "char" or token.startswith("unsigned ")


def _base(token):
    return token.removeprefix("unsigned ").removeprefix("signed ")


def _limits(token, widths):
    """Guaranteed interval for testing the small constants in this fragment."""
    bits = (widths or _MIN_BITS)[_base(token)]
    if _unsigned(token):
        return 0, (1 << bits) - 1
    bound = 1 << (bits - 1)
    # In the portable subset, allow a symmetric signed range as in C11.
    return (-bound if widths else 1 - bound), bound - 1


def _promote(token, widths):
    base = _base(token)
    if _RANK[base] >= _RANK["int"]:
        return token
    if not _unsigned(token):
        return "int"
    _require(widths, "unsigned integer promotion depends on implementation widths")
    return "int" if widths[base] < widths["int"] else "unsigned int"


def _common(a, b, widths):
    """C 6.3.1.8 and C++ [expr.arith.conv], after the integer promotions."""
    if _unsigned(a) == _unsigned(b):
        return max((a, b), key=lambda t: _RANK[_base(t)])
    unsigned, signed = (a, b) if _unsigned(a) else (b, a)
    if _RANK[_base(unsigned)] >= _RANK[signed]:
        return unsigned
    _require(widths, "mixed signedness requires a representability check")
    if widths[signed] > widths[_base(unsigned)]:
        return signed
    return "unsigned " + signed


def _range_preserved(source, common, widths):
    if widths is None:
        # The only portable paths to this point are same-sign widening
        # and signed to unsigned. The latter cannot preserve negatives.
        return _unsigned(source) == _unsigned(common)
    lo, hi = _limits(source, widths)
    low, high = _limits(common, widths)
    return low <= lo and hi <= high


def _atom(node):
    for _ in range(8):
        if node.type != "parenthesized_expression":
            return node
        nested = children(node)
        _require(len(nested) == 1, "unsupported grouping")
        node = nested[0]
    raise Unresolved("integer operand nesting limit exceeded")


def _literal(query, file, node, lang):
    """Small canonical decimal magnitudes or simple Java character literals."""
    node = _atom(node)
    _require(node.end_byte - node.start_byte <= 64, "oversized integer literal")
    if lang == "java" and node.type == "character_literal":
        _require(len(node.text) == 3 and 32 <= node.text[1] < 127 and node.text[1] not in b"'\\",
                 "unsupported character literal")
        return _Operand(query.expr(file, node).token, node.text[1])
    leaf = node
    negative = False
    if node.type == "unary_expression":
        items = parts(node)
        _require(len(items) == 2 and items[0].type in {"-", "+"}, "unsupported unary operand")
        negative, leaf = items[0].type == "-", items[1]
    kind = "decimal_integer_literal" if lang == "java" else "number_literal"
    _require(leaf.type == kind, "expected a simple integer literal")
    # The C grammars may include the sign in a number_literal.
    match = _NUMBER.fullmatch(leaf.text)
    _require(match and (leaf == node or not match[1]), "unsupported decimal integer spelling")
    negative = negative or bool(match[1])
    value = int(match[2])
    _require(value <= 32767, "integer magnitude outside portable literal subset")
    if negative:
        value = -value
    suffix = (match[3] or b"").lower()
    if not suffix:
        known = scalar(node, lang)
        _require(known["complete"] and known["kind"] == "integer" and known["value"] == value,
                 "inexact integer literal")
    if lang == "java":
        _require(suffix in {b"", b"l"}, "unsupported Java literal suffix")
        token = query.expr(file, node).token
    else:
        unsigned = b"u" in suffix
        _require(not (negative and unsigned), "unsupported unary unsigned arithmetic")
        token = ("int", "long", "long long")[suffix.count(b"l")]
        if unsigned:
            token = "unsigned " + token
    return _Operand(token, value)


def _native(hint):
    """Canonicalize only ordinary, explicitly spelled standard integer types."""
    _require(hint.type == "sized_type_specifier", "unsupported integer declaration")
    raw = " ".join(hint.text.decode().split())
    if raw in {"signed char", "unsigned char"}:
        return raw
    first, _, rest = raw.partition(" ")
    base = (rest or "int") if first in {"signed", "unsigned"} else raw
    if base in {"short int", "long int", "long long int"}:
        base = base.removesuffix(" int")
    _require(base in {"short", "int", "long", "long long"}, "unsupported integer specifier")
    return "unsigned " + base if first == "unsigned" else base


def _declared(query, file, lang, statement, slot):
    hint = statement.child_by_field_name("type")
    _require(hint and hint.end_byte - hint.start_byte <= 64, "missing or oversized integer type")
    fields = children(statement)
    if fields and fields[0].type in {"type_qualifier", "modifiers"} and fields[0].text in {b"const", b"final"}:
        fields = fields[1:]
    _require(fields == [hint, slot], "expected a plain scalar declaration")
    if lang == "java":
        _require(hint.type == "integral_type", "expected a Java primitive integer")
        token = query.declared(file, hint).token
        _require(token in _JAVA, "unsupported Java integer type")
        return token
    if hint.type == "primitive_type" and hint.text == b"int":
        return query.declared(file, hint).token
    return _native(hint)


def _context(root, unit, node):
    lang, function = unit.lang, unit.node
    _require(function == enclosing(node) and not function.child_by_field_name("type_parameters"),
             "expected an ordinary enclosing function")
    if lang == "java":
        body = function.parent
        _require(function.type == "method_declaration" and body.type == "class_body"
                 and children(body) == [function] and body.parent.type == "class_declaration"
                 and children(root) == [body.parent] and b"\\u" not in root.text,
                 "expected a standalone Java method")
    else:
        _require(function.type == "function_definition" and children(root) == [function]
                 and b"\\\n" not in root.text and b"\\\r" not in root.text and b"??/" not in root.text,
                 "expected a standalone native function")
        signature = function.child_by_field_name("declarator")
        name = signature.child_by_field_name("declarator") if signature else None
        _require(name and signature.type == "function_declarator" and name.type == "identifier",
                 "unsupported native function signature")
    block = function.child_by_field_name("body")
    statements = children(block) if block else []
    _require(1 <= len(statements) <= 3 and statements[-1].type == "return_statement",
             "expected a direct return with at most two local declarations")
    result = children(statements[-1])
    _require(len(result) == 1 and _atom(result[0]) == node, "expected the returned binary expression")
    return statements[:-1]


def _slots(query, file, unit, statements, widths):
    """Prove a straight-line environment, including C++ non-const locals.

    Only primitive parameters and up to two literal initializers precede
    the return. No address, reference, call, nested scope or other write
    can intervene in this fragment.
    """
    lang = unit.lang
    params = parameters(unit.node, lang)
    _require(len(params) <= 16 and not unit.bindings.issues, "uncertain or excessive local bindings")
    slots = {}
    for name in params:
        kind = "formal_parameter" if lang == "java" else "parameter_declaration"
        _require(name.parent.type == kind, "expected a direct parameter")
        token = _declared(query, file, lang, name.parent, name)
        slots[name] = _Operand(token, declaration=name)
    for statement in statements:
        local, kind, key = (("local_variable_declaration", "variable_declarator", "name") if lang == "java"
                            else ("declaration", "init_declarator", "declarator"))
        slot = statement.child_by_field_name("declarator")
        _require(statement.type == local and slot and slot.type == kind, "expected a literal initializer")
        name, initial = slot.child_by_field_name(key), slot.child_by_field_name("value")
        _require(name and name.type == "identifier" and initial and children(slot) == [name, initial],
                 "unsupported initializer syntax")
        token = _declared(query, file, lang, statement, slot)
        literal = _literal(query, file, initial, lang)
        low, high = _limits(token, widths)
        _require(low <= literal.value <= high and not (
            lang == "java" and literal.token == "long" and token != "long"), "unproven initializer conversion")
        slots[name] = _Operand(token, literal.value, name, initial)
    for declaration, kind, _, writes in unit.bindings.references():
        _require(declaration in slots and (not writes if kind == "parameter" else writes == (declaration,)),
                 "unconfirmed local declaration or write")
    return slots


def _operand(query, file, unit, slots, expr):
    atom = _atom(expr)
    if atom.type != "identifier":
        return _literal(query, file, atom, unit.lang)
    declaration = unit.bindings.declaration(atom)
    _require(declaration in slots and declaration.start_byte < atom.start_byte, "unresolved integer operand")
    return slots[declaration]


def _at(file, node):
    return dict(file=file, **position(node)) if node is not None else None


def _row(file, expr, operand, promoted, common, widths):
    original = operand.token
    known = None
    if operand.value is not None:
        low, high = _limits(common, widths)
        known = low <= operand.value <= high
    return dict(sourceType=original, promotedType=promoted, convertedType=common,
                promotionSignChange=_unsigned(original) != _unsigned(promoted),
                conversionSignChange=_unsigned(promoted) != _unsigned(common),
                signednessChanged=_unsigned(original) != _unsigned(common),
                rangePreserved=_range_preserved(original, common, widths), constantPreserved=known,
                expression=_at(file, expr), declaration=_at(file, operand.declaration),
                initializer=_at(file, operand.initializer))


def _unknown(reason):
    return dict(kind=_KIND, complete=False, status="unknown", reasons=[reason], operands=[],
                expression=None, operator=None, model=None, widths=None, commonType=None, resultType=None)


def describe(flow, file: str, node: Node, unit, *, model: str | None = None) -> dict:
    """Describe the two operands in source order, or return one open result.

    C and C++ accept optional models i16-l32-ll64, i32-l32-ll64 and
    i32-l64-ll64, with 8-bit char, 16-bit short and no padding bits.
    Java uses binary numeric promotion in one step (JLS 5.6).
    """
    try:
        ev, resolver = flow.ev, flow.resolver
        _require(isinstance(file, str) and isinstance(resolver, TypedCalls) and resolver.ev is ev
                 and isinstance(node, Node) and node.type == "binary_expression" and unit,
                 "expected a selected integer operation")
        root, lang = ev.root_of(file), ev.language_of(file)
        _require(lang in {"c", "cpp", "java"} and unit.lang == lang and root and not root.has_error
                 and root.descendant_count <= 4096 and root.end_byte <= 512 * 1024 and node.descendant_count <= 64
                 and ev.exact_node(file, *node.byte_range) == node, "unsupported snapshot or inspection limit")
        profile, widths = _model(lang, model)
        items = parts(node)
        _require(len(items) == 3 and items[1].type in _OPERATORS, "unsupported binary operator")
        left, op, right = items[0], items[1].type, items[2]
        query = _Inference(resolver.types)
        slots = _slots(query, file, unit, _context(root, unit, node), widths)
        operands = [_operand(query, file, unit, slots, expr) for expr in (left, right)]
        types = [x.token for x in operands]
        if lang == "java":
            common = "long" if "long" in types else "int"
            promoted = [common, common]
        else:
            promoted = [_promote(token, widths) for token in types]
            common = _common(*promoted, widths)
        rows = [_row(file, expr, value, first, common, widths)
                for expr, value, first in zip((left, right), operands, promoted, strict=True)]
        result = common if op not in _COMPARISONS else {"java": "boolean", "c": "int", "cpp": "bool"}[lang]
        status = "unchanged" if types == promoted == [common, common] else "converted"
        return dict(kind=_KIND, complete=True, status=status, reasons=[], operands=rows, operator=op,
                    commonType=common, resultType=result, expression=_at(file, node), model=profile, widths=widths)
    except Unresolved as exc:
        return _unknown(str(exc))
    except (ValueError, RecursionError, OverflowError):
        return _unknown("unsupported integer expression or operation")
