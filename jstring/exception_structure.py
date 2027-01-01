"""Local Java syntax observations only. Names do not imply resolved types."""

from .model import children
from .predicates import parts


_SITES = {"catch_clause", "throws", "throw_statement", "return_statement"}
_BOUNDARIES = {
    "method_declaration", "constructor_declaration", "compact_constructor_declaration",
    "lambda_expression", "class_body", "interface_body", "enum_body",
    "class_declaration", "interface_declaration", "enum_declaration", "record_declaration",
    "annotation_type_declaration",
}
_GENERIC = {b"Exception", b"Throwable"}


class _Uncertain(Exception):
    pass


def _check(node):
    if node is None or node.has_error or node.is_missing or node.child_count > 128:
        raise _Uncertain


def _spelling(hint):
    # Walk only the type's left spine, so spaces and comments around dots are harmless.
    path = []
    current = hint
    for _ in range(16):
        _check(current)
        if current.type == "type_identifier":
            path.append(current)
            break
        if current.type != "scoped_type_identifier":
            raise _Uncertain
        seq = parts(current)
        if len(seq) != 3 or seq[1].type != "." or seq[2].type != "type_identifier":
            raise _Uncertain
        path.append(seq[2])
        current = seq[0]
    else:
        raise _Uncertain
    if len(path) not in (1, 3) or any(n.end_byte - n.start_byte > 64 for n in path):
        return None
    if len(path) == 3 and (path[2].text, path[1].text) != (b"java", b"lang"):
        return None
    return path[0].text


def _types(group, generic, *, catch=False):
    _check(group)
    hints = children(group)
    if not hints or len(hints) > 16:
        raise _Uncertain
    events = []
    for hint in hints:
        name = _spelling(hint)
        if name in _GENERIC:
            events.append((generic, hint))
        elif catch and name == b"NullPointerException":
            events.append(("nullCatch", hint))
    return events


def _catch(node):
    items = children(node)
    if len(items) != 2 or items[0].type != "catch_formal_parameter" or items[1].type != "block":
        raise _Uncertain
    param, body = items
    _check(param)
    _check(body)
    groups = [child for child in children(param) if child.type == "catch_type"]
    if len(groups) != 1:
        raise _Uncertain
    events = _types(groups[0], "genericCatch", catch=True)
    if all(item.type in {"{", "}", ";", "empty_statement"} for item in parts(body)):
        events.insert(0, ("emptyCatch", body))
    return events


def _throw(node):
    items = children(node)
    if len(items) != 1:
        raise _Uncertain
    expr = items[0]
    if expr.type != "object_creation_expression":
        return []
    _check(expr)
    hint = expr.child_by_field_name("type")
    args = expr.child_by_field_name("arguments")
    if not hint or not args or children(expr) != [hint, args]:
        raise _Uncertain
    return [("genericThrow", hint)] if _spelling(hint) in _GENERIC else []


def _return(node):
    child = node
    for _ in range(64):
        parent = child.parent
        if parent is None or parent.type in _BOUNDARIES:
            return []
        if parent.type == "finally_clause":
            _check(parent)
            if child.type != "block" or children(parent) != [child]:
                raise _Uncertain
            return [("returnInFinally", parent)]
        child = parent
    raise _Uncertain


def inspect_exception(node, emit):
    """Inspect a single visited Java node. The caller owns the traversal."""
    if node.type not in _SITES:
        return
    try:
        _check(node)
        if node.type == "catch_clause":
            events = _catch(node)
        elif node.type == "throws":
            events = _types(node, "genericThrows")
        elif node.type == "throw_statement":
            events = _throw(node)
        else:
            events = _return(node)
    except _Uncertain:
        emit("uncertainException", node)
        return
    for kind, evidence in events:
        emit(kind, node, evidence)
