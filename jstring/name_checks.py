"""Shared lexical checks for plain bindings, independent of event analysis."""
import re

from .event_order import _Unknown

_TS = {"typescript", "tsx", "arkts"}
_ECMA = _TS | {"javascript"}


def _check(test, reason):
    if not test:
        raise _Unknown(reason)


def _name(node):
    _check(node and node.type == "identifier" and node.end_byte - node.start_byte <= 128
           and re.fullmatch(rb"[A-Za-z_][A-Za-z_0-9]*", node.text), "expected a simple local identifier")
    return node.text
