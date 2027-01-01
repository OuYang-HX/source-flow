"""Bounded, syntax-only normal completion of direct Java switch groups."""

from .model import children
from .predicates import parts


_MAX_NODES = 8192
_MAX_DEPTH = 48
_GROUP = "switch_block_statement_group"
_ARMS = {_GROUP, "switch_rule"}
_ABRUPT = {"break_statement", "return_statement", "throw_statement", "continue_statement",
           "yield_statement"}
_SIMPLE = {"expression_statement", "local_variable_declaration", "assert_statement",
           "empty_statement", ";"}


def _sequence(statements, depth):
    """All statements must complete. An abrupt suffix also closes an unknown prefix."""
    result = True
    for statement in statements:
        value = _normal(statement, depth)
        if value is False:
            return False
        if value is None:
            result = None
    return result


def _normal(statement, depth):
    if depth > _MAX_DEPTH:
        return None
    kind = statement.type
    if kind in _ABRUPT:
        return False
    if kind in _SIMPLE:
        return True
    if kind == "block":
        return _sequence(children(statement), depth + 1)
    if kind != "if_statement":
        return None

    # Structural alternatives only. A missing else admits the bypass path.
    yes = statement.child_by_field_name("consequence")
    no = statement.child_by_field_name("alternative")
    if yes is None:
        return None
    if no is None:
        return True
    left = _normal(yes, depth + 1)
    if left is True:
        return True
    right = _normal(no, depth + 1)
    if right is True:
        return True
    return False if left is False and right is False else None


def inspect_switch(node, emit):
    """Emit evidence for this switch only. Nested switches require their own visit."""
    if node.type not in {"switch_expression", "switch_statement"}:
        return
    body = node.child_by_field_name("body")
    if node.has_error or node.descendant_count > _MAX_NODES or body is None:
        emit("uncertainSwitch", node)
        return

    arms = children(body)
    has_default = False
    groups = []
    for arm in arms:
        if arm.type not in _ARMS:
            emit("uncertainSwitch", arm)
            return
        tokens = parts(arm)
        labels = [token for token in tokens if token.type == "switch_label"]
        if not labels:
            emit("uncertainSwitch", arm)
            return
        if any(part.type == "default" for label in labels for part in parts(label)):
            has_default = True
        # Java's standalone empty statement is an anonymous ';'. Keep it distinct
        # from a label with no statement, while discarding delimiters and extras.
        groups.append([t for t in tokens if t.type not in {"switch_label", ":"}])

    if not has_default:
        emit("switchNoDefault", node)
    for arm, following, statements in zip(arms, arms[1:], groups):
        if arm.type != _GROUP or not statements:
            continue
        completion = _sequence(statements, 0)
        if completion is None:
            emit("uncertainSwitch", arm)
        elif completion:
            emit("switchFallthrough", arm, following)
