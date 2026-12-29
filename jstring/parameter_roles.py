"""Position-only parameter summaries for small, directly resolved functions.

Roles are syntactic across all arms. An argument supplied to an ignored
parameter is still read by its caller, even though it contributes no result.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import partial

from tree_sitter import Node

from .call_values import CallValues, _BLOCKS, _CALLS, _declaration, _one, _type
from .direct_calls import DirectCalls, Unresolved, parameters
from .engine import Evaluator
from .scalar import _Evaluation, _NUMBER, _Unknown, _parts
from .structure import enclosing, position

_BINARY = {"binary_expression", "binary_operator", "boolean_operator", "comparison_operator"}
_OPERATORS = {b"+", b"-", b"*", b"/", b"//", b"%", b"==", b"!=", b"===", b"!==",
              b"<", b"<=", b">", b">=", b"and", b"or", b"&&", b"||", b"??"}
_LITERALS = _NUMBER | {"true", "false", "boolean_literal"}


def _scalar_type(lang: str, node: Node, *, result=False):
    if lang == "python":
        hint = node.child_by_field_name("return_type" if result else "type")
        if hint is not None and hint.text not in {b"bool", b"int", b"float"}:
            raise _Unknown("unsupported scalar annotation")
        return
    # Check the same set of supported declared types as numeric applications.
    # No actual argument values are assumed or evaluated.
    for representative in (0, False, 0.0):
        try:
            _type(lang, node, representative, result=result)
            return
        except _Unknown:
            continue
    raise _Unknown("unsupported scalar declaration")


def _positions(mask: int) -> list[int]:
    return [i for i in range(mask.bit_length()) if mask & (1 << i)]


@dataclass(frozen=True, slots=True)
class _Summary:
    count: int
    values: int
    conditions: int
    reads: int
    calls: tuple[tuple[str, Node], ...]
    height: int
    cost: int


@dataclass(slots=True)
class _Budget:
    calls: int
    nodes: int = 4096

    def spend(self, calls=0, nodes=0):
        self.calls -= calls
        self.nodes -= nodes
        if self.calls < 0:
            raise _Unknown("parameter call limit exceeded")
        if self.nodes < 0:
            raise _Unknown("parameter analysis work limit exceeded")


class _Function:
    """A bit identifies a formal by position. Locals refer to declarations."""

    def __init__(self, owner, file, unit, stack, budget):
        self.owner, self.file, self.unit = owner, file, unit
        self.stack, self.budget = stack, budget
        self.lang = owner.syntax.evaluator.language_of(file)
        params = parameters(unit, self.lang)
        owner.syntax._check_unit(unit, self.lang)
        self.bindings = owner.syntax._bindings(unit, self.lang)
        if self.bindings.issues:
            raise _Unknown("uncertain function bindings")
        _scalar_type(self.lang, unit, result=True)
        for name in params:
            _scalar_type(self.lang, name.parent)
            if self.bindings.declaration(name) != name:
                raise _Unknown("ambiguous formal binding")
        self.formals = {name: 1 << i for i, name in enumerate(params)}
        self.locals = dict(self.formals)
        c_bool = partial(owner.syntax.evaluator._c_bool_context, file) if self.lang == "c" else None
        self.literals = _Evaluation(self.lang, {}, c_bool=c_bool)
        self.values = self.conditions = self.reads = self.height = 0
        self.calls = []

    def _call(self, node, depth):
        self.budget.spend(calls=1)
        target = self.owner.syntax.resolver.resolve(self.file, node)
        self.calls.append((target.file, target.unit))
        args = [self.expr(arg, depth + 1) for arg in target.arguments]
        callee = self.owner._summary(target.file, target.unit, self.stack, self.budget)
        self.calls.extend(callee.calls)
        self.height = max(self.height, 1 + callee.height)
        result = 0
        for index, mask in enumerate(args):
            if callee.values & (1 << index):
                result |= mask
            if callee.conditions & (1 << index):
                self.conditions |= mask
        return result

    def expr(self, node, depth=0):
        if node is None or depth > 32:
            raise _Unknown("parameter expression limit exceeded")
        kind = node.type
        if kind == "identifier":
            declaration = self.bindings.declaration(node)
            if declaration not in self.locals:
                raise _Unknown("unknown scalar binding")
            self.reads |= self.formals.get(declaration, 0)
            return self.locals[declaration]
        if kind in _LITERALS:
            self.literals.visit(node, depth)
            return 0
        if kind in _CALLS:
            return self._call(node, depth)
        if kind in {"parenthesized_expression", "condition_clause", "expression_list"} or (
                self.lang == "rust" and kind in {"block", "else_clause"}):
            return self.expr(_one(node), depth + 1)
        parts = _parts(node)
        if kind in _BINARY and len(parts) == 3 and parts[1].text in _OPERATORS:
            left = self.expr(parts[0], depth + 1)
            if parts[1].text in {b"and", b"or", b"&&", b"||", b"??"}:
                self.conditions |= left
            return left | self.expr(parts[2], depth + 1)
        if (kind in {"unary_expression", "unary_operator", "not_operator"} and len(parts) == 2
                and parts[0].text in {b"+", b"-", b"!", b"not"}):
            return self.expr(parts[1], depth + 1)
        if kind in {"conditional_expression", "ternary_expression", "if_expression"}:
            if self.lang == "python" and len(parts) == 5:
                yes, condition, no = parts[::2]
            else:
                condition, yes, no = (node.child_by_field_name(k)
                                      for k in ("condition", "consequence", "alternative"))
            self.conditions |= self.expr(condition, depth + 1)
            return self.expr(yes, depth + 1) | self.expr(no, depth + 1)
        raise _Unknown("unsupported parameter expression")

    def _branch(self, arm, depth, tail):
        # A local introduced in one arm can only be read inside that arm.
        outer, self.locals = self.locals, self.locals.copy()
        returns = self.statement(arm, depth + 1, tail)
        self.locals = outer
        return returns

    def statement(self, node, depth=0, tail=False):
        """Collect all arms and check that every path has a scalar return."""
        if node is None or depth > 32:
            raise _Unknown("parameter statement limit exceeded")
        kind = node.type
        if kind in _BLOCKS:
            statements = [c for c in node.named_children if not c.is_extra]
            returns = False
            for i, stmt in enumerate(statements):
                if returns:
                    raise _Unknown("unreachable statement")
                returns = self.statement(stmt, depth + 1, tail and i == len(statements) - 1)
            return returns
        if kind in {"return_statement", "return_expression"}:
            self.values |= self.expr(_one(node))
            return True
        if kind in {"if_statement", "if_expression", "elif_clause"}:
            guaranteed = True
            for arm in (node, *node.children_by_field_name("alternative")):
                if arm != node and arm.type != "elif_clause":
                    return self._branch(arm, depth, tail) and guaranteed
                if arm.child_by_field_name("initializer"):
                    raise _Unknown("unsupported condition initializer")
                self.conditions |= self.expr(arm.child_by_field_name("condition"))
                guaranteed &= self._branch(arm.child_by_field_name("consequence"), depth, tail)
            return False
        if kind in {"expression_statement", "var_declaration", "const_declaration"}:
            inner = _one(node)
            if self.lang == "rust" and inner.type in {"return_expression", "if_expression"}:
                return self.statement(inner, depth + 1, tail and node.children[-1].type != ";")
            node = inner
        elif tail:
            self.values |= self.expr(node)
            return True
        name, expr = _declaration(node)
        if name in self.locals or self.bindings.declaration(name) != name:
            raise _Unknown("reassigned or ambiguous local")
        _scalar_type(self.lang, node)
        self.locals[name] = self.expr(expr)
        return False

    def run(self):
        body = self.unit.child_by_field_name("body")
        if self.unit.type == "arrow_function" and body.type != "statement_block":
            self.values = self.expr(body)
        elif not self.statement(body, tail=self.lang == "rust"):
            raise _Unknown("missing scalar return on some paths")


class ParameterRoles:
    """Summarize the enclosing function. Only complete summaries are cached."""

    def __init__(self, evaluator: Evaluator, resolver: DirectCalls, *, unit_for=None,
                 max_depth: int = 8, max_calls: int = 64):
        self.syntax = CallValues(evaluator, resolver, unit_for=unit_for, max_depth=max_depth, max_calls=max_calls)
        self._memo: dict[Node, _Summary] = {}

    def _summary(self, file, unit, stack, budget):
        if unit in stack:
            raise _Unknown("recursive parameter call")
        cached = self._memo.get(unit)
        if len(stack) + (cached.height if cached else 0) > self.syntax.max_depth:
            raise _Unknown("parameter call depth limit exceeded")
        if cached:
            budget.spend(calls=len(cached.calls), nodes=cached.cost)
            return cached
        before = budget.nodes
        budget.spend(nodes=unit.descendant_count)
        scan = _Function(self, file, unit, (*stack, unit), budget)
        scan.run()
        summary = _Summary(len(scan.formals), scan.values, scan.conditions, scan.reads,
                           tuple(scan.calls), scan.height, before - budget.nodes)
        if len(self._memo) < 1024:
            self._memo[unit] = summary
        return summary

    def describe(self, file: str, node: Node) -> dict:
        try:
            evaluator = self.syntax.evaluator
            if not isinstance(node, Node) or evaluator.exact_node(file, *node.byte_range) != node:
                raise _Unknown("selection outside this snapshot")
            summary = self._summary(file, enclosing(node), (), _Budget(self.syntax.max_calls))
            return dict(complete=True, reasons=[], parameterCount=summary.count,
                        valueParameters=_positions(summary.values),
                        conditionParameters=_positions(summary.conditions),
                        unusedParameters=_positions(((1 << summary.count) - 1) & ~summary.reads),
                        calls=[dict(file=path, **position(target)) for path, target in dict.fromkeys(summary.calls)])
        except (Unresolved, _Unknown) as exc:
            return dict(complete=False, reasons=[str(exc)], calls=[])
        except (ValueError, RecursionError):
            return dict(complete=False, reasons=["unsupported or deeply nested function"], calls=[])
