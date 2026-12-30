"""First arrival and later failures at a Java assertion in two modes.

Each visit has one concrete Boolean row and its own local environment. The
step planner checks the entire method before either mode can return results.
"""
from types import SimpleNamespace

from . import assertion_paths as paths
from .bindings import Bindings
from .constant_members import MemberScalars
from .decision_errors import Exhausted
from .direct_calls import Unresolved
from .finite_steps import prepare
from .guard_values import UnmodeledCondition, bounded, expect
from .guards import _constant
from .local_assertions import _bound, _scope
from .model import children
from .predicates import declared, parts
from .structure import position

_TYPES = {"integer": int, "boolean": bool, "string": str}
_INT_WRITES = {"*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>=", ">>>="}
_EXITS = {"aborted": "earlierStop", "return": "returned", "bypass": "bypassed"}


class _SwitchBindings(Bindings):
    # Traditional colon cases share one scope ending at the closing brace.
    _scopes = Bindings._scopes | {"switch_block"}


def _value(local, expr, env):
    values = local.evaluate(expr, env, 1)
    expect(len(values) == 1 and next(iter(values.values())) == 1, "incomplete scalar row")
    return next(iter(values))[1]


def _write(local, node):
    declaration = node.type == "local_variable_declaration"
    operation = "="
    if declaration:
        fields = children(node)
        if fields and fields[0].type == "modifiers":
            expect([p.type for p in parts(fields.pop(0))] == ["final"], "unsupported local modifier")
        expect(len(fields) == 2 and fields[0].text in {b"boolean", b"String", b"int"}
               and fields[1].type == "variable_declarator", "expected one local declaration")
        slot = fields[1].child_by_field_name("name")
        expr = fields[1].child_by_field_name("value")
    else:
        terms = parts(node)
        if node.type == "update_expression":
            expect(len(terms) == 2 and any(t.type in {"++", "--"} for t in terms), "expected int update")
            operation = next(t.type for t in terms if t.type in {"++", "--"})
            expr = terms[1] if terms[0].type == operation else terms[0]
            target = expr
        else:
            expect(len(terms) == 3 and (terms[1].type in {"=", "+=", "-="} or
                   local.java_int and terms[1].type in _INT_WRITES), "unsupported assignment")
            operation = terms[1].type
            target, _, expr = terms
        paths._name(target)
        slot = local.unit.bindings.declaration(target)
    expect(slot is not None and declared(slot, "java") in _TYPES, "unconfirmed local write")
    typ = _TYPES[declared(slot, "java")]
    if expr is not None:
        source = local.operands(expr)
        expect(source is typ or typ is str and source is type(None), "unsupported local conversion")
    expect(operation == "=" or typ is int or
           local.java_int and typ is bool and operation in {"&=", "|=", "^="}, "expected int update")
    return slot, expr, operation


def _plan(local, target, *, extended=False):
    writes = {}
    assertions = {}

    def validate(role, node):
        local.spend()
        if role == "statement":
            writes[node] = _write(local, node)
            return
        expr = node
        if role == "assert":
            operands = assertions[node] = children(node)
            expr = operands[0]
            if len(operands) == 2:
                expect(local.operands(operands[1]) in (str, int, bool), "unsupported Java assertion detail")
        expected = int if role in {"case", "selector"} else bool
        expect(local.operands(expr) is expected, "wrong Java control expression type")
        if role == "case":
            # A label is independent of method inputs. Exclude invocations
            # even if the helper happens to return the same integer on all rows.
            pending = [expr]
            while pending:
                item = pending.pop()
                local.spend()
                expect(item.type != "method_invocation", "nonconstant switch label")
                pending.extend(children(item))
            return _value(local, expr, {})

    plan = prepare(local.unit.node.child_by_field_name("body"), target, validate, extended=extended)
    return plan, writes, assertions


