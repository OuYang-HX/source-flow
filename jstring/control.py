"""Bounded statement-level control flow for one Tree-sitter function or file.

Reachability means a graph path from entry. Predicates may take either outcome.
Expressions are atomic; implicit exceptions, call effects and short-circuit
evaluation are outside this model. No source text is stored in the report.
"""
from __future__ import annotations

from tree_sitter import Node

from .languages import LANGUAGES
from .review_scope import _CONTAINERS, _FUNCTIONS

_ROOTS = {"program", "module", "source_file", "translation_unit"}
_BLOCKS = _ROOTS | {"block", "statement_block", "constructor_body", "compound_statement",
                    "statement_list", "else_clause"}
_NESTED = _FUNCTIONS | _CONTAINERS | {
    "lambda", "lambda_expression", "func_literal", "closure_expression", "class_body",
}
_IF = {"if_statement", "if_expression", "elif_clause"}
_LOOPS = {
    "for_statement", "enhanced_for_statement", "for_in_statement", "for_range_loop",
    "for_expression", "while_statement", "while_expression", "do_statement", "loop_expression",
}
_TRANSFERS = {
    "return_statement": "return", "return_expression": "return",
    "throw_statement": "throw", "raise_statement": "throw",
    "break_statement": "break", "break_expression": "break",
    "continue_statement": "continue", "continue_expression": "continue",
}
_CONTROL = _IF | _LOOPS | _TRANSFERS.keys()
_CHOICES = {"conditional_expression", "ternary_expression"}
_CHOICE_REASONS = {"unsupported control: " + kind for kind in _CHOICES}
_OPAQUE = _CHOICES | {
    "try_statement", "try_with_resources_statement", "try_expression", "try_block",
    "with_statement", "synchronized_statement", "switch_statement", "switch_expression",
    "expression_switch_statement", "type_switch_statement", "select_statement",
    "match_statement", "match_expression", "goto_statement", "labeled_statement",
    "label", "fallthrough_statement", "defer_statement", "go_statement",
    "assert_statement", "yield", "yield_statement", "yield_expression", "await",
    "await_expression", "co_return_statement", "co_yield_statement", "throw_expression",
    "preproc_if", "preproc_ifdef", "preproc_elif", "macro_invocation",
    "asm_statement", "gnu_asm_expression", "co_await_expression",
    "for_in_clause",
}


class _Stop(Exception):
    """Do not return a disconnected fragment when a construction budget runs out."""


class _Limit(_Stop):
    """Construction stopped because a resource bound was reached."""


def _location(node: Node, kind: str) -> dict:
    start, end = node.byte_range
    if kind == "entry":
        end = start
    if kind == "exit":
        start = end
    point = node.end_point if kind == "exit" else node.start_point
    return {"line": point.row + 1, "byteOffset": {"start": start, "end": end}}


def _loop_parts(node: Node, lang: str):
    """Separate one-time setup, the test, iteration binding and update."""
    header = node
    if lang == "go":
        header = next((c for c in node.named_children if not c.is_extra and c.type != "block"), None)
        if header is None or header.type not in {"for_clause", "range_clause"}:
            return [], header, None, [], False
    init = header.children_by_field_name("initializer") + header.children_by_field_name("init")
    iterable = header.child_by_field_name("right") or header.child_by_field_name("value")
    if iterable is not None:
        fields = ("left", "name", "pattern", "declarator")
        target = next((n for key in fields if (n := header.child_by_field_name(key))), None)
        return [*init, iterable], None, target, [], True
    condition = header.child_by_field_name("condition")
    if condition is not None and condition.type == "empty_statement":
        condition = None
    updates = header.children_by_field_name("update") + header.children_by_field_name("increment")
    return init, condition, None, updates, False


