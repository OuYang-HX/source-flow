"""Compare bounded integer return expressions under explicit C/C++ data models."""
from __future__ import annotations

from dataclasses import dataclass
import operator
import re

from tree_sitter import Node

from .direct_calls import _require
from .model import children
from .predicates import parts
from .structure import enclosing, position


@dataclass(frozen=True, slots=True, repr=False)
class DataModelContract:
    """Ordered distinct model profiles, for exactly one expression in this snapshot."""

    file: str
    expression: Node
    models: tuple[str, ...]


# These are explicit classroom profiles. The model names alone do not specify
# CHAR_BIT, every integer's storage or the underlying type of size_t.
_COMMON = {"char": 1, "short": 2, "int": 4, "long long": 8}
_PROFILES = {
    "ILP32": {**_COMMON, "long": 4, "void *": 4, "size_t": 4},
    "LP64": {**_COMMON, "long": 8, "void *": 8, "size_t": 8},
    "LLP64": {**_COMMON, "long": 4, "void *": 8, "size_t": 8},
}
_ARITHMETIC = {"+": operator.add, "-": operator.sub, "*": operator.mul,
               "/": operator.floordiv, "%": operator.mod}
_COMPARE = {"==": operator.eq, "!=": operator.ne, "<": operator.lt,
            ">": operator.gt, "<=": operator.le, ">=": operator.ge}
_LIMIT = "data model expression budget exceeded"
_RANGE = "intermediate outside the common nonnegative int range"


def _models(contract, file, node):
    _require(type(contract) is DataModelContract and type(contract.file) is str and contract.file == file
             and isinstance(contract.expression, Node) and contract.expression == node,
             "expected an explicit model contract at this expression")
    models = contract.models
    _require(type(models) is tuple and 2 <= len(models) <= 3
             and all(type(m) is str and len(m) <= 5 and m in _PROFILES for m in models)
             and len(set(models)) == len(models), "expected two or three distinct model profiles")
    return models


def _scope(ev, file, node, unit):
    _require(type(file) is str and len(file) <= 512 and isinstance(node, Node) and unit
             and unit.lang in {"c", "cpp"} and ev.language_of(file) == unit.lang
             and len(ev._roots) == 1 and not ev._errors and ev.exact_node(file, *node.byte_range) == node,
             "expected a single parsed C or C++ source unit")
    root, raw = ev.root_of(file), ev._data[file]
    _require(len(raw) <= 16384 and root.descendant_count <= 2048
             and node.descendant_count <= 256 and node.end_byte - node.start_byte <= 1024, _LIMIT)
    _require(not any(part in raw for part in (b"#", b"%:", b"??", b"\\", b"\0", b"\x1a"))
             and b"\r" not in raw.replace(b"\r\n", b""), "unsupported preprocessing or source spelling")
    fn = unit.node
    _require(fn == enclosing(node) and fn.type == "function_definition" and children(root) == [fn],
             "expected one isolated function")
    signature = parts(fn)
    _require([p.type for p in signature] == ["primitive_type", "function_declarator", "compound_statement"]
             and signature[0].text == b"int", "expected a plain int result")
    declarator = parts(signature[1])
    _require([p.type for p in declarator] == ["identifier", "parameter_list"]
             and re.fullmatch(rb"[a-zA-Z][a-zA-Z0-9_]{0,62}", declarator[0].text)
             and re.fullmatch(rb"\(\s*void\s*\)", declarator[1].text), "expected a plain void parameter list")
    statements = parts(signature[2])
    _require([s.type for s in statements] == ["{", "return_statement", "}"]
             and children(statements[1]) == [node], "select the complete, isolated return expression")


def _storage(node):
    hint = node.child_by_field_name("type")
    _require(hint and hint.type == "type_descriptor" and hint.end_byte - hint.start_byte <= 64,
             "expected sizeof on a plain scalar type")
    spelling = b" ".join(hint.text.split())
    if spelling in {b"void*", b"void *"}:
        return "void *"
    if spelling in {b"signed", b"unsigned"}:
        return "int"
    match = re.fullmatch(rb"(?:(?:un)?signed )?(char|int|(?:short|long|long long)(?: int)?)", spelling)
    _require(match, "type storage outside the declared models")
    return match[1].decode().removesuffix(" int")


def _sizeof(node):
    # The type of the inner sizeof is size_t. Its value is never needed.
    value = node.child_by_field_name("value")
    if value is None:
        return _storage(node)
    inner = children(value)
    _require(value.type == "parenthesized_expression" and len(inner) == 1
             and inner[0].type == "sizeof_expression", "unconfirmed sizeof expression type")
    _storage(inner[0])
    return "size_t"


def _project(node, models, evidence, *, top=True, depth=0):
    _require(depth <= 16, _LIMIT)
    if node.type == "parenthesized_expression":
        items = children(node)
        _require(len(items) == 1, "unsupported grouped expression")
        return _project(items[0], models, evidence, top=top, depth=depth + 1)
    if node.type == "sizeof_expression":
        _require(len(evidence) < 16, _LIMIT)
        key = _sizeof(node)
        evidence.append(dict(storage=key, **position(node)))
        return tuple(_PROFILES[model][key] for model in models)
    if node.type == "number_literal":
        _require(re.fullmatch(rb"0|[1-9][0-9]{0,9}", node.text), "expected a small decimal int literal")
        value = int(node.text)
        _require(value < 2 ** 31, _RANGE)
        return (value,) * len(models)
    items = parts(node)
    _require(node.type == "binary_expression" and len(items) == 3, "unsupported constant expression")
    op = items[1].type
    operation = _ARITHMETIC.get(op) or (_COMPARE.get(op) if top else None)
    _require(operation, "unsupported data model operator")
    left = _project(items[0], models, evidence, top=False, depth=depth + 1)
    right = _project(items[2], models, evidence, top=False, depth=depth + 1)
    _require(op not in {"/", "%"} or all(right), "zero divisor in at least one model")
    # Every operand and intermediate fits both signed int and size_t in every
    # requested model. Nonnegative integer division therefore rounds down.
    # A final C++ comparison is converted from bool to the declared int.
    values = tuple(int(operation(a, b)) for a, b in zip(left, right, strict=True))
    _require(all(0 <= n < 2 ** 31 for n in values), _RANGE)
    return values


def describe(flow, file: str, node: Node, unit, *, contract: DataModelContract | None = None) -> dict:
    """Compare only the specified profiles. Never substitute the host data model."""
    kind = "data-model-values"
    try:
        models = _models(contract, file, node)
        _scope(flow.ev, file, node, unit)
        sites = []
        values = _project(node, models, sites)
        _require(sites, "expected at least one sizeof term")
        lang = "C11" if unit.lang == "c" else "C++17"
        return dict(kind=kind, complete=True, reasons=[], byteOffset=position(node)["byteOffset"],
                    assumptions=[lang + " isolated translation unit without external macros",
                                 "8-bit bytes and no integer padding",
                                 "short 16, int 32, long long 64",
                                 "ILP32, LP64 and LLP64 profiles use unsigned int, unsigned long and "
                                 "unsigned long long respectively for size_t"],
                    comparison="same-value" if len(set(values)) == 1 else "different-value",
                    values=[dict(model=m, value=str(v)) for m, v in zip(models, values, strict=True)],
                    evidence=sites)
    except ValueError as exc:
        return dict(kind=kind, complete=False, reasons=[str(exc)], assumptions=[],
                    comparison="unknown", values=[], evidence=[])