def _mode(local, formals, plan, writes, assertions, target, enabled):
    rows = {key: [] for key in paths._OUTCOMES}
    examples = {}
    repeated = False
    parent = target.parent
    while parent and parent != local.unit.node:
        repeated |= parent.type in {"for_statement", "while_statement", "do_statement"}
        parent = parent.parent
    counts_by_row, failures = [], []
    later = None

    def render(steps):
        # Only publish one witness per outcome. Render separate location
        # records even for repeated visits to the same syntax node.
        return [dict(kind=k, file=local.file, **position(n), value=v) for k, n, v in steps]

    def jump(kind, node):
        local.spend()
        trail.append((kind, node, None))

    def visit(role, node):
        local.spend()
        if role == "statement":
            slot, expr, operation = writes[node]
            if expr is None:
                env.pop(slot, None)
                value = None
            else:
                value = _value(local, expr, env)
                if operation != "=" and local.java_int:
                    value = local.update(operation, env.get(slot), value)
                elif operation in {"++", "--"}:
                    value = bounded(value + (1 if operation == "++" else -1), "java")
                elif operation in {"+=", "-="}:
                    previous = env.get(slot)
                    expect(previous and len(previous) == 1, "missing initial counter value")
                    base = next(iter(previous))[1]
                    value = bounded(base + (value if operation == "+=" else -value), "java")
                env[slot] = _constant(value, 1)
            role = "write"
        elif role == "assert":
            parts_ = assertions[node]
            value = _value(local, parts_[0], env) if enabled else None
            # JLS 14.10 evaluates the optional detail only on failure.
            if value is False and len(parts_) == 2:
                _value(local, parts_[1], env)
        else:
            value = _value(local, node, env)
        # Keep only Boolean observations, never the contents of a scalar.
        trail.append((role, node, value if role != "write" and type(value) is bool else None))
        if role == "assert" and not enabled:
            return True
        return None if role == "write" else value

    def observe():
        nonlocal first, visits, later
        visits += 1
        passed = visit("assert", target)
        expect(type(passed) is bool, "expected Boolean assertion")
        if first is None:
            outcome = "skipped" if not enabled else "passed" if passed else "stopped"
            first = outcome, len(trail)
        if enabled and not passed:
            failures.append(row)
            if visits > 1 and later is None:
                later = dict(arguments=arguments, path=render(trail), visit=visits)
        return passed

    for row in range(local.worlds):
        local.spend(1 + len(formals))
        arguments = [bool(row & (1 << index)) for index in range(len(formals))]
        env = {slot: _constant(arg, 1) for slot, arg in zip(formals, arguments, strict=True)}
        trail, first, visits = [], None, 0
        exit_kind = plan.run(visit, target_visit=observe if repeated else None, jump=jump)
        if exit_kind == "reached":
            observe()
        counts_by_row.append(visits)
        if first is not None:
            outcome, size = first
        else:
            outcome = _EXITS[exit_kind]
            size = len(trail)
        rows[outcome].append(row)
        if outcome not in examples:
            examples[outcome] = dict(outcome=outcome, arguments=arguments, path=render(trail[:size]))

    counts = {key: len(group) for key, group in rows.items()}
    checked = counts["passed"] + counts["stopped"]
    reached = checked + counts["skipped"]
    verdict = ("unreachable" if not reached else "skipped" if not enabled else
               "mixed" if counts["passed"] and counts["stopped"] else
               "always-pass" if counts["passed"] else "always-stop")
    return dict(verdict=verdict, verdictScope="first-visit", reached=reached, checked=checked, counts=counts, rows=rows,
                totalVisits=sum(counts_by_row), failingInputs=len(failures), mayRepeat=repeated,
                anyVisitFails=bool(failures),
                visitCounts=counts_by_row, failureRows=failures, laterFailureWitness=later,
                witnesses=[examples[key] for key in rows if key in examples])


