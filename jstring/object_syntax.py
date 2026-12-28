"""Small, local Tree-sitter adapters for reference assignments and aggregate literals.

Keys are private lookup tokens. Never put them in user-facing results. None means
an unknown key or shape, whereas an empty member tuple is a known empty shape.
"""
from __future__ import annotations

from dataclasses import dataclass
from unicodedata import normalize

from tree_sitter import Node


@dataclass(frozen=True, slots=True)
class Action:
    kind: str
    target: Node | None = None
    value: Node | None = None
    compound: bool = False


_ECMA = {"javascript", "typescript", "tsx", "arkts"}
_LANGUAGES = _ECMA | {"python", "java", "go"}
_UNKNOWN = (Action("unknown"),)
_DECLARATIONS = {"local_variable_declaration", "lexical_declaration", "variable_declaration",
                 "var_declaration", "const_declaration"}
_DECLARATORS = {"variable_declarator", "var_spec", "const_spec"}
_WRITES = {"assignment", "assignment_expression", "assignment_statement", "short_var_declaration",
           "augmented_assignment", "augmented_assignment_expression"}
_UPDATES = {"update_expression", "inc_statement", "dec_statement"}
_FIELDS = {"field_access": ("object", "field"), "attribute": ("object", "attribute"),
           "member_expression": ("object", "property"), "selector_expression": ("operand", "field")}
_INDEX = {"array_access": ("array", "index"), "subscript": ("value", "subscript"),
          "subscript_expression": ("object", "index"), "index_expression": ("operand", "index")}
_WRAPPERS = {"expression_list", "parenthesized_expression", "literal_element", "non_null_expression"}
_MAX_MEMBERS = 64


def _children(node: Node) -> list[Node]:
    return [c for c in node.named_children if not c.is_extra]


def unwrap(node: Node) -> Node:
    """Drop grouping and TS type wrappers without collapsing tuples or comma lists."""
    for _ in range(24):
        if node.type in _WRAPPERS:
            if node.child_count > 16 or (node.type == "expression_list" and
                                         any(c.type == "," for c in node.children)):
                break
            children = _children(node)
            if len(children) != 1:
                break
            node = children[0]
        elif node.type in {"as_expression", "satisfies_expression", "type_assertion"}:
            # In "as const", const is an anonymous token.
            if node.child_count > 16 or not (children := _children(node)):
                break
            node = children[-1 if node.type == "type_assertion" else 0]
        elif node.type == "cast_expression":
            typ, value = node.child_by_field_name("type"), node.child_by_field_name("value")
            if not typ or not value or typ.type not in {
                "type_identifier", "scoped_type_identifier", "generic_type", "array_type",
            }:
                break
            node = value
        else:
            break
    return node


def _key(node: Node, lang: str, *, field: bool = False) -> str | None:
    node = unwrap(node)
    if node.end_byte - node.start_byte > 256 or node.has_error:
        return None
    raw = node.text.decode("utf-8")
    if "\\" in raw:
        return None
    if field and node.type in {"identifier", "property_identifier", "field_identifier",
                               "shorthand_property_identifier"}:
        return normalize("NFKC", raw) if lang == "python" else raw
    if node.type in {"integer", "int_literal", "number", "decimal_integer_literal"}:
        # Avoid legacy octal, rounding and language-specific literal syntax.
        if raw.isascii() and raw.isdecimal() and (raw == "0" or not raw.startswith("0")):
            if lang not in _ECMA or int(raw) <= 2**53 - 1:
                return raw
    if node.type in {"string", "interpreted_string_literal", "raw_string_literal"}:
        if len(raw) < 2 or raw[0] not in ("'", '"', "`") or raw[0] != raw[-1]:
            return None
        if raw[0] in raw[1:-1] or "\r" in raw:
            return None
        # Python attributes, numeric indices and mapping strings are distinct.
        return ("" if lang in _ECMA else "s:") + raw[1:-1]
    return None


