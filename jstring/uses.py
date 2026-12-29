"""First lexical uses after a completed Java local write.

For each expression retain two independent facts: the possible first reads,
and the values still possible on paths with no read. Only the latter flow
into a subsequent operand, an overwrite or another CFG block. These are
overapproximations. A mixed result establishes neither necessity nor absence.
"""
from __future__ import annotations

import operator
from typing import NamedTuple

from .predicates import declared, parts

_WORK = 8192
_EXPRESSION = 256
_EVIDENCE = 64
_BOOLEAN = frozenset((False, True))
_OTHER = frozenset((None,))
_EMPTY = frozenset()
_COMPARE = {"==": operator.eq, "!=": operator.ne, "<": operator.lt, ">": operator.gt,
            "<=": operator.le, ">=": operator.ge}
_BIT = {"&": operator.and_, "|": operator.or_, "^": operator.xor}


class _Unknown(Exception):
    pass


class _Expression(NamedTuple):
    kind: str
    unread: frozenset = _OTHER
    first: frozenset = _EMPTY


def _require(condition, reason="unsupported local expression"):
    if not condition:
        raise _Unknown(reason)


def _binary(op, left, right):
    kind = left.kind
    _require(kind == right.kind and kind in {"integer", "boolean"}, "unsupported operand conversion")
    if op in {"&&", "||"}:
        _require(kind == "boolean")
        gate = op == "&&"
        if gate not in left.unread:
            return left
        return _Expression(kind, (left.unread - {gate}) | right.unread, left.first | right.first)

    first = left.first | (right.first if left.unread else _EMPTY)
    if op in _COMPARE or op in _BIT and kind == "boolean":
        _require(kind == "integer" or op in {"==", "!="} or op in _BIT)
        fn = _COMPARE.get(op) or _BIT[op]
        if not left.unread or not right.unread:
            unread = _EMPTY
        elif None in left.unread or None in right.unread:
            unread = _BOOLEAN
        else:
            unread = frozenset(fn(x, y) for x in left.unread for y in right.unread)
        return _Expression("boolean", unread, first)
    # These primitive operations have no abrupt arithmetic exit. Do not
    # interpret wrapped Java integer results as unbounded integer constants.
    _require(kind == "integer" and (op in {"+", "-", "*", "<<", ">>", ">>>"} or op in _BIT))
    return _Expression(kind, _OTHER if left.unread and right.unread else _EMPTY, first)


def _choice(test, yes, no):
    _require(test.kind == "boolean" and yes.kind == no.kind, "unsupported conditional conversion")
    first, unread = test.first, _EMPTY
    for truth, arm in ((True, yes), (False, no)):
        if truth in test.unread:
            first |= arm.first
            unread |= arm.unread
    if yes.kind != "boolean" and len(unread) > 1:
        unread = _OTHER
    return _Expression(yes.kind, unread, first)


def _storage(slot, *, result=False):
    kind = declared(slot, "java", result=result)
    context = slot if result else slot.parent
    if context.type == "variable_declarator":
        if kind == "infer":
            initial = context.child_by_field_name("value")
            if initial and initial.type in {"true", "false"}:
                return "boolean"
            if (initial and initial.type == "decimal_integer_literal"
                    and initial.end_byte - initial.start_byte <= 32 and initial.text.isdigit()):
                return "integer"
        _require(not context.child_by_field_name("dimensions"))
        context = context.parent
    hint = context.child_by_field_name("type")
    if (kind == "unknown" and hint and hint.type == "integral_type" and hint.end_byte - hint.start_byte == 4
            and hint.text == b"long" and not context.child_by_field_name("dimensions")):
        return "long"
    _require(kind in {"integer", "boolean", "float", "string"}, "unsupported local storage")
    return kind


def _compatible(dest, value):
    return (dest == value or dest in {"long", "float"} and value == "integer"
            or dest == "string" and value == "null")


def _rhs(target):
    parent = target.parent
    if parent.type == "variable_declarator":
        return parent.child_by_field_name("value")
    if parent.type == "assignment_expression":
        return parent.child_by_field_name("right")
    return None


def _location(file, row):
    return dict(file=file, id=row["id"], slot=row["slot"], block=row["block"],
                line=row["line"], byteOffset=dict(row["byteOffset"]))


