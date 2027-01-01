"""Order of two ordinary statement events in the same function.

The caller designates predecessor A and target B. Classify finite entry-to-B
prefixes of the statement CFG, strictly *before* the last B. This does not
test path feasibility, prove normal continuation, or require that B happens.
"""
from __future__ import annotations

from dataclasses import dataclass

from tree_sitter import Node

from .decision_errors import is_strict
from .structure import FUNCTIONS, enclosing, position


@dataclass(frozen=True, slots=True, repr=False)
class OrderContract:
    """Both locations must be syntax nodes from the queried file's tree."""
    file: str
    node: Node
    predecessor: Node


_LANGUAGES = {"java", "javascript", "typescript", "tsx", "arkts", "python", "go", "c", "cpp", "rust"}
_FUNCTIONS = {"function_definition", "function_declaration", "method_declaration", "method_definition", "function_item"}
_STATEMENTS = {
    "expression_statement", "assignment_statement", "short_var_declaration",
    "inc_statement", "dec_statement", "local_variable_declaration", "lexical_declaration",
    "variable_declaration", "var_declaration", "const_declaration", "declaration",
    "return_statement", "break_statement", "continue_statement", "pass_statement",
}
_CALLS = {"call", "call_expression", "method_invocation"}
_EXCLUDED = FUNCTIONS | {
    "optional_chain", "?.", "async", "throw_statement", "raise_statement",
    "throw_expression", "await", "yield", "await_expression", "yield_expression",
    "statement_expression", "generator_expression", "class_definition", "class_declaration",
}


class _Unknown(Exception):
    pass


def _bind(flow, file, node, unit, contract, *, literal_returns=False, ticket_returns=False,
          defer_rust_conditions=False, defer_rust_locals=False):
    if type(contract) is not OrderContract:
        raise _Unknown("explicit event order contract required")
    if (type(file) is not str or type(contract.file) is not str or file != contract.file
            or not all(isinstance(n, Node) for n in (node, contract.node, contract.predecessor))
            or node != contract.node):
        raise _Unknown("event contract does not match the selected location")
    ev = flow.ev
    root = ev.root_of(file)
    if root is None or unit is None or unit.lang not in _LANGUAGES or ev.language_of(file) != unit.lang:
        raise _Unknown("unsupported source or language")
    data = ev._data[file]
    if len(data) > 16_384 or unit.node.descendant_count > 2048:
        raise _Unknown("event order size limit exceeded")
    if root.has_error or unit.node.type not in _FUNCTIONS:
        raise _Unknown("ordinary function with complete syntax required")
    # An unchanged tree can be shared between snapshots. Matching byte
    # offsets in a separately parsed tree never establish node identity.
    if ev.exact_node(file, *unit.node.byte_range) != unit.node:
        raise _Unknown("function outside the selected tree")
    try:
        if any(enclosing(n) != unit.node for n in (node, contract.predecessor)):
            raise _Unknown("events must belong to one function in the selected tree")
    except ValueError as exc:
        if is_strict():
            raise
        raise _Unknown("event nesting limit exceeded") from exc
    if unit.lang == "rust":
        from .rust_events import validate
        validate(unit.node, literal_returns=literal_returns, ticket_returns=ticket_returns,
                 defer_rust_conditions=defer_rust_conditions, defer_rust_locals=defer_rust_locals)
        return
    if unit.lang in {"c", "cpp"} and any(s in data for s in (b"#", b"%:", b"??", b"\\\n", b"\\\r")):
        raise _Unknown("preprocessing outside the statement model")
    if unit.lang == "java" and b"\\u" in data:
        raise _Unknown("Unicode translation outside the statement model")
    pending = list(unit.node.children)
    while pending:
        child = pending.pop()
        if child.type in _EXCLUDED or child.type.startswith("preproc_"):
            raise _Unknown("unsupported syntax for ordinary statement events")
        pending.extend(child.children)


def _location(file, node, report, owners):
    index = report["selectedBlock"]
    if index is None or report["blocks"][index]["kind"] not in {"statement", "break", "continue", "return"}:
        raise _Unknown("expected an atomic statement event")
    owner = owners[index]
    if owners[0].type == "function_item":
        from .rust_events import anchor
        anchor(node, owner)
        return dict(file=file, block=index, **position(node))
    if owner.type not in _STATEMENTS:
        raise _Unknown("unsupported statement event")
    if node != owner:
        # Some grammars give an expression and its statement the same
        # extent. With distinct spans only the entire standalone call is
        # interchangeable with its statement. Never lift an argument,
        # short-circuited subcall or arbitrary identifier to a CFG event.
        parts = [n for n in owner.named_children if not n.is_extra]
        if (owner.type != "expression_statement" or parts != [node]
                or (node.type not in _CALLS and node.byte_range != owner.byte_range)):
            raise _Unknown("expected a whole statement or standalone call")
    return dict(file=file, block=index, **position(node))


def _routes(report, a, b):
    """Explore the finite product of the graph and two monotone history bits."""
    blocks, edges = report["blocks"], report["edges"]
    if not 2 <= len(blocks) <= 256 or len(edges) > 1024:
        raise _Unknown("event graph limit exceeded")
    successors = [[] for _ in blocks]
    for edge in edges:
        successors[edge["from"]].append(edge["to"])

    start = (0, False, False)
    pending = [start]
    parent = {start: None}
    witnesses = []
    for state in pending:
        block, prior, repeated = state
        if block == b:
            route = []
            cursor = state
            while cursor is not None:
                route.append(cursor[0])
                cursor = parent[cursor]
            witnesses.append(dict(prior=prior, repeated=repeated, blocks=route[::-1]))
        # Observe before advancing either bit, especially when A and B
        # name the same block. Continue past B to find later occurrences.
        for target in successors[block]:
            following = target, prior or block == a, repeated or block == b
            if following not in parent:
                parent[following] = state
                pending.append(following)
    if bool(witnesses) != blocks[b]["reachable"]:
        raise _Unknown("inconsistent statement reachability")
    return witnesses


def _status(witnesses, *, repeated=None):
    values = {w["prior"] for w in witnesses if repeated is None or w["repeated"] == repeated}
    if not values:
        return "unreachable"
    if len(values) == 2:
        return "mixed"
    return "all" if True in values else "none"


def describe(flow, file, node, unit, *, contract=None):
    """Classify every finite visit to node, conditional on the stated CFG model."""
    try:
        _bind(flow, file, node, unit, contract)
        cfg = unit.cfg
        report = cfg.describe(node)
        if not report["complete"]:
            raise _Unknown("incomplete statement control flow")
        owners = cfg.block_nodes()
        target = _location(file, node, report, owners)
        other = contract.predecessor
        predecessor = _location(file, other, cfg.describe(other), owners)
        witnesses = _routes(report, predecessor["block"], target["block"])
    except _Unknown as exc:
        return dict(kind="event-order", complete=False, status="unknown", firstVisit="unknown",
                    repeatVisit="unknown", reasons=[str(exc)], assumptions=[], witnesses=[],
                    predecessor=None, target=None)
    return dict(kind="event-order", complete=True, status=_status(witnesses), reasons=[],
                firstVisit=_status(witnesses, repeated=False), repeatVisit=_status(witnesses, repeated=True),
                assumptions=["intraprocedural statement paths", "independent condition outcomes",
                             "ordinary continuation of atomic evaluations"],
                predecessor=predecessor, target=target, witnesses=witnesses)
