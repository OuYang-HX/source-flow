"""Direct instance access graph. Bind simple names locally before joining method summaries."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from tree_sitter import Node

from .decision_errors import Exhausted, Unsupported
from .model import children
from .predicates import parts
from .structure import position

MAX_METHODS, MAX_POINTS = 32, 96


def need(ok, message="expected a plain member with direct, unambiguous bindings"):
    if not ok:
        raise Unsupported(message)


def bound(ok):
    if not ok:
        raise Exhausted("member analysis budget exceeded")


@dataclass(frozen=True)
class Method:
    node: Node
    name: bytes
    access: str
    formals: tuple[bytes, ...]
    result: str
    body: Node


def route(rows):
    """Reject cycles anywhere. Then prove a shortest route or exhaustion of all public roots."""
    degree = [0] * len(rows)
    for row in rows:
        for edge in row["calls"]:
            degree[edge["target"]] += 1
    work = [i for i, n in enumerate(degree) if not n]
    for i in work:
        for edge in rows[i]["calls"]:
            j = edge["target"]
            degree[j] -= 1
            if degree[j] == 0:
                work.append(j)
    need(len(work) == len(rows), "recursive member path")
    links = {i: None for i, r in enumerate(rows) if r["access"] == "public"}
    pending = deque(links)
    while pending:
        i = pending.popleft()
        if rows[i]["uses"]:
            steps = []
            point = rows[i]["uses"][0]
            while True:
                steps.append(dict(method=rows[i]["method"], use=point))
                if links[i] is None:
                    return steps[::-1]
                i, point = links[i]
        for edge in rows[i]["calls"]:
            j = edge["target"]
            if j not in links:
                links[j] = i, edge["site"]
                pending.append(j)
    return []


def _direct(expr):
    """Only a bare identifier or an explicit reference on this."""
    if expr.type == "identifier":
        return expr.text, False
    need(expr.type in ("field_access", "field_expression"))
    seq = parts(expr)
    need(len(seq) == 3 and seq[0].type == "this" and seq[1].type in (".", "->")
         and seq[2].type in ("identifier", "field_identifier"))
    return seq[2].text, True


def graph(target, fields, methods, cpp):
    bound(len(methods) <= MAX_METHODS)
    index = {m.name: i for i, m in enumerate(methods)}
    need(len(index) == len(methods), "overloaded member")
    rows = []
    steps = count = 0
    for method in methods:
        row = dict(method=position(method.node), access=method.access, uses=[], calls=[])
        rows.append(row)
        formals = method.formals

        def visit(node, depth=0, write=False):
            nonlocal count, steps
            steps += 1
            bound(depth < 16 and steps <= 256)
            if not write and node.type == "parenthesized_expression":
                items = children(node)
                need(len(items) == 1)
                return visit(items[0], depth+1)
            if not write and node.type in ("decimal_integer_literal", "number_literal"):
                need(node.text.isdigit() and len(node.text) <= 9)
                return "int"
            if not write and node.type in ("method_invocation", "call_expression"):
                get = node.child_by_field_name
                args = get("arguments")
                if cpp:
                    name, explicit = _direct(get("function"))
                    need(explicit or name not in formals)
                else:
                    receiver = get("object")
                    need((not receiver or receiver.type == "this") and not get("type_arguments"))
                    name = get("name").text
                need(name in index, "unresolved member call")
                j = index[name]
                inputs = children(args)
                need(len(inputs) == len(methods[j].formals))
                for arg in inputs:
                    need(visit(arg, depth+1) == "int")
                count += 1
                bound(count <= MAX_POINTS)
                row["calls"].append(dict(site=position(node), target=j))
                return methods[j].result
            name, explicit = _direct(node)
            if not explicit and name in formals:
                return "int"
            need(name in fields, "unresolved data member")
            if name == target:
                count += 1
                bound(count <= MAX_POINTS)
                row["uses"].append(position(node))
            return "int"

        stmts = children(method.body)
        bound(len(stmts) <= 64)
        returned = False
        for stmt in stmts:
            expr = children(stmt)
            need(not returned and len(expr) == 1)
            expr = expr[0]
            if stmt.type == "return_statement":
                need(method.result == "int" and visit(expr) == "int")
                returned = True
            elif stmt.type == "expression_statement":
                if expr.type == "assignment_expression":
                    seq = parts(expr)
                    need(len(seq) == 3 and seq[1].type == "=")
                    need(visit(seq[0], write=True) == visit(seq[2]) == "int")
                else:
                    need(expr.type in ("method_invocation", "call_expression"))
                    visit(expr)
            else:
                raise Unsupported("expected a straight-line member body")
        need(returned == (method.result == "int"))
    return rows
