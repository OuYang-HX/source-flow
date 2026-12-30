"""Bounded ordinary Java string tokens (JLS 3.10.5 and 3.10.7)."""

from .decision_errors import Exhausted
from .guard_values import expect
from .java_literals import _ESCAPES

_OCTAL = "01234567"


def string_token(node) -> str:
    """Decode one ordinary literal without performing Unicode preprocessing."""
    if node.end_byte - node.start_byte > 1024:
        raise Exhausted("Java string literal exceeds source byte limit")
    expect(node.type == "string_literal" and not node.has_error,
           "expected a Java string literal")
    data = node.text
    expect(isinstance(data, bytes) and len(data) == node.end_byte - node.start_byte,
           "missing Java token source")
    try:
        raw = data.decode("utf-8")
    except UnicodeDecodeError:
        raw = ""
    expect(len(raw) >= 2 and raw[0] == raw[-1] == '"',
           "expected a quoted UTF-8 string")
    end = len(raw) - 1
    i = 1
    result = []
    while i < end:
        ch = raw[i]
        i += 1
        expect(ch not in '"\r\n', "expected ordinary string content")
        if ch != "\\":
            result.append(ch)
            continue
        expect(i < end, "incomplete Java escape")
        code = raw[i]
        i += 1
        if code in _ESCAPES:
            result.append(_ESCAPES[code])
            continue
        expect(code in _OCTAL, "unsupported Java string escape")
        # A leading 4..7 leaves a third octal digit in the string.
        start = i - 1
        stop = min(end, start + (3 if code in "0123" else 2))
        while i < stop and raw[i] in _OCTAL:
            i += 1
        result.append(chr(int(raw[start:i], 8)))
    return "".join(result)
