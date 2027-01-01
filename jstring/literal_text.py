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
    limit: int = -1
    kind: str = "replace"
    start: int = 0
    end: int | None = None


def _limit(node):
    expect(node.type in ("integer", "int_literal", "decimal_integer_literal", "number") and node.end_byte - node.start_byte <= 5, _SHAPE)
    raw = node.text
    expect(raw.isdigit() and (len(raw) == 1 or raw[:1] != b"0"), _SHAPE)
    return int(raw)


def go_import(root, package=b"strings"):
    """A regular standard-library import without competing aliases."""
    from .go_packages import standard_name
    expect(package in (b"strings", b"path"), _SHAPE)
    found = 0
    todo = [c for c in children(root) if c.type == "import_declaration"]
    while todo:
        entry = todo.pop()
        if entry.type != "import_spec":
            todo.extend(children(entry))
            continue
        path = entry.child_by_field_name("path").text
        alias = entry.child_by_field_name("name")
        if path[1:-1] == package and not alias:
            found += 1
        elif alias:
            expect(alias.text != package, _SHAPE)
        else:
            expect(standard_name(path[1:-1].decode()) != package.decode(), _SHAPE)
    expect(found == 1, "expected the standard Go " + package.decode() + " import")


def _slice(node, lang):
    if lang == "go":
        expect(not node.child_by_field_name("capacity") and sum(c.type == ":" for c in parts(node)) == 1,
               "expected a two-index string slice")
        receiver = node.child_by_field_name("operand")
        lo = node.child_by_field_name("start")
        hi = node.child_by_field_name("end")
    else:
        items = children(node)
        expect(len(items) == 2 and items[1].type == "slice" and len(parts(node)) == 4,
               "expected a single string slice")
        receiver = items[0]
        bounds = parts(items[1])
        expect(sum(c.type == ":" for c in bounds) == 1 and len(bounds) <= 3, "unsupported slice stride")
        lo = bounds[0] if bounds[0].type != ":" else None
        hi = bounds[-1] if bounds[-1].type != ":" else None
    return Operation((receiver,), kind="slice", start=_limit(lo) if lo else 0, end=_limit(hi) if hi else None)


_TRIM = {"java": {b"trim": "strip"},
         "go": {b"TrimSpace": "strip"},
         "python": {b"strip": "strip", b"lstrip": "left", b"rstrip": "right"},
         **dict.fromkeys(_JS, {b"trim": "strip", b"trimStart": "left", b"trimEnd": "right"})}


def plan(call, lang, bindings):
    """Leave direct calls to normal resolution. Keep only syntax in plans."""
    if call.type in ("subscript", "slice_expression"):
        return _slice(call, lang)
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
        expect(receiver.type == "identifier" and not bindings.declaration(receiver),
               "unverified Go text receiver")
        if receiver.text == b"path":
            from .go_path_ops import operation
            return Operation(args, kind=operation(method, args))
        expect(receiver.text == b"strings", "unverified Go strings receiver")
        if method in _TRIM[lang]:
            expect(len(args) == 1, _SHAPE)
            return Operation(args, kind=_TRIM[lang][method])
        if method == b"Replace":
            expect(len(args) == 4, _SHAPE)
            limit = _limit(args[-1])
            args = args[:-1]
        else:
            expect(method == b"ReplaceAll", _SHAPE)
    else:
        if method in _TRIM[lang]:
            expect(not args, _SHAPE)
            return Operation((receiver,), kind=_TRIM[lang][method])
        if (lang == "java" and method == b"substring") or (lang in _JS and method == b"slice"):
            expect(len(args) in (1, 2), _SHAPE)
            return Operation((receiver,), kind="slice", start=_limit(args[0]),
                             end=_limit(args[1]) if len(args) == 2 else None)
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


def _charge(paths, size):
    paths.expanded += size
    if size > _MAX_TEXT or paths.expanded > _MAX_TOTAL:
        raise Exhausted("text expansion limit exceeded")


_UNICODE_SPACE = ("\t\n\v\f\r \x85\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006"
                  "\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000")
_SPACE = {"go": _UNICODE_SPACE, "java": "".join(map(chr, range(33))),
          "python": _UNICODE_SPACE + "\x1c\x1d\x1e\x1f",
          **dict.fromkeys(_JS, _UNICODE_SPACE.replace("\x85", "\ufeff"))}


def _cut(lang, operation, text):
    if operation.kind != "slice":
        trim = {"strip": str.strip, "left": str.lstrip, "right": str.rstrip}[operation.kind]
        return trim(text, _SPACE[lang])
    start, end = operation.start, operation.end
    if lang == "python":
        return text[start:end]
    encoding, width = ("utf-8", 1) if lang == "go" else ("utf-16-le", 2)
    raw = text.encode(encoding)
    n = len(raw) // width
    end = n if end is None else end
    if lang in _JS:
        start, end = min(n, start), min(n, end)
        if start >= end:
            return ""
    expect(start <= end <= n, "invalid string bounds")
    try:
        return raw[start * width:end * width].decode(encoding)
    except UnicodeDecodeError:
        expect(False, "slice may split a Unicode character")


def _replace(paths, limit, source, old, new):
    expect(old, "empty search pattern is unsupported")
    if paths.lang in _JS:
        expect("$" not in new, "unverified substitution in a replacement string")
    paths.spend(1 + (len(source) + len(old) + len(new)) // 16)
    hits = source.count(old)
    if limit >= 0:
        hits = min(hits, limit)
    size = len(source) + hits * (len(new) - len(old))
    _charge(paths, size)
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
        if operation.kind == "replace":
            value = _replace(paths, operation.limit, *values)
        elif operation.kind.startswith("path-"):
            from .go_path_ops import evaluate
            value = evaluate(paths, operation.kind, values)
            if type(value) is str:
                _charge(paths, len(value))
            elif type(value) is tuple:
                _charge(paths, sum(map(len,value)))
        else:
            paths.spend(1 + len(values[0]) // 16)
            value = _cut(paths.lang, operation, values[0])
            _charge(paths, len(value))
        _merge(result, _constant(value, bits))
    return result
