"""Compare normal scalar returns on the entire finite Boolean input domain."""
from .argument_dependency import _returned
from .argument_sources import _LANGUAGES
from .decision_errors import Exhausted, Unsupported
from .direct_calls import parameters
from .guard_values import DYNAMIC, UnmodeledCondition, expect
from .guards import _MAX_BLOCKS, _MAX_EVIDENCE, _MAX_PARAMS, _Paths, _constant, _merge
from .input_influence import _compare, _finish, _inputs
from .predicates import declared
from .scalar import _JS
from .structure import _walk, position
from .text_choices import _row_ids


class _Returns(_Paths):
    def spend(self, amount=1):
        if amount > self.remaining:
            raise Exhausted("finite return work limit exceeded")
        self.remaining -= amount

    def note(self, role, node):
        if len(self.proof) >= _MAX_EVIDENCE and (role, node) not in self.proof:
            raise Exhausted("finite return evidence limit exceeded")
        super().note(role, node)

    def combine(self, a, op, b):
        if op not in ("&", "|", "^") or self.lang not in ("java", "rust", "python"):
            return super().combine(a, op, b)
        self.spend(len(a) * len(b))
        out = {}
        for (ta, x), first in a.items():
            for (tb, y), second in b.items():
                if common := first & second:
                    expect(ta is tb is bool, "expected Boolean operands")
                    result = x & y if op == "&" else x | y if op == "|" else x ^ y
                    _merge(out, _constant(result, common))
        return out


def _validate(paths, node):
    unit, lang, ir = paths.unit, paths.lang, paths.ir
    fn = unit.node
    if (lang not in _LANGUAGES or fn.has_error or fn.type not in
            ("method_declaration", "function_declaration", "function_definition", "function_item")):
        raise Unsupported("expected a named ordinary procedure")
    if (ir.exhausted or len(ir.blocks) > _MAX_BLOCKS or fn.descendant_count > 4096
            or fn.end_byte - fn.start_byte > 262144 or len(ir.slots) > 64 or len(ir.params) > _MAX_PARAMS):
        raise Exhausted("finite return procedure limit exceeded")
    if node != fn:
        _returned(node, lang)
    if lang == "java":
        expect(b"\\u" not in fn.text, "unverified Unicode escape")
    if lang == "python":
        from .units_of_text import _encoding
        expect(_encoding(paths.flow, paths.flow.ev.root_of(paths.file)), "expected a UTF-8 source")
    expect(not any(child.type == "async" for child in fn.children), "unsupported asynchronous return")
    for part, owner in _walk(fn, 4096):
        expect(owner == fn and part.type not in {"yield", "yield_expression", "await", "with_statement",
                    "global_statement", "nonlocal_statement", "named_expression", "async_modifier"},
               "unexpected return scope or effect")
        if lang in _JS and part.type == "identifier":
            expect(part.text not in (b"arguments", b"eval") and b"\\" not in part.text,
                   "unverified parameter alias")
    if lang == "rust":
        expect(not any(c.type == "function_modifiers" and b"async" in c.text for c in fn.children),
               "unsupported asynchronous return")
    return parameters(fn, lang)


def _convert(value, lang, hint):
    expect(type(value) in (bool, int), "expected Boolean or small integer result")
    if lang in DYNAMIC:
        return type(value), value
    if lang in ("c", "cpp"):
        return (bool, bool(value)) if hint == "boolean" else (int, int(value))
    expect(type(value) is (bool if hint == "boolean" else int), "mismatched result type")
    return type(value), value


def _tail(ir, fn):
    # The Rust grammar distinguishes a bare tail from an expression_statement
    # (including a semicolon). Demand the very same single terminal IR action.
    body = fn.child_by_field_name("body")
    items = [n for n in body.named_children if not n.is_extra] if body else []
    if items and items[-1].type != "expression_statement":
        for i, n in enumerate(ir.nodes):
            if (n == items[-1] and ir.blocks[i]["kind"] == "statement" and len(ir.code[i]) == 1
                    and ir.code[i][0].action.kind == "expr" and ir.code[i][0].action.value == n
                    and ir.succ[i] == [(1, "next")]):
                return i
    return None


def _observe(paths, node, contract):
    formals = _validate(paths, node)
    size = len(formals)
    selected = _inputs(size, contract["mask"])
    universe, env = paths.signature()
    ir, fn = paths.ir, paths.unit.node
    hint = declared(fn, paths.lang, result=True, c_bool=paths.c_bool)
    expect(hint in ("dynamic", "boolean", "integer"), "unsupported result declaration")
    single = node != fn
    if single:
        expect(any(n == node and ir.blocks[i]["kind"] == "return" for i, n in enumerate(ir.nodes)),
               "expected a return block in the selected procedure")
    tail = _tail(ir, fn) if paths.lang == "rust" else None
    visits = [None] * paths.worlds
    seen = 0
    for i, active, current in paths.stops(tail, universe, env):
        expect(not seen & active, "overlapping return paths")
        seen |= active
        expect(i == tail or ir.blocks[i]["kind"] == "return", "unmodelled function fallthrough")
        statement = ir.nodes[i]
        if single and statement != node:
            continue
        expr = statement if i == tail else _returned(statement, paths.lang)[0]
        paths.note("observed return", statement)
        result = paths.evaluate(expr, current, active)
        assigned = 0
        for (_, value), bits in result.items():
            expect(not assigned & bits, "ambiguous return")
            assigned |= bits
            observation = _convert(value, paths.lang, hint)
            for row in _row_ids(bits):
                visits[row] = observation
        expect(assigned == active, "incomplete return")
    expect(seen == universe, "missing inputs at return")
    base = dict(assumptions=[*paths.assumptions, "all formal inputs are Boolean, primitive operations only",
                             "normal returns, observing Boolean or small integer values"],
                evidence=[*paths.proof.values(), *(dict(file=paths.file, role="parameter", index=i, **position(p))
                                                  for i, p in enumerate(formals))])
    answer = _finish(contract, base, selected, "parameters", (2,) * size,
                     *_compare(visits, size, contract["mask"]))
    answer["scope"] = "single-return" if single else "procedure"
    return answer


def describe(flow, file, node, unit, contract):
    try:
        return _observe(_Returns(file, unit, flow), node, contract)
    except UnmodeledCondition as exc:
        raise Unsupported(str(exc)) from None
