"""Equality classes of local text reads over a complete Boolean input box.

A bit is one assignment to the parameters, in declaration order. Only a
partition of row numbers is released. Intermediate strings stay in the solver.
"""
from unicodedata import normalize

from .decision_errors import Exhausted
from .direct_calls import IndexLimit, Unresolved, parameters
from .guard_values import UnmodeledCondition, expect
from .guards import (_MAX_BLOCKS, _MAX_DEPTH, _MAX_EVIDENCE, _MAX_PARAMS, _MAX_STEPS,
                     _Paths, _constant, _merge, _strip)
from .predicates import parts
from .scalar import _JS, scalar
from .structure import SyntaxIndexExhausted, _walk, position

_TEXT = _JS | {"python", "java", "go"}
_MAX_TEXT = 1024
_MAX_TOTAL = 65_536
_OPERATORS = {"binary_expression", "binary_operator", "boolean_operator"}
_REJECT = {"with_statement", "global_statement", "nonlocal_statement", "yield", "yield_expression",
           "function_expression", "await", "await_expression", "named_expression", "class_definition"}


def _row_ids(bits):
    while bits:
        lowest = bits & -bits
        yield lowest.bit_length() - 1
        bits ^= lowest


def _split(values, active):
    yes, no = values.get((bool, True), 0), values.get((bool, False), 0)
    expect((yes | no) == active and not (yes & no)
           and all(sort is bool for sort, _ in values), "expected Boolean choice")
    return yes, no


def _prefix(ins, node, ir, multiple):
    """Return preceding arguments of a direct call, or None outside this selection."""
    action = ins.action
    if (ins.conditional or action.compound or action.value is None
            or action.kind not in {"return", "bind", "expr"}):
        return None
    expr = _strip(action.value)
    if expr == node:
        return ()
    # Never invoke the enclosing call or evaluate arguments following the selection.
    # The caller must account for the entire prefix before using the read.
    if expr.type not in {"method_invocation", "call_expression", "call"}:
        return None
    name = expr.child_by_field_name("function") or expr.child_by_field_name("name")
    args = expr.child_by_field_name("arguments")
    if not (name and name.type == "identifier" and args and parts(expr) == [name, args]):
        return None
    if ir.lang != "java":
        label = name.text.decode()
        if ir.lang == "python":
            if ir.bindings.declaration(name) is not None:
                return None  # includes a local written through a class-private spelling
            label = normalize("NFKC", label)
        if any(bound == label for _, bound, _, _ in ir.bindings.locals_in_order()):
            return None
    if multiple:
        if not args.start_byte < node.start_byte < node.end_byte < args.end_byte:
            return None
        from .direct_calls import arguments
        actuals = arguments(expr, ir.lang)
        for index, arg in enumerate(actuals):
            if _strip(arg) == node:
                return actuals[:index]
        return None
    arglist = [c for c in args.named_children if not c.is_extra]
    return () if len(arglist) == 1 and _strip(arglist[0]) == node else None


def _domain(flow, file, node, unit, *, expressions=False, composed=False, observe_argument=False,
            allow_exit=False, transforms=False, common_literals=False, argument_count=None):
    fn, lang = unit.node, unit.lang
    expect(lang in _TEXT and (expressions or node.type == "identifier") and len(file) <= 1024
           and fn.type in {"method_declaration", "function_declaration", "function_definition"}
           and not fn.has_error, "expected a local read in an ordinary text function")
    if fn.descendant_count > 4096 or fn.end_byte - fn.start_byte > 262144:
        raise Exhausted("text choice function limit exceeded")
    if lang == "java":
        expect(b"\\u" not in fn.text, "unverified Java Unicode escape")
    if lang == "python":
        from .units_of_text import _encoding
        root = flow.ev.root_of(file)
        if root.end_byte > 262144:
            raise Exhausted("Python encoding check limit exceeded")
        expect(_encoding(flow, root), "expected a UTF-8 source")
    for item, scope in _walk(fn, 4096):
        expect(scope == fn and item.type not in _REJECT, "expected isolated primitive locals")
        if item.type == "identifier":
            expect(item.end_byte - item.start_byte <= 256 and b"\\" not in item.text,
                   "unsupported identifier spelling")
            if lang in _JS:
                expect(item.text not in {b"arguments", b"eval"}, "unverified parameter alias")
    ir = unit.ir
    if ir.exhausted or len(ir.code) > _MAX_BLOCKS or len(ir.slots) > 64 or len(ir.params) > _MAX_PARAMS:
        raise Exhausted("text choice instruction or parameter limit exceeded")
    formals = parameters(fn, lang)
    if lang == "go":
        from .go_text_choices import check
        check(flow, file, fn, node, ir.bindings, composed=composed, observe_argument=observe_argument,
              allow_exit=allow_exit, transforms=transforms, common_literals=common_literals, argument_count=argument_count)
    expect(not ir.reasons and len(formals) == len(ir.params), "incomplete local instructions")
    return formals


