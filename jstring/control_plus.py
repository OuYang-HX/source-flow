"""Opt-in statement CFG with switch dispatch and structured exceptions.

Within try statements, an evaluation may raise before its effects complete.
No type resolution is assumed. Explicit transfers pass through one copy of
each enclosing cleanup per continuation, retaining their original targets.
"""
from __future__ import annotations

from tree_sitter import Node

from .control import ControlFlow, _BLOCKS, _CHOICE_REASONS, _IF, _LOOPS, _Limit, _Stop, _location
from .dominance import dominance

_SWITCH = {"switch_statement", "switch_expression", "expression_switch_statement"}
_CASE = {"switch_case", "switch_default", "case_statement", "switch_rule",
         "switch_block_statement_group", "expression_case", "default_case"}
_EXTRA = _SWITCH | _CASE | {"try_statement", "fallthrough_statement"}
_COMPOUND = _BLOCKS | _IF | _LOOPS | _SWITCH | {"try_statement"}
_ECMA = {"javascript", "typescript", "tsx", "arkts"}
_EVAL = {"statement", "branch", "switch", "loop", "bind", "init", "update"}
_SIMPLE = {"true", "false", "null", "none", "number", "int_literal", "integer",
           "float", "float_literal", "decimal_integer_literal", "number_literal",
           "null_literal", "character_literal", "string_literal"}


def _children(node):
    return [child for child in node.named_children if not child.is_extra]


def _may_raise(node, kind, lang):
    if kind == "return":
        # Skip bare and literal returns, retaining Python string interpolation.
        return any(c.type not in _SIMPLE and
                   (c.type != "string" or any(n.type == "interpolation" for n in c.named_children))
                   for c in _children(node))
    if kind == "loop" and node.type == "for" and node.parent.type == "for_statement":
        return lang == "python"  # Iterator advance vs. a missing C-style loop condition.
    return kind in _EVAL and node.type not in {"pass_statement", "empty_statement"}


def _clause_body(clause):
    body = clause.child_by_field_name("body")
    if body is not None:
        return body
    # Python except/finally and Java finally have no body field.
    return next((child for child in _children(clause) if child.type == "block"), None)


def _case(arm):
    if arm.type not in _CASE:
        raise _Stop("unsupported switch body")
    value = arm.child_by_field_name("value")
    children = _children(arm)
    if arm.type in {"switch_rule", "switch_block_statement_group"}:
        if not children or children[0].type != "switch_label":
            raise _Stop("unsupported switch label")
        label = children.pop(0)
        if any(c.type in {"pattern", "guard"} for c in _children(label)):
            raise _Stop("unsupported switch pattern")
        return label, label.child(0).type == "default", children
    if value is not None:
        children.remove(value)
    if children and children[0].type == "statement_list":  # Go
        children = _children(children[0])
    return value or arm.child(0), value is None, children


def _literal_label(label, lang):
    if lang == "go":
        return all(c.type in _SIMPLE or c.type in {"interpreted_string_literal", "raw_string_literal"}
                   for c in _children(label))
    return label.type in _SIMPLE or label.type == "string"


def _catch_all(handler, lang):
    if lang in _ECMA:
        return True
    if lang == "python":
        return handler.child_by_field_name("value") is None
    if lang == "cpp":
        params = handler.child_by_field_name("parameters")
        return params is not None and any(c.type == "..." for c in params.children)
    return False


