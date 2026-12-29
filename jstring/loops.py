"""Progress of a pure, single-counter loop, conditional on reaching its first test.

No interpretation of a source fragment. Verify the shape of the entire cycle,
then reason over x(k) = start + k * step in mathematical integers. Java also
requires a proof that each executed translation is representable as an int.
"""
from __future__ import annotations

import operator

from .control import _LOOPS
from .ir import contains
from .predicates import declared, parts
from .structure import FUNCTIONS, position

_MAX_BODY = 32
_MAX_SYNTAX = 512
_COMPARE = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge,
            "==": operator.eq, "!=": operator.ne}
_SWAP = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "==": "==", "!=": "!="}
_WRITES = {"assignment", "augmented_assignment", "assignment_expression", "update_expression"}


class _Unknown(Exception):
    """All messages are fixed strings, never formatted source or values."""


def _select(ir, node):
    if node == ir.node:
        headers = [b["id"] for b in ir.blocks if b["kind"] == "loop"]
        if len(headers) != 1:
            raise _Unknown("expected one loop in the selected unit")
        node = ir.nodes[headers[0]].parent
    else:
        for _ in range(64):
            if node is None or node == ir.node or node.type in _LOOPS:
                break
            node = node.parent
        else:
            raise _Unknown("loop selection limit exceeded")
    if node is None or node.type not in _LOOPS:
        raise _Unknown("no selected loop")
    if (node.type != "while_statement" and not (ir.lang == "java" and node.type == "for_statement")
            or node.child_by_field_name("alternative") is not None):
        raise _Unknown("unsupported loop form")
    if node.descendant_count > _MAX_SYNTAX:
        raise _Unknown("loop syntax limit exceeded")
    selected = ir.selected(node)
    if len(selected) != 1:
        raise _Unknown("ambiguous loop header")
    h = selected[0]
    if (ir.blocks[h]["kind"] != "loop" or ir.nodes[h].parent != node
            or ir.blocks[h]["reachable"] is not True):
        raise _Unknown("unavailable loop header")
    return node, h


def _cycle(ir, loop, h):
    """Find a single normal entry and a straight-line path back to h."""
    incoming = [[] for _ in ir.blocks]
    for edge in ir.edges:
        incoming[edge["to"]].append(edge)
    exits = [e for e in ir.edges if e["from"] == h and e["kind"] == "false"]
    arms = [(dst, kind) for dst, kind in ir.succ[h] if kind != "false"]
    implicit = ir.nodes[h].type == "for"
    if (len(exits) != int(not implicit) or len(arms) != 1
            or arms[0][1] != ("next" if implicit else "true")):
        raise _Unknown("unsupported loop edges")
    src, (dst, label) = h, arms[0]
    update = None
    seen = set()
    while dst != h:
        if len(seen) >= _MAX_BODY:
            raise _Unknown("loop body limit exceeded")
        if (dst in seen or len(incoming[dst]) != 1 or len(ir.succ[dst]) != 1
                or not contains(loop, ir.nodes[dst])
                or ir.blocks[dst]["kind"] not in {"statement", "update"}):
            raise _Unknown("loop body requires one normal path")
        seen.add(dst)
        if ir.code[dst]:
            if len(ir.code[dst]) != 1 or update is not None:
                raise _Unknown("multiple loop operations")
            update = dst
        elif ir.nodes[dst].type not in {"pass_statement", "empty_statement", ";"}:
            raise _Unknown("unsupported empty operation")
        src, (dst, label) = dst, ir.succ[dst][0]
        if label not in {"next", "back"}:
            raise _Unknown("unsupported loop transfer")
    back = {"from": src, "to": h, "kind": label}
    entries = [e for e in incoming[h] if e != back]
    if len(entries) != 1 or len(incoming[h]) != 2:
        raise _Unknown("ambiguous loop entry")
    entry = entries[0]["from"]
    init = loop.children_by_field_name("init")
    if init and init != [ir.nodes[entry]]:
        raise _Unknown("unsupported loop initializer")
    return entry, update, back, dict(exits[0]) if exits else None


def _plain(node):
    # Do not strip casts, conversions or other wrappers.
    while node.type == "parenthesized_expression":
        children = parts(node)
        if len(children) != 3:
            raise _Unknown("unsupported loop operand")
        node = children[1]
    return node