class ControlFlow:
    """Build once per unit. Descriptions share the read-only blocks and edges."""

    # Extended graphs share the syntax walk and budgets, but recognize
    # additional statements and must still reject them inside expressions.
    _opaque = _OPAQUE
    _control = _CONTROL

    def __init__(self, unit: Node, lang: str):
        self.unit = unit
        self.lang = lang
        self.exhausted = False
        self._blocks = []
        self._edges = []
        self._owners = {}
        self._branches = []
        self._reasons = set()
        self._pending = set()
        self._decisions = 0
        self._add(unit, "entry", ())
        self._add(unit, "exit", ())
        self._owners[unit] = 0
        try:
            if lang == "sql" or lang not in LANGUAGES:
                raise _Stop("unsupported control-flow language")
            if unit.has_error:
                raise _Stop("syntax error")
            body = unit if unit.type in _ROOTS else unit.child_by_field_name("body")
            if body is None:
                raise _Stop("missing function body")
            self._inspect(body)
            first = self._statement(body, (1, "next"), None, (), 0)
            self._edge(0, first, "next")
            for item in self._pending:
                self._reasons.add("embedded control: " + item.type)
        except _Stop as exc:
            self.exhausted = isinstance(exc, _Limit)
            self._reasons.add(str(exc))
            del self._blocks[2:], self._branches[2:]
            self._owners = {unit: 0}
            self._edges.clear()
            self._decisions = 0
        self._pending.clear()
        self._reachability()

    def _inspect(self, body: Node):
        # Catch transfers embedded in otherwise atomic expressions, including
        # Rust's nested control expressions. Never descend into another unit.
        pending, remaining = [body], 8192
        while pending:
            node = pending.pop()
            if node.is_extra or node.type in _NESTED:
                continue
            if node.type in self._opaque:
                self._reasons.add("unsupported control: " + node.type)
                # Consumers with expression-level transfers can handle these
                # arms, but still need to know about opaque syntax inside them.
                if node.type not in _CHOICES:
                    continue
            if node.type in self._control:
                self._pending.add(node)
            remaining -= node.child_count
            if remaining < 0:
                raise _Limit("syntax node limit exceeded")
            pending.extend(node.named_children)

    def _add(self, node: Node, kind: str, path: tuple) -> int:
        if len(self._blocks) >= 256:
            raise _Limit("control block limit exceeded")
        index = len(self._blocks)
        self._blocks.append(dict(id=index, kind=kind, syntax=node.type, **_location(node, kind)))
        self._owners[node] = index
        self._branches.append(path)
        return index

    def _edge(self, src: int, dst: int, kind: str):
        self._edges.append({"from": src, "to": dst, "kind": kind})

    def _chain(self, nodes, kind, following, path):
        for node in reversed(nodes):
            if node.type != "empty_statement":
                block = self._add(node, kind, path)
                self._edge(block, *following)
                following = block, "next"
        return following

    def _statement(self, node, following, loop, path, depth):
        # Build backwards. Both branches share the real continuation, whereas
        # a transfer bypasses it even if that leaves later statements isolated.
        if depth >= 64 or len(path) >= 64:
            raise _Limit("control nesting limit exceeded")
        if node is None:
            raise _Stop("missing statement")
        if self.lang == "rust" and node.type == "expression_statement":
            expr = node.named_child(0)
            if expr is not None and (expr.type in _CONTROL or expr.type == "block"):
                first = self._statement(expr, following, loop, path, depth + 1)
                self._owners[node] = self._owners.get(expr, first)
                return first
        self._pending.discard(node)
        kind = node.type
        if kind in _BLOCKS:
            for child in reversed(node.named_children):
                if not child.is_extra:
                    first = self._statement(child, following, loop, path, depth + 1)
                    following = first, "next"
            return following[0]
        if kind in _IF:
            return self._branch(node, following, loop, path, depth)
        if kind in _LOOPS:
            return self._loop(node, following, loop, path, depth)
        transfer = _TRANSFERS.get(kind)
        block = self._add(node, transfer or "statement", path)
        if transfer in {"return", "throw"}:
            self._edge(block, 1, transfer)
        elif transfer:
            if loop is None or any(not c.is_extra for c in node.named_children):
                self._reasons.add("unsupported jump: " + kind)
            else:
                self._edge(block, loop[0 if transfer == "break" else 1], transfer)
        else:
            self._edge(block, *following)
        return block

    def _branch(self, node, following, loop, path, depth):
        # Python has sibling elif clauses. Other languages nest another if
        # directly or inside an else_clause on the false edge.
        alternatives = node.children_by_field_name("alternative")
        other = None
        if alternatives and alternatives[-1].type != "elif_clause":
            other = alternatives.pop()
        first = previous = None
        for arm in (node, *alternatives):
            self._pending.discard(arm)
            condition = arm.child_by_field_name("condition")
            if condition is None:
                raise _Stop("missing condition")
            test = self._add(condition, "branch", path)
            self._owners[arm] = test
            self._decisions += 1
            start, _ = self._chain(arm.children_by_field_name("initializer"), "init", (test, "next"), path)
            if first is None:
                first = start
            else:
                self._edge(previous, start, "false")
            yes = self._statement(arm.child_by_field_name("consequence"), following, loop,
                                  path + ((test, "true"),), depth + 1)
            self._edge(test, yes, "true")
            previous = test
            path += ((test, "false"),)
        no = following[0] if other is None else self._statement(other, following, loop, path, depth + 1)
        self._edge(previous, no, "false")
        return first

    def _loop(self, node, following, enclosing, path, depth):
        init, condition, target, updates, iterator = _loop_parts(node, self.lang)
        if condition is None and not iterator and node.type not in {"for_statement", "loop_expression"}:
            raise _Stop("missing loop condition")
        test = self._add(condition or node.child(0), "loop", path)
        self._owners[node] = test
        conditional = iterator or condition is not None
        inside = path + ((test, "true"),) if conditional and node.type != "do_statement" else path
        repeat = self._chain(updates, "update", (test, "back"), inside)
        body = self._statement(node.child_by_field_name("body"), repeat,
                               (following[0], repeat[0]), inside, depth + 1)
        if target is not None:
            body, _ = self._chain([target], "bind", (body, "next"), inside)
        self._edge(test, body, "true" if conditional else "next")
        if conditional:
            self._decisions += 1
            other = node.child_by_field_name("alternative")
            done = following[0] if other is None else self._statement(
                other, following, enclosing, path + ((test, "false"),), depth + 1)
            self._edge(test, done, "false")
        if node.type == "do_statement":
            return body
        return self._chain(init, "init", (test, "next"), path)[0]

    def _reachability(self):
        successors = [[] for _ in self._blocks]
        for edge in self._edges:
            successors[edge["from"]].append(edge["to"])
        seen, pending = set(), [0]
        while pending:
            block = pending.pop()
            if block not in seen:
                seen.add(block)
                pending.extend(successors[block])
        for block in self._blocks:
            block["reachable"] = None if self._reasons else block["id"] in seen

    def _selected(self, node: Node) -> int | None:
        if node == self.unit:
            return 0
        for _ in range(128):
            if node is None or node == self.unit or node.type in _NESTED or node.is_extra:
                return None
            if node in self._owners:
                return self._owners[node]
            node = node.parent
        return None

    def block_nodes(self) -> tuple[Node, ...]:
        """Original syntax in CFG order. Several parent nodes can select one block."""
        nodes = [self.unit] * len(self._blocks)
        for node, i in self._owners.items():
            if i > 1 and nodes[i] == self.unit:
                nodes[i] = node
        return tuple(nodes)

    def describe(self, node: Node, *, handles_choices=False) -> dict:
        reasons = self._reasons - _CHOICE_REASONS if handles_choices else self._reasons
        selected = self._selected(node)
        path = self._branches[selected] if selected is not None else ()
        return {
            "complete": not reasons, "reasons": sorted(reasons),
            "blocks": self._blocks, "edges": self._edges, "complexity": 1 + self._decisions,
            "selectedBlock": selected,
            "reachable": self._blocks[selected]["reachable"] if selected is not None else None,
            "branches": [{"block": index, "arm": arm} for index, arm in path],
        }
