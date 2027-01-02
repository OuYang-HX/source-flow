"""Demand-driven read-before-overwrite facts for completed local writes.

An obligation is the least fixed point of "reads here, or preserves the
slot and has a nonempty set of successors which all satisfy the obligation".
Explore its dual: cut paths at their first read, overwrite, exit or back edge
in the remaining graph. Thus an infinite read-free path defeats 'must', even
when every *exiting* path reads. A shared continuation is not a cycle.

Results concern direct lexical reads on syntactic CFG paths. They say nothing
about feasibility, observable effects, or whether a write can be removed.
An opaque operation before the first cut invalidates the whole answer.
"""
from __future__ import annotations

from .ir import contains
from .predicates import declared, parts
from .structure import FUNCTIONS, position

_MAX_WORK = 8192
_MAX_EVIDENCE = 64
_MAX_EXPRESSION = 256
_ECMA = {"javascript", "typescript", "tsx", "arkts"}
_PRIMITIVES = {"boolean", "integer", "float"}
_LITERALS = {"true", "false", "boolean_literal", "integer", "float", "int_literal",
             "number", "number_literal", "float_literal", "integer_literal",
             "decimal_integer_literal", "hex_integer_literal", "octal_integer_literal",
             "binary_integer_literal", "decimal_floating_point_literal", "character_literal"}
_BINARY = {"binary_expression", "binary_operator", "comparison_operator"}
_EAGER = {"+", "-", "*", "==", "!=", "===", "!==", "is", "is not", "<", "<=", ">", ">="}
_EXCEPTION = {"exception", "throw", "catch", "uncaught", "finally"}


class _Unknown(Exception):
    """No partial positive or negative proof may escape a failed search."""


def _outer(node):
    """Recover the parent before grouping was removed by IR lowering."""
    parent = node.parent
    while parent and parent.type in {"parenthesized_expression", "expression_list"}:
        parent = parent.parent
    return parent


def _plain_slots(ir):
    """Propagate scalar storage through direct copies in declaration order."""
    initial = {ins.slot: ins.action.value for code in ir.code for ins in code
               if ins.slot is not None and ins.action.target == ins.slot}
    plain = set()
    for slot in ir.slots:
        storage = declared(slot, ir.lang)
        if storage in _PRIMITIVES:
            plain.add(slot)
        elif storage == "infer" and (value := initial.get(slot)) is not None:
            if (parent := _outer(value)) and parent.type == "cast_expression":
                continue
            if value.type in _LITERALS or value.type == "identifier" and ir.bindings.declaration(value) in plain:
                plain.add(slot)
    return plain