def _integer(flow, lang, node):
    node = _plain(node)
    sign = 1
    if node.type in {"unary_operator", "unary_expression"}:
        pair = parts(node)
        if len(pair) != 2 or pair[0].type not in {"+", "-"}:
            raise _Unknown("unsupported integer sign")
        sign = -1 if pair[0].type == "-" else 1
        node = _plain(pair[1])
    if (node.type not in {"integer", "decimal_integer_literal"}
            or node.end_byte - node.start_byte > 32 or not node.text.isdigit()):
        raise _Unknown("expected a signed decimal integer")
    value = flow.constant(node, lang)
    if value.kind != "integer" or not value.exact:
        raise _Unknown("integer literal outside exact model")
    return sign * value.values[0]


def _guard(flow, ir, h):
    """Return either a fixed Boolean or a comparison with the local on the left."""
    node = _plain(ir.nodes[h])
    if node.type in {"true", "false", "for"}:
        return node.type != "false"
    if node.type not in {"binary_expression", "comparison_operator"}:
        raise _Unknown("unsupported loop test")
    terms = parts(node)
    if len(terms) != 3 or terms[1].type not in _COMPARE:
        raise _Unknown("expected a single integer comparison")
    left, op, right = _plain(terms[0]), terms[1].type, _plain(terms[2])
    if right.type == "identifier":
        left, op, right = right, _SWAP[op], left
    bound = _integer(flow, ir.lang, right)
    if left.type != "identifier":
        return _COMPARE[op](_integer(flow, ir.lang, left), bound)
    return left, op, bound


def _write(ir, block, slot):
    """Check the raw statement as well as its lowered target and read set."""
    if len(ir.code[block]) != 1:
        raise _Unknown("expected a single local write")
    ins = ir.code[block][0]
    if ins.slot != slot or ins.conditional or ins.action.kind not in {"bind", "invalidate"}:
        raise _Unknown("expected an unconditional counter write")
    stmt = ir.nodes[block]
    if stmt.descendant_count > _MAX_SYNTAX:
        raise _Unknown("counter syntax limit exceeded")
    if stmt.type == "expression_statement":
        exprs = [n for n in stmt.named_children if not n.is_extra]
        if len(exprs) != 1:
            raise _Unknown("unsupported counter statement")
        stmt = exprs[0]
    if stmt.type == "local_variable_declaration":
        declarators = stmt.children_by_field_name("declarator")
        if len(declarators) != 1:
            raise _Unknown("expected a single declarator")
        stmt = declarators[0]
    elif stmt.type not in _WRITES:
        raise _Unknown("unsupported counter write")
    if ins.action.target.parent != stmt:
        raise _Unknown("indirect counter write")
    return ins, parts(stmt)


def _translation(flow, ir, block, slot):
    if block is None:
        return 0
    ins, terms = _write(ir, block, slot)
    if len(ins.reads) != 1 or ir.bindings.declaration(ins.reads[0]) != slot:
        raise _Unknown("expected a single counter read")
    if len(terms) == 2 and ir.lang == "java":
        op = terms[1] if terms[0] == ins.action.target else terms[0]
        if op.type in {"++", "--"}:
            return 1 if op.type == "++" else -1
    if len(terms) != 3 or terms[0] != ins.action.target:
        raise _Unknown("unsupported counter update")
    op, rhs = terms[1].type, _plain(terms[2])
    if op in {"+=", "-="}:
        step = _integer(flow, ir.lang, rhs)
        return step if op == "+=" else -step
    if op != "=" or rhs.type not in {"binary_operator", "binary_expression"}:
        raise _Unknown("expected a constant translation")
    terms = parts(rhs)
    if len(terms) != 3 or terms[1].type not in {"+", "-"}:
        raise _Unknown("expected an additive update")
    left, op, right = _plain(terms[0]), terms[1].type, _plain(terms[2])
    if op == "+" and right == ins.reads[0]:
        left, right = right, left
    if left != ins.reads[0]:
        raise _Unknown("expected a translated counter")
    step = _integer(flow, ir.lang, right)
    return step if op == "+" else -step


