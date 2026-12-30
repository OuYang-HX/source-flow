"""Per-entry counts for one direct call in a closed, structured loop fragment."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import product
import re

from tree_sitter import Node

from . import iterations, loops
from .decision_errors import Exhausted, Unsupported, is_strict, legacy_failure
from .model import children
from .predicates import parts
from .structure import enclosing, position

_MAX_COUNT = 10 ** 78
_MAX_WORK = 4096
_MAX_FLAGS = 4
_MAX_LOOPS = 6
_MAX_DEPTH = 16


def _require(check, reason):
    if not check:
        raise loops._Unknown(reason)


def _budget(check, reason):
    if not check:
        if is_strict():
            raise Exhausted(reason)
        raise loops._Unknown(reason)


def _name(node):
    _require(node and node.type == "identifier" and node.end_byte - node.start_byte <= 128
             and re.fullmatch(rb"[a-zA-Z_$][a-zA-Z_$0-9]*", node.text),
             "expected a simple identifier")
    return node.text


def _number(node):
    node = loops._plain(node)
    if node.type in {"integer", "unary_operator"}:
        return iterations._integer(node)
    sign = 1
    if node.type == "unary_expression":
        pair = parts(node)
        _require(len(pair) == 2 and pair[0].type in {"+", "-"}, "expected a signed int")
        sign, node = (-1 if pair[0].type == "-" else 1), pair[1]
    _require(node.type == "decimal_integer_literal" and node.end_byte - node.start_byte <= 10
             and node.text.isdigit(), "expected a decimal int literal")
    number = sign * int(node.text)
    _require(-(1 << 31) <= number < 1 << 31, "int literal outside supported range")
    return number


def _comparison(node):
    node = loops._plain(node)
    terms = parts(node)
    _require(node.type in {"binary_expression", "comparison_operator"} and len(terms) == 3
             and terms[1].type in loops._COMPARE, "expected one counter comparison")
    left, op, right = loops._plain(terms[0]), terms[1].type, loops._plain(terms[2])
    if right.type == "identifier":
        left, op, right = right, loops._SWAP[op], left
    return _name(left), op, _number(right)


def _single(stmt):
    terms = children(stmt)
    _require(stmt.type == "expression_statement" and len(terms) == 1, "expected one statement expression")
    return terms[0]


def _seed(stmt):
    if stmt.type == "local_variable_declaration":
        terms = parts(stmt)
        _require(len(terms) == 3 and terms[0].type == "integral_type" and terms[0].text == b"int"
                 and terms[1].type == "variable_declarator" and terms[2].type == ";",
                 "expected one local int")
        assignment = terms[1]
    else:
        assignment = _single(stmt)
        _require(assignment.type == "assignment", "expected a literal initialization")
    terms = parts(assignment)
    _require(len(terms) == 3 and terms[1].type == "=", "expected one literal initialization")
    return terms[0], _number(terms[2])


def _step(node, name):
    terms = parts(node)
    if node.type == "update_expression" and len(terms) == 2:
        if terms[0].type == "identifier":
            terms.reverse()
        _require(terms[0].type in {"++", "--"} and _name(terms[1]) == name, "ambiguous update")
        return 1 if terms[0].type == "++" else -1
    _require(node.type in {"augmented_assignment", "assignment", "assignment_expression"}
             and len(terms) == 3 and _name(terms[0]) == name, "expected a counter update")
    op, value = terms[1].type, loops._plain(terms[2])
    if op in {"+=", "-="}:
        return _number(value) * (1 if op == "+=" else -1)
    terms = parts(value)
    _require(op == "=" and value.type in {"binary_operator", "binary_expression"}
             and len(terms) == 3 and terms[1].type in {"+", "-"}, "expected a constant step")
    left, op, right = loops._plain(terms[0]), terms[1].type, loops._plain(terms[2])
    if right.type == "identifier" and op == "+":
        left, right = right, left
    _require(_name(left) == name, "ambiguous translated counter")
    return _number(right) * (1 if op == "+" else -1)


@dataclass
class _Counter:
    name: bytes
    start: int
    step: int
    length: int
    cuts: set[int] = field(default_factory=set)

    def split(self, boundary):
        # x(k) is monotone. Isolate a possible equality as well as a crossing
        # between two consecutive values. This also holds for descending x(k).
        q = (boundary - self.start) // self.step
        self.cuts.update(k for k in (q, q + 1) if 0 < k < self.length)


@dataclass
class _Branch:
    test: Callable[[dict], bool]
    yes: list
    no: list


@dataclass
class _Repeat:
    counter: _Counter
    body: list


def _original_lines(ev, file):
    # This counting contract only admits LF and CRLF in the original file.
    # The parser also accepts normalized CR, so its tree cannot attest to this.
    from .engine import _LONE_CR
    data = ev._data[file]
    _require(len(data) <= 65536 and (b"\r" not in data or not _LONE_CR.search(data)),
             "unsupported Python line ending or encoding")


class _Plan:
    """Validate every statement, even beyond a transfer or on an empty path."""

    def __init__(self, root, unit, selected):
        self.python = unit.lang == "python"
        self.selected = selected
        self.found = self.uses_range = False
        self.flags, self.params, self.booleans = set(), set(), set()
        self.callbacks, self.bindings = set(), set()
        self.annotation_assumption = None
        self.active = {}
        self.evidence = []
        fn = unit.node
        self.note("call", selected)
        self.note("function", fn)
        self.function = self.name(fn.child_by_field_name("name"))
        if self.python:
            _require(root.descendant_count <= 2048 and root.end_byte <= 65536 and children(root) == [fn]
                     and [s.type for s in parts(fn)] == ["def", "identifier", "parameters", ":", "block"],
                     "expected an isolated plain function")
            # An alternate decoder can introduce lines too.
            from .units_of_text import _header
            _require(_header(root), "unsupported Python line ending or encoding")
        for arg in children(fn.child_by_field_name("parameters")):
            if self.python:
                if arg.type == "identifier":
                    name, boolean = self.name(arg), True
                else:
                    from .calling_forms import Unsupported, python_formal
                    try:
                        ident, boolean, assumption = python_formal(arg)
                    except Unsupported as exc:
                        raise loops._Unknown(str(exc)) from exc
                    self.annotation_assumption = assumption or self.annotation_assumption
                    name = self.name(ident)
            else:
                terms = parts(arg)
                _require(arg.type == "formal_parameter" and len(terms) == 2
                         and terms[0].type in {"boolean_type", "integral_type"}, "unsupported parameter")
                name, boolean = self.name(terms[1]), terms[0].type == "boolean_type"
            _require(name not in self.params, "ambiguous parameter")
            self.params.add(name)
            if boolean:
                self.booleans.add(name)
        self.body = self.block(children(fn.child_by_field_name("body")), 0, None)
        _require(self.found, "expected a direct statement call")
        if self.python:
            # Python decides locality from *all* bindings in the function.
            _require(not self.callbacks.intersection(self.bindings | self.flags),
                     "callback conflicts with a local binding")

    def name(self, node):
        name = _name(node)
        _require(not self.python or name not in {b"range", b"__debug__", b"__builtins__"},
                 "ambiguous Python binding")
        return name

    def note(self, role, site):
        _budget(len(self.evidence) < 64, "invocation evidence limit exceeded")
        self.evidence.append(dict(role=role, **position(site)))

    def call(self, node):
        if self.python:
            _require(node.type == "call", "unsupported statement or effect")
            callee = self.name(node.child_by_field_name("function"))
        else:
            receiver = node.child_by_field_name("object")
            _require(node.type == "method_invocation" and (not receiver or receiver.type == "this")
                     and not node.child_by_field_name("type_arguments"), "unsupported receiver or statement")
            callee = self.name(node.child_by_field_name("name"))
        _require(callee != self.function and callee not in self.active, "ambiguous callback")
        self.callbacks.add(callee)
        args = node.child_by_field_name("arguments")
        _require(args and args.type == "argument_list", "unsupported arguments")
        for arg in children(args):
            arg = loops._plain(arg)
            if arg.type == "identifier":
                name = self.name(arg)
                _require(name in self.params or name in self.active, "unresolved call argument")
            elif arg.type not in {"true", "false"}:
                _number(arg)
        if node == self.selected:
            self.found = True
            return "count"
        self.note("callback", node)
        return "next"

    def test(self, node, depth=0):
        _budget(depth <= _MAX_DEPTH, "condition depth limit exceeded")
        node = loops._plain(node)
        if node.type in {"true", "false"}:
            truth = node.type == "true"
            return lambda env: truth
        if node.type == "identifier":
            name = self.name(node)
            _require(name in self.booleans, "expected a stable Boolean parameter")
            self.flags.add(name)
            _budget(len(self.flags) <= _MAX_FLAGS, "Boolean decision limit exceeded")
            return lambda env: env[name]
        terms = parts(node)
        if len(terms) == 2 and terms[0].type in {"!", "not"}:
            inner = self.test(terms[1], depth + 1)
            return lambda env: not inner(env)
        if len(terms) == 3 and terms[1].type in {"&&", "||", "and", "or"}:
            left = self.test(terms[0], depth + 1)
            right = self.test(terms[2], depth + 1)
            if terms[1].type in {"&&", "and"}:
                return lambda env: left(env) and right(env)
            return lambda env: left(env) or right(env)
        name, op, limit = _comparison(node)
        _require(name in self.active, "expected an active counter")
        self.active[name].split(limit)
        return lambda env: loops._COMPARE[op](env[name], limit)

    def branch(self, stmt, depth, target):
        condition = stmt.child_by_field_name("condition")
        self.note("guard", condition)
        test = self.test(condition)
        yes = self.block(_suite(stmt.child_by_field_name("consequence")), depth + 1, target)
        no = []
        alternatives = stmt.children_by_field_name("alternative")
        if alternatives:
            alt = alternatives[0]
            _require(len(alternatives) == 1 and (not self.python or alt.type == "else_clause"),
                     "unsupported alternative")
            if self.python:
                alt = alt.child_by_field_name("body")
            no = self.block(_suite(alt), depth + 1, target)
        return _Branch(test, yes, no)

    def builtin_range(self, loop):
        _require([s.type for s in parts(loop)] == ["for", "identifier", "in", "call", ":", "block"],
                 "expected one direct range")
        call = loop.child_by_field_name("right")
        _require(_name(call.child_by_field_name("function")) == b"range", "expected built-in range")
        args = call.child_by_field_name("arguments")
        _require(args and args.type == "argument_list" and 1 <= len(children(args)) <= 3,
                 "expected one to three range arguments")
        numbers = [_number(a) for a in children(args)]
        start, stop = (0, numbers[0]) if len(numbers) == 1 else numbers[:2]
        step = numbers[2] if len(numbers) == 3 else 1
        _require(step, "zero range step")
        self.note("range", call)
        self.uses_range = True
        length = iterations._count(start, "<" if step > 0 else ">", stop, step)
        return _Counter(self.name(loop.child_by_field_name("left")), start, step, length)

    def repeat(self, loop, depth, prior=None):
        _budget(len(self.active) < _MAX_LOOPS, "loop nesting limit exceeded")
        _require(not loop.child_by_field_name("alternative"), "unsupported loop exit")
        self.note("loop", loop)
        body = _suite(loop.child_by_field_name("body"))
        if self.python and prior is None:
            counter = self.builtin_range(loop)
        else:
            if prior is not None:
                _require(body, "missing while update")
                update = _single(body[-1])
                body = body[:-1]
            else:
                seeds = loop.children_by_field_name("init")
                updates = loop.children_by_field_name("update")
                _require(len(seeds) == len(updates) == 1, "expected one initializer and update")
                prior, update = seeds[0], updates[0]
            guard = loop.child_by_field_name("condition")
            _require(guard, "missing counter comparison")
            target, start = _seed(prior)
            name = self.name(target)
            slot, op, stop = _comparison(guard)
            _require(name == slot, "ambiguous counter")
            step = _step(update, name)
            _require(step, "zero translation")
            finite, _ = loops._prove("python" if self.python else "java", start, op, stop, step)
            _require(finite, "unproved finite counter")
            counter = _Counter(name, start, step, iterations._count(start, op, stop, step))
            self.note("initialization", prior)
            self.note("guard", guard)
            self.note("update", update)
        _require(counter.name not in self.params and counter.name not in self.active,
                 "shared or shadowed counter")
        self.bindings.add(counter.name)
        self.active[counter.name] = counter
        plan = self.block(body, depth + 1, loop.type)
        del self.active[counter.name]
        return _Repeat(counter, plan)

    def block(self, statements, depth, target):
        _budget(depth <= _MAX_DEPTH, "statement depth limit exceeded")
        plan = []
        i = 0
        while i < len(statements):
            stmt = statements[i]
            i += 1
            kind = stmt.type
            if kind in {"pass_statement", "empty_statement", ";"}:
                continue
            if (i < len(statements) and statements[i].type == "while_statement"
                    and kind in {"expression_statement", "local_variable_declaration"}
                    and (kind == "local_variable_declaration" or _single(stmt).type == "assignment")):
                plan.append(self.repeat(statements[i], depth, stmt))
                i += 1
            elif kind == "expression_statement":
                plan.append(self.call(_single(stmt)))
            elif kind == "if_statement":
                plan.append(self.branch(stmt, depth, target))
            elif kind == "for_statement":
                plan.append(self.repeat(stmt, depth))
            elif kind in {"return_statement", "break_statement", "continue_statement"}:
                _require(not children(stmt) and (target or kind == "return_statement"),
                         "expected an unlabelled local transfer")
                _require(kind != "continue_statement" or target != "while_statement",
                         "continue may bypass the while update")
                self.note("transfer", stmt)
                plan.append(kind)
            elif kind == "block":
                plan.extend(self.block(children(stmt), depth + 1, target))
            else:
                raise loops._Unknown("unsupported statement or exceptional control")
        return plan


def _suite(node):
    return children(node) if node.type == "block" else [node]


class _Summary:
    """Compose statement effects. Each loop segment has a constant transfer."""

    def __init__(self):
        self.remaining = _MAX_WORK

    def block(self, plan, env):
        total = 0
        for stage in plan:
            self.remaining -= 1
            _budget(self.remaining >= 0, "invocation work limit exceeded")
            if isinstance(stage, _Branch):
                count, outcome = self.block(stage.yes if stage.test(env) else stage.no, env)
            elif isinstance(stage, _Repeat):
                count, outcome = self.repeat(stage, env)
            elif stage in {"count", "next"}:
                count, outcome = int(stage == "count"), "next"
            else:
                return total, stage
            total += count
            _budget(total < _MAX_COUNT, "invocation count limit exceeded")
            if outcome != "next":
                return total, outcome
        return total, "next"

    def repeat(self, stage, env):
        c = stage.counter
        cuts = [0, *sorted(c.cuts), c.length]
        total = 0
        for begin, end in zip(cuts, cuts[1:]):
            if end == begin:
                continue
            # All comparisons against this counter are invariant on [begin, end).
            # Other counters have independent, constant bounds. No supported
            # statement can carry state from one iteration to the next.
            scope = env.copy()
            scope[c.name] = c.start + c.step * begin
            count, outcome = self.block(stage.body, scope)
            if outcome == "return_statement":
                return total + count, outcome
            if outcome == "break_statement":
                return total + count, "next"
            total += (end - begin) * count
            _budget(total < _MAX_COUNT, "invocation count limit exceeded")
        return total, "next"


def describe(flow, file: str, node: Node, unit) -> dict:
    """Count this site under explicit callback assumptions, without executing source."""
    base = dict(kind="invocation-count", scope="per-function-entry")
    if isinstance(node, Node):
        base.update(position(node))
    try:
        root = flow.ev.root_of(file)
        _require(root and not root.has_error and unit.lang == flow.ev.language_of(file)
                 and unit.lang in {"python", "java"} and isinstance(node, Node)
                 and node.type == ("call" if unit.lang == "python" else "method_invocation")
                 and node.parent and node.parent.type == "expression_statement"
                 and flow.ev.exact_node(file, *node.byte_range) == node and enclosing(node) == unit.node
                 and unit.node.type in {"function_definition", "method_declaration"},
                 "unsupported invocation selection or snapshot")
        _budget(unit.node.descendant_count <= 2048 and unit.node.end_byte - unit.node.start_byte <= 65536,
                 "invocation syntax limit exceeded")
        if unit.lang == "python":
            _original_lines(flow.ev, file)
        plan = _Plan(root, unit, node)
        flags = sorted(plan.flags)
        summary = _Summary()
        counts = [summary.block(plan.body, dict(zip(flags, values)))[0]
                  for values in product((False, True), repeat=len(flags))]
        lo, hi = min(counts), max(counts)
        assumptions = ["valid program and ordinary execution",
                       "direct callbacks resolve, return normally and have no side effects"]
        if plan.uses_range:
            assumptions.append("standard Python builtins")
        if plan.annotation_assumption:
            assumptions.append(plan.annotation_assumption)
        if flags and plan.python:
            assumptions.append("branch parameters are plain booleans")
        result = dict(base, complete=True, reasons=[], status="exact" if lo == hi else "range",
                      minCount=str(lo), maxCount=str(hi), assumptions=assumptions, evidence=plan.evidence)
        if lo == hi:
            result["count"] = str(lo)
        return result
    except loops._Unknown as exc:
        if is_strict():
            raise Unsupported(str(exc)) from exc
        reason = str(exc)
    except (ValueError, RecursionError) as exc:
        if is_strict():
            legacy_failure(exc)
        reason = "unsupported invocation structure"
    return dict(base, complete=False, status="unknown", reasons=[reason], assumptions=[], evidence=[])