def access(node: Node, lang: str) -> tuple[Node, str | None] | None:
    node = unwrap(node)
    spec = _FIELDS.get(node.type) or _INDEX.get(node.type)
    if not spec or lang not in _LANGUAGES:
        return None
    base, key = map(node.child_by_field_name, spec)
    if base is None or key is None:
        return None
    dynamic = node.has_error or node.child_by_field_name("optional_chain") is not None
    if node.type == "subscript" and (node.child_count > 16 or any(c.type == "," for c in node.children)):
        dynamic = True
    return unwrap(base), None if dynamic else _key(key, lang, field=node.type in _FIELDS)


def receiver(call: Node, lang: str) -> Node | None:
    if lang == "java" and call.type == "method_invocation":
        base = call.child_by_field_name("object")
        return unwrap(base) if base else None
    if call.type in {"call", "call_expression"}:
        func = call.child_by_field_name("function")
        if func is not None and (item := access(func, lang)):
            return item[0]
    return None


def _go_type(node: Node) -> str | None:
    if node.type == "composite_literal":
        typ = node.child_by_field_name("type")
        if typ is not None:
            return typ.type
    return None


def _addressed_struct(node: Node) -> Node | None:
    if node.type == "unary_expression":
        op, base = node.child_by_field_name("operator"), node.child_by_field_name("operand")
        if op and op.type == "&" and base:
            literal = unwrap(base)
            if _go_type(literal) in {"type_identifier", "qualified_type", "generic_type", "struct_type"}:
                return literal
    return None


def fresh(node: Node, lang: str) -> bool:
    """Recognize allocations with a distinct identity, never assume a call allocates."""
    node = unwrap(node)
    if node.has_error:
        return False
    if lang == "java":
        return node.type in {"object_creation_expression", "array_creation_expression", "array_initializer"}
    if lang in _ECMA:
        # Even a JS constructor can explicitly return an existing object.
        return node.type in {"array", "object"}
    if lang == "python":
        return node.type in {"dictionary", "list", "set"}
    if lang == "go":
        return _go_type(node) in {"map_type", "slice_type"} or _addressed_struct(node) is not None
    return False


def members(node: Node, lang: str) -> tuple[tuple[str, Node], ...] | None:
    """Enumerate direct initializer expressions of small, unambiguous literals."""
    node = unwrap(node)
    if not fresh(node, lang) or node.child_count > 3 * _MAX_MEMBERS + 2:
        return None
    if node.type == "object_creation_expression":
        args = node.child_by_field_name("arguments")
        if not args or args.child_count > 16 or _children(args):
            return None
        if any(c.type in {".", "class_body"} for c in node.children):
            return None
        return ()
    if node.type == "array_creation_expression":
        value = node.child_by_field_name("value")
        if value is None:
            # Nested dimensions allocate implicit arrays. Size expressions may call code.
            dims = [c for c in node.named_children if c.type == "dimensions_expr"]
            if len(dims) != 1 or dims[0].named_child_count != 1:
                return None
            size = unwrap(dims[0].named_child(0))
            return () if size.type in {"identifier", "decimal_integer_literal"} else None
        node = value
    struct = lang == "go" and node.type == "unary_expression"
    if struct:
        node = _addressed_struct(node)
        if node is None:
            return None
    mapping = struct or node.type in {"dictionary", "object"} or _go_type(node) == "map_type"
    if node.type == "composite_literal":
        node = node.child_by_field_name("body")
    if not node or node.type == "set" or node.child_count > 3 * _MAX_MEMBERS + 2:
        return None
    result: dict[str, Node] = {}
    previous = "["
    for item in node.children:
        if item.is_extra:
            continue
        if node.type == "array" and item.type == "," and previous in {"[", ","}:
            return None  # Elisions shift subsequent array indices.
        previous = item.type
        if not item.is_named:
            continue
        if len(result) == _MAX_MEMBERS:
            return None
        if mapping:
            if item.type == "shorthand_property_identifier":
                key = value = item
            elif item.type in {"pair", "keyed_element"}:
                key, value = item.child_by_field_name("key"), item.child_by_field_name("value")
            else:
                return None
            if key is None or value is None:
                return None
            if struct and unwrap(key).type != "identifier":
                return None
            name = _key(key, lang, field=struct or lang in _ECMA)
            if name is None or name in result or (lang in _ECMA and name == "__proto__"):
                return None
        else:
            if item.type in {"list_splat", "spread_element", "keyed_element"}:
                return None
            name, value = str(len(result)), item
        result[name] = unwrap(value)
    return tuple(result.items())


