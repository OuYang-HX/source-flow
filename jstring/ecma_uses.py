"""First lexical reads following one completed ECMAScript local write.

A node denotes an evaluation event, not an entire statement. Build backwards
from a continuation so RHS reads precede a store, updates read before writing,
and loop back edges re-enter the exact test or increment. Graph paths do not
assert that independent choices can coexist at run time.
"""
from __future__ import annotations

from typing import NamedTuple

from tree_sitter import Node

from .model import children
from .structure import position

LANGUAGES = frozenset({"javascript", "typescript", "tsx", "arkts"})
_FUNCTIONS = {"function_declaration", "function_expression", "method_definition", "arrow_function"}
_ASSIGN = {"assignment_expression", "augmented_assignment_expression"}
_LOGICAL = {"&&", "||", "??"}
_BINARY = {"+", "-", "*", "/", "%", "**", "<<", ">>", ">>>", "&", "^", "|", "==", "!=",
           "===", "!==", "<", "<=", ">", ">="}
_LITERAL = {"true", "false", "number", "string", "null"}
_LIMIT = "local evaluation graph limit exceeded"


class _Unknown(ValueError):
    pass


def _require(test, reason="unsupported local evaluation"):
    if not test:
        raise _Unknown(reason)


class _Event(NamedTuple):
    action: str
    node: Node | None
    slot: int | None
    out: tuple[int, ...]


def _suffixes(events):
    """Summarize slot touches in acyclic suffixes and in short common runs.

    Event zero is the unique exit. Backwards construction numbers every
    successor before its parent except for loop links. Never skip a loop,
    even a loop with no relevant touches: its witness is observable.
    """
    table = [(0, 0, 0)]
    for i, (action, _, slot, out) in enumerate(events):
        if not i:
            continue
        if len(out) not in (1, 2) or any(j >= i for j in out):
            return ()
        bits = (1 << (slot+2)) if slot is not None else (action == "normal") | ((action == "opaque") << 1)
        # Low bits preserve an ordinary-completion requirement and unknown
        # effects. A short summary stops at a shared boundary, excluding it.
        full, partial, stop = table[out[0]]
        if len(out) == 2:
            other, more, end = table[out[1]]
            full |= other
            if end == stop:
                partial |= more
            else:
                stop, partial = i, 0
        if i % 32 == 0 or stop == i:
            table.append((full | bits, 0, i))
        else:
            table.append((full | bits, partial | bits, stop))
    return table


def _op(node):
    op = node.child_by_field_name("operator")
    _require(op is not None, "missing expression operator")
    return op.type


def _one(node):
    parts = children(node)
    _require(len(parts) == 1)
    return parts[0]


def _unwrapped(node):
    for _ in range(64):
        if node.type in {"parenthesized_expression", "non_null_expression"}:
            node = _one(node)
        elif node.type in {"as_expression", "satisfies_expression"}:
            parts = children(node)
            _require(len(parts) == 2)
            node = parts[0]
        else:
            return node
    raise _Unknown(_LIMIT)


def _signature(method):
    _require(method.type in _FUNCTIONS and not method.has_error, "expected an ordinary local function")
    _require(not any(n.type in {"async", "decorator", "*"} for n in method.children),
             "asynchronous or decorated function")
    params = method.child_by_field_name("parameters")
    if params:
        for param in children(params):
            if param.type == "identifier":
                continue
            head = param.child_by_field_name("pattern")
            _require(param.type == "required_parameter" and head and head.type == "identifier"
                     and all(x == head or x.type == "type_annotation" for x in children(param)),
                     "unsupported function parameters")
    else:
        one = method.child_by_field_name("parameter")
        _require(one and one.type == "identifier", "unsupported function parameters")
    return method.child_by_field_name("body")


