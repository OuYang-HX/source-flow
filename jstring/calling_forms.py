"""Syntactic preconditions for counting calls, without evaluating source."""
from __future__ import annotations

import re

from tree_sitter import Node


class Unsupported(ValueError):
    """Outside the recognized calling forms."""


def python_formal(param: Node) -> tuple[Node, bool, str | None]:
    """The caller still checks isolated function scope, names and duplicates."""
    if isinstance(param, Node) and not param.has_error and not param.is_missing:
        if param.type == "identifier":
            return param, True, None
        if param.type == "typed_parameter" and param.child_count == 3:
            name, colon, annotation = param.children
            if (name.type == "identifier" and colon.type == ":"
                    and annotation == param.child_by_field_name("type")
                    and annotation.type == "type" and annotation.child_count == 1):
                kind = annotation.children[0]
                # No attributes, subscriptions, calls, strings or compound types.
                # A bare name is resolved outside the function's parameter scope.
                if kind.type == "identifier" and re.fullmatch(
                        rb"[A-Za-z_][A-Za-z_0-9]{0,127}", kind.text):
                    return name, kind.text == b"bool", (
                        "Python annotation names resolve without side effects "
                        "and bool denotes the built-in type")
                if kind.type == "none":
                    return name, False, None
    raise Unsupported("unsupported Python parameter")


_INCLUDE = re.compile(rb"#[ \t]*include[ \t]*<stdbool\.h>\r?\n")
_MACROS = {b"bool", b"true", b"false", b"__bool_true_false_are_defined"}


def c_environment(data: bytes, root: Node) -> str | None:
    """Check the complete C snapshot before skipping a top-level include.

    The caller supplies the matching C parse and checks ordinary declarations.
    Preserve the original byte exclusions even in comments and literals.
    """
    if (not isinstance(data, bytes) or len(data) > 262144
            or any(token in data for token in (b"%:", b"??", b"\\", b"\0"))
            or not isinstance(root, Node) or root.type != "translation_unit"
            or root.has_error or root.descendant_count > 4096
            or root.end_byte != len(data) or root.text != data[root.start_byte:]):
        raise Unsupported("unsupported preprocessing")
    if b"#" not in data:
        return None
    # Only one physical directive, before any declaration. No alternate
    # spellings, line splices, local headers, flags or conditional includes.
    item = next((n for n in root.named_children if n.type != "comment"), None)
    if (data.count(b"#") != 1 or item is None or item.type != "preproc_include"
            or not _INCLUDE.fullmatch(item.text)
            or data[data.rfind(b"\n", 0, item.start_byte) + 1:item.start_byte].strip(b" \t")):
        raise Unsupported("expected a single leading <stdbool.h> include")
    # Standard macros are fine as types/literals, never as declaration or
    # callback names. Traverse iteratively within the file's syntax budget.
    stack = [root]
    while stack:
        part = stack.pop()
        if part.type.endswith("identifier") and part.text in _MACROS:
            raise Unsupported("identifier conflicts with <stdbool.h>")
        stack.extend(part.named_children)
    return ("standard C <stdbool.h> with ordinary Boolean definitions "
            "and no other macro substitutions affecting the source")
