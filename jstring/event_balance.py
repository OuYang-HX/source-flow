"""A signed balance and its prefix history on ordinary statement paths.

The caller declares every change to one abstract quantity. A history bit
records any earlier excursion, including an out-of-range initial value.
This adapter reuses the event protocol's anchors and finite product search.
"""
from __future__ import annotations

from dataclasses import dataclass

from tree_sitter import Node

from .decision_errors import is_strict
from . import event_protocol
from .event_order import _Unknown


@dataclass(frozen=True, slots=True, repr=False)
class BalanceContract:
    """Apply deltas[i] at events[i]. All signed inputs must fit in 32 bits."""

    file: str
    node: Node
    events: tuple[Node, ...]
    deltas: tuple[int, ...]
    initial: int
    lower: int
    upper: int
    phase: str


_Pair = tuple[int, bool]
_LIMIT = 64


def _anchors(flow, file, node, unit, contract, plans=None):
    if type(contract) is not BalanceContract:
        raise _Unknown("explicit event balance contract required")
    events, deltas = contract.events, contract.deltas
    if (type(events) is not tuple or not 1 <= len(events) <= 16
            or type(deltas) is not tuple or len(deltas) != len(events)):
        raise _Unknown("expected one delta per event at one to sixteen distinct sites")
    if any(type(n) is not int or not -(1 << 31) <= n < (1 << 31)
           for n in (contract.initial, contract.lower, contract.upper, *deltas)):
        raise _Unknown("expected signed 32-bit balance inputs")
    if contract.lower > contract.upper:
        raise _Unknown("empty balance interval")

    # The one-state identity is used only for the shared syntax and location
    # checks. Numeric transitions below use the exact reachable balances.
    spec = event_protocol.ProtocolContract(contract.file, contract.node, events, ((0,),) * len(events),
                                           0, (0,), contract.phase)
    return event_protocol._ordinary(flow, file, node, unit, spec, plans)


def _prefixes(graph, target):
    """Discard edges that cannot occur in any finite entry-to-target prefix.

    The target is not absorbing. Paths leaving it and returning later matter.
    A drifting cycle after the last possible visit must not consume the budget.
    """
    incoming = [[] for _ in graph["blocks"]]
    for edge in graph["edges"]:
        incoming[edge["to"]].append(edge["from"])
    pending, relevant = [target], {target}
    for block in pending:
        for parent in incoming[block]:
            if parent not in relevant:
                relevant.add(parent)
                pending.append(parent)
    return dict(graph, edges=[e for e in graph["edges"] if e["to"] in relevant])


@dataclass(slots=True)
class _Row:
    """Lazy transition row indexed by the protocol's current state."""

    delta: int
    lower: int
    upper: int
    seen: set[_Pair]

    def __getitem__(self, state: _Pair) -> _Pair:
        value, crossed = state
        value += self.delta
        following = value, crossed or not self.lower <= value <= self.upper
        self.seen.add(following)
        if len(self.seen) > _LIMIT:
            raise _Unknown("balance state limit exceeded")
        return following


def _status(checks):
    values = set(checks)
    if not values:
        return "unreachable"
    if len(values) == 2:
        return "mixed"
    return "all" if True in values else "none"


def describe(flow, file: str, node: Node, unit, *, contract: BalanceContract | None = None,
             _plans=None) -> dict:
    """Return exact arrivals, departures and prefix compliance, or abstain."""
    try:
        graph, target, sites = _anchors(flow, file, node, unit, contract, _plans)
        low, high = contract.lower, contract.upper
        start = contract.initial, not low <= contract.initial <= high
        seen = {start}
        events = [dict(site, delta=d) for site, d in zip(sites, contract.deltas, strict=True)]
        table = {e["block"]: _Row(e["delta"], low, high, seen) for e in events}
        block = target["block"]
        visits = event_protocol._routes(_prefixes(graph, block), block, table, start)
    except (_Unknown, ValueError, RecursionError) as exc:
        if is_strict() and not isinstance(exc, _Unknown):
            raise
        reason = str(exc) if isinstance(exc, _Unknown) else "unsupported event nesting"
        return dict(kind="event-balance", complete=False, status="unknown", currentStatus="unknown",
                    phase="unknown", reasons=[reason], assumptions=[], before=[], after=[], balances=[],
                    states=[], events=[], target=None, witnesses=[])

    witnesses = []
    for visit in visits:
        a, prior = visit["before"]
        b, ever = visit["after"]
        witnesses.append(dict(before=a, after=b, everOutsideBefore=prior, everOutsideAfter=ever,
                              repeated=visit["repeated"], blocks=visit["blocks"]))
    phase = contract.phase
    selected = sorted({visit["after" if phase == "after" else "before"] for visit in visits})
    return dict(kind="event-balance", complete=True, reasons=[], phase=phase,
                status=_status(not crossed for _, crossed in selected),
                currentStatus=_status(low <= value <= high for value, _ in selected),
                assumptions=["intraprocedural statement paths", "independent condition outcomes",
                             "ordinary continuation of atomic evaluations",
                             "declared events account for all changes to one mathematical integer balance"],
                before=sorted({w["before"] for w in witnesses}), after=sorted({w["after"] for w in witnesses}),
                balances=sorted({value for value, _ in selected}),
                states=[dict(balance=value, everOutside=crossed) for value, crossed in selected],
                events=events, target=target, witnesses=witnesses)
