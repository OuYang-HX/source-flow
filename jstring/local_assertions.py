"""Two finite assertion modes at one selected Java or Python source position.

The local environment is private to an acyclic function. Only verified
literal strings, small signed int operations, and Boolean inputs are modeled.
"""
from types import SimpleNamespace

from . import assertion_paths as paths
from .control import ControlFlow
from .decision_errors import Exhausted
from .direct_calls import Unresolved, parameters
from .guards import _Paths, _constant, _merge, _strip
from .guard_values import UnmodeledCondition, expect
from .ir import Instructions
from .model import children
from .predicates import declared, parts
from .scalar import scalar
from .structure import enclosing, position


def _bound(ok, description):
    if not ok:
        raise Exhausted(description)


class _Scalars(_Paths):
    """Carry sets of input rows for each distinct typed value."""

    def spend(self, amount=1):
        _bound(self.remaining >= amount, "finite condition work limit exceeded")
        self.remaining -= amount

    def note(self, role, node):
        from .guards import _MAX_EVIDENCE
        _bound((role, node) in self.proof or len(self.proof) < _MAX_EVIDENCE, "condition evidence limit exceeded")
        super().note(role, node)

    def evaluate(self, node, env, active, depth=0):
        if not active:
            return {}
        _bound(depth <= 32, "local expression depth limit exceeded")
        atom = _strip(node)
        if self.lang == "java":
            if atom.type == "null_literal":
                self.spend()
                return _constant(None, active)
            if atom.type == "string_literal":
                self.spend()
                if atom not in self.literals:
                    _bound(atom.end_byte - atom.start_byte <= 1024, "string literal limit exceeded")
                    value = scalar(atom, self.lang)
                    expect(value["complete"] and value["kind"] == "string", "unsupported literal encoding")
                    self.literals[atom] = value["value"]
                return _constant(self.literals[atom], active)
            if atom.type == "method_invocation":
                self.spend()
                obj = atom.child_by_field_name("object")
                name = atom.child_by_field_name("name")
                args = atom.child_by_field_name("arguments")
                expect(obj and name and args and children(atom) == [obj, name, args] and not children(args)
                       and name.text in {b"length", b"isEmpty"}, "expected a local String observation")
                values = self.evaluate(obj, env, active, depth + 1)
                self.spend(len(values))
                answer = {}
                for (sort, text), mask in values.items():
                    expect(sort is str, "receiver may be null or not a String")
                    size = len(text.encode("utf-16-le")) // 2
                    _merge(answer, _constant(size if name.text == b"length" else size == 0, mask))
                return answer
        return super().evaluate(node, env, active, depth)

    def combine(self, a, op, b):
        if self.lang == "java" and (any(k is str for k, _ in a) or any(k is str for k, _ in b)):
            # Java reference equality does not compare the character sequences.
            self.spend(len(a) * len(b))
            result = {}
            for (left_type, x), left in a.items():
                for (right_type, y), right in b.items():
                    if not (mask := left & right):
                        continue
                    if left_type is right_type is str and op == "+":
                        _bound(len(x) + len(y) <= 1024, "concatenation limit exceeded")
                        value = x + y
                    else:
                        expect(op in {"==", "!="} and (x is None or y is None),
                               "String identity is outside the scalar domain")
                        value = (x is y) == (op == "==")
                    _merge(result, _constant(value, mask))
            return result
        return super().combine(a, op, b)

    def store(self, ins, env, active):
        action, slot = ins.action, ins.slot
        expect(slot is not None and not ins.conditional and not action.compound, "unsupported local write")
        if self.lang == "java":
            hint = declared(slot, "java")
            expect(hint in {"integer", "boolean", "string"}, "unverified local storage")
            if hint == "string":
                self.note("local write", ins.region)
                if action.value is None:
                    env.pop(slot, None)
                else:
                    values = self.evaluate(action.value, env, active)
                    expect(all(k in {str, type(None)} for k, _ in values), "unsupported reference conversion")
                    env[slot] = values
                return
        super().store(ins, env, active)


def _scope(ev, file, node, unit):
    lang, fn = unit.lang, unit.node
    expect(lang in paths._ASSUMPTIONS and node.type == "assert_statement" and enclosing(node) == fn
           and ev.exact_node(file, *node.byte_range) == node and ev.language_of(file) == lang,
           "select one complete Java or Python assert statement")
    root = ev.root_of(file)
    expect(root and not root.has_error and not fn.has_error, "invalid local scope")
    _bound(len(file) <= 512 and fn.descendant_count <= 2048 and fn.end_byte - fn.start_byte <= 16384
           and len(ev._data[file]) <= 262144, "assertion source limit exceeded")
    paths._name(fn.child_by_field_name("name"))
    args = fn.child_by_field_name("parameters")
    if args is not None:
        _bound(len(children(args)) <= 8, "Boolean parameter limit exceeded")
    formals = parameters(fn, lang)
    _bound(len(formals) <= 8, "Boolean parameter limit exceeded")
    for param in formals:
        paths._name(param)
    if lang == "java":
        expect(fn.type == "method_declaration" and fn.parent.type == "class_body"
               and fn.parent.parent.type == "class_declaration" and fn.child_by_field_name("type")
               and fn.child_by_field_name("type").type == "void_type"
               and b"\\u" not in ev._data[file], "expected a plain void method")
        fixed = {p for p in formals if paths._ordinary(p.parent, ["boolean_type", "identifier"], {"final"})}
        expect(all(not writes for p, _, _, writes in unit.bindings.references() if p in fixed),
               "write to a final parameter")
        ends = {}
        for slot, name, scope, _ in sorted(unit.bindings.locals_in_order(), key=lambda e: e[0].start_byte):
            paths._name(slot)
            expect(ends.get(name, 0) <= slot.start_byte, "overlapping local declarations")
            ends[name] = scope.end_byte
    else:
        from .units_of_text import _header
        expect(_header(root), "unsupported Python source encoding")
        expect(fn.type == "function_definition" and fn.parent.type == "module"
               and (not fn.child_by_field_name("return_type") or fn.child_by_field_name("return_type").text == b"None"),
               "expected an ordinary module-level function")
    return formals


