"""Statement-level paths in a bounded acyclic CFG. No feasibility claims."""
from __future__ import annotations

from dataclasses import dataclass

from tree_sitter import Node

from .control import _NESTED
from .structure import position


@dataclass(frozen=True, slots=True, repr=False)
class PathContract:
    """An inclusive upper bound for exactly one function in the supplied tree."""

    file: str
    function: Node
    maximum: int | str


_FUNCTIONS = {
    "java": {"method_declaration"},
    "python": {"function_definition"},
    **{lang: {"function_declaration", "method_definition"} for lang in ("javascript", "typescript", "tsx")},
}
_STATEMENTS = {"expression_statement", "local_variable_declaration", "lexical_declaration",
               "variable_declaration", "empty_statement", "pass_statement", ";"}
_ARMS = {"entry": ["next"], "exit": [], "statement": ["next"], "branch": ["false", "true"],
         "return": ["return"]}


class _Unknown(Exception):
    pass


def _need(test, reason):
    if not test:
        raise _Unknown(reason)


def _maximum(contract, file, node):
    _need(type(contract) is PathContract and type(contract.file) is str and contract.file == file
          and isinstance(contract.function, Node) and contract.function == node, "path contract target mismatch")
    value = contract.maximum
    if (type(value) is str and 1 <= len(value) <= 78 and value.isascii() and value.isdigit()
            and (value == "0" or value[0] != "0")):
        value = int(value)
    _need(type(value) is int and 0 <= value < 10 ** 78, "invalid path limit")
    return value


def _body(node):
    _need(node.descendant_count <= 8192 and node.end_byte - node.start_byte <= 262144,
          "path syntax limit exceeded")
    body = node.child_by_field_name("body")
    _need(body and body.type in {"block", "statement_block"}
          and all(c.type not in {"async", "*"} for c in node.children), "expected an ordinary function body")
    # CFG construction treats nested units as opaque. Keep these outside the
    # metric even when the nested declaration is inside a larger expression.
    stack = [body]
    while stack:
        part = stack.pop()
        _need(part.type not in _NESTED, "nested declaration or function")
        stack.extend(part.named_children)


def _count(graph):
    """Propagate prefix multiplicities once per edge, including parallel arms."""
    if not graph["complete"]:
        raise _Unknown(graph["reasons"][0])
    blocks, edges = graph["blocks"], graph["edges"]
    _need(2 <= len(blocks) <= 256 and len(edges) <= 512, "path graph limit exceeded")
    targets = [[] for _ in blocks]
    incoming = [0] * len(blocks)
    for edge in edges:
        src, dst = edge["from"], edge["to"]
        targets[src].append((edge["kind"], dst))
        incoming[dst] += 1
    for block, arms in zip(blocks, targets, strict=True):
        kind = block["kind"]
        _need(kind in _ARMS and sorted(label for label, _ in arms) == _ARMS[kind],
              "unsupported control transfer or loop")
        _need(kind != "statement" or block["syntax"] in _STATEMENTS, "unsupported statement")
    # Unreachable tails also have to be acyclic. Their initial weight is zero
    # and remains zero even when they join a reachable continuation.
    order = [i for i, degree in enumerate(incoming) if degree == 0]
    paths = [0] * len(blocks)
    paths[0] = 1
    for src in order:
        for _, dst in targets[src]:
            paths[dst] += paths[src]
            incoming[dst] -= 1
            if incoming[dst] == 0:
                order.append(dst)
    _need(len(order) == len(blocks) and paths[1] > 0, "expected an acyclic graph with an exit")
    returns = sum(paths[i] for i, block in enumerate(blocks) if block["kind"] == "return")
    return paths[1], returns


def describe(flow, file: str, node: Node, unit, *, contract: PathContract | None = None) -> dict:
    """Count entry-to-exit edge sequences. Predicates have two structural arms."""
    result = dict(kind="structural-path-count", complete=False, reasons=[])
    if contract is not None:
        result["comparison"] = "unknown"
    try:
        _need(type(file) is str and len(file) <= 512 and isinstance(node, Node)
              and getattr(unit, "node", None) == node and unit.lang == flow.ev.language_of(file)
              and node.type in _FUNCTIONS.get(unit.lang, ())
              and flow.ev.exact_node(file, *node.byte_range) == node, "expected the exact function declaration")
        maximum = None if contract is None else _maximum(contract, file, node)
        _body(node)
        count, returns = _count(unit.cfg.describe(node))
        result.update(complete=True, byteOffset=position(node)["byteOffset"], count=str(count),
                      returns=str(returns), fallthrough=str(count - returns))
        if maximum is not None:
            result["comparison"] = "over-limit" if count > maximum else "within-limit"
    except _Unknown as exc:
        result["reasons"] = [str(exc)]
    return result
