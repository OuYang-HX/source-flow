"""Scalar operations of Go's slash-only path package over finite primitive text."""
from .decision_errors import Exhausted
from .guard_values import expect
from .word_hierarchy import reduce_name

_OPERATIONS = {b"Clean":"path-clean", b"Join":"path-join", b"Dir":"path-dir",
               b"Base":"path-base", b"Ext":"path-ext", b"IsAbs":"path-absolute", b"Split":"path-split"}


def operation(name, args):
    op = _OPERATIONS.get(name)
    expect(op and (len(args)<=8 if op=="path-join" else len(args)==1),
           "unsupported Go path operation or arity")
    return op


def evaluate(paths, op, values):
    size = sum(map(len, values))
    paths.spend(1 + len(values) + size//8)
    expect(all("\0" not in s for s in values), "expected ordinary Go label text")
    if op == "path-join":
        items = [s for s in values if s]
        if not items:
            return ""
        if size+len(items)-1 > 4096:
            raise Exhausted("joined Go path length limit exceeded")
        return reduce_name("/".join(items),"slash").clean
    value, = values
    if op == "path-absolute":
        return value.startswith("/")
    if op == "path-split":
        cut = value.rfind("/")+1
        return value[:cut],value[cut:]
    if op == "path-base":
        if not value:
            return "."
        return value.rstrip("/").rpartition("/")[2] or "/"
    if op == "path-ext":
        tail = value.rpartition("/")[2]
        dot = tail.rfind(".")
        return tail[dot:] if dot >= 0 else ""
    if op == "path-dir":
        value = value[:value.rfind("/")+1]
    else:
        expect(op=="path-clean", "unexpected Go path operation")
    return reduce_name(value,"slash").clean
