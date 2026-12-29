"""Bounded Python local binding states at one source-backed read.

Each mask describes one set of locals holding values. Keep different masks
apart across branches and different exit kinds apart through cleanup blocks.
This is an optional structural analysis. It never loads target code.
"""
from __future__ import annotations

from tree_sitter import Node

from .py_bindings import (
    _Scope, _Unknown, _children, _field, _import_names, _inside, _name, _scope_of, _truth,
)
from .structure import position


_EXITS = ("normal", "error", "returned", "broken", "continued")
_REPEATING = {"for_statement", "while_statement"}
_EXTRA = {"break_statement", "continue_statement", "while_statement", "finally_clause"}
_GROUPS = {"tuple_pattern", "list_pattern", "pattern_list", "expression_list", "tuple", "list"}
_SIMPLE = {"true", "false", "none", "integer", "float", "ellipsis"}
_LIMIT = 64


def _require(test, reason):
    if not test:
        raise _Unknown(reason)


def _one(node):
    items = _children(node)
    _require(len(items) == 1, "expected one expression")
    return items[0]


class _Locals(_Scope):
    """Reuse the lexical scanner, with explicit transfers for extra statements."""

    def __init__(self, owner):
        super().__init__(owner, 4096)
        # A failed operation on *another* local can remove the only path
        # where the selected name lacks a value. Check all tracked names
        # for collisions in the enclosing class's private namespace.
        parent = owner.parent
        while parent:
            if parent.type == "class_definition":
                stem = _name(_field(parent, "name")).lstrip("_")
                names = self.locals.keys() | self.mentions.keys()
                for key in names:
                    if (stem and key.startswith("__") and not key.endswith("__")
                            and "_" + stem + key in names):
                        raise _Unknown("colliding private names")
                break
            parent = parent.parent

    def _scan(self, node, depth, nested):
        if nested or node.type not in _EXTRA:
            return super()._scan(node, depth, nested)
        _require(depth <= 48, "scope depth limit")
        if node.type in {"break_statement", "continue_statement"}:
            parent = node.parent
            while parent and parent != self.body:
                if parent.type in _REPEATING and _inside(_field(parent, "body"), node):
                    break
                parent = parent.parent
            _require(parent and parent != self.body, "jump outside a loop")
        for child in _children(node):
            self._scan(child, depth + 1, nested)


class _Paths:
    __slots__ = _EXITS

    def __init__(self, normal=(), error=()):
        self.normal = set(normal)
        self.error = set(error)
        self.returned, self.broken, self.continued = set(), set(), set()

    def merge(self, other, exits=_EXITS):
        for kind in exits:
            dest = getattr(self, kind)
            dest.update(getattr(other, kind))
            _require(len(dest) <= _LIMIT, "binding state limit")
        return self

    def finish(self, kind):
        getattr(self, kind).update(self.normal)
        self.normal.clear()
        return self


