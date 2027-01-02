"""Go syntax and static primitive checks for the shared helper evaluator."""
from .decision_errors import Exhausted
from .direct_calls import arguments, parameters
from .guard_values import expect
from .guards import _MAX_DEPTH, _strip
from .model import children
from .predicates import declared
from .structure import _walk
from .ticket_returns import _binding, _one

_SHAPE = "expected plain Go Boolean or string declarations"
_TYPES = {"boolean": bool, "string": str}


def _type(node, *, result=False):
    sort = declared(node, "go", result=result)
    expect(sort in _TYPES, _SHAPE)
    return _TYPES[sort]


def body(target, statement=None):
    """Peel the statement and expression lists specific to the Go grammar."""
    fn = target.unit
    if statement is None:
        statement = _one(_one(fn.child_by_field_name("body")))
    expect(statement.type == "return_statement", "expected a single Go return")
    return _one(_one(statement)), [_type(p) for p in target.params], _type(fn, result=True)


def _terminal(tail, selected):
    # Only a direct argument of the final call is read without invoking it.
    expr = _strip(_one(tail))
    if expr.type == "call_expression":
        args = expr.child_by_field_name("arguments")
        if args and any(_strip(arg) == selected for arg in children(args)):
            return expr
    return None


def prepare_entry(paths, node):
    fn = paths.unit.node
    paths.spend(fn.descendant_count)
    tail = children(_one(fn.child_by_field_name("body")))[-1]
    terminal = _terminal(tail, node)
    for item, _ in _walk(fn, 4096):
        if item.type == "call_expression" and item != terminal:
            # Include short-circuited calls. prepare owns recursion detection,
            # work limits and the cache used again by the row evaluator.
            paths.prepare(item, paths.unit, (fn,))


_RESERVED = frozenset(b"""
    bool byte complex64 complex128 error float32 float64 int int8 int16 int32 int64 rune
    string uint uint8 uint16 uint32 uint64 uintptr any comparable true false iota nil
    append cap clear close complex copy delete imag len make max min new panic print
    println real recover init _
""".split())


def check_types(flow, file, fn, selected, bindings, imports, tail, *, observe_argument=False, allow_exit=False, transforms=False, argument_count=None):
    """Reject mismatches even on excluded rows and skipped Boolean operands."""
    name = fn.child_by_field_name("name")
    index = flow.resolver._index("go")
    expect(not bindings.issues and name.text not in imports
           and index.lookup(file, name) == (file, fn), "uncertain Go declaration")
    slots = {p: _type(p) for p in parameters(fn, "go")}
    result = _type(fn, result=True) if fn.child_by_field_name("result") else None
    terminal = _terminal(tail, selected)

    def expression(expr, depth=0):
        if depth > _MAX_DEPTH:
            raise Exhausted("Go text expression limit exceeded")
        expr = _strip(expr)
        kind = expr.type
        if kind == "identifier":
            slot = bindings.declaration(expr)
            expect(slot in slots, _SHAPE)
            return slots[slot]
        if kind in {"true", "false"}:
            return bool
        if kind == "interpreted_string_literal":
            return str
        if kind in {"unary_expression", "binary_expression"}:
            # The shared syntax pass has restricted operators to !, &&, ||, +.
            sort = str if expr.child_by_field_name("operator").type == "+" else bool
            expect(all(expression(c, depth + 1) is sort for c in children(expr)), _SHAPE)
            return sort
        if transforms and kind == "slice_expression":
            from .literal_text import plan
            op = plan(expr, "go", bindings)
            expect(expression(op.arguments[0], depth + 1) is str, _SHAPE)
            return str
        expect(kind == "call_expression", _SHAPE)
        callee = expr.child_by_field_name("function")
        if transforms and callee and callee.type == "selector_expression":
            from .literal_text import plan
            op = plan(expr, "go", bindings)
            expect(op and all(expression(arg, depth + 1) is str for arg in op.arguments), _SHAPE)
            if op.kind == "path-split":
                return (str, str)
            return bool if op.kind == "path-absolute" else str
        expect(callee and callee.type == "identifier" and callee.text not in imports
               and not bindings.declaration(callee), "uncertain Go callee")
        if observe_argument and expr == terminal and index.absent_go_name(file, callee):
            # The selected value is observed before transfer of control.
            # Only a single unqualified, otherwise unbound destination may
            # be supplied by the rest of the package. Never assume its return.
            args = arguments(expr, "go")
            if argument_count is None:
                expect(callee.text not in _RESERVED and len(args) == 1 and _strip(args[0]) == selected
                       and expression(args[0], depth + 1) is str, "expected a single Go text argument")
            else:
                expect(callee.text not in _RESERVED and 2 <= argument_count == len(args) <= 8
                       and _strip(args[0]) == selected and all(expression(arg, depth+1) is str for arg in args),
                       "expected a positional Go text tuple")
            return None
        target = flow.resolver.resolve(file, expr)
        expect(target.file == file and target.unit.type == "function_declaration"
               and target.unit.parent == fn.parent, "expected a same-file Go function")
        for slot, arg in zip(target.params, target.arguments, strict=True):
            _binding(slot.text, "go")
            expect(slot.text not in {b"bool", b"string", b"true", b"false", b"nil"}
                   and expression(arg, depth + 1) is _type(slot), _SHAPE)
        if expr == terminal and not target.unit.child_by_field_name("result"):
            return None
        return _type(target.unit, result=True)

    for item, _ in _walk(fn, 4096):
        kind = item.type
        get = item.child_by_field_name
        if kind == "identifier":
            _binding(item.text, "go")
        elif kind == "var_spec":
            slot = get("name")
            hint = _type(slot) if get("type") else None
            value = expression(get("value")) if get("value") else hint
            expect(value in (str,bool) and (not hint or value is hint), _SHAPE)
            slots[slot] = value
        elif kind in {"short_var_declaration", "assignment_statement"}:
            if item in getattr(bindings,"groups",{}):
                from .go_parallel import check
                check(item, bindings, slots, expression)
                continue
            left = _one(get("left"))
            value = expression(get("right"))
            expect(value in (str,bool), _SHAPE)
            if kind == "short_var_declaration":
                slots[left] = value
            else:
                expect(slots.get(bindings.declaration(left)) is value, _SHAPE)
        elif kind == "if_statement":
            expect(expression(get("condition")) is bool, _SHAPE)
        elif kind == "return_statement":
            if allow_exit and result is None and terminal is not None:
                # A bare return ends this path before observing the final argument.
                expect(not children(item), _SHAPE)
            else:
                expect(result and expression(_one(item)) is result, _SHAPE)
        elif kind == "expression_statement":
            expect(item == tail and terminal is not None and result is None, _SHAPE)
            expression(terminal)