class ReadObligations:
    """Share the immutable IR, definition/use IDs and lazy summaries in one unit."""

    def __init__(self, reaching):
        self.reaching = reaching
        self.ir = ir = reaching.ir
        self.reasons = list(reaching.reasons)
        if self.reasons:
            return
        if ir.node.type not in FUNCTIONS:
            self.reasons.append("requires a function-local binding")
            return
        self.plain = _plain_slots(ir)
        params = ir.node.child_by_field_name("parameters")
        self.defaults = ir.lang in _ECMA and params is not None and any(
            p.type == "assignment_pattern" or p.child_by_field_name("value") for p in params.named_children)
        self.uses = {(u["block"], n): u for u, n in zip(reaching.uses, reaching.use_nodes, strict=True)}
        self.starts = {(b, ins.action.target): i + 1 for b, code in enumerate(ir.code)
                       for i, ins in enumerate(code) if ins.slot is not None}
        self.exceptional = {b for b, edges in enumerate(ir.succ)
                            if any(label in _EXCEPTION for _, label in edges)}
        self.effects = {}
        self.results = {}

    def _expression(self, node, reads):
        """Check eager evaluation. 'effect' can fail *after* these operands.

        A use in the IR is only a candidate: conditional, unevaluated, or
        unbound operands and user-defined conversions need stronger evidence.
        """
        kind, lang = node.type, self.ir.lang
        if kind in _LITERALS:
            # Tree-sitter uses the same token for BigInt and Number. Mixing
            # them in arithmetic can throw before the next instruction.
            if kind == "number" and lang in _ECMA and (node.end_byte - node.start_byte > 80 or node.text.endswith(b"n")):
                return "other"
            return "plain"
        if kind in {"null", "null_literal", "none", "nil", "string_literal",
                    "interpreted_string_literal", "raw_string_literal"}:
            return "other"
        if kind == "string" and all(c.type in {"string_start", "string_content", "string_end",
                                               "string_fragment", "escape_sequence"} for c in node.named_children):
            return "other"
        if kind == "identifier":
            slot = self.ir.bindings.declaration(node)
            if slot is None:
                raise _Unknown("unresolved identifier")
            reads.append(node)
            return "plain" if slot in self.plain else "other"
        if kind in {"condition_clause", "parenthesized_expression", "expression_list", "switch_label"}:
            children = [c for c in node.named_children if not c.is_extra]
            if len(children) == 1:
                return self._expression(children[0], reads)
        if kind in _BINARY or kind in {"unary_expression", "unary_operator", "not_operator"}:
            items = parts(node)
            if len(items) != (3 if kind in _BINARY else 2):
                raise _Unknown("unsupported operator shape")
            op = items[-2].type
            if op not in (_EAGER if kind in _BINARY else {"+", "-", "!", "not"}):
                raise _Unknown("conditional or unsupported operator")
            operands = [self._expression(n, reads) for n in items if n != items[-2]]
            if "effect" in operands:
                raise _Unknown("possibly throwing operand")
            if op in {"===", "!==", "is", "is not"} or op == "!" and lang in _ECMA:
                return "plain"
            if "other" in operands:
                if lang in _ECMA or lang == "python":
                    return "effect"
                raise _Unknown("unproven primitive conversion")
            if op in {"+", "-", "*"} and lang in {"c", "cpp", "rust", "python"}:
                return "effect"  # No overflow proof.
            return "plain"
        raise _Unknown("conditional or unsupported expression: " + kind)

    def _effect(self, block, index):
        """Only return uses whose evaluation precedes the next possible effect."""
        ir = self.ir
        ins = ir.code[block][index]
        a, value = ins.action, ins.action.value
        if ins.conditional or a.kind not in {"bind", "invalidate", "return", "expr", "test"}:
            raise _Unknown("conditional or unsupported instruction")
        reads = [a.target] if a.compound else []
        form = "plain"
        if value is not None:
            if value.descendant_count > _MAX_EXPRESSION:
                raise _Unknown("read expression limit exceeded")
            # Missing C-style conditions are synthetic unconditional loop heads.
            if value.type in {"for", "loop"} and ir.blocks[block]["kind"] == "loop":
                if any(label != "next" for _, label in ir.succ[block]):
                    raise _Unknown("iterator effects")
            else:
                if (parent := _outer(value)) and parent.type == "cast_expression":
                    raise _Unknown("unmodeled cast")
                form = self._expression(value, reads)
        if set(reads) != set(ins.reads):
            raise _Unknown("unmodeled local access")
        if ir.blocks[block]["kind"] == "case" and reads and ir.lang in {"c", "cpp", "java"}:
            raise _Unknown("unevaluated case label")
        if ir.lang == "go" and a.kind == "return" and value is None:
            result = ir.node.child_by_field_name("result")
            if result and result.type == "parameter_list":
                raise _Unknown("implicit named result read")
        if ins.slot is not None and ir.lang in _ECMA and ins.slot != a.target:
            decl = ins.slot.parent
            if decl and decl.type == "variable_declarator":
                keyword = decl.parent.child_by_field_name("kind")
                if (keyword and keyword.type == "const") or a.target.start_byte < ins.slot.start_byte:
                    raise _Unknown("invalid lexical write")
        first = {}
        for name in reads:
            use = self.uses.get((block, name))
            if use is None or use["mayBeUnassigned"]:
                raise _Unknown("unproven initialized read")
            first.setdefault(use["slot"], use)
        # Reads happen before an update. Dynamic operations (including Python
        # truth conversion) can invoke code before a *later* read is reached.
        barrier = form == "effect"
        if a.compound:
            if ir.lang == "java" and (ins.slot not in self.plain or form != "plain"):
                raise _Unknown("possible unboxing in update")
            if value is not None:
                parent = _outer(a.target)
                op = parent and parent.child_by_field_name("operator")
                if not op or op.type not in {"+=", "-=", "*="}:
                    raise _Unknown("unsupported compound operation")
            barrier |= ir.lang not in {"java", "go"}
        if a.kind == "test" and form != "plain" and ir.lang not in _ECMA:
            barrier = True
        if ir.lang == "java" and ins.slot is not None and value is not None:
            if (ins.slot in self.plain) != (form == "plain"):
                barrier = True  # Possible boxing or unboxing.
        return first, barrier

    def _checked(self, block, index):
        key = block, index
        if key not in self.effects:
            try:
                self.effects[key] = self._effect(block, index)
            except _Unknown as exc:
                self.effects[key] = str(exc)
        effect = self.effects[key]
        if isinstance(effect, str):
            raise _Unknown(effect)
        return effect

    def _search(self, definition, name, *, capture=None):
        """Visit the selected write's suffix once, then each full block at most once."""
        ir = self.ir
        block, slot = definition["block"], definition["slot"]
        if not definition["reachable"]:
            raise _Unknown("unreachable definition")
        # Local edges alone cannot account for references, overloaded
        # operators, volatile reads or implicit destructors.
        if ir.lang in {"c", "cpp", "rust"} and len(self.plain) != len(ir.slots):
            raise _Unknown("unproven native scalar storage")
        if self.defaults and definition["kind"] == "parameter":
            raise _Unknown("unmodeled parameter initialization")
        if definition["kind"] in {"iteration", "catch"}:
            raise _Unknown("implicit binding effects")
        offset = 0 if block == 0 else self.starts[block, name]
        if offset:
            # Verify the write shape, but do not count its own operands as
            # reads of the new value, even if the same name occurs on the RHS.
            self._checked(block, offset - 1)
        stack = [(block, offset, False)]
        active, done, uses, stops = set(), set(), set(), set()
        budget = _MAX_WORK
        while stack:
            b, start, leaving = stack.pop()
            key = b, start
            if leaving:
                active.remove(key)
                done.add(key)
                continue
            if key in done:
                continue
            if key in active:
                stops.add((b, "cycle"))
            elif b == 1:
                stops.add((b, "exit"))
                if capture is not None:
                    capture[key] = ("exit", None)
            else:
                budget -= 1 + len(ir.succ[b]) + len(ir.code[b]) - start
                if budget < 0:
                    raise _Unknown("read traversal limit exceeded")
                if b in self.exceptional:
                    raise _Unknown("exceptional control flow")
                active.add(key)
                stack.append((b, start, True))
                for i in range(start, len(ir.code[b])):
                    first, barrier = self._checked(b, i)
                    if slot in first:
                        use = first[slot]
                        if definition["id"] not in use["definitions"]:
                            raise _Unknown("inconsistent definition-use evidence")
                        uses.add(use["id"])
                        if capture is not None:
                            capture[key] = ("read", use["id"])
                        break
                    if barrier:
                        raise _Unknown("possible effect before read")
                    target = ir.code[b][i].slot
                    if target is not None and ir.slots[target] == slot:
                        stops.add((b, "overwrite"))
                        if capture is not None:
                            capture[key] = ("overwrite", ir.code[b][i].action.target)
                        break
                else:
                    if not ir.succ[b]:
                        raise _Unknown("incomplete control flow")
                    if capture is not None:
                        capture[key] = ("flow", [(dst, 0) for dst, _ in ir.succ[b]])
                    stack.extend((dst, 0, False) for dst, _ in ir.succ[b])
            if len(uses) + len(stops) > _MAX_EVIDENCE:
                raise _Unknown("read evidence limit exceeded")
        if not uses and not stops:
            raise _Unknown("missing path evidence")
        status = "never" if not uses else "may" if stops else "must"
        return dict(status=status, reasons=[], firstUses=sorted(uses),
                    stops=[dict(block=b, kind=k) for b, k in sorted(stops)])

    def _row(self, definition, name):
        index = definition["id"]
        if index not in self.results:
            try:
                result = self._search(definition, name)
            except _Unknown as exc:
                result = dict(status="unknown", reasons=[str(exc)], firstUses=[], stops=[])
            self.results[index] = dict(id=index, block=definition["block"], slot=definition["slot"],
                                       kind=definition["kind"], **position(name), **result)
        return self.results[index]

    def describe(self, node):
        reasons = set(self.reasons)
        rows = []
        if not reasons:
            for definition, name in zip(self.reaching.defs, self.reaching.def_nodes, strict=True):
                if definition["kind"] != "uninitialized" and contains(node, name):
                    row = self._row(definition, name)
                    rows.append(row)
                    reasons.update(row["reasons"])
            if not rows:
                reasons.add("no selected local write")
        result = dict(kind="read-obligations", complete=not reasons, reasons=sorted(reasons),
                      selectedDefinitions=[r["id"] for r in rows], definitions=rows)
        if len(rows) <= 1:
            result["status"] = rows[0]["status"] if rows else "unknown"
        return result


def describe(unit, node):
    return unit.read_obligations.describe(node)
