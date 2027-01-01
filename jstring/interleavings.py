"""Finite interleavings of two explicitly annotated, independent event sequences.

The caller supplies ordinary atomic events and a closed token model. No
callee, runtime, shared object or synchronization behavior is inferred.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass

from tree_sitter import Node

from .event_order import OrderContract, _Unknown, _bind, _location
from .model import children
from .structure import enclosing, position


@dataclass(frozen=True, slots=True, repr=False)
class InterleavingContract:
    """The first lane belongs to file, the second to peer_file.

    Owners are 0 for available, 1 for the first lane and 2 for the peer.
    A signed action takes (+k) or returns (-k) token k. Zero is ordinary.
    window_start optionally selects an earlier zero-based first-lane event.
    """
    file: str
    node: Node
    peer_file: str
    peer: Node
    lanes: tuple[tuple[tuple[Node, int], ...], ...]
    initial: tuple[int, ...]
    window_start: int | None = None


_STEPS = 12
_TOKENS = 4
_STATES = 2 * (_STEPS + 1) ** 2
_REGIONS = ("before", "inside", "after", "unobserved")
_ASSUMPTIONS = (
    "one independent entry per lane",
    "ordinary atomic steps return normally without other effects or reentry",
    "equal token numbers denote one identity, with no external participants",
    "no implicit returns of held tokens on completion",
    "all maximal interleavings of enabled steps",
)


def _require(test, message="expected two ordinary straight-line routines"):
    if not test:
        raise _Unknown(message)


def _parts(node):
    return [c for c in node.children if not c.is_extra]


def _signature(fn, lang):
    """Only simple, parameterless routines. The event model starts at body entry."""
    body = fn.child_by_field_name("body")
    _require(fn.parent and body)
    signature = fn
    if lang in {"c", "cpp"}:
        signature = fn.child_by_field_name("declarator")
        kind = fn.child_by_field_name("type")
        parts = children(fn)
        _require(fn.parent.type == "translation_unit" and signature and signature.type == "function_declarator"
                 and kind and kind.text == b"void" and parts[-3:] == [kind, signature, body]
                 and all(c.type == "storage_class_specifier" and c.text in {b"static", b"inline"}
                         for c in parts[:-3]))
        name = signature.child_by_field_name("declarator")
    else:
        name = fn.child_by_field_name("name")
    params = signature.child_by_field_name("parameters")
    _require(name and name.type == "identifier" and params, "expected a named routine")
    if lang in {"c", "cpp"}:
        args = children(params)
        _require(children(signature) == [name, params] and len(args) <= 1
                 and not any(c.type in {",", "..."} for c in params.children))
        if args:
            declared = args[0].child_by_field_name("type")
            _require(args[0].type == "parameter_declaration" and declared and declared.text == b"void"
                     and children(args[0]) == [declared])
    else:
        _require(not children(params), "expected a parameterless routine")
    if lang == "java":
        result = fn.child_by_field_name("type")
        _require(fn.parent.type == "class_body" and result and result.type == "void_type")
        for item in children(fn):
            if item.type == "modifiers":
                _require(all(c.type in {"static", "public", "protected", "private", "final"} for c in _parts(item)))
            else:
                _require(item in {result, name, params, body})
    elif lang == "python":
        result = fn.child_by_field_name("return_type")
        _require(fn.parent.type == "module" and (not result or result.text == b"None")
                 and children(fn) == [name, params] + ([result] if result else []) + [body])
    elif lang == "go":
        _require(fn.parent.type == "source_file" and children(fn) == [name, params, body])
    elif lang in {"javascript", "typescript", "tsx", "arkts"}:
        result = fn.child_by_field_name("return_type")
        parent = fn.parent
        if parent.type == "export_statement" and children(parent) == [fn]:
            parent = parent.parent
        _require(parent and parent.type == "program" and fn.type == "function_declaration"
                 and children(fn) == [name, params] + ([result] if result else []) + [body])
        if result:
            _require(result.type == "type_annotation" and len(children(result)) == 1
                     and children(result)[0].text == b"void")
    # event_order._bind already validates the complete Rust signature.
    statements = children(body)
    if lang == "go" and len(statements) == 1 and statements[0].type == "statement_list":
        statements = children(statements[0])
    return statements


def _call(statement, lang):
    if statement.type == "expression_statement":
        exprs = children(statement)
        _require(len(exprs) == 1)
        call = exprs[0]
    else:
        _require(lang == "rust")
        call = statement
    _require(call.type in {"call", "call_expression", "method_invocation"},
             "expected an ordinary standalone call")
    name = call.child_by_field_name("name" if lang == "java" else "function")
    args = call.child_by_field_name("arguments")
    _require(name and name.type == "identifier" and args and _parts(call) == [name, args]
             and [n.type for n in _parts(args)] == ["(", ")"], "expected a direct no-argument event")
    return call


def _chain(flow, file, unit):
    """Cache a certified chain of syntax nodes, never an action or an answer."""
    fn = unit.node
    if not hasattr(flow, "_interleaving_units"):
        flow._interleaving_units = OrderedDict()
    cache = flow._interleaving_units
    key = file, unit.lang, fn
    if key in cache:
        cache.move_to_end(key)
        return cache[key]
    _bind(flow, file, fn, unit, OrderContract(file, fn, fn))
    statements = _signature(fn, unit.lang)
    _require(1 <= len(statements) <= _STEPS, "event count outside lane limits")
    cfg = unit.cfg
    graph = cfg.describe(fn)
    _require(graph["complete"] and len(graph["blocks"]) == len(statements) + 2
             and len(graph["edges"]) == len(statements) + 1
             and all(b["reachable"] is True for b in graph["blocks"]), "incomplete or nonlinear event graph")
    owners = cfg.block_nodes()
    chain, indices = [], [0]
    for statement in statements:
        call = _call(statement, unit.lang)
        site = _location(file, call, cfg.describe(call), owners)
        block = site["block"]
        _require(owners[block] == statement and block not in indices, "ambiguous statement identity")
        chain.append((statement, call, block))
        indices.append(block)
    indices.append(1)
    _require({(e["from"], e["to"]) for e in graph["edges"] if e["kind"] == "next"}
             == set(zip(indices, indices[1:])), "requires a single ordinary entry-to-exit path")
    if len(cache) >= 64:
        cache.popitem(last=False)
    cache[key] = tuple(chain)
    return cache[key]


def _lane(flow, file, unit, steps, target, count):
    _require(type(steps) is tuple and 1 <= len(steps) <= _STEPS, "expected one to twelve events per lane")
    chain = _chain(flow, file, unit)
    _require(len(chain) == len(steps), "all lane events must be supplied exactly once")
    sites, selected = [], None
    for i, (step, (statement, call, block)) in enumerate(zip(steps, chain, strict=True)):
        _require(type(step) is tuple and len(step) == 2 and isinstance(step[0], Node)
                 and type(step[1]) is int and -count <= step[1] <= count, "invalid event or token number")
        event, action = step
        _require(event in (statement, call) and flow.ev.exact_node(file, *event.byte_range) == event,
                 "expected an exact event in certified statement order")
        if event == target:
            selected = i
        sites.append(dict(file=file, action=action, block=block, **position(event)))
    _require(selected is not None, "selected anchor missing from its lane")
    return sites, selected


def _validate(flow, file, node, unit, contract):
    c = contract
    _require(type(c) is InterleavingContract, "explicit interleaving contract required")
    _require(all(type(f) is str and 0 < len(f) <= 1024 for f in (file, c.file, c.peer_file))
             and file == c.file and unit and all(isinstance(n, Node) for n in (node, c.node, c.peer))
             and c.node == node, "contract outside the selected location")
    _require(type(c.lanes) is tuple and len(c.lanes) == 2 and type(c.initial) is tuple
             and len(c.initial) <= _TOKENS and all(type(k) is int and 0 <= k <= 2 for k in c.initial),
             "expected two lanes and up to four explicit token owners")
    ev = flow.ev
    _require(ev.language_of(file) == unit.lang == ev.language_of(c.peer_file)
             and ev.exact_node(file, *node.byte_range) == node
             and ev.exact_node(c.peer_file, *c.peer.byte_range) == c.peer
             and enclosing(node) == unit.node, "both anchors must be exact in the same snapshot and language")
    peer_fn = enclosing(c.peer)
    _require(peer_fn != unit.node, "expected two distinct routines")
    first = _lane(flow, file, unit, c.lanes[0], node, len(c.initial))
    peer_unit = flow.unit_for(peer_fn, unit.lang)
    second = _lane(flow, c.peer_file, peer_unit, c.lanes[1], c.peer, len(c.initial))
    return [first[0], second[0]], (first[1], second[1])


def _holdings(sequence, lane, initial):
    """A lane's progress uniquely determines its holdings on every legal run."""
    held = sum(1 << i for i, owner in enumerate(initial) if owner == lane)
    masks = [held]
    for action in sequence:
        if action:
            bit = 1 << (abs(action) - 1)
            _require(bool(held & bit) == (action < 0), "repeated take or return without ownership")
            held ^= bit
        masks.append(held)
    return masks