class _Query:
    def __init__(self, flow, file, unit, node, *, refinement=None):
        self.flow, self.file, self.ir = flow, file, unit.ir
        self.reaching = r = unit.reaching
        _require(not r.reasons and self.ir.graph is unit.cfg, "incomplete or exceptional local graph")
        self.uses = {(u["block"], name): u for u, name in zip(r.uses, r.use_nodes, strict=True)}
        self.writes = {(d["block"], name): d for d, name in zip(r.defs, r.def_nodes, strict=True)}
        selected = [d for (_, name), d in self.writes.items() if name == node]
        _require(len(selected) == 1 and selected[0]["kind"] in {"assignment", "update"}
                 and selected[0]["reachable"], "expected a reachable initialized local write")
        self.definition = selected[0]
        self.slot = self.ir.bindings.declaration(node)
        _require(self.slot is not None and self.slot not in self.ir.params
                 and self.slot.parent.type == "variable_declarator"
                 and self.slot.parent.parent.type == "local_variable_declaration",
                 "expected an ordinary local binding")
        self.work = _WORK
        self.refinement = refinement
        self.partition = None
        self.correlated = False

    def _charge(self, amount=1):
        self.work -= amount
        _require(self.work >= 0, "local use work limit exceeded")

    def _literal(self, node):
        if node.type in {"true", "false"}:
            return _Expression("boolean", frozenset((node.type == "true",)))
        if node.type == "null_literal":
            return _Expression("null")
        if node.type in {"decimal_integer_literal", "decimal_floating_point_literal"}:
            _require(node.end_byte - node.start_byte <= 32, "literal limit exceeded")
            value = self.flow.constant(node, "java")
            _require(value.exact and value.kind in {"integer", "float"}, "unsupported primitive literal")
            return _Expression(value.kind, frozenset(value.values) if value.kind == "integer" else _OTHER)
        return None

    def _name(self, node):
        slot = self.ir.bindings.declaration(node)
        use = self.uses.get((self.block, node))
        _require(slot is not None and use and not use["mayBeUnassigned"] and use["definitions"],
                 "unproven initialized local read")
        kind = _storage(slot)
        self.seen.append(node)
        if slot == self.slot and (self.partition is None or self.partition.observing):
            return _Expression(kind, _EMPTY, frozenset((use["id"],)))
        # Refine only another local's unique reaching literal. Do not follow
        # copy chains, hidden conversions, updates or path-dependent values.
        if kind in {"integer", "boolean"} and len(use["definitions"]) == 1:
            index = use["definitions"][0]
            if self.reaching.defs[index]["kind"] == "assignment":
                value = _rhs(self.reaching.def_nodes[index])
                literal = self._literal(value) if value else None
                if literal and literal.kind == kind:
                    return literal
        if kind == "boolean" and self.refinement is not None:
            if self.partition is not None:
                return _Expression(kind, frozenset((self.partition.read(slot),)))
            # A single, unchanged input used only once does not require
            # splitting. Copies and redefinitions may hide correlations.
            if not self.correlated:
                defs = use["definitions"]
                first = self.reaching.defs[defs[0]]
                self.correlated = (len(defs) != 1 or first["kind"] != "parameter"
                                   or len(first["uses"]) > 1)
        return _Expression(kind, _BOOLEAN if kind == "boolean" else _OTHER)

    def _expr(self, node, depth=0):
        self._charge()
        _require(node is not None and node.descendant_count <= _EXPRESSION and depth < 48,
                 "local expression limit exceeded")
        if node.type == "identifier":
            return self._name(node)
        if literal := self._literal(node):
            return literal
        items = parts(node)
        if node.type == "parenthesized_expression" and len(items) == 3:
            return self._expr(items[1], depth+1)
        if node.type == "unary_expression" and len(items) == 2:
            arg = self._expr(items[1], depth+1)
            if items[0].type == "!" and arg.kind == "boolean":
                return _Expression("boolean", frozenset(not x for x in arg.unread), arg.first)
            _require(items[0].type in {"+", "-", "~"} and arg.kind == "integer")
            return _Expression("integer", _OTHER if arg.unread else _EMPTY, arg.first)
        if node.type == "binary_expression" and len(items) == 3:
            return _binary(items[1].type, self._expr(items[0], depth+1), self._expr(items[2], depth+1))
        if node.type == "ternary_expression" and len(items) == 5:
            return _choice(*(self._expr(items[i], depth+1) for i in (0, 2, 4)))
        raise _Unknown("conditional, effectful or unsupported operand")

    def _assignment(self, ins):
        target = ins.action.target
        syntax = target.parent
        if target != ins.slot:
            declaration = ins.slot.parent
            if declaration.type == "variable_declarator":
                declaration = declaration.parent
            _require(not any(n.type == "modifiers" for n in declaration.named_children),
                     "write to a modified declaration")
        dest = _storage(ins.slot)
        if syntax.type == "update_expression":
            _require(ins.action.compound and dest == "integer")
            return self._name(target)
        value = _rhs(target)
        if value is None:
            _require(syntax.type == "variable_declarator" and not ins.action.compound)
            return _Expression("void")
        if ins.action.compound:
            op = syntax.child_by_field_name("operator")
            _require(op is not None and op.type.endswith("="), "unsupported compound update")
            expr = _binary(op.type[:-1], self._name(target), self._expr(value))
        else:
            expr = self._expr(value)
        _require(_compatible(dest, expr.kind), "unsupported storage conversion")
        return expr

    def _instruction(self, block, ins):
        self._charge()
        self.block, self.seen = block, []
        kind, node = ins.action.kind, self.ir.nodes[block]
        _require(not ins.conditional, "conditional local write")
        if ins.slot is not None and kind in {"bind", "invalidate"}:
            expr = self._assignment(ins)
        elif kind == "test" and self.ir.blocks[block]["kind"] in {"loop", "branch"}:
            if node.type == "for":
                _require(node.parent.type == "for_statement" and
                         all(label == "next" for _, label in self.ir.succ[block]), "implicit iteration")
                expr = _Expression("boolean", frozenset((True,)))
            else:
                expr = self._expr(node)
            _require(expr.kind == "boolean", "non-primitive test")
        elif kind == "return" and node.type == "return_statement":
            values = [n for n in node.named_children if not n.is_extra]
            _require(len(values) <= 1)
            expr = self._expr(values[0]) if values else _Expression("void")
            if values:
                _require(_compatible(_storage(self.ir.node, result=True), expr.kind), "unsupported return conversion")
        else:
            raise _Unknown("unmodeled operation before first read")
        _require(tuple(self.seen) == ins.reads, "unmodeled read order")
        return expr

    def _continuations(self, block, offset, first, stops):
        ir = self.ir
        truth = None
        for ins in ir.code[block][offset:]:
            effect = self._instruction(block, ins)
            for index in effect.first:
                use = self.reaching.uses[index]
                _require(self.definition["id"] in use["definitions"], "inconsistent reaching write")
                first.add(index)
            if not effect.unread:
                return []
            if ins.slot == self.slot:
                overwrite = self.writes.get((block, ins.action.target))
                _require(overwrite and overwrite["slot"] == self.definition["slot"], "unmodeled overwrite")
                stops.add(("overwrite", block, overwrite["id"]))
                return []
            if ins.action.kind == "test":
                truth = effect.unread
        return self._edges(block, truth)

    def _edges(self, block, truth):
        pending = []
        for dst, label in self.ir.succ[block]:
            self._charge()
            if label in {"true", "false"}:
                _require(truth is not None, "unmodeled branch")
                if (label == "true") not in truth:
                    continue
            elif label not in {"next", "return", "break", "continue", "back"}:
                raise _Unknown("exceptional or unsupported control flow")
            pending.append(dst)
        _require(pending, "missing normal continuation")
        return pending

    def run(self, node):
        block = self.definition["block"]
        code = self.ir.code[block]
        start = [i for i, ins in enumerate(code) if ins.action.target == node and ins.slot == self.slot]
        _require(len(start) == 1, "missing write instruction")
        # Check the selected operation but discard all of its own reads. On
        # a subsequent visit to the same block the full prefix executes again.
        self._instruction(block, code[start[0]])
        stack = [(block, start[0]+1, False)]
        active, done, first, stops = set(), set(), set(), set()
        while stack:
            self._charge()
            b, offset, leaving = stack.pop()
            key = b, offset
            if leaving:
                active.remove(key)
                done.add(key)
            elif key in active:
                # A cycle in the residual graph admits an infinite unread
                # path. Shared joins already in done do not have this effect.
                stops.add(("cycle", b, None))
            elif b == 1:
                stops.add(("exit", b, None))
            elif key not in done:
                active.add(key)
                stack.append((b, offset, True))
                stack.extend((dst, 0, False) for dst in self._continuations(b, offset, first, stops))
            _require(len(first) + len(stops) <= _EVIDENCE, "first use evidence limit exceeded")
        _require(first or stops, "missing read or stop evidence")
        if self.correlated and len(first) + len(stops) > 1 and self.work > 0:
            first, stops = self.refinement(self, block, start[0], first, stops)
        status = "never" if not first else "must" if not stops else "unknown"
        return dict(kind="local-write-uses", status=status, complete=status != "unknown",
                    reasons=["possible read and unread paths"] if status == "unknown" else [],
                    definition=dict(_location(self.file, self.definition), kind=self.definition["kind"]),
                    firstUses=[_location(self.file, self.reaching.uses[i]) for i in sorted(first)],
                    stops=[dict(kind=k, block=b, definition=d) for k, b, d in sorted(stops)])


def describe(flow, file, node, unit):
    """Select the destination identifier of one local assignment or update."""
    if unit.lang in {"javascript", "typescript", "tsx", "arkts"}:
        from .ecma_uses import describe as ecma
        return ecma(flow, file, node, unit)
    return _describe(flow, file, node, unit, refinement=None)


def _describe(flow, file, node, unit, *, refinement):
    try:
        _require(unit.lang == "java" and unit.node.type == "method_declaration"
                 and node is not None and node.type == "identifier", "expected a Java local destination")
        _require(flow.ev.exact_node(file, *node.byte_range) == node
                 and flow.ev.exact_node(file, *unit.node.byte_range) == unit.node,
                 "write is outside this snapshot")
        return _Query(flow, file, unit, node, refinement=refinement).run(node)
    except _Unknown as exc:
        return dict(kind="local-write-uses", status="unknown", complete=False, reasons=[str(exc)],
                    definition=None, firstUses=[], stops=[])
