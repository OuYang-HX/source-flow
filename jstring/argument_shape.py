"""Local ECMAScript syntax guards for arity's existing module walk.

Only reject unambiguous errors. No additional tree traversal, type check,
strict-mode inference, numeric conversion or general early-error analysis.
"""
from __future__ import annotations

import re

from .direct_calls import _require


def _bad_separator(digits):
    return re.compile(rb"(?<![" + digits + rb"])_|_(?![" + digits + rb"])")


_DECIMAL = _bad_separator(b"0-9")
_PREFIXED = {b"0b": _bad_separator(b"01"), b"0o": _bad_separator(b"0-7"), b"0x": _bad_separator(b"0-9a-fA-F")}
_LEADING = re.compile(rb"0[0-9]*_")


def _numeric(raw: bytes) -> bool:
    """Check only separator placement and leading zeros of decimal BigInts."""
    if raw.startswith(b"0") and raw.endswith(b"n") and raw[1:2].isdigit():
        return False
    if b"_" not in raw:
        return True
    # The integer part of a leading-zero decimal or legacy octal cannot
    # have separators. Its fraction or exponent may have digit separators.
    if _LEADING.match(raw):
        return False
    return _PREFIXED.get(raw[:2].lower(), _DECIMAL).search(raw) is None


def check_item(item) -> None:
    """Check one named node already visited in an ordinary script module."""
    kind = item.type
    if kind in {"arguments", "formal_parameters"}:
        # The grammar accepts empty and trailing-comma lists. An elision
        # *inside* an array belongs to that array and never reaches here.
        waiting = True
        for part in item.children:
            if part.is_extra or part.type in {"(", ")"}:
                continue
            if part.type == ",":
                _require(not waiting, "missing item before argument or parameter separator")
                waiting = True
            else:
                waiting = False
    elif kind == "number" and item.end_byte - item.start_byte >= 3:
        _require(_numeric(item.text), "invalid script numeric spelling")
    elif kind == "variable_declarator" and item.parent.type == "lexical_declaration":
        name = item.child_by_field_name("name")
        if name and name.type == "identifier":
            _require(name.text != b"let", "invalid lexical binding name")
