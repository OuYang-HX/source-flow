"""Primitive argument relations for one small, explicitly supplied source file.

The question is conditional on a call to the indicated declaration. Neither
execution, acceptance of a whole program nor the meaning of a value is inferred.
An integer interval must be supplied separately, anchored in the same tree.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

from tree_sitter import Node

from .arity import _KINDS, _target
from .direct_calls import Unresolved, _require, arguments, parameters
from .model import children
from .scalar import scalar
from .structure import enclosing, position
from .type_facts import _Inference, _PRIMITIVES
from .typed_calls import TypedCalls


@dataclass(frozen=True, slots=True)
class IntegerRange:
    """Inclusive bounds on one identifier of one declaration in a source tree."""
    file: str
    target: Node
    parameter: Node
    minimum: int
    maximum: int


_TYPES = "argument-types"
_RANGE = "argument-range"
_SAFE = (1 << 53) - 1
_HINTS = {
    "java": {"integral_type", "floating_point_type", "boolean_type"},
    "go": {"type_identifier"},
    "rust": {"primitive_type"},
    "typescript": {"type_annotation"},
}
_DECIMAL = {"java": "decimal_integer_literal", "go": "int_literal", "rust": "integer_literal",
            "typescript": "number", "python": "integer"}
_ALIASES = {"byte": "uint8", "rune": "int32"}
# JLS 5.1.2. Invocation admits widening even when precision could be lost.
_WIDEN = {
    "byte": {"short", "int", "long", "float", "double"},
    "short": {"int", "long", "float", "double"},
    "char": {"int", "long", "float", "double"},
    "int": {"long", "float", "double"},
    "long": {"float", "double"},
    "float": {"double"},
}


def _unknown(kind, reason):
    extra = dict(arguments=[]) if kind == _TYPES else dict(parameter=None, argument=None, index=None)
    return dict(kind=kind, status="unknown", complete=False, reasons=[reason], target=None, call=None, **extra)


def _at(file, node):
    return dict(file=file, **position(node))


def _standalone(call, body):
    """Avoid evaluating earlier statements, control-flow narrowing and nesting."""
    wrappers = {"return_statement", "expression_statement", "parenthesized_expression",
                "expression_list", "statement_list", "return_expression"}
    for _ in range(12):
        parent = call.parent
        if not parent or children(parent) != [call]:
            return False
        if parent == body:
            return True
        if parent.type not in wrappers:
            return False
        call = parent
    return False


def _bind(resolver, file, node, unit):
    ev = resolver.ev
    root, lang = ev.root_of(file), ev.language_of(file)
    _require(root and not root.has_error and ev.files() == (file,) and lang in _DECIMAL
             and unit and unit.lang == lang and unit.node.type == _KINDS[lang]
             and isinstance(node, Node) and ev.exact_node(file, *node.byte_range) == node,
             "unsupported scope or snapshot")
    _require(root.descendant_count <= 4096 and root.end_byte <= 512 * 1024
             and node.descendant_count <= 256, "argument inspection limit exceeded")
    _require(_standalone(node, unit.node.child_by_field_name("body")), "expected a standalone call")
    args = arguments(node, lang)
    _require(0 < len(args) <= 16, "expected one to sixteen positional arguments")
    if lang == "java":
        owner = unit.node.parent.parent
        _require(children(root) == [owner] and owner.type == "class_declaration"
                 and not any(owner.child_by_field_name(k) for k in ("superclass", "interfaces", "type_parameters"))
                 and b"\\u" not in root.text, "unsupported Java class context")
    elif lang == "rust":
        _require(all(n.type == "function_item" for n in children(root)), "unsupported Rust module context")
    elif lang == "python":
        # Defaults and annotations on *other* declarations can execute while
        # binding the module. Accept only a file of plain function definitions.
        _require(all(n.type == "function_definition" and not n.child_by_field_name("return_type")
                     and all(p.parent.type == "parameters" for p in parameters(n, lang))
                     for n in children(root)), "expected plain Python signatures")

    # Resolve independently of argument types first. In particular, never
    # select one Java overload using the very relation under consideration.
    declaration = _target(resolver, file, node, root, unit, lang)
    target = resolver.resolve(file, node)
    _require(target.file == file and target.unit == declaration and target.arguments == args
             and target.params == parameters(declaration, lang), "uncertain target or parameter binding")
    caller = parameters(unit.node, lang)
    _require(len(caller) <= 16 and not unit.bindings.issues, "uncertain caller bindings")
    return target, caller


def _declared(query, file, param, lang):
    declaration = param.parent
    hint = declaration.child_by_field_name("type")
    _require(hint and hint.type in _HINTS[lang] and not declaration.child_by_field_name("dimensions"),
             "expected a primitive parameter declaration")
    if lang == "typescript":
        parts = children(hint)
        _require(len(parts) == 1 and parts[0].type == "predefined_type", "unsupported parameter annotation")
    ty = query.declared(file, hint)
    _require(not ty.hint and ty.identity is None and len(ty.evidence) == 1
             and ty.token in _PRIMITIVES[lang] and ty.token != "void", "unproven primitive type")
    return ty.token


def _atom(node):
    for _ in range(8):
        if node.type != "parenthesized_expression":
            return node
        parts = children(node)
        _require(len(parts) == 1, "unsupported grouping")
        node = parts[0]
    raise Unresolved("argument nesting limit exceeded")


def _integer(node, lang):
    """A sign and a canonical decimal magnitude. No folding or conversions."""
    node = _atom(node)
    magnitude = node
    if node.type in {"unary_expression", "unary_operator"}:
        parts = [p for p in node.children if not p.is_extra]
        _require(len(parts) == 2 and parts[0].type in {"-", "+"}
                 and (lang != "rust" or parts[0].type == "-"), "unsupported unary expression")
        magnitude = parts[1]
    _require(magnitude.type == _DECIMAL[lang] and magnitude.end_byte - magnitude.start_byte <= 16
             and re.fullmatch(rb"0|[1-9][0-9]*", magnitude.text), "expected a decimal integer")
    result = scalar(node, lang)
    _require(result["complete"] and result["kind"] == "integer" and abs(result["value"]) <= _SAFE,
             "integer value outside exact model")
    return result["value"]


def _fits(lang, expected, value):
    # Use only the width guaranteed across implementations for int/uint
    # and isize/usize. A failed check leaves the relation open.
    if lang == "go":
        token = _ALIASES.get(expected, expected)
        if token in {"int", "uint"}:
            token += "32"
    else:
        token = {"isize": "i16", "usize": "u16"}.get(expected, expected)
    shape = re.fullmatch(r"(u?int|[iu])(8|16|32|64|128)", token)
    if not shape:
        return False
    bits = int(shape[2])
    if token.startswith("u"):
        return 0 <= value < 1 << bits
    limit = 1 << (bits - 1)
    return -limit <= value < limit


def _literal(query, file, node, lang):
    """Accept a small subset of valid literal spellings before inferring a type."""
    _require(node.end_byte - node.start_byte <= 256, "oversized literal")
    if node.type == _DECIMAL[lang] or node.type in {"unary_expression", "unary_operator"}:
        if lang == "java" and re.fullmatch(rb"(?:0|[1-9][0-9]*)[Ll]", node.text):
            _require(node.type == "decimal_integer_literal", "unsupported long literal")
        else:
            _integer(node, lang)
    elif lang == "java" and node.type == "decimal_floating_point_literal":
        _require(re.fullmatch(rb"[0-9]{1,7}\.[0-9]{1,7}[fFdD]?", node.text), "unsupported floating literal")
    elif lang == "java" and node.type == "character_literal":
        _require(re.fullmatch(rb"'[^'\\\n\r]'", node.text), "unsupported character literal")
    elif node.type in {"string", "interpreted_string_literal"}:
        _require(scalar(node, lang)["complete"], "unsupported string literal")
    else:
        _require(node.type in {"true", "false", "boolean_literal"}, "unsupported argument expression")
    return query.expr(file, node).token


def _pair(query, unit, caller, file, argument, expected):
    lang = unit.lang
    atom = _atom(argument)
    if atom.type == "identifier":
        decl = unit.bindings.declaration(atom)
        _require(decl in caller and unit.bindings.unchanged_parameter(atom), "uncertain argument binding")
        actual = _declared(query, file, decl, lang)
    elif lang in {"go", "rust"} and atom.type in {_DECIMAL[lang], "unary_expression"}:
        # Even -0 invokes Rust's unary negation, unavailable for unsigned types.
        _require(not (lang == "rust" and atom.type == "unary_expression" and expected.startswith("u")),
                 "unsupported unsigned negation")
        value = _integer(atom, lang)
        _require(_fits(lang, expected, value), "integer context or representability uncertain")
        return "integer-literal", "context"
    else:
        actual = _literal(query, file, atom, lang)
        if lang == "go":
            return actual, "context" if actual == expected else "mismatch"

    if actual == expected or (lang == "go" and _ALIASES.get(actual, actual) == _ALIASES.get(expected, expected)):
        return actual, "identity"
    if lang == "java" and expected in _WIDEN.get(actual, ()):
        return actual, "widening"
    return actual, "mismatch"


def _compare(resolver, file, unit, target, caller):
    query = _Inference(resolver.types)
    rows = []
    for i, (formal, actual) in enumerate(zip(target.params, target.arguments, strict=True)):
        expected = _declared(query, file, formal, unit.lang)
        token, relation = _pair(query, unit, caller, file, actual, expected)
        rows.append(dict(index=i, argument=_at(file, actual), parameter=_at(file, formal),
                         expected=expected, actual=token, relation=relation))
    status = "incompatible" if any(row["relation"] == "mismatch" for row in rows) else "compatible"
    return status, rows


def describe(flow, file: str, node: Node, unit) -> dict:
    """Check all written positions. One unproven pair leaves the whole call open."""
    try:
        resolver = flow.resolver
        _require(isinstance(resolver, TypedCalls) and resolver.ev is flow.ev and isinstance(file, str)
                 and flow.ev.language_of(file) in _HINTS, "unsupported static type context")
        target, caller = _bind(resolver, file, node, unit)
        status, rows = _compare(resolver, file, unit, target, caller)
        return dict(kind=_TYPES, complete=True, reasons=[], status=status, arguments=rows,
                    call=_at(file, node), target=_at(file, target.unit))
    except Unresolved as exc:
        return _unknown(_TYPES, str(exc))
    except (ValueError, RecursionError, OverflowError):
        return _unknown(_TYPES, "unsupported argument context")


def check_range(view, file: str, node: Node, contract: IntegerRange | None = None) -> dict:
    """Check an externally specified inclusive interval, without returning its values."""
    from .inspection import Inspector

    try:
        _require(isinstance(view, Inspector) and isinstance(file, str) and isinstance(node, Node)
                 and isinstance(contract, IntegerRange) and contract.file == file
                 and isinstance(contract.target, Node) and isinstance(contract.parameter, Node),
                 "expected an explicit interval for this file")
        lo, hi = contract.minimum, contract.maximum
        _require(type(lo) is type(hi) is int and -_SAFE <= lo <= hi <= _SAFE, "invalid integer interval")
        ev = view.evaluator
        lang = ev.language_of(file)
        _require(lang in _DECIMAL and ev.exact_node(file, *node.byte_range) == node,
                 "unsupported scope or snapshot")
        unit = view._unit(enclosing(node), lang)
        if view._resolver is None:
            view._resolver = TypedCalls(ev, unit_for=view._unit)
        resolver = view._resolver
        target, caller = _bind(resolver, file, node, unit)
        _require(target.unit == contract.target and contract.parameter in target.params,
                 "interval does not identify the resolved parameter")
        index = target.params.index(contract.parameter)
        if lang == "python":
            # No runtime type conclusions from hints or implicit conversion.
            for arg in target.arguments:
                _integer(arg, lang)
        else:
            status, rows = _compare(resolver, file, unit, target, caller)
            expected = rows[index]["expected"]
            _require(status == "compatible" and (lang in {"go", "rust"} or expected in {"int", "long", "number"}),
                     "expected a compatible integer position")
        argument = target.arguments[index]
        value = _integer(argument, lang)
        status = "within" if lo <= value <= hi else "outside"
        return dict(kind=_RANGE, complete=True, reasons=[], status=status, call=_at(file, node),
                    target=_at(file, target.unit), index=index, parameter=_at(file, contract.parameter),
                    argument=_at(file, argument))
    except Unresolved as exc:
        return _unknown(_RANGE, str(exc))
    except (ValueError, RecursionError, OverflowError):
        return _unknown(_RANGE, "unsupported interval context")