class ExtendedGraph(ControlFlow):
    """Reuse the default builder, retaining syntax for each copy of a block."""
    _opaque = ControlFlow._opaque - _EXTRA
    _control = ControlFlow._control | _EXTRA

    def __init__(self, unit: Node, lang: str):
        self._nodes = []
        self._copies = {}
        self._handler = None
        self._dominance = None
        self._remaining = 16384
        super().__init__(unit, lang)
        # A failed build keeps only the two sentinel blocks.
        del self._nodes[len(self._blocks):]
        self._unknown_blocks = None
        if self._reasons and not self._reasons - _CHOICE_REASONS:
            # Consumers with expression models may request the graph with
            # choice warnings suppressed. Keep the ordinary report unknown.
            self._unknown_blocks = [dict(b, reachable=None) for b in self._blocks]
            reasons, self._reasons = self._reasons, set()
            self._reachability()
            self._reasons = reasons

    def _add(self, node, kind, path):
        block = super()._add(node, kind, path)
        self._nodes.append(node)
        if block > 1:
            self._copies.setdefault(node, []).append(block)
        if self._handler is not None and _may_raise(node, kind, self.lang):
            self._edge(block, self._handler, "exception")
        return block

    def _edge(self, src, dst, kind):
        if len(self._edges) >= 1024:
            raise _Limit("control edge limit exceeded")
        super()._edge(src, dst, kind)

    def _statement(self, node, following, loop, path, depth):
        self._remaining -= 1
        if self._remaining < 0:
            raise _Limit("control traversal limit exceeded")
        if depth >= 64 or len(path) >= 64:
            raise _Limit("control nesting limit exceeded")
        if node is None:
            raise _Stop("missing statement")
        kind = node.type
        if kind in _SWITCH or kind == "try_statement":
            self._pending.discard(node)
            if kind == "try_statement":
                return self._try(node, following, loop, path, depth)
            return self._switch(node, following, loop, path, depth)
        if kind in {"raise_statement", "throw_statement"} and self._handler is not None:
            self._pending.discard(node)
            block = self._add(node, "throw", path)
            self._edge(block, self._handler, "throw")
            return block
        if kind in _CASE or kind == "fallthrough_statement":
            raise _Stop("unsupported jump: " + kind)
        if kind == "continue_statement" and loop and loop[1] is None:
            loop = None  # Switch with no enclosing loop.
        return super()._statement(node, following, loop, path, depth)

    def _switch(self, node, following, loop, path, depth):
        value = node.child_by_field_name("condition") or node.child_by_field_name("value")
        init = node.children_by_field_name("initializer")
        if self.lang == "go":
            arms = [c for c in _children(node) if c != value and c not in init]
        else:
            body = node.child_by_field_name("body")
            if body is None or value is None:
                raise _Stop("missing switch body or condition")
            arms = _children(body)
        if value is not None and value.type == "condition_clause":  # C++17
            init = value.children_by_field_name("initializer")
            value = value.child_by_field_name("value") or value
        test = self._add(value or node.child(0), "switch", path)
        self._owners[node] = test
        cases = [_case(arm) for arm in arms]
        # JS and Go evaluate dynamic case expressions in order. A fallthrough
        # enters the next body directly, skipping evaluation of its label.
        ordered = (self.lang in _ECMA or self.lang == "go") and any(
            not default and not _literal_label(label, self.lang) for label, default, _ in cases)
        jump = (following[0], loop[1] if loop else None)
        next_arm = default_id = None
        tests = []
        for arm, (label, default, children) in reversed(list(zip(arms, cases, strict=True))):
            self._pending.discard(arm)
            kind = "default" if default else "case"
            inside = path + ((test, kind),)
            block = self._add(label, kind, inside)
            self._owners[arm] = block
            if default:
                if default_id is not None:
                    raise _Stop("duplicate default label")
                default_id = block
            else:
                self._decisions += 1
                tests.append(block)
                if ordered and self._handler is not None:
                    self._edge(block, self._handler, "exception")
            end = following
            if self.lang == "go":
                if children and children[-1].type == "fallthrough_statement":
                    if next_arm is None:
                        raise _Stop("unsupported jump: fallthrough_statement")
                    statement = children.pop()
                    self._pending.discard(statement)
                    transfer = self._add(statement, "fallthrough", inside)
                    self._edge(transfer, next_arm, "fallthrough")
                    end = transfer, "next"
            elif next_arm is not None and arm.type != "switch_rule":
                end = next_arm, "fallthrough"
            for child in reversed(children):
                end = self._statement(child, end, jump, inside, depth + 1), "next"
            self._edge(block, end[0], "case" if ordered and not default else end[1])
            next_arm = end[0] if ordered else block

        miss = (default_id, "default") if default_id is not None else (following[0], "no-match")
        if ordered:
            for block in tests:
                self._edge(block, *miss)
                miss = block, "no-match"
            self._edge(test, miss[0], "next")
        else:
            for block in reversed(tests):
                self._edge(test, block, "case")
            self._edge(test, *miss)
        return self._chain(init, "init", (test, "next"), path)[0]

    def _try(self, node, following, loop, path, depth):
        body = node.child_by_field_name("body")
        clauses = [c for c in _children(node) if c != body]
        handlers = [c for c in clauses if c.type in {"catch_clause", "except_clause"}]
        final = next((c for c in clauses if c.type == "finally_clause"), None)
        other = next((c for c in clauses if c.type == "else_clause"), None)
        if (len(clauses) != len(handlers) + bool(final) + bool(other)
                or not (handlers or final) or body is None):
            raise _Stop("unsupported try structure")
        start, edge_start = len(self._blocks), len(self._edges)
        # Handler and else exceptions escape to the *enclosing* handler.
        outer = self._handler
        self._handler = outer if outer is not None else 1
        normal = following
        if other is not None:
            normal = self._statement(other, following, loop, path, depth + 1), "next"
        if handlers:
            dispatch = self._add(node.child(0), "dispatch", path)
            caught = False
            for handler in handlers:
                if caught or any(c.type == "*" for c in handler.children):
                    raise _Stop("unsupported catch structure")
                caught = _catch_all(handler, self.lang)
                self._decisions += 1
                inside = path + ((dispatch, "catch"),)
                gate = self._add(handler.child(0), "catch", inside)
                self._owners[handler] = gate
                self._edge(dispatch, gate, "catch")
                parameter = handler.child_by_field_name("parameter")
                if (self.lang == "python" and not caught or
                        parameter is not None and parameter.type in {"array_pattern", "object_pattern"}):
                    self._edge(gate, self._handler, "exception")
                first = self._statement(_clause_body(handler), following, loop, inside, depth + 1)
                self._edge(gate, first, "next")
            if not caught:
                self._edge(dispatch, self._handler, "uncaught")
            self._handler = dispatch
        first = self._statement(body, normal, loop, path, depth + 1)
        self._handler = outer if outer is not None else 1
        if final is not None:
            first = self._cleanup(final, first, start, edge_start, following, loop, path, depth)
        self._handler = outer
        self._owners[node] = first
        return first

    def _cleanup(self, final, first, start, edge_start, following, loop, path, depth):
        # Backwards construction guarantees that an edge leaving this region
        # targets an older block. Rewrite precisely those edges. An inner
        # loop's break/continue and jumps to this try's handlers stay inside.
        entries = {}
        suite = _clause_body(final)
        if suite is None:
            raise _Stop("missing finally body")
        tail = next((c for c in reversed(suite.named_children) if not c.is_extra), None)

        def cleanup(target):
            if target not in entries:
                marker = self._add(final.child(0), "finally", path)
                entries[target] = marker
                self._blocks[marker]["resume"] = target[1]
                continuation = target
                if target[1] != "next" and tail and tail.type in _COMPOUND:
                    # A final branch needs both its own arm label and the
                    # pending transfer. Keep these on two separate edges.
                    resume = self._add(final, "resume", path)
                    self._blocks[resume].update(_location(final, "exit"))
                    self._edge(resume, *target)
                    continuation = resume, "next"
                self._owners[final] = marker
                decisions = self._decisions
                body = self._statement(suite, continuation, loop, path, depth + 1)
                if len(entries) > 1:  # Complexity counts source decisions only.
                    self._decisions = decisions
                self._edge(marker, body, "next" if body != continuation[0] else continuation[1])
            return entries[target]

        # Snapshot before emitting copies so a return or throw inside finally
        # overrides the pending continuation and never re-enters this cleanup.
        for edge in self._edges[edge_start:]:
            if edge["to"] >= start:
                continue
            kind = edge["kind"]
            if kind in {"exception", "uncaught"}:
                resume = "throw"
            elif kind in {"break", "continue", "return", "throw"}:
                resume = kind
            else:
                resume = following[1]
            edge["to"] = cleanup((edge["to"], resume))
            if kind == "next":
                edge["kind"] = "finally"
        if first < start:  # Empty protected body
            first = cleanup(following)
        elif not entries:  # No exit. Retain the unreachable cleanup syntax.
            cleanup(following)
        return first

    def block_nodes(self) -> tuple[Node, ...]:
        return tuple(self._nodes)

    def describe(self, node: Node, *, handles_choices=False) -> dict:
        report = super().describe(node, handles_choices=handles_choices)
        selected = report["selectedBlock"]
        if not handles_choices and self._unknown_blocks is not None:
            report["blocks"] = self._unknown_blocks
            report["reachable"] = None
        ids = [] if selected is None else [selected]
        if selected is not None and selected > 1:
            # Different analyses can publish positions from the same cleanup.
            ids = self._copies[self._nodes[selected]].copy()
            selected = next((i for i in ids if report["blocks"][i]["reachable"]), ids[0])
            report["branches"] = [{"block": i, "arm": k} for i, k in self._branches[selected]]
            report["selectedBlock"] = selected
            report["reachable"] = report["blocks"][selected]["reachable"]
        report["selectedBlocks"] = ids
        return report

    def with_dominance(self, node: Node) -> dict:
        report = self.describe(node)
        if self._dominance is None:
            self._dominance = dominance(report)
        return {**report, **self._dominance}


def describe(unit, node: Node) -> dict:
    """One cached expanded control graph and pair of trees per source unit."""
    return unit.deep_cfg.with_dominance(node)