class _Analysis:
    def __init__(self, owner, point):
        self.scope = scope = _Locals(owner)
        self.point, self.key = point, _name(point)
        _require(not scope.external and self.key in scope.locals and point not in scope.not_reads
                 and point in scope.mentions.get(self.key, ()), "expected an ordinary function local read")
        _require(len(scope.locals) <= _LIMIT and len(scope.mentions[self.key]) <= 128, "binding name limit")
        self.bits = {key: 1 << i for i, key in enumerate(scope.locals)}
        self.remaining = 32768
        self.observed, self.evidence = set(), {}
        self.conditional = False

    def check(self, states, depth):
        self.remaining -= 1 + len(states)
        _require(len(states) <= _LIMIT and depth <= 48 and self.remaining >= 0, "binding path limit")

    def note(self, role, node):
        self.evidence[role, node] = None
        _require(len(self.evidence) <= _LIMIT, "binding evidence limit")

    def run(self):
        entry = sum(self.bits[key] for key in self.scope.parameters)
        decl = self.scope.locals[self.key]
        self.note("parameter" if self.key in self.scope.parameters else "lexical-binding", decl)
        result = self.block(self.scope.body, {entry}, 0)
        _require(not result.broken and not result.continued, "jump crosses the function boundary")
        _require(self.observed, "no reachable selected read")
        if len(self.observed) == 2:
            return "mixed"
        return "assigned" if True in self.observed else "missing"

    def uncertain(self, paths):
        """An opaque evaluation may raise before any subsequent local write."""
        if paths.normal:
            self.conditional = True
            paths.error.update(paths.normal)
        return paths

    def load(self, node, states):
        bit = self.bits.get(_name(node))
        if not bit:
            return self.uncertain(_Paths(states))
        if node == self.point:
            self.note("read", node)
            self.observed.update(bool(s & bit) for s in states)
        success = {s for s in states if s & bit}
        return _Paths(success, states - success)

    def store(self, name, states, role):
        self.check(states, 0)
        key = _name(name)
        _require(key in self.bits, "unrecognized binding")
        if states and key == self.key:
            self.note(role, name)
        bit = self.bits[key]
        return {s | bit for s in states}

    def bind(self, target, states, role):
        if target.type == "as_pattern_target":
            target = _one(target)
        if target.type == "identifier":
            return _Paths(self.store(target, states, role))
        _require(target.type in _GROUPS, "unsupported assignment target")
        # A flat unpack either fails before its stores or binds every local.
        # Nested unpacking can fail after a partial update.
        out = self.uncertain(_Paths(states))
        for name in _children(target):
            if name.type == "list_splat_pattern":
                name = _one(name)
            out.normal = self.store(name, out.normal, role)
        return out

    def sequence(self, items, states, depth):
        result = _Paths(states)
        for item in items:
            if not result.normal:
                break
            part = self.expr(item, result.normal, depth + 1)
            result.normal = part.normal
            result.merge(part, ("error",))
        return result

    def split(self, condition, states, depth):
        self.check(states, depth)
        if not states:
            return set(), set(), set()
        kind = condition.type
        if kind in {"not_operator", "parenthesized_expression"}:
            yes, no, error = self.split(_one(condition), states, depth + 1)
            return (no, yes, error) if kind == "not_operator" else (yes, no, error)
        if kind == "boolean_operator":
            yes, no, error = self.split(_field(condition, "left"), states, depth + 1)
            either = _field(condition, "operator").type == "or"
            pos, neg, failed = self.split(_field(condition, "right"), no if either else yes, depth + 1)
            return (yes | pos if either else pos, neg if either else no | neg, error | failed)
        if kind == "conditional_expression":
            then, test, other = _children(condition)
            yes, no, error = self.split(test, states, depth + 1)
            left = self.split(then, yes, depth + 1)
            right = self.split(other, no, depth + 1)
            return left[0] | right[0], left[1] | right[1], error | left[2] | right[2]
        path = self.expr(condition, states, depth + 1)
        value = _truth(condition)
        if value is None:
            self.uncertain(path)
        return (path.normal if value is not False else set(),
                path.normal if value is not True else set(), path.error)

    def expr(self, node, states, depth):
        self.check(states, depth)
        if not states:
            return _Paths()
        kind = node.type
        if kind == "identifier":
            return self.load(node, states)
        if kind in _SIMPLE:
            return _Paths(states)
        if kind == "string":
            _require(not any(c.type == "interpolation" for c in _children(node)), "interpolated string")
            return _Paths(states)
        if kind in {"parenthesized_expression", "keyword_argument", "attribute"}:
            if kind == "parenthesized_expression":
                return self.expr(_one(node), states, depth + 1)
            base = _field(node, "value" if kind == "keyword_argument" else "object")
            result = self.expr(base, states, depth + 1)
            return self.uncertain(result) if kind == "attribute" else result
        if kind == "boolean_operator":
            yes, no, error = self.split(_field(node, "left"), states, depth)
            if _field(node, "operator").type == "or":
                yes, no = no, yes
            return _Paths(no, error).merge(self.expr(_field(node, "right"), yes, depth + 1))
        if kind == "conditional_expression":
            then, test, other = _children(node)
            yes, no, error = self.split(test, states, depth)
            result = self.expr(then, yes, depth + 1)
            return result.merge(self.expr(other, no, depth + 1)).merge(_Paths(error=error))
        if kind in {"tuple", "list", "argument_list", "expression_list", "slice", "pair"}:
            return self.sequence(_children(node), states, depth)
        if kind == "comparison_operator":
            _require(len(_children(node)) == 2, "chained comparison")
        if kind in {"binary_operator", "comparison_operator", "unary_operator", "not_operator",
                    "call", "subscript", "dictionary", "set"}:
            return self.uncertain(self.sequence(_children(node), states, depth))
        raise _Unknown("unmodeled expression")

    def assignment(self, node, states, depth):
        targets = []
        while node.type in {"assignment", "augmented_assignment"}:
            _require(len(targets) < 16, "assignment chain limit")
            left, right = _field(node, "left"), node.child_by_field_name("right")
            if right is None:
                _require(left.type == "identifier" and not targets, "unsupported bare declaration")
                return _Paths(states)
            if node.type == "augmented_assignment":
                _require(not targets and left.type == "identifier", "unsupported update")
                step = self.uncertain(self.sequence((left, right), states, depth))
                step.normal = self.store(left, step.normal, "update")
                return step
            targets.append(left)
            node = right
        result = self.expr(node, states, depth + 1)
        for target in targets:
            part = self.bind(target, result.normal, "assignment")
            result.normal = part.normal
            result.merge(part, ("error",))
        return result

    def branch(self, node, states, depth):
        result = _Paths()
        for clause in (node, *node.children_by_field_name("alternative")):
            if not states:
                break
            if clause.type == "else_clause":
                return result.merge(self.block(_field(clause, "body"), states, depth + 1))
            condition = _field(clause, "condition")
            self.note("guard", condition)
            yes, states, error = self.split(condition, states, depth)
            result.merge(_Paths(error=error))
            result.merge(self.block(_field(clause, "consequence"), yes, depth + 1))
        return result.merge(_Paths(states))

    def loop(self, node, states, depth):
        result, exhausted, seen = _Paths(), set(), set()
        body, other = _field(node, "body"), node.child_by_field_name("alternative")
        count = None
        each = node.type == "for_statement"
        if each:
            source = _field(node, "right")
            start = self.expr(source, states, depth + 1)
            result.merge(start, ("error",))
            states = start.normal
            if source.type in {"list", "tuple", "expression_list"}:
                count = len(_children(source))
                _require(count <= 32, "literal iteration limit")
            self.note("iteration", source)
        else:
            self.note("guard", _field(node, "condition"))
        # For an unknown iterator or while condition, only a newly seen
        # binding set can change the structural answer at the loop head.
        while states:
            self.check(states, depth)
            if count is None:
                states = states - seen
                if not states:
                    break
                seen.update(states)
                _require(len(seen) <= _LIMIT, "loop state limit")
            if each:
                if count is None:
                    self.conditional = True
                    exhausted.update(states)
                    result.merge(_Paths(error=states))
                elif count == 0:
                    exhausted.update(states)
                    break
                else:
                    count -= 1
                entered = self.bind(_field(node, "left"), states, "iteration-target")
                result.merge(entered, ("error",))
                running = entered.normal
            else:
                running, done, error = self.split(_field(node, "condition"), states, depth)
                exhausted.update(done)
                result.merge(_Paths(error=error))
            step = self.block(body, running, depth + 1)
            result.merge(step, ("error", "returned"))
            result.merge(_Paths(step.broken))
            states = step.normal | step.continued
        if other:
            return result.merge(self.block(_field(other, "body"), exhausted, depth + 1))
        return result.merge(_Paths(exhausted))

    def handler(self, clause, states, depth):
        _require(not any(c.type == "*" for c in clause.children), "exception group")
        value = clause.child_by_field_name("value")
        name = None
        if value:
            if value.type == "as_pattern":
                name = _one(_field(value, "alias"))
                value = _children(value)[0]
            tested = self.uncertain(self.expr(value, states, depth + 1))
            remaining = tested.normal
        else:
            tested = _Paths(states)
            remaining = set()
        ready = self.store(name, tested.normal, "handler") if name else tested.normal
        caught = self.block(_children(clause)[-1], ready, depth + 1)
        if name:
            key = _name(name)
            if key == self.key:
                self.note("handler-cleanup", name)
            bit = self.bits[key]
            for kind in _EXITS:
                setattr(caught, kind, {s & ~bit for s in getattr(caught, kind)})
        return caught.merge(tested, ("error",)), remaining

    def protect(self, node, states, depth):
        body = _field(node, "body")
        clauses = [n for n in _children(node) if n != body]
        _require(all(n.type in {"except_clause", "else_clause", "finally_clause"} for n in clauses),
                 "unsupported handler structure")
        normal = self.block(body, states, depth + 1)
        other = next((n for n in clauses if n.type == "else_clause"), None)
        final = next((n for n in clauses if n.type == "finally_clause"), None)
        result = (self.block(_field(other, "body"), normal.normal, depth + 1)
                  if other else _Paths(normal.normal))
        result.merge(normal, ("broken", "continued", "returned"))
        pending = normal.error
        for clause in clauses:
            if clause.type == "except_clause" and pending:
                handled, pending = self.handler(clause, pending, depth)
                result.merge(handled)
        result.merge(_Paths(error=pending))
        if final is None:
            return result
        # A cleanup that completes normally resumes the original transfer.
        # A transfer from inside the cleanup replaces the old one.
        merged = _Paths()
        for kind in _EXITS:
            incoming = getattr(result, kind)
            if incoming:
                clean = self.block(_one(final), incoming, depth + 1)
                if kind != "normal":
                    clean.finish(kind)
                merged.merge(clean)
        return merged

    def context(self, items, body, states, depth):
        self.check(states, depth)
        if not items or not states:
            return self.block(body, states, depth + 1)
        value, target = _field(items[0], "value"), None
        if value.type == "as_pattern":
            target, value = _field(value, "alias"), _children(value)[0]
        enter = self.uncertain(self.expr(value, states, depth + 1))
        active = self.bind(target, enter.normal, "context") if target else _Paths(enter.normal)
        inside = self.context(items[1:], body, active.normal, depth + 1)
        inside.merge(active, ("error",))
        # Only exceptions from this protected region may be suppressed.
        # Entry failure propagates, and each exit can itself fail.
        normal = inside.normal | inside.error
        failed = set(enter.error)
        for kind in _EXITS:
            failed.update(getattr(inside, kind))
        self.check(normal, depth)
        self.check(failed, depth)
        return _Paths(normal, failed).merge(inside, ("returned", "broken", "continued"))

    def statement(self, node, states, depth):
        self.check(states, depth)
        kind = node.type
        if kind == "expression_statement":
            expr = _one(node)
            if expr.type in {"assignment", "augmented_assignment"}:
                return self.assignment(expr, states, depth)
            return self.expr(expr, states, depth + 1)
        if kind == "delete_statement":
            target = _one(node)
            items = _children(target) if target.type in _GROUPS else [target]
            result = _Paths(states)
            for item in items:
                self.check(result.normal, depth)
                key = _name(item)
                _require(key in self.bits, "unsupported deletion")
                bit = self.bits[key]
                if key == self.key:
                    self.note("delete", item)
                result.error.update(s for s in result.normal if not s & bit)
                result.normal = {s & ~bit for s in result.normal if s & bit}
            return result
        if kind in {"import_statement", "import_from_statement"}:
            paths = _Paths(states)
            for name in _import_names(node):
                self.uncertain(paths)
                paths.normal = self.store(name, paths.normal, "import")
            return paths
        if kind in {"decorated_definition", "class_definition", "function_definition"}:
            definition = _field(node, "definition") if kind == "decorated_definition" else node
            paths = _Paths(states)
            if kind != "function_definition" or any(
                    p.type.endswith("default_parameter") or p.type == "typed_parameter"
                    for p in _children(_field(node, "parameters"))) or node.child_by_field_name("return_type"):
                self.uncertain(paths)
            paths.normal = self.store(_field(definition, "name"), states, "definition")
            return paths
        if kind in {"return_statement", "raise_statement"}:
            out = self.sequence(_children(node), states, depth)
            return out.finish("returned" if kind == "return_statement" else "error")
        if kind == "assert_statement":
            # Both ordinary and optimized Python are admitted.
            self.conditional = True
            condition, *messages = _children(node)
            _, no, error = self.split(condition, states, depth)
            return _Paths(states, error).merge(self.sequence(messages, no, depth).finish("error"))
        if kind == "pass_statement":
            return _Paths(states)
        if kind in {"break_statement", "continue_statement"}:
            return _Paths(states).finish("broken" if kind == "break_statement" else "continued")
        if kind == "if_statement":
            return self.branch(node, states, depth)
        if kind in _REPEATING:
            return self.loop(node, states, depth)
        if kind == "try_statement":
            return self.protect(node, states, depth)
        if kind == "with_statement":
            clause, body = _children(node)
            items = _children(clause)
            _require(0 < len(items) <= 8, "context manager limit")
            return self.context(items, body, states, depth + 1)
        raise _Unknown("unsupported local statement")

    def block(self, node, states, depth):
        self.check(states, depth)
        _require(node.type == "block", "expected a statement block")
        out = _Paths(states)
        for statement in _children(node):
            if not out.normal:
                break
            step = self.statement(statement, out.normal, depth + 1)
            out.normal = step.normal
            out.merge(step, _EXITS[1:])
        return out