class _TextPaths(_Paths):
    expanded = 0
    multiple = False
    common_literals = False

    def spend(self, amount=1):
        if amount > self.remaining:
            raise Exhausted("text choice work limit exceeded")
        self.remaining -= amount

    def note(self, role, node):
        if len(self.proof) >= _MAX_EVIDENCE and (role, node) not in self.proof:
            raise Exhausted("text choice evidence limit exceeded")
        super().note(role, node)

    def store(self, ins, env, active):
        expect(not ins.action.compound and ins.action.kind in {"bind", "invalidate"},
               "expected a plain assignment")
        if self.lang == "java" and (slot := ins.slot) is not None and slot not in self.hints:
            parent = slot.parent
            if parent.type == "variable_declarator":
                typ = parent.parent.child_by_field_name("type")
                if (typ and typ.text in {b"String", b"java.lang.String"}
                        and not parent.child_by_field_name("dimensions")):
                    self.hints[slot] = "infer"
        if self.lang == "go" and (slot := ins.slot) is not None and slot.parent.type == "var_spec":
            hint = slot.parent.child_by_field_name("type")
            if hint and hint.text == b"string":
                self.hints[slot] = "infer"
        super().store(ins, env, active)

    def _test(self, node, env, active, depth):
        self.note("choice", node)
        return _split(self.evaluate(node, env, active, depth), active)

    def _branch(self, code, env, active):
        expect(len(code) == 1 and code[0].action.kind == "test", "unexpected branch instruction")
        return self._test(code[0].action.value, env, active, 0)

    def _plus(self, left, right):
        self.spend(len(left) * len(right))
        out = {}
        for (a, x), first in left.items():
            for (b, y), second in right.items():
                if both := first & second:
                    expect(a is str and b is str, "expected text concatenation without conversions")
                    size = len(x) + len(y)
                    self.expanded += size
                    if size > _MAX_TEXT or self.expanded > _MAX_TOTAL:
                        raise Exhausted("text expansion limit exceeded")
                    _merge(out, _constant(x + y, both))
        return out

    def evaluate(self, node, env, active, depth=0):
        if not active:
            return {}
        expect(node is not None, "missing local expression")
        # Escapes are grammar children of a string, not separate operands.
        # A complete literal is scanned once under its own byte/text caps.
        leaf = self.common_literals and node.type in ("string_literal","string","interpreted_string_literal")
        if depth > _MAX_DEPTH or not leaf and node.child_count > 16:
            raise Exhausted("text choice expression limit exceeded")
        node = _strip(node)
        k = node.type
        if k in {"identifier", "true", "false", "boolean_literal"}:
            return super().evaluate(node, env, active, depth)
        self.spend()
        if k in {"string_literal", "string"} or self.lang == "go" and k == "interpreted_string_literal":
            self.note("text literal", node)
            if node.end_byte - node.start_byte > 4 * _MAX_TEXT + 2:
                raise Exhausted("text literal byte limit exceeded")
            if node not in self.literals:
                if len(node.text.decode("utf-8")) > _MAX_TEXT + 2:
                    raise Exhausted("text literal length limit exceeded")
                if self.common_literals and node.text.startswith(b'"'):
                    from .text_spelling import decode
                    self.literals[node] = decode(node.text.decode(),self.lang)
                else:
                    token = scalar(node, self.lang)
                    expect(token["complete"] and token["kind"] == "string", "expected a plain text literal")
                    self.literals[node] = token["value"]
            return _constant(self.literals[node], active)
        if k in {"ternary_expression", "conditional_expression"}:
            options = [c for c in node.named_children if not c.is_extra]
            expect(len(options) == 3, "ambiguous conditional expression")
            if self.lang == "python":
                yes, condition, no = options
            else:
                condition, yes, no = options
            t, f = self._test(condition, env, active, depth + 1)
            return _merge(self.evaluate(yes, env, t, depth + 1),
                          self.evaluate(no, env, f, depth + 1))
        pieces = parts(node)
        if k in {"unary_expression", "not_operator"}:
            expect(len(pieces) == 2 and pieces[0].type in {"!", "not"}, "expected Boolean negation")
            t, f = self._test(pieces[1], env, active, depth + 1)
            return _merge(_constant(False, t), _constant(True, f))
        expect(k in _OPERATORS and len(pieces) == 3, "unsupported text choice expression")
        lhs, symbol, rhs = pieces
        if symbol.type == "+":
            return self._plus(self.evaluate(lhs, env, active, depth + 1),
                              self.evaluate(rhs, env, active, depth + 1))
        expect(symbol.type in {"and", "&&", "or", "||"}, "expected Boolean conjunction or disjunction")
        first, second = self._test(lhs, env, active, depth + 1)
        and_op = symbol.type in {"and", "&&"}
        take, skip = (first, second) if and_op else (second, first)
        t, f = self._test(rhs, env, take, depth + 1)
        return _merge(_constant(not and_op, skip), _merge(_constant(True, t), _constant(False, f)))

    def preceding(self, node, env, active):
        self.note("preceding argument", node)
        literal = _strip(node)
        if literal.type in {"integer", "decimal_integer_literal", "number"}:
            # A small decimal token cannot mutate the selected value. Avoid
            # coercions, integer parsing and any change of the result domain.
            expect(literal.end_byte - literal.start_byte <= 9 and literal.text.isdigit()
                   and not (len(literal.text) > 1 and literal.text.startswith(b"0")),
                   "expected a simple decimal argument")
            self.spend()
            return
        self.evaluate(node, env, active)

    def choices(self, node, formals):
        universe, initial = self.signature()
        sites = [(i, j, prefix) for i, code in enumerate(self.ir.code)
                 for j, ins in enumerate(code)
                 if (prefix := _prefix(ins, node, self.ir, self.multiple)) is not None]
        expect(len(sites) == 1, "select a whole text expression or direct positional argument"
               if self.multiple else "select a whole local read or a sole direct argument")
        target, offset, prefix = sites[0]
        self.note("selected read", node)
        reached = exited = 0
        results = {}
        for active, env in self.arrivals(target, universe, initial):
            expect(not (active & (exited | reached)), "overlapping Boolean arrivals")
            if env is None:
                exited |= active
                continue
            for ins in self.ir.code[target][:offset]:
                self.spend()
                self.store(ins, env, active)
            for actual in prefix:
                self.preceding(actual, env, active)
            for (sort, value), bits in self.evaluate(node, env, active).items():
                expect(sort is str and not bits & reached and bits & active == bits,
                       "expected one text value for each arriving input")
                reached |= bits
                results[value] = results.get(value, 0) | bits
        expect((reached | exited) == universe, "incomplete Boolean partition")
        groups = sorted(list(_row_ids(mask)) for mask in results.values())
        comparison = "unreachable" if not groups else "fixed" if len(groups) == 1 else "varies"
        classes = [None] * self.worlds
        for index, rows in enumerate(groups):
            for row in rows:
                classes[row] = index
        axes = []
        for j, slot in enumerate(formals):
            step = 1 << j
            reach = change = False
            for row, left in enumerate(classes):
                if not row & step:
                    right = classes[row | step]
                    reach |= (left is None) != (right is None)
                    change |= left is not None and right is not None and left != right
            axes.append(dict(**position(slot), changesValue=change, changesReach=reach))
        self.text_rows = results
        return dict(parameters=axes, inputs=self.worlds, comparison=comparison,
                    groups=groups, excluded=list(_row_ids(exited)), evidence=list(self.proof.values()),
                    steps=_MAX_STEPS - self.remaining)


def unknown(reason=None):
    return dict(kind="argument-sources", scope="boolean-text", indexUsed=False,
                complete=False, status="unsupported", comparison="unknown", inputs=None,
                groups=[], excluded=[], parameters=[], evidence=[], steps=None, reasons=[] if not reason else [reason],
                assumptions=["valid source, ordinary primitive Boolean and text operations",
                             "all Boolean input vectors, parameter zero is the low bit",
                             "normal evaluation to the read, no dynamic or indirect effects",
                             "direct callee names resolve normally before argument evaluation",
                             "comparison only among rows reaching this read"])


def describe(flow, file, node, unit):
    data = unknown()
    try:
        formals = _domain(flow, file, node, unit)
        query = _TextPaths(file, unit, flow)
        report = query.choices(node, formals)
    except (Exhausted, IndexLimit, SyntaxIndexExhausted, RecursionError) as exc:
        data.update(status="exhausted", reasons=[str(exc) or "text choice nesting limit exceeded"])
    except (UnmodeledCondition, Unresolved) as exc:
        data.update(reasons=[str(exc)])
    else:
        data.update(complete=True, status="solved", **report)
    return data