def _unsupported_write(node: Node) -> bool:
    # Avoid recursive traversal and never interpret nested writes as reads.
    stack = node.named_children
    while stack:
        child = stack.pop()
        if child.type in _WRITES or child.type in _UPDATES or child.type == "named_expression":
            return True
        if child.type == "unary_expression":
            operator = child.child_by_field_name("operator")
            if operator and operator.type == "delete":
                return True
        if child.named_child_count:
            stack.extend(child.named_children)
    return False


def _declare(node: Node, lang: str) -> tuple[Action, ...]:
    if node.type in _DECLARATORS:
        declarators = [node]
    else:
        children = _children(node)
        if len(children) == 1 and children[0].type in {"var_spec_list", "const_spec_list"}:
            children = _children(children[0])
        declarators = [c for c in children if c.type in _DECLARATORS]
    result = []
    for item in declarators:
        names = item.children_by_field_name("name")
        if len(names) != 1 or names[0].type != "identifier":
            return _UNKNOWN
        value = item.child_by_field_name("value")
        if value is not None:
            value = unwrap(value)
            if value.type == "expression_list":
                return _UNKNOWN
        if lang == "go" and names[0].text == b"_":
            if value is not None:
                result.append(Action("expr", value=value))
        else:
            result.append(Action("bind", names[0], value))
    return tuple(result) if declarators else _UNKNOWN


def statement(node: Node, lang: str) -> tuple[Action, ...]:
    """Normalize one CFG instruction. Unhandled assignment shapes lose precision."""
    if lang not in _LANGUAGES or node.has_error or node.descendant_count > 2048:
        return _UNKNOWN
    if node.type in {"pass_statement", "empty_statement", ";"} or node.is_extra:
        return ()
    if node.type == "expression_statement":
        parts = _children(node)
        if len(parts) != 1:
            return _UNKNOWN
        node = parts[0]
    node = unwrap(node)
    if _unsupported_write(node) or node.type in {"expression_list", "named_expression"}:
        return _UNKNOWN
    if node.type in _DECLARATIONS or node.type in _DECLARATORS:
        return _declare(node, lang)
    if node.type == "return_statement":
        parts = _children(node)
        value = unwrap(parts[0]) if parts else None
        if len(parts) > 1 or (value and value.type == "expression_list"):
            return _UNKNOWN
        return (Action("return", value=value),)
    if node.type in _UPDATES:
        parts = _children(node)
        if len(parts) != 1:
            return _UNKNOWN
        target, value, compound = unwrap(parts[0]), None, True
    elif node.type in _WRITES:
        left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
        if left is None or right is None:
            return _UNKNOWN
        target, value = unwrap(left), unwrap(right)
        if value.type == "expression_list":
            return _UNKNOWN
        op = node.child_by_field_name("operator")
        compound = node.type.startswith("augmented_") or (op is not None and op.type not in {"=", ":="})
    else:
        if node.type.endswith("_statement") or node.type.endswith("_declaration"):
            return _UNKNOWN
        if node.type == "unary_expression":
            op = node.child_by_field_name("operator")
            if op and op.type == "delete":
                return _UNKNOWN
        return (Action("expr", value=node),)
    if target.type == "identifier":
        if lang == "go" and target.text == b"_":
            return (Action("expr", value=value),) if value is not None else _UNKNOWN
        return (Action("invalidate" if compound else "bind", target, value, compound),)
    if access(target, lang):
        return (Action("store", target, value, compound),)
    return _UNKNOWN
