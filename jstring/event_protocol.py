"""Explicit finite-state observations on one ordinary statement CFG.

Observe incoming states on every finite visit, then apply the selected event
before taking the outgoing edge. Calls have ordinary continuation by assumption.
No conclusion about feasibility or eventual arrival follows.
"""
from __future__ import annotations

from dataclasses import dataclass

from tree_sitter import Node

from .decision_errors import is_strict
from .event_order import OrderContract, _Unknown, _bind, _location
from .structure import enclosing


@dataclass(frozen=True, slots=True, repr=False)
class ProtocolContract:
    """Row i gives the next state for every state on visiting events[i].

    Select a statement for "before" or "after", or the whole function for
    "exit". All nodes must belong to the selected function in this tree.
    """
    file: str
    node: Node
    events: tuple[Node, ...]
    transitions: tuple[tuple[int, ...], ...]
    initial: int
    allowed: tuple[int, ...]
    phase: str


def _table(file, contract):
    if type(contract) is not ProtocolContract:
        raise _Unknown("explicit event protocol contract required")
    if (type(file) is not str or len(file) > 512 or type(contract.file) is not str
            or len(contract.file) > 512 or type(contract.phase) is not str
            or contract.phase not in ("before", "after", "exit")):
        raise _Unknown("expected a source file and an observation phase")
    events, rows, allowed = contract.events, contract.transitions, contract.allowed
    if (type(events) is not tuple or not 1 <= len(events) <= 16
            or not all(isinstance(e, Node) for e in events)):
        raise _Unknown("expected one to sixteen statement events")
    if (type(rows) is not tuple or len(rows) != len(events) or type(rows[0]) is not tuple
            or not 1 <= len(rows[0]) <= 8):
        raise _Unknown("expected one total transition row per event over one to eight states")
    count = len(rows[0])

    def valid(s):
        return type(s) is int and 0 <= s < count

    if any(type(row) is not tuple or len(row) != count or not all(map(valid, row)) for row in rows):
        raise _Unknown("incomplete or invalid state transition")
    if (not valid(contract.initial) or type(allowed) is not tuple or len(allowed) > count
            or not all(map(valid, allowed)) or len(set(allowed)) != len(allowed)):
        raise _Unknown("invalid initial or allowed states")


def _locations(flow, file, node, unit, contract, *, literal_returns=False, ticket_returns=False,
               defer_rust_conditions=False, defer_rust_locals=False):
    events = contract.events
    # The shared function, tree, language, preprocessing and syntax checks
    # need only one walk. Check the remaining anchors by declaration identity.
    _bind(flow, file, node, unit, OrderContract(contract.file, contract.node, events[0]),
          literal_returns=literal_returns, ticket_returns=ticket_returns,
          defer_rust_conditions=defer_rust_conditions, defer_rust_locals=defer_rust_locals)
    if (contract.phase == "exit") != (node == unit.node):
        raise _Unknown("select the whole function only for its normal exit")
    if any(enclosing(e) != unit.node for e in events[1:]):
        raise _Unknown("events must belong to one function in the selected tree")


def _validate(flow, file, node, unit, contract, *, literal_returns=False, ticket_returns=False,
              defer_rust_conditions=False, defer_rust_locals=False):
    _table(file, contract)
    _locations(flow, file, node, unit, contract, literal_returns=literal_returns,
               ticket_returns=ticket_returns, defer_rust_conditions=defer_rust_conditions,
               defer_rust_locals=defer_rust_locals)


def _ordinary(flow, file, node, unit, contract, plans):
    """Reuse only ordinary syntax and CFG positions within one bound batch."""
    _table(file, contract)
    if plans is not None:
        # A balance specification also uses this exact statement model.
        # Keep the event order and the actual (not just declared) target.
        key = flow, unit, file, node, contract.file, contract.node, contract.events, contract.phase
        if key in plans:
            return plans[key]
    _locations(flow, file, node, unit, contract)
    result = _anchors(file, node, unit, contract)
    if plans is not None and len(plans) < 4:
        plans[key] = result
    return result