class _Window:
    """Retain a replayable prefix per reachable peer position in the order graph.

    All incoming edges precede a state in breadth-first expansion. Holdings and
    enabled steps depend only on the two progress counts, so one representative
    per position suffices. Before the peer there is just one history. Afterwards
    there are at most three across both orders for a given pair of counts.
    """

    def __init__(self, start, index, end):
        _require(type(index) is int and 0 <= index < end,
                 "window start must precede the selected first-lane event")
        self.index = index
        self.end = end
        self.paths = {start: {"unobserved": ()}}
        self.proofs = {}

    def advance(self, state, successor, lane, peer_step):
        paths = self.paths.setdefault(successor, {})
        for region, schedule in self.paths[state].items():
            if peer_step:
                # state[0] counts completed events immediately before the peer.
                region = ("before" if state[0] <= self.index else
                          "inside" if state[0] <= self.end else "after")
            if region not in paths:
                paths[region] = schedule + (lane,)

    def terminal(self, state):
        for region, schedule in self.paths[state].items():
            if state[2] == "unobserved":
                region = "unobserved"
            if region not in self.proofs:
                self.proofs[region] = dict(region=region, schedule=list(schedule), progress=list(state[:2]))

    def result(self):
        regions = [r for r in _REGIONS if r in self.proofs]
        return dict(startIndex=self.index, regions=regions, witnesses=[self.proofs[r] for r in regions])