def describe(flow, file, node, unit, *, contract=None):
    result = dict(kind="finite-assertions", **position(node), complete=False, status="unsupported",
                  reasons=[], assumptions=[], parameters=[], inputs=None, universe=None, domain="unknown",
                  enabled=paths._unknown(), disabled=paths._unknown())
    try:
        expect(unit.lang == "java", "expected a Java assertion")
        if "unsupported binding construct: switch_block" in unit.bindings.issues:
            unit = SimpleNamespace(node=unit.node, lang=unit.lang,
                                   bindings=_SwitchBindings(unit.node, unit.lang, max_nodes=2048))
        formals = _scope(flow.ev, file, node, unit)
        _bound(len(unit.bindings.locals_in_order()) <= 64, "local slot limit exceeded")
        expect(all(declared(p, "java") == "boolean" for p in formals), "expected Boolean parameters")
        bindings = unit.bindings
        _bound(not bindings.exhausted, "local binding limit exceeded")
        # Only switch control is delegated to the step planner. Reads and
        # writes use the same lexical declarations, independent of CFG lowering.
        expect(bindings.issues <= {"unsupported binding construct: switch_expression",
                                   "unsupported binding construct: switch_block"}, "uncertain Java bindings")
        scope = SimpleNamespace(node=unit.node, lang=unit.lang, bindings=bindings,
                                ir=SimpleNamespace(bindings=bindings))
        declared_members, extended = (False, False) if contract is None else contract[:2]
        providers = contract[3] if contract is not None and len(contract) >= 4 else ()
        parents = contract[4] if providers and len(contract) == 5 else None
        if providers:
            from .linked_constants import LinkedScalars
            local = LinkedScalars(file, scope, flow, budget=32768, declared_members=True,
                                  providers=providers, parents=parents)
        else:
            scalars = MemberScalars
            if contract is not None and len(contract) == 3 and contract[2]:
                from .finite_integers import IntScalars, NonvirtualScalars
                scalars = NonvirtualScalars if contract[2] == "nonvirtual" else IntScalars
            local = scalars(file, scope, flow, budget=32768, declared_members=declared_members)
        # The bounded plan replaces the ordinary acyclic CFG signature.
        local.worlds = 1 << len(formals)
        plan, writes, assertions = _plan(local, node, extended=extended)
        enabled, disabled = (_mode(local, formals, plan, writes, assertions, node, mode) for mode in (True, False))
    except (Exhausted, RecursionError) as exc:
        result.update(status="exhausted", reasons=[str(exc) if isinstance(exc, Exhausted)
                                                   else "nesting limit exceeded"])
    except (UnmodeledCondition, Unresolved) as exc:
        result["reasons"].append(str(exc) or "unsupported finite assertion")
    else:
        assumptions = list(paths._ASSUMPTIONS["java"] + paths._COMMON)
        assumptions.extend(["well-typed Java with java.lang.String", "ordinary method entry after initialization",
                            "rows and verdict describe first arrival, failureRows covers every visit"])
        if declared_members:
            assumptions.append("fully initialized receiver and same-class constant declarations")
        if local.nonvirtual:
            assumptions.append("complete unambiguous same-class bindings and initialized receiver")
        if providers:
            assumptions.append("explicit public class bindings in this snapshot, normal class initialization")
        if parents is not None:
            assumptions.append("complete type bindings for referenced constants and their parent chain")
            result["boundClasses"] = [
                dict(file=source, role=role, **position(name))
                for role, bound in (("provider", providers), ("parent", parents)) for source, name in bound
            ]
        if local.java_int:
            assumptions.append("Java int operations with signed 32-bit wraparound")
        result.update(complete=True, status="solved", assumptions=assumptions, inputs=local.worlds,
                      evidence=list(local.proof.values()),
                      parameters=[dict(file=file, **position(p)) for p in formals], universe=local.worlds,
                      domain="all-boolean-inputs", enabled=enabled, disabled=disabled)
    return result
