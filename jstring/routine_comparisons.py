"""Local Java comparison operands classified by written form, without a class path."""
from collections import defaultdict

from .guards import _strip
from .model import children

_TEXT = {b"String", b"java.lang.String"}
_NAMES = {b"getName", b"getCanonicalName", b"getSimpleName", b"getTypeName"}
_TESTS = {b"equals", b"equalsIgnoreCase", b"compareTo", b"compareToIgnoreCase", b"contentEquals"}
_PRIMITIVES = {"integral_type", "boolean_type", "floating_point_type"}


def _method(node):
    if node.type != "method_invocation":
        return None
    name = node.child_by_field_name("name")
    return name.text if name else None


def _class_name(expr):
    if _method(expr) not in _NAMES or children(expr.child_by_field_name("arguments")):
        return False
    owner = expr.child_by_field_name("object")
    if owner is None:
        return False
    owner = _strip(owner)
    return (owner.type == "class_literal" or _method(owner) == b"getClass" and
            not children(owner.child_by_field_name("arguments")))


def _limit(expr):
    if expr.type == "field_access":
        return expr.child_by_field_name("field").text == b"length"
    return _method(expr) in (b"length", b"size") and not children(expr.child_by_field_name("arguments"))


class Comparisons:
    """Only local or formal declarations in scope may supply a name's declared type."""

    def __init__(self):
        self.names = defaultdict(list)

    def declare(self, node):
        name = node.child_by_field_name("name")
        if not name:
            return
        if node.type == "variable_declarator":
            decl = node.parent
            if decl.type != "local_variable_declaration":
                return
            owner = decl.parent
        elif node.type == "formal_parameter":
            decl, owner = node, node.parent.parent
        else:
            return
        if owner.type not in ("block", "method_declaration", "constructor_declaration", "for_statement"):
            return
        hint = decl.child_by_field_name("type")
        if hint and not node.child_by_field_name("dimensions"):
            self.names[name.text].append((name.end_byte, owner.end_byte, hint))

    def _kind(self, expr):
        if expr.type == "string_literal":
            return "text", expr
        if _class_name(expr):
            return "text", expr
        if expr.type in ("true", "false") or expr.type.endswith(("_integer_literal", "_floating_point_literal")):
            return "primitive", None
        if expr.type == "identifier":
            hints = [h for a,b,h in self.names[expr.text] if a < expr.start_byte < b]
            hint = hints[0] if len(hints) == 1 else None
        elif expr.type in ("object_creation_expression", "cast_expression"):
            hint = expr.child_by_field_name("type")
        else:
            hint = None
        if hint:
            if hint.text in _TEXT:
                return "text", hint
            if hint.type in _PRIMITIVES:
                return "primitive", None
        return None, None

    def observe(self, node, emit):
        if node.type == "method_invocation":
            if _method(node) in _TESTS:
                receiver = node.child_by_field_name("object")
                items = children(node.child_by_field_name("arguments"))
                for item in ([receiver] if receiver else []) + items:
                    if _class_name(_strip(item)):
                        emit("classNameComparison", node, item)
                        break
            return
        op = node.child_by_field_name("operator")
        if not op or op.type not in {"<=", ">=", "==", "!="}:
            return
        left, right = (_strip(node.child_by_field_name(k)) for k in ("left","right"))
        if op.type in ("<=", ">="):
            limit = right if op.type == "<=" else left
            if _limit(limit):
                emit("inclusiveLimit", node, limit)
            return
        if left.type == "null_literal" or right.type == "null_literal":
            return
        for operand in (left, right):
            if _class_name(operand):
                emit("classNameComparison", node, operand)
                break
        a, b = self._kind(left), self._kind(right)
        if "primitive" in (a[0], b[0]):
            return
        if a[0] == "text" or b[0] == "text":
            emit("textIdentity", node, a[1] or b[1])
        else:
            emit("uncertainText", node)