def describe(flow, file: str, node: Node, unit) -> dict:
    """Report pre-read binding on syntactic paths in an ordinary Python function."""
    out = dict(kind="binding-paths", status="unknown", scope=None, complete=False, evidence=[],
               conditional=False, assumptions=[])
    if isinstance(node, Node):
        out.update(position(node))
    try:
        ev = flow.ev
        _require(type(file) is str and len(file) <= 1024 and ev.language_of(file) == "python"
                 and isinstance(node, Node) and node.type == "identifier"
                 and ev.exact_node(file, *node.byte_range) == node, "expected an in-snapshot Python name")
        root = ev.root_of(file)
        owner = _scope_of(root, node)
        _require(root.type == "module" and not root.has_error and owner.type == "function_definition"
                 and unit and unit.lang == "python" and unit.node == owner, "expected a function body")
        out["scope"] = "function"
        _require(not any(c.type == "async" for c in owner.children), "asynchronous function")
        analysis = _Analysis(owner, node)
        status = analysis.run()
        evidence = [dict(file=file, role=role, **position(site)) for role, site in analysis.evidence]
        assumptions = ["valid Python function", "ordinary local storage without frame mutation",
                       "no asynchronous or resource exhaustion exceptions",
                       "selected read reached on a structural path"]
        if analysis.conditional:
            assumptions.append("opaque control and exceptional exits may have multiple outcomes")
        return dict(out, complete=True, reasons=[], evidence=evidence, assumptions=assumptions,
                    status=status, conditional=analysis.conditional)
    except _Unknown as exc:
        reason = str(exc)
    except (ValueError, IndexError, OverflowError, RecursionError):
        reason = "unsupported Python binding path"
    return dict(out, reasons=[reason])