class _Graph:
    def __init__(self, unit):
        method = unit.node
        _require(method.descendant_count <= 4096 and method.end_byte - method.start_byte <= 65536, _LIMIT)
        body = _signature(method)
        _require(body and body.type == "statement_block", "expected a statement body")
        self.bindings = unit.bindings
        _require(not self.bindings.issues, "incomplete lexical bindings")
        self.slots, self.ready, self.constant = {}, {}, set()
        for decl, kind, reads, writes in self.bindings.references():
            _require(len(self.slots) < 128 and decl.text != b"arguments", "unsupported local binding")
            self.slots[decl] = len(self.slots)
            if kind == "parameter":
                continue
            parent = decl.parent
            _require(parent and parent.type == "variable_declarator", "unsupported binding form")
            statement = parent.parent
            _require(statement.type in {"lexical_declaration", "variable_declaration"})
            if statement.type == "lexical_declaration":
                token = statement.child_by_field_name("kind")
                _require(token and token.type in {"let", "const"})
                self.ready[decl] = parent.end_byte
                if token.type == "const":
                    self.constant.add(decl)
        self._build(body)

    def _build(self, body):
        self.events = [_Event("exit", None, None, ())]
        self.writes = {}
        self.work = 8192
        self._visited = 0
        self._jumps = None
        self.entry = self._start(body)
        self.live = set()
        pending = [self.entry]
        while pending:
            i = pending.pop()
            if i not in self.live:
                self.live.add(i)
                pending.extend(self.events[i].out)

    def _start(self, body):
        return self._stmt(body, 0, None, None)

    def _step(self):
        self.work -= 1
        _require(self.work >= 0, _LIMIT)

    def _event(self, kind, dest, node=None, slot=None):
        index = len(self.events)
        _require(index < 2048, _LIMIT)
        self.events.append(_Event(kind, node, slot, dest))
        return index

    def _fork(self, yes, no):
        return yes if yes == no else self._event("choice", (yes, no))

    def _access(self, kind, node, nxt):
        _require(node and node.type == "identifier" and node.text != b"arguments",
                 "expected a direct local identifier")
        decl = self.bindings.declaration(node)
        _require(decl in self.slots, "unresolved or external binding")
        if node != decl:
            _require(node.start_byte >= self.ready.get(decl, 0), "access before lexical initialization")
            _require(kind == "read" or decl not in self.constant, "write to an immutable local")
        point = self._event(kind, (nxt,), node, self.slots[decl])
        if kind != "read":
            _require(node not in self.writes, "ambiguous destination")
            self.writes[node] = point
        return point

    def _decl(self, node, nxt):
        for decl in reversed(children(node)):
            _require(decl.type == "variable_declarator")
            dest = decl.child_by_field_name("name")
            value = decl.child_by_field_name("value")
            if value is not None:
                nxt = self._expr(value, self._access("assignment", dest, nxt))
            elif node.type == "lexical_declaration":
                _require(dest not in self.constant)
                # A new lexical instance starts with undefined. An uninitialized
                # var declaration, by contrast, does not store on each visit.
                nxt = self._access("implicit", dest, nxt)
        return nxt

    def _loop(self, node, nxt):
        get = node.child_by_field_name
        head = self._event("head", ())
        test = get("condition")
        inc = get("increment")
        again = self._expr(inc, head) if inc else head
        body = self._stmt(get("body"), again, nxt, again)
        entry = body if test is None or test.type == "empty_statement" else self._test(test, body, nxt)
        self.events[head] = _Event("head", None, None, (entry,))
        init = get("initializer")
        if init:
            if init.type in {"lexical_declaration", "variable_declaration"}:
                return self._decl(init, head)
            if init.type != "empty_statement":
                return self._expr(init, head)
        return body if node.type == "do_statement" else head

    def _stmt(self, node, nxt, leave, again):
        self._step()
        _require(node is not None)
        kind = node.type
        if kind == "statement_block":
            for part in reversed(children(node)):
                nxt = self._stmt(part, nxt, leave, again)
            return nxt
        if kind in {"lexical_declaration", "variable_declaration"}:
            return self._decl(node, nxt)
        if kind == "empty_statement":
            return nxt
        if kind == "expression_statement":
            return self._expr(_one(node), nxt)
        if kind == "return_statement":
            return self._expr(_one(node), 0) if children(node) else 0
        if kind == "if_statement":
            alt = node.child_by_field_name("alternative")
            if alt:
                _require(alt.type == "else_clause")
            yes = self._stmt(node.child_by_field_name("consequence"), nxt, leave, again)
            no = self._stmt(_one(alt), nxt, leave, again) if alt else nxt
            return self._test(node.child_by_field_name("condition"), yes, no)
        if kind in {"while_statement", "for_statement", "do_statement"}:
            return self._loop(node, nxt)
        if kind in {"break_statement", "continue_statement"}:
            _require(not children(node) and leave is not None and again is not None,
                     "unsupported jump")
            return leave if kind == "break_statement" else again
        raise _Unknown("unsupported statement or control effects")

    def _test(self, node, yes, no):
        """Retain short-circuit order without correlating independent tests."""
        self._step()
        _require(node is not None)
        node = _unwrapped(node)
        kind = node.type
        get = node.child_by_field_name
        if kind in {"true", "false", "null"}:
            return yes if kind == "true" else no
        if kind == "unary_expression" and _op(node) == "!":
            return self._test(get("argument"), no, yes)
        if kind == "binary_expression":
            op = _op(node)
            if op == "&&":
                return self._test(get("left"), self._test(get("right"), yes, no), no)
            if op == "||":
                return self._test(get("left"), yes, self._test(get("right"), yes, no))
        if kind == "ternary_expression":
            return self._test(get("condition"), self._test(get("consequence"), yes, no),
                              self._test(get("alternative"), yes, no))
        if kind == "sequence_expression":
            seq = children(node)
            _require(len(seq) >= 2)
            return self._sequence(seq[:-1], self._test(seq[-1], yes, no))
        return self._expr(node, self._fork(yes, no))

    def _sequence(self, items, nxt):
        for item in reversed(items):
            nxt = self._expr(item, nxt)
        return nxt

    def _expr(self, node, nxt):
        self._step()
        _require(node is not None)
        get, kind = node.child_by_field_name, node.type
        if kind in _LITERAL:
            return nxt
        if kind == "identifier":
            return self._access("read", node, nxt)
        if kind == "parenthesized_expression":
            return self._expr(_one(node), nxt)
        if kind == "sequence_expression":
            return self._sequence(children(node), nxt)
        if kind == "ternary_expression":
            return self._test(get("condition"), self._expr(get("consequence"), nxt),
                              self._expr(get("alternative"), nxt))
        if kind == "unary_expression":
            _require(_op(node) in {"+", "-", "!", "~", "void", "typeof"})
            return self._expr(get("argument"), nxt)
        if kind == "binary_expression":
            left, op = get("left"), _op(node)
            right = self._expr(get("right"), nxt)
            if op == "&&":
                return self._test(left, right, nxt)
            if op == "||":
                return self._test(left, nxt, right)
            if op == "??":
                left = _unwrapped(left)
                if left.type in _LITERAL:
                    return right if left.type == "null" else nxt
                return self._expr(left, self._fork(right, nxt))
            _require(op in _BINARY)
            return self._expr(left, right)
        if kind in _ASSIGN:
            target = get("left")
            write = self._access("assignment", target, nxt)
            right = self._expr(get("right"), write)
            if kind == "assignment_expression":
                return right
            op = _op(node)
            _require(op.endswith("=") and op[:-1] in _BINARY | _LOGICAL)
            if op[:-1] in _LOGICAL:
                right = self._fork(right, nxt)
            return self._access("read", target, right)
        if kind == "update_expression":
            target = get("argument")
            return self._access("read", target, self._access("update", target, nxt))
        if kind in {"as_expression", "satisfies_expression", "non_null_expression"}:
            # TypeScript syntax only. No type declarations create a value read.
            parts = children(node)
            _require(len(parts) == (1 if kind == "non_null_expression" else 2))
            return self._expr(parts[0], nxt)
        raise _Unknown("unsupported expression or indirect effects")

    def _frontier(self, start):
        """Three-colour DFS on the still-unread part of the graph."""
        slot = self.events[start].slot
        bit = 1 << (slot + 2)
        # No index on a one-off query. Amortize its construction only after
        # there has been enough traversal work across different writes.
        if self._jumps is None and self._visited >= max(256, len(self.events)):
            self._jumps = _suffixes(self.events)
        jumps = self._jumps
        pending = [(index, False) for index in self.events[start].out]
        active, done, reads, kills = set(), set(), set(), set()
        exit_seen, cycle, effect = False, None, False
        while pending:
            index, leaving = pending.pop()
            if leaving:
                active.remove(index)
                done.add(index)
                continue
            if index in done:
                continue
            if index in active:
                cycle = index if cycle is None else min(index, cycle)
                continue
            if jumps and index:
                full, partial, stop = jumps[index]
                if not full & bit or (stop != index and not partial & bit):
                    mask, target = (full, 0) if not full & bit else (partial, stop)
                    _require(not mask & 2, "unmodeled indirect access before the first use")
                    effect |= bool(mask & 1)
                    done.add(index)
                    pending.append((target, False))
                    continue
            event = self.events[index]
            _require(event.action != "opaque", "unmodeled indirect access before the first use")
            effect |= event.action == "normal"
            if event.action == "exit":
                exit_seen = True
            elif event.slot == slot:
                (reads if event.action == "read" else kills).add(index)
            else:
                active.add(index)
                pending.append((index, True))
                pending.extend((target, False) for target in event.out)
            _require(len(reads) + len(kills) + int(exit_seen) + int(cycle is not None) <= 64,
                     "local use evidence limit exceeded")
        if jumps is None:
            self._visited += len(done)
        return reads, kills, exit_seen, cycle, effect

    def describe(self, file, node):
        start = self.writes.get(node)
        _require(start in self.live and self.events[start].action != "implicit",
                 "expected a reachable explicit local write")
        selected = self.events[start]
        reads, kills, exit_seen, cycle, effect = self._frontier(start)

        def evidence(i):
            return dict(file=file, id=i, block=i, slot=selected.slot, **position(self.events[i].node))

        def offset(i):
            return self.events[i].node.start_byte

        first = [evidence(i) for i in sorted(reads, key=offset)]
        stops = [dict(file=file, kind="overwrite", block=i, definition=i, **position(self.events[i].node))
                 for i in sorted(kills, key=offset)]
        if exit_seen:
            stops.append(dict(kind="exit", block=0, definition=None))
        if cycle is not None:
            stops.append(dict(kind="cycle", block=cycle, definition=None))
        _require(first or stops, "no local continuation")
        status = "never" if not first else "must" if not stops else "may"
        result = dict(kind="local-write-uses", status=status, complete=True, reasons=[],
                      domain="structural-local-evaluations", definition=dict(evidence(start), kind=selected.action),
                      firstUses=first, stops=stops)
        if effect:
            result["_crossed_effect"] = True
        return result


def describe(flow, file, node, unit):
    """Bounded structural query on direct local accesses. Never certifies safe deletion."""
    try:
        _require(unit.lang in LANGUAGES and node and node.type == "identifier"
                 and flow.ev.language_of(file) == unit.lang
                 and flow.ev.exact_node(file, *node.byte_range) == node
                 and flow.ev.exact_node(file, *unit.node.byte_range) == unit.node,
                 "expected an in-snapshot destination")
        graph = getattr(unit, "_ecma_evaluation", None)
        if graph is None:
            try:
                graph = _Graph(unit)
            except _Unknown as exc:
                graph = str(exc)
            unit._ecma_evaluation = graph
        if isinstance(graph, str):
            raise _Unknown(graph)
        return graph.describe(file, node)
    except RecursionError:
        reason = _LIMIT
    except _Unknown as exc:
        reason = str(exc)
    return dict(kind="local-write-uses", status="unknown", complete=False, reasons=[reason],
                definition=None, firstUses=[], stops=[])
