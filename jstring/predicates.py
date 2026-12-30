"""Local storage conversions and inexpensive edge refinement for scalar facts."""
from __future__ import annotations

from .domain import BOOL, INT, NOT_NULL, UNKNOWN, narrow
from .object_syntax import unwrap
from .scalar import _JS, scalar

_INVERT = {"<": ">=", "<=": ">", ">": "<=", ">=": "<", "==": "!=", "!=": "==",
           "===": "!==", "!==": "===", "is": "is not", "is not": "is"}
_SWAP = {"<": ">", "<=": ">=", ">": "<", ">=": "<="}
_BINARY = {"binary_expression", "binary_operator", "comparison_operator", "boolean_operator"}
_NOT = {"not_operator", "unary_expression", "unary_operator"}
_DYNAMIC = _JS | {"python"}
_PLAIN = {"java": {"int": "integer", "boolean": "boolean", "double": "float", "String": "string"},
          "go": {"int": "integer", "bool": "boolean", "float64": "float", "string": "string"},
          "rust": {"i32": "integer", "bool": "boolean", "f64": "float"},
          "cpp": {"int": "integer", "bool": "boolean", "double": "float"},
          "c": {"int": "integer", "double": "float"}}


def parts(node):
    return [c for c in node.children if not c.is_extra]


def condition_node(node):
    if node.type == "condition_clause" and node.named_child_count == 1:
        node = node.named_child(0)
    return unwrap(node)


def c_bool_context(root):
    """Which C boolean spellings are unambiguous in this source snapshot?"""
    if not root or root.has_error or root.descendant_count > 32_768:
        return frozenset()
    clear = {"bool", "_Bool", "true", "false"}
    pending = [root]
    while pending:
        part = pending.pop()
        if part.type.startswith("preproc_"):
            # A named macro need not invalidate unrelated literals or _Bool.
            # Includes and other directives have no such local bound.
            if part.type not in {"preproc_def", "preproc_function_def"}:
                return frozenset()
            clear.discard("bool")
            name = part.child_by_field_name("name")
            if name is None:
                return frozenset()
            if name.end_byte - name.start_byte <= 5:
                clear.discard(name.text.decode())
            continue
        if part.end_byte - part.start_byte <= 5:
            if part.type in {"identifier", "type_identifier"} and part.text in {b"bool", b"true", b"false"}:
                clear.discard(part.text.decode())
                clear.discard("bool")
            # Even the name in 'typedef int bool;' parses as primitive_type.
            if (part.type == "primitive_type" and part.text == b"bool"
                    and part.parent.child_by_field_name("type") != part):
                clear.discard("bool")
        if part.named_child_count:
            pending.extend(part.named_children)
    return frozenset(clear)


JAVA_STORAGE = frozenset({"byte", "short", "char", "int", "long"})


def declared(decl, lang, *, result=False, c_bool=None, storage=False):
    """Closed primitive vocabulary. 'infer' is limited to known inference syntax."""
    if lang in _DYNAMIC:
        return "dynamic"
    context = decl if result else decl.parent
    if context is None:
        return "unknown"
    if context.type in {"variable_declarator", "init_declarator", "expression_list"}:
        if context.child_by_field_name("dimensions"):
            return "unknown"
        context = context.parent
    if not context or context.child_by_field_name("dimensions"):
        return "unknown"
    if lang in {"c", "cpp"}:
        if any((c.type == "type_qualifier" and c.text not in {b"const", b"constexpr"})
               or c.type in {"storage_class_specifier", "reference_declarator", "pointer_declarator"}
               and not (result and c.text in {b"static", b"inline"}) for c in context.named_children):
            return "unknown"
        if result:
            d = context.child_by_field_name("declarator")
            if not d or d.type != "function_declarator":
                return "unknown"
    if lang == "go" and context.type == "short_var_declaration":
        return "infer"
    key = {"rust": "return_type", "go": "result"}.get(lang, "type") if result else "type"
    hint = context.child_by_field_name(key)
    if context.type in {"let_declaration", "var_spec", "const_spec"} and hint is None:
        return "infer"
    if hint is None or hint.end_byte - hint.start_byte > 128:
        return "unknown"
    typ = hint.text.decode()
    if lang == "c" and typ in {"bool", "_Bool"}:
        if typ == "bool" and (context.type != "declaration" or hint.type != "primitive_type"):
            return "unknown"
        return "boolean" if c_bool and c_bool(typ) else "unknown"
    if lang == "java" and typ == "var" or lang == "cpp" and typ == "auto":
        return "infer"
    if storage and lang == "java" and typ in JAVA_STORAGE and hint.type == "integral_type":
        return typ
    if kind := _PLAIN.get(lang, {}).get(typ):
        return kind
    if lang == "java" and hint.type in {"type_identifier", "generic_type", "array_type",
                                         "scoped_type_identifier"}:
        return "reference"
    if lang == "go" and hint.type in {"map_type", "slice_type", "pointer_type"}:
        return "reference"
    return "unknown"


