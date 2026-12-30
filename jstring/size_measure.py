"""Source-level sizeof on simple object types, without a default target ABI."""
from __future__ import annotations

from dataclasses import dataclass
from math import prod
import re

from tree_sitter import Node

from .data_models import DataModelContract, _PROFILES
from .direct_calls import _require
from .model import children
from .predicates import parts
from .structure import enclosing, position


_LIMIT = "sizeof query budget exceeded"
_DECL = "unsupported object declaration"
_TYPE = "expected a supported built-in object type"
_BOUND = "expected small fixed decimal array bounds"
_CONTEXT = "expected an isolated ordinary C or C++ function"
_INTEGER = re.compile(rb"(?:(signed|unsigned) )?(char|int|(?:short|long|long long)(?: int)?)")

# These forms introduce names only through parameters and direct declarations
# in a compound statement. In particular there are no aliases, enumerators,
# local classes, selection statements with initializers or nested functions.
_BODY = frozenset({
    "compound_statement", "return_statement", "expression_statement", "declaration",
    "type_descriptor", "type_qualifier", "primitive_type", "sized_type_specifier",
    "pointer_declarator", "abstract_pointer_declarator", "array_declarator",
    "abstract_array_declarator", "init_declarator", "initializer_list",
    "sizeof_expression", "parenthesized_expression", "binary_expression",
    "assignment_expression", "unary_expression", "identifier", "number_literal",
    "char_literal", "character", "string_literal", "string_content", "true", "false", "null",
})


@dataclass(frozen=True, slots=True)
class _Object:
    base: str
    pointers: int
    bounds: tuple[int | None, ...]
    identifier: Node | None
    origin: str


def _models(contract, file, node):
    if contract is None:
        return ()
    _require(type(contract) is DataModelContract and type(contract.file) is str
             and contract.file == file and isinstance(contract.expression, Node)
             and contract.expression == node, "expected a model contract at this expression")
    models = contract.models
    _require(type(models) is tuple and 1 <= len(models) <= len(_PROFILES)
             and all(type(m) is str and len(m) <= 5 and m in _PROFILES for m in models)
             and len(set(models)) == len(models), "expected one to three distinct model profiles")
    return models


def _name(node):
    _require(node and node.type == "identifier"
             and re.fullmatch(rb"[A-Za-z_][A-Za-z_0-9]{0,62}", node.text), _DECL)
    # Predefined macros are possible even without directives in this snapshot.
    _require(b"__" not in node.text and not re.match(rb"_[A-Z]", node.text),
             "implementation-reserved identifier spelling")
    return node.text


def _base(node, lang):
    _require(node and node.end_byte - node.start_byte <= 64, _TYPE)
    if lang == "c" and node.type == "type_identifier" and node.text == b"_Bool":
        return "_Bool"
    _require(node.type in {"primitive_type", "sized_type_specifier"}, _TYPE)
    text = b" ".join(node.text.split())
    if text in {b"float", b"double", b"long double", b"void"} or (lang == "cpp" and text == b"bool"):
        return text.decode()
    if text in {b"signed", b"unsigned"}:
        text += b" int"
    match = _INTEGER.fullmatch(text)
    _require(match, _TYPE)
    sign, base = match.groups()
    if sign == b"unsigned" or sign == b"signed" and base == b"char":
        return (sign + b" " + base.removesuffix(b" int")).decode()
    return base.removesuffix(b" int").decode()


def _qualified(node):
    return node.type == "type_qualifier" and node.text in {b"const", b"volatile"}