def _anchors(file, node, unit, contract, *, locate_target=_location):
    cfg = unit.cfg
    report = cfg.describe(node)
    if not report["complete"]:
        raise _Unknown("incomplete statement control flow")
    blocks = report["blocks"]
    if not 2 <= len(blocks) <= 256 or len(report["edges"]) > 1024:
        raise _Unknown("event graph limit exceeded")
    owners = cfg.block_nodes()
    if contract.phase == "exit":
        # The selected syntax is the function. Control maps it to entry.
        # Only the synthetic exit merges returns and ordinary fallthrough.
        end = node.end_byte
        target = dict(file=file, block=1, line=node.end_point.row + 1,
                      byteOffset=dict(start=end, end=end))
        if (report["selectedBlock"] != 0 or blocks[0]["kind"] != "entry" or blocks[1]["kind"] != "exit"
                or owners[1] != node or any(blocks[1][k] != target[k] for k in ("line", "byteOffset"))):
            raise _Unknown("unconfirmed function exit")
    else:
        target = locate_target(file, node, report, owners)
    sites = [_location(file, event, cfg.describe(event), owners) for event in contract.events]
    if len({site["block"] for site in sites}) != len(sites):
        raise _Unknown("event locations must identify distinct statement blocks")
    return report, target, sites


def _routes(report, target, table, initial):
    """One shortest route per reachable incoming state and prior-visit flag."""
    outgoing = [[] for _ in report["blocks"]]
    for edge in report["edges"]:
        outgoing[edge["from"]].append(edge["to"])
    entry = (0, initial, False)
    pending, parent = [entry], {entry: None}
    witnesses, remaining = [], 8192
    for step in pending:
        block, state, seen = step
        following = table[block][state] if block in table else state
        if block == target:
            reverse = []
            cursor = step
            while cursor is not None:
                if not remaining:
                    raise _Unknown("event witness length limit exceeded")
                remaining -= 1
                reverse.append(cursor[0])
                cursor = parent[cursor]
            witnesses.append(dict(before=state, after=following, repeated=seen, blocks=reverse[::-1]))
        # Keep exploring past the target. A back edge can reach it again in
        # another state, or in the same state with a different visit flag.
        for successor in outgoing[block]:
            next_step = (successor, following, seen or block == target)
            if next_step not in parent:
                parent[next_step] = step
                pending.append(next_step)
    if bool(witnesses) != report["blocks"][target]["reachable"]:
        raise _Unknown("inconsistent target reachability")
    return witnesses


def describe(flow, file: str, node: Node, unit, *, contract: ProtocolContract | None = None,
             _plans=None) -> dict:
    """Compare the selected phase's reachable states with an explicit allowed set."""
    try:
        graph, target, sites = _ordinary(flow, file, node, unit, contract, _plans)
        table = {site["block"]: row for site, row in zip(sites, contract.transitions, strict=True)}
        witnesses = _routes(graph, target["block"], table, contract.initial)
    except (_Unknown, ValueError, RecursionError) as exc:
        if is_strict() and not isinstance(exc, _Unknown):
            raise
        reason = str(exc) if isinstance(exc, _Unknown) else "unsupported event nesting"
        return dict(kind="event-protocol", complete=False, status="unknown", phase="unknown",
                    reasons=[reason], assumptions=[], before=[], after=[], states=[],
                    events=[], target=None, witnesses=[])
    before = sorted({w["before"] for w in witnesses})
    after = sorted({w["after"] for w in witnesses})
    selected = after if contract.phase == "after" else before
    accepted = sum(s in contract.allowed for s in selected)
    status = ("unreachable" if not selected else "all" if accepted == len(selected)
              else "none" if not accepted else "mixed")
    return dict(kind="event-protocol", complete=True, status=status, phase=contract.phase,
                reasons=[], assumptions=["intraprocedural statement paths", "independent condition outcomes",
                                         "ordinary continuation of atomic evaluations"],
                before=before, after=after, states=list(selected), events=sites,
                target=target, witnesses=witnesses)
