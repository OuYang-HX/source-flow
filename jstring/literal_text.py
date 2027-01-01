"""Opt-in string operations on finite, correlated text rows. No runtime calls."""
from dataclasses import dataclass

from .decision_errors import Exhausted
from .direct_calls import arguments
from .guard_values import expect
from .guards import _constant, _merge
from .model import children
from .predicates import parts
from .scalar import _JS
from .text_choices import _MAX_TEXT, _MAX_TOTAL

_SHAPE = "expected a supported literal text operation"


@dataclass(frozen=True)
class Operation:
    arguments: tuple
    limit: int


def _limit(node):
    expect(node.type in ("integer", "int_literal") and node.end_byte - node.start_byte <= 5, _SHAPE)
    raw = node.text
    expect(raw.isdigit() and (len(raw) == 1 or raw[:1] != b"0"), _SHAPE)
    return int(raw)


def go_import(root):
    """A regular standard-library import without competing aliases."""
    from .go_packages import standard_name
    found = 0
    todo = [c for c in children(root) if c.type == "import_declaration"]
    while todo:
        entry = todo.pop()
        if entry.type != "import_spec":
            todo.extend(children(entry))
            continue
        path = entry.child_by_field_name("path").text
        alias = entry.child_by_field_name("name")
        if path in (b'"strings"', b"\x60strings\x60") and not alias:
            found += 1
        elif alias:
            expect(alias.text != b"strings", _SHAPE)
        else:
            expect(standard_name(path[1:-1].decode()) != "strings", _SHAPE)
    expect(found == 1, "expected the standard Go strings import")


def plan(call, lang, bindings):
    """Leave direct calls to normal resolution. Keep only syntax in plans."""
    fn = call.child_by_field_name("function")
    if lang == "java":
        receiver = call.child_by_field_name("object")
        if not receiver:
            return None
        name = call.child_by_field_name("name")
        expect(children(call) == [receiver, name, call.child_by_field_name("arguments")], _SHAPE)
    else:
        if not fn or fn.type == "identifier":
            return None
        expected = {"go": "selector_expression", "python": "attribute"}.get(lang, "member_expression")
        expect(fn.type == expected, _SHAPE)
        items = parts(fn)
        expect(len(items) == 3 and items[1].type == ".", _SHAPE)
        receiver, _, name = items
    args = arguments(call, lang)
    method = name.text
    limit = -1
    if lang == "go":
        expect(receiver.type == "identifier" and receiver.text == b"strings"
               and not bindings.declaration(receiver), "unverified Go strings receiver")
        if method == b"Replace":
            expect(len(args) == 4, _SHAPE)
            limit = _limit(args[-1])
            args = args[:-1]
        else:
            expect(method == b"ReplaceAll", _SHAPE)
    else:
        if lang in _JS:
            expect(method in (b"replace", b"replaceAll"), _SHAPE)
            limit = 1 if method == b"replace" else -1
        else:
            expect(lang in ("python", "java") and method == b"replace", _SHAPE)
            if lang == "python" and len(args) == 3:
                limit = _limit(args[-1])
                args = args[:-1]
        args = (receiver, *args)
    expect(len(args) == 3, _SHAPE)
    return Operation(args, limit)


def _replace(paths, limit, source, old, new):
    expect(old, "empty search pattern is unsupported")
    if paths.lang in _JS:
        expect("$" not in new, "unverified substitution in a replacement string")
    paths.spend(1 + (len(source) + len(old) + len(new)) // 16)
    hits = source.count(old)
    if limit >= 0:
        hits = min(hits, limit)
    size = len(source) + hits * (len(new) - len(old))
    paths.expanded += size
    if size > _MAX_TEXT or paths.expanded > _MAX_TOTAL:
        raise Exhausted("text expansion limit exceeded")
    return source.replace(old, new, limit)


def apply(paths, call, operation, env, active, depth):
    paths.note("literal transformation", call)
    # Refine the same input rows after each operand. Never combine values
    # belonging to disjoint rows or cache a value by the callee's syntax.
    rows = [((), active)]
    for arg in operation.arguments:
        values = paths.evaluate(arg, env, active, depth + 1)
        expect(values and all(t is str for t, _ in values), "expected primitive string operands")
        paths.spend(len(rows) * len(values))
        rows = [((*prefix, x), bits & mask) for prefix, bits in rows
                for (_, x), mask in values.items() if bits & mask]
    result = {}
    for values, bits in rows:
        _merge(result, _constant(_replace(paths, operation.limit, *values), bits))
    return result