def _operands(node, lang):
    """Bound each expression and reject unevaluated foreign calls and writes."""
    pending = [(node, 0)]
    while pending:
        expr, depth = pending.pop()
        _bound(depth <= 32 and expr.child_count <= 16, "local expression limit exceeded")
        if expr.type in {"identifier", "true", "false", "null_literal", "string_literal", "string"}:
            continue
        if lang == "java":
            if expr.type == "method_invocation":
                obj = expr.child_by_field_name("object")
                name = expr.child_by_field_name("name")
                args = expr.child_by_field_name("arguments")
                expect(obj and name and args and children(expr) == [obj, name, args] and not children(args)
                       and name.text in {b"length", b"isEmpty"}, "expected a local String observation")
                pending.append((obj, depth + 1))
                continue
            expect(expr.type in {"binary_expression", "unary_expression", "parenthesized_expression",
                                 "decimal_integer_literal", "hex_integer_literal", "binary_integer_literal",
                                 "octal_integer_literal"}, "unsupported scalar operation")
        pending.extend((child, depth + 1) for child in children(expr))


def _validate(node, unit):
    """Reject side effects even when they would occur on a skipped arm."""
    lang = unit.lang
    if lang == "python":
        if node.type == "assert_statement":
            _operands(children(node)[0], lang)
        elif node.type == "expression_statement":
            for part in children(node):
                if part.type == "assignment" and (value := part.child_by_field_name("right")):
                    _operands(value, lang)
        paths._statement(node, unit)
        return
    if node.type == "assert_statement":
        items = children(node)
        expect(len(items) in (1, 2) and (len(items) == 1 or
               items[1].type == "string_literal" and scalar(items[1], lang)["complete"]),
               "unsupported assertion detail")
        _operands(items[0], lang)
    elif node.type == "return_statement":
        expect(not children(node), "expected a void return")
    elif node.type == "local_variable_declaration":
        fields = children(node)
        expect(len(fields) == 2 and fields[1].type == "variable_declarator"
               and fields[0].text in {b"boolean", b"int", b"String"}, "expected one scalar declaration")
        if value := fields[1].child_by_field_name("value"):
            _operands(value, lang)
    else:
        items = children(node)
        expect(node.type == "expression_statement" and len(items) == 1
               and items[0].type == "assignment_expression", "unsupported preceding statement")
        terms = parts(items[0])
        expect(len(terms) == 3 and terms[1].type == "=", "expected a plain assignment")
        paths._name(terms[0])
        _operands(terms[2], lang)


def _prepare(flow, file, node, unit):
    graph = paths._AssertionFlow(unit.node, unit.lang)
    report = graph.describe(node)
    _bound(not graph.exhausted and len(report["blocks"]) <= 128, "assertion control budget exceeded")
    expect(report["complete"], "unsupported assertion control flow")
    owners = ControlFlow.block_nodes(graph)
    target = report["selectedBlock"]
    expect(target is not None and owners[target] == node, "unconfirmed assertion block")
    for block, owner in zip(report["blocks"], owners, strict=True):
        kind = block["kind"]
        if kind in {"return", "statement"}:
            _validate(owner, unit)
        elif kind == "branch":
            _operands(owner, unit.lang)
            if unit.lang == "python":
                paths._boolean(owner, unit)
        else:
            expect(kind in {"entry", "exit"}, "unsupported cyclic or exceptional control flow")
    local = SimpleNamespace(node=unit.node, cfg=graph, lang=unit.lang, bindings=unit.bindings)
    local.ir = Instructions(local)
    _bound(not local.ir.exhausted and len(local.ir.slots) <= 64, "local instruction budget exceeded")
    return _Scalars(file, local, flow), owners, target


def describe(flow, file, node, unit):
    result = dict(kind="local-assertions", **position(node), complete=False, status="unsupported", reasons=[],
                  assumptions=[], parameters=[], inputs=None, universe=None, domain="unknown",
                  enabled=paths._unknown(), disabled=paths._unknown())
    try:
        formals = _scope(flow.ev, file, node, unit)
        local, owners, target = _prepare(flow, file, node, unit)
        universe, initial = local.signature()
        enabled, disabled = (paths._mode(local, owners, target, universe, initial, enabled=mode, scalar_writes=True)
                             for mode in (True, False))
    except (Exhausted, RecursionError) as exc:
        result.update(status="exhausted", reasons=[str(exc) if isinstance(exc, Exhausted) else "nesting limit exceeded"])
    except (UnmodeledCondition, Unresolved) as exc:
        result["reasons"].append(str(exc) or "unsupported local check")
    else:
        assumptions = list(paths._ASSUMPTIONS[unit.lang] + paths._COMMON)
        if unit.lang == "java":
            assumptions.append("well-typed local code and java.lang.String where String is used")
        result.update(complete=True, status="solved", assumptions=assumptions, inputs=universe.bit_count(),
                      parameters=[dict(file=file, **position(p)) for p in formals], universe=local.worlds,
                      domain="all-boolean-inputs", enabled=enabled, disabled=disabled)
    return result