def java_var_integer_storage(slot, bindings, storage):
    """A compound write converts back to the initializer's type, even after reassignment."""
    pending = [slot]
    for _ in range(12):
        if not pending:
            break
        node = pending.pop()
        if node is None:
            return "unknown"
        if node.type == "identifier":
            decl = bindings.declaration(node)
            kind = storage.get(decl)
            if kind in {"int", "integer"}:
                continue
            if kind != "infer" or (parent := decl.parent).type != "variable_declarator":
                return "unknown"
            pending.append(parent.child_by_field_name("value"))
        elif node.type in {"parenthesized_expression", "unary_expression"} and node.named_child_count == 1:
            pending.append(node.named_child(0))
        elif node.type == "ternary_expression":
            # Even an unchosen arm can change the type. Both share the same work limit.
            pending.extend(node.child_by_field_name(k) for k in ("consequence", "alternative"))
        elif node.type == "cast_expression":
            target = node.child_by_field_name("type")
            if not target or target.type != "integral_type" or target.text != b"int":
                return "unknown"
        elif (not node.type.endswith("_integer_literal") or node.end_byte - node.start_byte > 80
              or node.text.endswith((b"l", b"L"))):
            return "unknown"
    return "unknown" if pending else "integer"


def converted(value, storage):
    if storage in {"dynamic", "infer"} or value.kind == storage:
        return value
    if storage in JAVA_STORAGE:
        from .integer_storage import store
        return store(value, storage)
    if storage in {"reference", "string"} and value.kind == "null":
        return value
    if value.kind == "unknown":
        primitive = {"integer": INT, "boolean": BOOL, "float": NOT_NULL}.get(storage)
        if primitive:
            return primitive.via(value.steps)
        if storage in {"reference", "string"}:
            return value
    return UNKNOWN.via(value.steps)


def truth(value, lang):
    if value.exact:
        if value.kind == "boolean":
            return value.values[0]
        if lang in {"c", "cpp"} and value.kind == "integer":
            return bool(value.values[0])
    return None


def assume(node, yes, frame, ir, *, depth=0, c_bool=None, constants=None, refine=narrow):
    """Restrict facts true on all paths of one edge, with no call evaluation."""
    if depth >= 12:
        return True
    lang = ir.lang
    node = condition_node(node)
    if node.type == "identifier":
        slot = ir.bindings.declaration(node)
        if slot is not None and frame.env.get(slot, UNKNOWN).kind == "boolean":
            value = refine(frame.env[slot], "==", yes, lang)
            if value is None:
                return False
            frame.env[slot] = value
        return True
    if node.type in _NOT:
        ps = parts(node)
        if len(ps) == 2 and ps[0].type in {"!", "not"}:
            return assume(ps[1], not yes, frame, ir, depth=depth + 1, c_bool=c_bool, constants=constants, refine=refine)
    if node.type not in _BINARY or node.child_count > 16:
        return True
    ps = parts(node)
    if len(ps) != 3:
        return True
    left, op, right = unwrap(ps[0]), ps[1].type, unwrap(ps[2])
    if op in {"and", "&&", "or", "||"}:
        # A true AND or a false OR requires both operands. Other outcomes
        # do not, and applying both assumptions would discard valid paths.
        if yes == (op in {"and", "&&"}):
            return (assume(left, yes, frame, ir, depth=depth + 1, c_bool=c_bool, constants=constants, refine=refine)
                    and assume(right, yes, frame, ir, depth=depth + 1, c_bool=c_bool, constants=constants, refine=refine))
        return True
    if op not in _INVERT:
        return True
    if right.type == "identifier" and (left.type != "identifier" or constants and left in constants):
        left, right = right, left
        op = _SWAP.get(op, op)
    if left.type != "identifier" or (slot := ir.bindings.declaration(left)) is None:
        return True
    immutable = constants.get(right) if constants else None
    if immutable is not None:
        wanted = immutable.values[0]
    elif right.type == "identifier" and (other := ir.bindings.declaration(right)) is not None:
        operand = frame.env.get(other, UNKNOWN)
        if not operand.exact:
            return True
        wanted = operand.values[0]
    else:
        item = scalar(right, lang, c_bool=c_bool)
        if not item["complete"] or item["kind"] not in {"integer", "boolean", "null"}:
            return True
        wanted = item["value"]
    value = refine(frame.env.get(slot, UNKNOWN), op if yes else _INVERT[op], wanted, lang)
    if value is None:
        return False
    frame.env[slot] = value.via(immutable.steps) if immutable is not None else value
    return True