def _shape(base, decl, origin):
    """Read stars outside array suffixes. Parenthesized declarators need a different algebra."""
    abstract = origin == "type"
    prefix = "abstract_" if abstract else ""
    pointers = 0
    while decl and decl.type == prefix + "pointer_declarator":
        nested = decl.child_by_field_name("declarator")
        tokens = parts(decl)
        _require(tokens[0].type == "*" and all(_qualified(t) for t in tokens[1:] if t != nested), _DECL)
        pointers += 1
        _require(pointers <= 8, _LIMIT)
        decl = nested
    _require(base != "void" or pointers, _TYPE)
    bounds = []
    while decl and decl.type == prefix + "array_declarator":
        nested = decl.child_by_field_name("declarator")
        size = decl.child_by_field_name("size")
        tokens = [p.type for p in parts(decl) if p != nested]
        _require(tokens == (["[", "number_literal", "]"] if size else ["[", "]"]), _BOUND)
        if size:
            _require(re.fullmatch(rb"[1-9][0-9]{0,4}", size.text) and int(size.text) <= 65535, _BOUND)
        bounds.append(int(size.text) if size else None)
        _require(len(bounds) <= 8, _LIMIT)
        decl = nested
    # The outermost syntax node carries the rightmost suffix.
    bounds.reverse()
    if bounds and origin == "parameter":
        origin = "adjusted-parameter"
    _require(None not in bounds[1 if origin == "adjusted-parameter" else 0:], _BOUND)
    _require(prod(n for n in bounds if n is not None) <= 1_048_576, _LIMIT)
    if abstract:
        _require(decl is None, _DECL)
    else:
        _name(decl)
    return _Object(base, pointers, tuple(bounds), decl, origin)


def _objects(stmt, lang):
    origin = {"type_descriptor": "type", "declaration": "local", "parameter_declaration": "parameter"}
    _require(stmt.type in origin, _DECL)
    hint = stmt.child_by_field_name("type")
    base = _base(hint, lang)
    declarations = stmt.children_by_field_name("declarator")
    plain = [p for p in children(stmt) if not _qualified(p)]
    _require(plain == [hint, *declarations], _DECL)
    if stmt.type == "type_descriptor":
        _require(len(declarations) <= 1, _DECL)
        return [_shape(base, stmt.child_by_field_name("declarator"), "type")]
    _require(1 <= len(declarations) <= 32, _DECL)
    objects = []
    for decl in declarations:
        if decl.type == "init_declarator":
            decl = decl.child_by_field_name("declarator")
        objects.append(_shape(base, decl, origin[stmt.type]))
    return objects


def _scope(ev, file, node, unit):
    _require(type(file) is str and len(file) <= 512 and isinstance(node, Node)
             and node.type == "sizeof_expression" and unit and unit.lang in {"c", "cpp"}
             and len(ev._roots) == 1 and not ev._errors and ev.language_of(file) == unit.lang
             and ev.exact_node(file, *node.byte_range) == node, "select a complete C or C++ sizeof")
    root, raw = ev.root_of(file), ev._data[file]
    _require(len(raw) <= 16384 and root.descendant_count <= 2048
             and node.descendant_count <= 256 and node.end_byte - node.start_byte <= 1024, _LIMIT)
    _require(not any(t in raw for t in (b"#", b"%:", b"??", b"\\", b"\0", b"\x1a"))
             and b"\r" not in raw.replace(b"\r\n", b""), "unsupported preprocessing or source spelling")
    fn = unit.node
    _require(not root.has_error and fn == enclosing(node) and fn.type == "function_definition"
             and children(root) == [fn], _CONTEXT)
    signature = parts(fn)
    _require(len(signature) == 3 and signature[1].type == "function_declarator"
             and signature[2].type == "compound_statement", _CONTEXT)
    _base(signature[0], unit.lang)
    declarator = parts(signature[1])
    _require(len(declarator) == 2 and declarator[1].type == "parameter_list", _CONTEXT)
    _name(declarator[0])
    body = signature[2]
    _require(body.start_byte <= node.start_byte < body.end_byte, _CONTEXT)
    pending = [(body, 0)]
    while pending:
        part, depth = pending.pop()
        _require(depth <= 64, _LIMIT)
        _require(part.type in _BODY or
                 (unit.lang == "c" and part.type == "type_identifier" and part.text == b"_Bool"), _CONTEXT)
        if part.type == "identifier":
            _name(part)
        pending.extend((child, depth + 1) for child in children(part))
    return declarator[1], body