def _counter(flow, unit, h, entry, update, name):
    ir = unit.ir
    slot = ir.bindings.declaration(name)
    if slot is None or slot in ir.params or ir.code[h][0].reads != (name,):
        raise _Unknown("expected a local counter")
    if ir.lang == "java":
        declaration = slot.parent.parent
        if (slot.parent.type != "variable_declarator" or declaration.type != "local_variable_declaration"
                or declared(slot, ir.lang) != "integer"
                or any(n.type == "modifiers" for n in declaration.named_children)):
            raise _Unknown("expected an unmodified local int declaration")
    if (ir.blocks[entry]["kind"] not in {"statement", "init"}
            or ir.succ[entry] != [(h, "next")]):
        raise _Unknown("expected an immediate counter initialization")
    seed, terms = _write(ir, entry, slot)
    if (seed.reads or len(terms) != 3 or terms[0] != seed.action.target or terms[1].type != "="):
        raise _Unknown("expected a literal counter initialization")
    start = _integer(flow, ir.lang, terms[2])
    step = _translation(flow, ir, update, slot)

    # The entry definition must dominate the initial test. Subsequent tests
    # must see exactly the same slot, with no additional reaching definitions.
    reaching = unit.reaching
    uses = [u for u, n in zip(reaching.uses, reaching.use_nodes) if n == name and u["block"] == h]
    if reaching.reasons or len(uses) != 1 or uses[0]["mayBeUnassigned"]:
        raise _Unknown("incomplete counter definitions")
    writes = {entry} if update is None else {entry, update}
    definitions = [reaching.defs[d] for d in uses[0]["definitions"]]
    if (len(definitions) != len(writes) or {d["block"] for d in definitions} != writes
            or any(d["slot"] != ir.slots[slot] or not d["reachable"] for d in definitions)):
        raise _Unknown("ambiguous counter definitions")
    return start, step


def _prove(lang, start, op, limit, step):
    if not _COMPARE[op](start, limit):
        return True, "false-guard"
    if step == 0:
        return False, "fixed-guard"

    # Derive the first failing test directly. The only persistent nonconstant
    # cases preserve the sign or a nonzero residue of the distance to the bound.
    if op == "==":
        count, proof = 1, "single-transition"
    elif op == "!=":
        count, remainder = divmod(limit - start, step)
        if remainder or count <= 0:
            if lang == "java":
                raise _Unknown("counter may wrap before exit")
            return False, "residue-invariant" if remainder else "outward-invariant"
        proof = "exact-hit"
    else:
        direction = 1 if op in {"<", "<="} else -1
        distance = direction * (limit - start) + int(op in {"<=", ">="})
        stride = direction * step
        if stride < 0:
            if lang == "java":
                raise _Unknown("counter may wrap before exit")
            return False, "outward-invariant"
        # ceil(distance / stride) decreases by one on each taken iteration.
        count, proof = (distance + stride - 1) // stride, "descending-rank"
    # Monotonicity traps every intermediate value between these endpoints.
    # The final update matters even if the next guard would already be false.
    if lang == "java" and not -(1 << 31) <= start + count * step < 1 << 31:
        raise _Unknown("counter may wrap before exit")
    return True, proof


def _location(role, block, node):
    return dict(role=role, block=block, **position(node))


def describe(flow, file, node, unit):
    """Describe the innermost selected loop or the sole loop in a function."""
    try:
        if unit.lang not in {"python", "java"} or unit.node.type not in FUNCTIONS:
            raise _Unknown("unsupported loop scope or language")
        ir = unit.ir
        if any("limit exceeded" in reason for reason in ir.reasons):
            raise _Unknown("loop graph limit exceeded")
        if ir.reasons or ir.graph is not unit.cfg:
            raise _Unknown("incomplete or exceptional loop graph")
        loop, h = _select(ir, node)
        entry, update, back, exit_edge = _cycle(ir, loop, h)
        guard = _guard(flow, ir, h)
        evidence = [_location("loop", h, loop), _location("guard", h, ir.nodes[h])]
        if type(guard) is bool:
            if update is not None or loop.child_by_field_name("init") is not None:
                raise _Unknown("fixed guard requires an empty cycle")
            bounded, proof = (False, "fixed-guard") if guard else (True, "false-guard")
        else:
            name, op, limit = guard
            start, step = _counter(flow, unit, h, entry, update, name)
            bounded, proof = _prove(unit.lang, start, op, limit, step)
            evidence.append(_location("initialization", entry, ir.nodes[entry]))
            if update is not None:
                evidence.append(_location("update", update, ir.nodes[update]))
    except _Unknown as exc:
        return dict(kind="loop-progress", status="unknown", complete=False, reasons=[str(exc)],
                    bounded=None, proof=None, header=None, backEdge=None, exitEdge=None, evidence=[])
    return dict(kind="loop-progress", status="bounded" if bounded else "persistent",
                complete=True, reasons=[], bounded=bounded, proof=proof, header=h,
                backEdge=back, exitEdge=exit_edge, evidence=evidence)
