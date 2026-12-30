"""Extract decimal literal nodes from one standalone SELECT clause."""

from tree_sitter import Node

from .decision_errors import Unsupported


def parse(target: Node) -> tuple[Node, ...]:
    """Accept the select node only. The caller bounds count and integer values."""
    error = "expected a standalone SELECT of decimal integers"
    statement = target.parent
    if (target.type != "select" or statement is None
            or statement.type != "statement" or statement.children != [target]):
        raise Unsupported(error)
    root = statement.parent
    if (root is None or root.type != "program" or root.parent is not None
            or root.has_error or root.child(0) != statement
            or [c.type for c in root.children] not in (["statement"], ["statement", ";"])):
        raise Unsupported(error)
    if [c.type for c in target.children] != ["keyword_select", "select_expression"]:
        raise Unsupported(error)

    parts = target.children[1].children
    if len(parts) % 2 == 0:
        raise Unsupported(error)
    values = []
    for index, part in enumerate(parts):
        if index % 2:
            if part.type != ",":
                raise Unsupported(error)
            continue
        if part.type != "term" or part.child_count != 1:
            raise Unsupported(error)
        value = part.child_by_field_name("value")
        if (value is None or value.type != "literal" or value.child_count
                or not (value.text or b"").isdigit()):
            raise Unsupported(error)
        values.append(value)
    return tuple(values)