def _resolve(unit, parameters, body, operand):
    """Supplement Bindings for arrays and nested declarators it does not index."""
    name = None if operand.type == "type_descriptor" else _name(operand)
    scopes = []
    current = operand.parent
    while current != body:
        if current.type == "compound_statement":
            scopes.append(current)
        current = current.parent
    scopes.append(body)

    params = children(parameters)
    if len(params) == 1 and params[0].text == b"void":
        params = []
    _require(len(params) <= 32 and all(p.type == "parameter_declaration" for p in params)
             and all(p.type in {"(", ")", ",", "parameter_declaration"} for p in parts(parameters)), _DECL)
    selected = None
    for block in reversed(scopes):
        # Function parameters share their scope with the outermost locals.
        seen = set()
        statements = list(params) if block == body else []
        statements.extend(c for c in children(block) if c.type == "declaration")
        for stmt in statements:
            for item in _objects(stmt, unit.lang):
                key = item.identifier.text
                _require(key not in seen, "duplicate declaration in one scope")
                seen.add(key)
                if key == name and item.identifier.end_byte <= operand.start_byte:
                    selected = item
    if name is None:
        return _objects(operand, unit.lang)[0]
    _require(selected, "missing visible local object declaration")
    if not selected.bounds and selected.pointers <= 1:
        _require(unit.bindings.declaration(operand) == selected.identifier, "unconfirmed declaration identity")
    return selected


def _operand(node):
    hint = node.child_by_field_name("type")
    if hint:
        _require(hint.type == "type_descriptor", _TYPE)
        return hint
    value = node.child_by_field_name("value")
    for _ in range(24):
        if not value or value.type != "parenthesized_expression":
            break
        grouped = children(value)
        _require(len(grouped) == 1, "unsupported grouped operand")
        value = grouped[0]
    _require(value and value.type == "identifier", "expected a simple object or type operand")
    return value


def describe(flow, file: str, node: Node, unit, *, contract: DataModelContract | None = None) -> dict:
    """Describe a selected sizeof. Only an explicit model request yields bytes."""
    site = position(node) if isinstance(node, Node) else {}
    try:
        models = _models(contract, file, node)
        parameters, body = _scope(flow.ev, file, node, unit)
        operand = _operand(node)
        obj = _resolve(unit, parameters, body, operand)
        adjusted = obj.origin == "adjusted-parameter"
        extents = obj.bounds[1:] if adjusted else obj.bounds
        pointers = obj.pointers + int(adjusted)
        kind = "pointer" if adjusted else "array" if extents else "pointer" if pointers else "scalar"
        lang = "C11" if unit.lang == "c" else "C++17"
        assumptions = [lang + " isolated translation unit without external macros"]
        values = []
        if models:
            assumptions.extend(["8-bit bytes and no integer padding", "short 16, int 32, long long 64"])
            if pointers:
                assumptions.append("modeled object pointers have the storage width of void *")
            key = "void *" if pointers else obj.base.removeprefix("unsigned ").removeprefix("signed ")
            # Residual dimensions of an adjusted parameter are part of the
            # pointee type. Only arrays measured directly have a multiplier.
            count = prod(extents) if kind == "array" else 1
            for model in models:
                _require(key in _PROFILES[model], "object width outside the selected profiles")
                values.append(dict(model=model, bytes=count * _PROFILES[model][key]))
        declaration = dict(file=file, **position(obj.identifier)) if obj.identifier else None
        return dict(kind="size-measure", **site, complete=True, reasons=[], assumptions=assumptions,
                    objectKind=kind, origin=obj.origin, baseType=obj.base, pointerDepth=pointers,
                    declaredExtents=list(obj.bounds), extents=list(extents), values=values,
                    operand=dict(file=file, **position(operand)), declaration=declaration)
    except ValueError as exc:
        return dict(kind="size-measure", **site, complete=False, reasons=[str(exc)], assumptions=[],
                    objectKind="unknown", origin="unknown", baseType=None, pointerDepth=None,
                    declaredExtents=[], extents=[], values=[], operand=None, declaration=None)