def _search(actions, selected, initial, window_start=None):
    """Acyclic product of two prefixes. Distinguish both joint visit orders."""
    holdings = [_holdings(sequence, i, initial) for i, sequence in enumerate(actions, 1)]
    start = (0, 0, "unobserved")
    window = None if window_start is None else _Window(start, window_start, selected[0])
    parents, pending = {start: None}, [start]
    witnesses, waiting = [], {}
    transitions = 0

    def proof(state, held, blocked):
        schedule, cursor = [], state
        while parents[cursor] is not None:
            cursor, lane = parents[cursor]
            schedule.append(lane)
        owners = [1 if held[0] & (1 << i) else 2 if held[1] & (1 << i) else 0
                  for i in range(len(initial))]
        return dict(progress=list(state[:2]), order=state[2], owners=owners,
                    blocked=blocked, schedule=schedule[::-1])

    for state in pending:
        held = holdings[0][state[0]], holdings[1][state[1]]
        _require(not held[0] & held[1], "inconsistent token ownership")
        advanced, blocked = False, []
        for i in range(2):
            at = state[i]
            if at == len(actions[i]):
                continue
            action = actions[i][at]
            if action > 0 and held[1 - i] & (1 << (action - 1)):
                blocked.append(i + 1)
                continue
            advanced = True
            transitions += 1
            order = state[2]
            if at == selected[i] and state[1 - i] > selected[1 - i]:
                order = "after" if i == 0 else "before"
            successor = state[0] + (i == 0), state[1] + (i == 1), order
            if successor not in parents:
                _require(len(parents) < _STATES, "interleaving state limit exceeded")
                parents[successor] = state, i + 1
                pending.append(successor)
            if window is not None:
                window.advance(state, successor, i + 1, i == 1 and at == selected[1])
        if not advanced:
            _require(len(witnesses) < 96, "terminal witness limit exceeded")
            witnesses.append(proof(state, held, blocked))
            if window is not None:
                window.terminal(state)
        elif blocked and blocked[0] not in waiting:
            waiting[blocked[0]] = proof(state, held, blocked)
    _require(witnesses, "no maximal interleaving")
    statuses = {"blocked" if w["blocked"] else "finish" for w in witnesses}
    orders = {w["order"] for w in witnesses} - {"unobserved"}
    result = dict(status="mixed" if len(statuses) > 1 else next(iter(statuses)),
                  order="both" if len(orders) > 1 else next(iter(orders), "unobserved"),
                  states=len(parents), transitions=transitions, witnesses=witnesses,
                  waiting=[waiting[k] for k in sorted(waiting)])
    if window is not None:
        result["window"] = window.result()
    return result


def describe(flow, file, node, unit, *, contract: InterleavingContract | None = None):
    """Classify maximal schedules conditional on one explicit two-lane model."""
    try:
        lanes, selected = _validate(flow, file, node, unit, contract)
        actions = tuple(tuple(step["action"] for step in lane) for lane in lanes)
        summary = _search(actions, selected, contract.initial, contract.window_start)
        return dict(kind="interleavings", complete=True, reasons=[], assumptions=list(_ASSUMPTIONS),
                    target=lanes[0][selected[0]], peer=lanes[1][selected[1]],
                    lanes=lanes, initial=list(contract.initial), **summary)
    except (_Unknown, ValueError, RecursionError) as ex:
        reason = str(ex) if isinstance(ex, _Unknown) else "unsupported event scope or nesting"
        return dict(kind="interleavings", complete=False, reasons=[reason], assumptions=[],
                    status="unknown", order="unknown", states=None, transitions=None,
                    target=None, peer=None, initial=[], lanes=[], witnesses=[], waiting=[])
