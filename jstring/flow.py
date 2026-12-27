"""Forward evaluation of local string bindings at selected Java expressions."""
from __future__ import annotations

from bisect import bisect_left
from collections.abc import Callable, Sequence

from tree_sitter import Node

from .model import Value, children, concat, join, step, text, unknown

Env = dict[str, Value]
Evaluate = Callable[[Node, Env], Value]


def _unwrap(node: Node) -> Node:
    while node.type == "parenthesized_expression":
        node = children(node)[0]
    return node


def _effects(node: Node, env: Env) -> bool:
    """Invalidate possible writes even in statements we cannot interpret."""
    pending = [node]
    unsupported = False
    while pending:
        part = pending.pop()
        if part.type in ("lambda_expression", "class_body"):
            # Nested functions have different scopes and cannot reassign a captured local.
            unsupported = True
            continue
        if part.type in ("assignment_expression", "update_expression"):
            left = part.child_by_field_name("left") or children(part)[0]
            left = _unwrap(left)
            if left.type == "identifier" and (name := text(left)) in env:
                env[name] = step("assign", part, unknown("unsupported write: " + name))
            unsupported = True
        elif part.type == "switch_expression":
            unsupported = True
        elif part.type in ("instanceof_expression", "record_pattern_component"):
            # An instanceof guard can put a binding in scope even *after* an if.
            name = part.child_by_field_name("name")
            if part.type == "record_pattern_component":
                name = children(part)[-1]
            if name is not None and name.type == "identifier":
                env[text(name)] = unknown("pattern variable: " + text(name))
                unsupported = True
        pending.extend(children(part))
    return unsupported


class _Flow:
    def __init__(self, targets: Sequence[Node], evaluate: Evaluate):
        self.targets = sorted(set(targets), key=lambda t: t.start_byte)
        self.starts = [t.start_byte for t in self.targets]
        self.results: dict[Node, Value] = {}
        self.evaluate = evaluate
        self.writable: set[str] = set()

    def expression(self, node: Node, env: Env, *, bind: bool = False) -> Value | None:
        """Observe selected subexpressions before the enclosing assignment."""
        unsupported = _effects(node, env)
        first = bisect_left(self.starts, node.start_byte)
        last = bisect_left(self.starts, node.end_byte, first)
        for target in self.targets[first:last]:
            if target.end_byte <= node.end_byte:
                self.results[target] = (
                    unknown("unsupported expression effects") if unsupported
                    else self.evaluate(target, env)
                )
        if bind:
            if unsupported:
                return unknown("unsupported initializer or assignment")
            return self.results.get(node) or self.evaluate(node, env)
        return None

    def block(self, node: Node, env: Env) -> bool:
        """Return whether execution can reach the end of this block."""
        saved: dict[str, tuple[Value | None, bool]] = {}
        reachable = True
        for stmt in children(node):
            if not reachable or stmt.start_byte > self.starts[-1]:
                break
            if stmt.type != "local_variable_declaration":
                reachable = self.statement(stmt, env)
                continue

            typ = text(stmt.child_by_field_name("type"))
            for decl in stmt.children_by_field_name("declarator"):
                name = text(decl.child_by_field_name("name"))
                saved.setdefault(name, (env.get(name), name in self.writable))
                supported = typ in ("String", "java.lang.String", "var") and not (
                    decl.child_by_field_name("dimensions")
                )
                # The local already shadows a field within its own initializer.
                if supported:
                    self.writable.add(name)
                    env[name] = unknown("uninitialized local: " + name)
                else:
                    self.writable.discard(name)
                    env[name] = unknown("unsupported local type: " + name)
                value = decl.child_by_field_name("value")
                if value is not None:
                    result = self.expression(value, env, bind=supported)
                    if result is not None:
                        env[name] = result
                env[name] = step("declare", decl, env[name])

        for name, (old, writable) in saved.items():
            if old is None:
                env.pop(name, None)
            else:
                env[name] = old
            if writable:
                self.writable.add(name)
            else:
                self.writable.discard(name)
        return reachable

    def statement(self, stmt: Node, env: Env) -> bool:
        if stmt.type == "block":
            return self.block(stmt, env)
        if stmt.type == "if_statement":
            return self.branch(stmt, env)
        if stmt.type in ("return_statement", "throw_statement"):
            self.expression(stmt, env)
            return False
        if stmt.type == "expression_statement":
            expr = children(stmt)[0]
            if expr.type == "assignment_expression":
                left = _unwrap(expr.child_by_field_name("left"))
                right = expr.child_by_field_name("right")
                if left.type != "identifier":
                    _effects(left, env)
                    self.expression(right, env)
                    return True
                name = text(left)
                op = expr.child_by_field_name("operator").type
                before = env.get(name)
                value = self.expression(right, env, bind=op in {"=", "+="} and name in self.writable)
                if op == "+=" and before is not None and value is not None:
                    value = concat(before, value)
                if name in env:
                    env[name] = step("assign", expr, value or unknown("unsupported assignment: " + name))
                return True
            self.expression(expr, env)
        elif stmt.type == "explicit_constructor_invocation":
            self.expression(stmt, env)
        else:
            # Loops, try, switch, etc. may write locals on any number of paths.
            # Their internal targets stay unknown, but unrelated locals survive.
            _effects(stmt, env)
        return True

    def branch(self, stmt: Node, env: Env) -> bool:
        condition = stmt.child_by_field_name("condition")
        self.expression(condition, env)
        then = stmt.child_by_field_name("consequence")
        other = stmt.child_by_field_name("alternative")
        literal = _unwrap(condition).type
        if literal == "true":
            return self.statement(then, env)
        if literal == "false":
            return other is None or self.statement(other, env)

        yes = env.copy()
        reaches_yes = self.statement(then, yes)
        reaches_no = other is None or self.statement(other, env)
        if reaches_yes and reaches_no:
            # All assignments at this merge share a choice, even when a
            # different if statement uses the very same condition text.
            choice = object()
            for name in yes.keys() | env.keys():
                if name not in yes or name not in env:
                    env[name] = unknown("conditional binding: " + name)
                elif yes[name] is not env[name]:
                    env[name] = join(yes[name], env[name], choice)
        elif reaches_yes:
            env.clear()
            env.update(yes)
        return reaches_yes or reaches_no


def evaluate_locals(method: Node, targets: Sequence[Node], evaluate: Evaluate) -> dict[Node, Value]:
    """Evaluate a batch of expressions from the same method in one forward pass."""
    if not targets:
        return {}
    body = method.child_by_field_name("body")
    if body is None or method.has_error:
        return {t: unknown("missing or invalid method body") for t in targets}

    flow = _Flow(targets, evaluate)
    env: Env = {}
    for param in children(method.child_by_field_name("parameters")):
        if param.type == "spread_parameter":
            param = children(param)[-1]
        name_node = param.child_by_field_name("name")
        if name_node is None:
            continue
        name = text(name_node)
        env[name] = step("declare", param, unknown("parameter: " + name))
        typ = param.child_by_field_name("type")
        if (typ and text(typ) in ("String", "java.lang.String")
                and not param.child_by_field_name("dimensions")):
            flow.writable.add(name)
    flow.block(body, env)
    missing = unknown("unsupported or unreachable control flow")
    return {t: flow.results.get(t, missing) for t in targets}


def evaluate_local(method: Node, target: Node, evaluate: Evaluate) -> Value:
    return evaluate_locals(method, [target], evaluate)[target]
