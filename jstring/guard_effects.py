"""Opt-in bounded Java observations for guards with local primitive writes.

The ordinary IR deliberately stops at an unmodeled guard write. Reuse its
lexical declarations, intraprocedural CFG and int32 primitive operations;
validate a separate typed expression plan before following any edge. Never
replace a prior answer or make a type-only bound into a finite observation.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from tree_sitter import Node

from .int_summaries import _COMPARE, _Unknown, _name, _parts, _require
from .integer_storage import _operation
from .model import children
from .predicates import parts
from .structure import position

_WORK, _INPUTS, _SITES = 32768, 16, 96
_TYPES = {b"int": "int", b"boolean": "boolean"}
_MATH = {"+", "-", "*", "/", "%"}
_ASSIGN = {"=", "+=", "-=", "*=", "/=", "%="}
_SHAPE = "expected an ordinary static int or boolean method in a plain Java class"
_BAD = "unsupported or ill-typed primitive expression"
_BODY = "expected initialized locals, assignments, if branches and returns"
_SCOPE = "unresolved, duplicate or shadowed local binding"


@dataclass(slots=True)
class _Budget:
    limit: int
    used: int = 0

    def spend(self, n=1):
        _require(n <= self.limit - self.used, "guard work limit exceeded")
        self.used += n


@dataclass(frozen=True, slots=True)
class _Term:
    node: Node
    kind: str
    op: str
    # Literal value, declaration identity or token anchoring a decision.
    item: int | bool | Node | None = None
    args: tuple[_Term, ...] = ()


def _scope(flow, file, selected, unit):
    _require(
        type(file) is str
        and len(file) <= 512
        and isinstance(selected, Node)
        and unit
        and unit.lang == "java"
        and unit.node.type == "method_declaration",
        _SHAPE,
    )
    method = unit.node
    ev = flow.ev
    root = ev.root_of(file)
    _require(
        root
        and ev.language_of(file) == "java"
        and not root.has_error
        and ev.exact_node(file, *selected.byte_range) == selected
        and ev.exact_node(file, *method.byte_range) == method,
        "expected exact Java syntax in this snapshot",
    )
    _require(
        root.end_byte <= 32768 and root.descendant_count <= 4096 and method.descendant_count <= 1024,
        "source or method size limit exceeded",
    )
    _require(b"\\u" not in ev._data[file], "unsupported Java Unicode escapes")
    top = children(root)
    _require(len(top) == 1 and top[0].type == "class_declaration", _SHAPE)
    try:
        (name, body), _ = _parts(top[0], ["identifier", "class_body"], {"public", "final"})
        members = children(body)
        _require(
            _name(name) not in {b"permits", b"record", b"sealed", b"var", b"yield"}
            and method in members
            and len(members) <= 12
            and all(m.type == "method_declaration" for m in members)
            and len({_name(m.child_by_field_name("name")) for m in members}) == len(members),
            _SHAPE,
        )
        declared = method.child_by_field_name("type")
        _require(declared and declared.text in _TYPES, _SHAPE)
        (result, _, formals, block), mods = _parts(
            method,
            [declared.type, "identifier", "formal_parameters", "block"],
            {"public", "private", "protected", "final", "static"},
        )
        _require("static" in mods, _SHAPE)
    except _Unknown:
        raise _Unknown(_SHAPE) from None
    return _TYPES[result.text], formals, block


class _Plan:
    def __init__(self, flow, file, selected, unit, budget, max_inputs, max_evidence):
        self.result, formals, body = _scope(flow, file, selected, unit)
        self.budget = budget
        budget.spend(unit.node.descendant_count)
        self.selected = selected
        self.target = self.result if selected == unit.node else None
        self.max_evidence = max_evidence
        self.sites = set()
        self.writes = 0
        self.effect = False
        self.bindings = unit.bindings
        _require(not self.bindings.issues and not self.bindings.external_writes(), _SCOPE)
        self.slots = {}
        self.names = set()
        params = children(formals)
        _require(len(params) <= 4 and 1 << len(params) <= max_inputs, "boolean input limit exceeded")
        for p in params:
            fields = children(p)
            _require(
                p.type == "formal_parameter" and [n.type for n in fields] == ["boolean_type", "identifier"],
                "expected plain boolean parameters",
            )
            self._declare(fields[1], "boolean")
        self.params = tuple(self.slots)
        self.statements = {}
        self._statement(body, 0)
        _require(self.effect, "no local write in an if condition")
        _require(self.target, "expected a method or an evaluated expression")
        _require(set(self.slots) == {n for n, *_ in self.bindings.references()}, _SCOPE)
        self._connect(unit)

    def _declare(self, node, kind):
        name = _name(node)
        _require(name not in self.names and self.bindings.declaration(node) == node, _SCOPE)
        _require(len(self.slots) < 32, "local declaration limit exceeded")
        self.slots[node] = kind
        self.names.add(name)

    def _reference(self, node):
        _name(node)
        slot = self.bindings.declaration(node)
        _require(slot in self.slots, _SCOPE)
        return slot

    def _site(self, node):
        self.sites.add(node)
        _require(len(self.sites) <= self.max_evidence, "guard evidence limit exceeded")

    def _statement(self, node, depth):
        _require(depth <= 32, "statement depth limit exceeded")
        kind = node.type
        fields = children(node)
        if kind == "block":
            for child in fields:
                self._statement(child, depth + 1)
            return
        if kind == "if_statement":
            _require(len(fields) in (2, 3) and fields[0].type == "parenthesized_expression", _BODY)
            guard = fields[0]
            before = self.writes
            term = self._term(guard)
            _require(term.kind == "boolean", _BAD)
            self.effect |= self.writes != before
            self._site(guard)
            self.statements[guard] = ("branch", term, None)
            for arm in fields[1:]:
                self._statement(arm, depth + 1)
            return
        slot = None
        if kind == "local_variable_declaration":
            _require(
                node.parent.type == "block"
                and len(fields) == 2
                and fields[0].text in _TYPES
                and fields[1].type == "variable_declarator",
                _BODY,
            )
            decl = fields[1]
            bits = parts(decl)
            _require(len(bits) == 3 and bits[1].type == "=" and bits[0].type == "identifier", _BODY)
            slot = bits[0]
            term = self._term(bits[2])
            _require(term.kind == _TYPES[fields[0].text], _BAD)
            self._declare(slot, term.kind)
            self._site(decl)
        elif kind == "expression_statement":
            _require(
                len(fields) == 1 and fields[0].type in ("assignment_expression", "update_expression"), _BODY
            )
            term = self._term(fields[0])
        else:
            _require(kind == "return_statement" and len(fields) == 1, _BODY)
            term = self._term(fields[0])
            _require(term.kind == self.result, _BAD)
        self.statements[node] = ("return" if kind == "return_statement" else "statement", term, slot)

    def _connect(self, unit):
        """Match every statement/guard to the shared CFG, including skipped arms."""
        graph = unit.cfg.describe(unit.node, handles_choices=True)
        _require(graph["complete"], "unsupported control flow")
        nodes = unit.cfg.block_nodes()
        _require(len(nodes) <= 64, "control block limit exceeded")
        _require(len(nodes) == len(self.statements) + 2 and set(nodes[2:]) == self.statements.keys(), _BODY)
        self.steps = [None, None] + [self.statements[n] for n in nodes[2:]]
        self.edges = [{} for _ in nodes]
        for e in graph["edges"]:
            i, j, k = e["from"], e["to"], e["kind"]
            _require(
                k not in self.edges[i] and ((k == "return" and j == 1) or (k != "return" and j > 1)),
                "missing return or invalid transfer",
            )
            self.edges[i][k] = j
        # The shared CFG caches reachability before handles_choices can remove
        # the opaque ternary warning. Recompute structural coverage from the
        # validated edges here. Never turn a missing reachability bit into True.
        reached, pending = set(), [0]
        while pending:
            block = pending.pop()
            if block not in reached:
                reached.add(block)
                pending.extend(self.edges[block].values())
        _require(len(reached) == len(nodes), "unreachable statement or missing return")
        for block in graph["blocks"]:
            i, k = block["id"], block["kind"]
            if i > 1:
                _require(self.steps[i][0] == k, _BODY)
            required = {
                "entry": {"next"},
                "exit": set(),
                "branch": {"true", "false"},
                "statement": {"next"},
                "return": {"return"},
            }.get(k)
            _require(self.edges[i].keys() == required, _BODY)

    def _term(self, node, depth=0):
        _require(depth <= 40, "expression depth limit exceeded")
        expr = self._parse(node, depth + 1)
        if node == self.selected:
            self.target = expr.kind
        return expr

    def _parse(self, node, depth):
        form = node.type
        if form in ("true", "false"):
            return _Term(node, "boolean", "literal", form == "true")
        if form == "decimal_integer_literal":
            raw = node.text
            _require(
                len(raw) <= 10
                and raw.isdigit()
                and (raw == b"0" or raw[:1] != b"0")
                and int(raw) <= 2147483647,
                "unsupported int literal",
            )
            return _Term(node, "int", "literal", int(raw))
        if form == "identifier":
            slot = self._reference(node)
            return _Term(node, self.slots[slot], "read", slot)
        p = parts(node)
        if form == "parenthesized_expression":
            _require(len(p) == 3 and p[0].type == "(" and p[2].type == ")", _BAD)
            value = self._term(p[1], depth)
            return _Term(node, value.kind, "group", args=(value,))
        if form == "unary_expression":
            _require(len(p) == 2 and p[0].type in ("!", "-", "+"), _BAD)
            value = self._term(p[1], depth)
            _require(value.kind == ("boolean" if p[0].type == "!" else "int"), _BAD)
            return _Term(node, value.kind, "unary" + p[0].type, args=(value,))
        if form == "update_expression":
            _require(len(p) == 2, _BAD)
            prefix = p[0].type in ("++", "--")
            op = p[0 if prefix else 1].type
            slot = self._reference(p[1 if prefix else 0])
            _require(op in ("++", "--") and self.slots[slot] == "int", _BAD)
            self.writes += 1
            self._site(node)
            return _Term(node, "int", ("pre" if prefix else "post") + op, slot)
        if form == "assignment_expression":
            _require(len(p) == 3 and p[1].type in _ASSIGN, _BAD)
            slot = self._reference(p[0])
            op = p[1].type
            right = self._term(p[2], depth)
            _require(right.kind == self.slots[slot] and (op == "=" or right.kind == "int"), _BAD)
            self.writes += 1
            self._site(node)
            return _Term(node, right.kind, op, slot, (right,))
        if form == "ternary_expression":
            _require(len(p) == 5 and p[1].type == "?" and p[3].type == ":", _BAD)
            test, left, right = (self._term(x, depth) for x in p[::2])
            _require(test.kind == "boolean" and left.kind == right.kind, _BAD)
            self._site(p[1])
            return _Term(node, left.kind, "?:", p[1], (test, left, right))
        _require(form == "binary_expression" and len(p) == 3, _BAD)
        op = p[1].type
        left = self._term(p[0], depth)
        right = self._term(p[2], depth)
        _require(left.kind == right.kind, _BAD)
        if op in ("&&", "||"):
            _require(left.kind == "boolean", _BAD)
            self._site(p[1])
        elif op not in ("==", "!="):
            _require(left.kind == "int" and (op in _COMPARE or op in _MATH), _BAD)
            if op in ("/", "%"):
                self._site(node)
        return _Term(node, "int" if op in _MATH else "boolean", op, p[1], (left, right))


class _ZeroDivisor(Exception):
    """Interrupt exactly this input, leaving previously completed observations intact."""


class _Path:
    def __init__(self, plan, inputs):
        self.plan = plan
        self.inputs = inputs
        self.state = dict(zip(plan.params, inputs))
        self.events = []
        self.method = plan.selected.type == "method_declaration"
        self.status = "abrupt" if self.method else "unreached"
        self.value = None

    def _event(self, kind, node, value, **extra):
        self.plan.budget.spend()
        self.events.append(dict(kind=kind, value=value, **position(node), **extra))

    def _math(self, expr, op, left, right):
        if op in ("/", "%") and right == 0:
            self._event("error", expr.node, None, operator=expr.op, reason="zero-divisor")
            raise _ZeroDivisor
        return _operation(op, left, right, 32)

    def _store(self, expr, value, **extra):
        slot = expr.item
        self._event("write", expr.node, value, declaration=position(slot), before=self.state[slot], **extra)
        self.state[slot] = value

    def _observe(self, term):
        self.plan.budget.spend()
        selected = term.node == self.plan.selected
        if selected:
            self.status = "abrupt"
        result = self._evaluate(term)
        if selected:
            self.status, self.value = "normal", result
        return result

    def _evaluate(self, t):
        op, args = t.op, t.args
        if op == "literal":
            return t.item
        if op == "read":
            return self.state[t.item]
        if op.startswith(("pre", "post")):
            old = self.state[t.item]
            updated = _operation(op[-1], old, 1, 32)
            self._store(t, updated)
            return old if op.startswith("post") else updated
        if op in _ASSIGN:
            # Compound assignment saves the left value before any RHS writes.
            saved = self.state[t.item]
            right = self._observe(args[0])
            if op == "=":
                self._store(t, right)
                return right
            value = self._math(t, op[0], saved, right)
            self._store(t, value, savedLeft=saved)
            return value
        left = self._observe(args[0])
        if op in ("group", "unary+"):
            return left
        if op == "unary-":
            return _operation("-", 0, left, 32)
        if op == "unary!":
            return not left
        if op in ("&&", "||"):
            take = left if op == "&&" else not left
            self._event("logic", t.item, left, operator=op, rightEvaluated=take)
            return self._observe(args[1]) if take else left
        if op == "?:":
            self._event("choice", t.item, left)
            return self._observe(args[1] if left else args[2])
        right = self._observe(args[1])
        if op in _COMPARE:
            return _COMPARE[op](left, right)
        return self._math(t, op, left, right)

    def run(self):
        block = self.plan.edges[0]["next"]
        termination = "returned"
        return_site = None
        try:
            for _ in range(len(self.plan.steps)):
                self.plan.budget.spend()
                kind, term, slot = self.plan.steps[block]
                value = self._observe(term)
                if kind == "return":
                    return_site = dict(value=value, **position(term.node))
                    if self.method:
                        self.status, self.value = "normal", value
                    break
                edge = "next"
                if kind == "branch":
                    self._event("branch", term.node, value)
                    edge = "true" if value else "false"
                elif slot is not None:
                    self._event("init", slot.parent, value, declaration=position(slot))
                    self.state[slot] = value
                block = self.plan.edges[block][edge]
            else:
                raise _Unknown("incomplete control path")
        except _ZeroDivisor:
            termination = "zero-divisor"
        return dict(
            inputs=list(self.inputs),
            status=self.status,
            value=self.value,
            termination=termination,
            returnSite=return_site,
            events=self.events,
        )


def describe(flow, file, node, unit, *, max_work=_WORK, max_inputs=_INPUTS, max_evidence=_SITES):
    """An explicit supplementary query. Do not substitute it into old reports."""
    loc = position(node) if isinstance(node, Node) else {}
    report = dict(
        kind="guard-effects",
        complete=False,
        basis="unknown",
        storageType=None,
        values=[],
        interval=None,
        inputs=0,
        normal=0,
        abrupt=0,
        unreached=0,
        failures=0,
        rows=[],
        parameters=[],
        assumptions=[],
        reasons=[],
        work=0,
        **loc,
    )
    budget = _Budget(max_work)
    try:
        for n, limit in ((max_work, _WORK), (max_inputs, _INPUTS), (max_evidence, _SITES)):
            _require(type(n) is int and 0 < n <= limit, "invalid guard limit")
        plan = _Plan(flow, file, node, unit, budget, max_inputs, max_evidence)
        rows = [_Path(plan, args).run() for args in product((False, True), repeat=len(plan.params))]
    except _Unknown as exc:
        return dict(report, reasons=[str(exc)], work=budget.used)
    normal = [r["value"] for r in rows if r["status"] == "normal"]
    report.update(
        storageType=plan.target,
        inputs=len(rows),
        normal=len(normal),
        abrupt=sum(r["status"] == "abrupt" for r in rows),
        unreached=sum(r["status"] == "unreached" for r in rows),
        failures=sum(r["termination"] == "zero-divisor" for r in rows),
        parameters=[position(d) for d in plan.params],
        rows=rows,
        work=budget.used,
        assumptions=[
            "ordinary well-formed Java method entry with independent primitive boolean inputs",
            "normal completion of the selected expression or method",
        ],
    )
    if not normal:
        return dict(report, reasons=["no normally completed observation"])
    bounds = dict(lower=min(normal), upper=max(normal)) if plan.target == "int" else None
    return dict(report, complete=True, basis="finite", values=sorted(set(normal)), interval=bounds)
