"""Wider structural paths for ECMAScript direct lexical reads.

Build a fresh graph for the selected owner only. Each may-throwing evaluation
inside a handler adds a transfer to the handler as well as the normal edge.
Ordinary calls never inspect code beyond the lexical unit.
"""
from __future__ import annotations

from .ecma_slots import Locals, NAMES, _DEFAULT
from .ecma_uses import _Graph, _Event, _Unknown, _one, _op, _require, _LIMIT, LANGUAGES
from .model import children

_PATTERNS = {"object_pattern", "array_pattern"}
_MEMBER = {"member_expression", "subscript_expression"}
_SEQUENCES = {"object", "array", "arguments", "template_string", "template_substitution"}
_SKIP = {"property_identifier", "private_property_identifier", "string_fragment", "this", "super",
         "escape_sequence", "undefined", "regex", "meta_property", "import"}
_OPAQUE = {"jsx_element", "jsx_self_closing_element", "jsx_fragment"}


class _Paths(_Graph):
    def __init__(self, root):
        self.bindings = Locals(root)
        self.slots = self.bindings.slots
        self.handler = None
        self.closing = 0
        self.conditional = set()
        self._build(self.bindings.body)

    def _start(self, body):
        if body.type in {"program", "statement_block"}:
            return self._statements(children(body), 0, None, None)
        return self._expr(body, 0)

    def _statements(self, parts, nxt, leave, again):
        for part in reversed(parts):
            nxt = self._stmt(part, nxt, leave, again)
        return nxt

    def _effect(self, nxt):
        if self.handler is not None:
            return self._fork(nxt, self.handler)
        return self._event("normal", (nxt,))

    def _access(self, kind, node, nxt):
        _require(node and node.type in NAMES, "indirect destination")
        decl = self.bindings.resolve(node, write=kind != "read")
        if decl is None:
            return self._effect(nxt)
        index = self._event(kind, (nxt,), node, self.slots[decl])
        if kind != "read":
            _require(node not in self.writes, "multiple visits to the same assignment syntax")
            self.writes[node] = index
        return index

    def _reference(self, node, nxt):
        get = node.child_by_field_name
        _require(not get("optional_chain") and not any(c.type == "?." for c in node.children),
                 "conditional member evaluation")
        if node.type == "subscript_expression":
            nxt = self._expr(get("index"), nxt)
        return self._expr(get("object"), nxt)

    def _pattern(self, node, nxt, kind="assignment"):
        self._step()
        _require(node is not None)
        get = node.child_by_field_name
        if node.type in NAMES:
            return self._access(kind, node, nxt)
        if node.type in _PATTERNS:
            if node.type == "array_pattern":
                # Closing a partially consumed iterator follows its final store.
                nxt = self._effect(nxt)
            for element in reversed(children(node)):
                nxt = self._effect(self._pattern(element, nxt, kind))
            return self._effect(nxt)
        if node.type in _DEFAULT:
            left = get("left")
            if left.type in _MEMBER:
                # Get the reference first, evaluate the default only on the
                # undefined branch, then put the value through that reference.
                _require(self.handler is None, "destructuring reference under a handler")
                put = self._effect(nxt)
                return self._reference(left, self._fork(put, self._expr(get("right"), put)))
            assign = self._pattern(left, nxt, kind)
            return self._fork(assign, self._expr(get("right"), assign))
        if node.type == "rest_pattern":
            return self._pattern(_one(node), nxt, kind)
        if node.type == "pair_pattern":
            key = get("key")
            value = self._pattern(get("value"), nxt, kind)
            _require(key is not None)
            return self._expr(key, value) if key.type == "computed_property_name" else value
        if node.type in _MEMBER:
            _require(self.handler is None, "destructuring reference under a handler")
            return self._reference(node, self._effect(nxt))
        raise _Unknown("unsupported binding pattern")

    def _decl(self, node, nxt):
        for decl in reversed(children(node)):
            _require(decl.type == "variable_declarator")
            target = decl.child_by_field_name("name")
            initial = decl.child_by_field_name("value")
            if initial:
                nxt = self._expr(initial, self._pattern(target, nxt))
            elif node.type == "lexical_declaration":
                _require(node.child_by_field_name("kind").type == "let" and target.type == "identifier")
                nxt = self._pattern(target, nxt, "implicit")
        return nxt

    def _switch(self, node, nxt, again):
        body = node.child_by_field_name("body")
        _require(body and body.type == "switch_body")
        entries, fallback, fallthrough = [], None, nxt
        for arm in reversed(children(body)):
            _require(arm.type in {"switch_case", "switch_default"})
            parts = arm.children_by_field_name("body")
            fallthrough = self._statements(parts, fallthrough, nxt, again)
            if arm.type == "switch_default":
                _require(fallback is None)
                fallback = fallthrough
            else:
                entries.append((arm.child_by_field_name("value"), fallthrough))
        start = nxt if fallback is None else fallback
        for test, hit in entries:
            start = self._expr(test, self._fork(hit, start))
        return self._expr(node.child_by_field_name("value"), start)

    def _iterable(self, node, nxt):
        get = node.child_by_field_name
        _require(not any(n.type == "await" for n in node.children))
        head = self._event("head", ())
        iterator = any(n.type == "of" for n in node.children)
        step = self._effect(head)
        self.closing += int(iterator and self.handler is not None)
        try:
            body = self._stmt(get("body"), step, self._effect(nxt) if iterator else nxt, step)
        finally:
            self.closing -= int(iterator and self.handler is not None)
        write = self._pattern(get("left"), body, "iteration")
        self.events[head] = _Event("head", None, None, (write, nxt))
        return self._expr(get("right"), step)

    def _try(self, node, nxt, leave, again):
        handler = node.child_by_field_name("handler")
        # Duplicating a finalizer without preserving every abrupt completion
        # would invent paths. Keep it outside the ordinary statement model.
        _require(handler and not node.child_by_field_name("finalizer"), "unmodeled finalization")
        after = self._stmt(handler.child_by_field_name("body"), nxt, leave, again)
        param = handler.child_by_field_name("parameter")
        if param:
            after = self._access("catch", param, after)
        outer = self.handler
        self.handler = after
        try:
            self.conditional.add("structural exception edges to local handlers")
            return self._stmt(node.child_by_field_name("body"), nxt, leave, again)
        finally:
            self.handler = outer

    def _stmt(self, node, nxt, leave, again):
        k = node.type
        _require(not (k == "return_statement" and self.closing),
                 "nonlocal iterator close under a handler")
        if k == "for_in_statement":
            return self._iterable(node, nxt)
        if k == "switch_statement":
            return self._switch(node, nxt, again)
        if k == "break_statement":
            _require(not children(node) and leave is not None, "unsupported jump")
            return leave
        if k == "throw_statement":
            return self._expr(_one(node), self.handler if self.handler is not None else 0)
        if k == "try_statement":
            return self._try(node, nxt, leave, again)
        if k in {"function_declaration", "generator_function_declaration", "type_alias_declaration",
                 "interface_declaration", "import_statement", "export_statement"}:
            return nxt
        return super()._stmt(node, nxt, leave, again)

    def _expr(self, node, nxt):
        _require(node is not None)
        k, get = node.type, node.child_by_field_name
        if k in _SKIP or k in {"arrow_function", "function_expression", "generator_function"}:
            return nxt
        if k in _OPAQUE:
            # JSX can hide a reference to a component. Do not infer that an
            # identifier is unused across syntax with extra binding behavior.
            return self._event("opaque", (nxt,))
        if k == "shorthand_property_identifier":
            return self._access("read", node, nxt)
        if k == "assignment_expression":
            target = get("left")
            if target.type in _PATTERNS:
                return self._expr(get("right"), self._pattern(target, nxt))
            if target.type in _MEMBER:
                return self._reference(target, self._expr(get("right"), self._effect(nxt)))
        if k in _MEMBER:
            return self._reference(node, self._effect(nxt))
        if k in {"call_expression", "new_expression"}:
            _require(not get("optional_chain") and not any(c.type == "?." for c in node.children),
                     "conditional call evaluation")
            args = get("arguments")
            effect = self._effect(nxt)
            if args:
                _require(args.type == "arguments")
                effect = self._sequence(children(args), effect)
            return self._expr(get("constructor" if k == "new_expression" else "function"), effect)
        if k in _SEQUENCES:
            if k == "template_substitution":
                nxt = self._effect(nxt)  # ToString follows the substitution.
            return self._sequence(children(node), nxt)
        if k == "pair":
            key = get("key")
            value = self._expr(get("value"), nxt)
            return self._expr(key, value) if key and key.type == "computed_property_name" else value
        if k in {"spread_element", "computed_property_name"}:
            return self._expr(_one(node), self._effect(nxt))
        if k == "binary_expression" and _op(node) not in {"&&", "||", "??", "===", "!=="}:
            nxt = self._effect(nxt)
        if k in {"unary_expression", "update_expression", "augmented_assignment_expression"} and self.handler is not None:
            # Model the coercion only when the operation cannot itself update
            # the slot before it throws. Other writes under a catch are open.
            _require(k == "unary_expression", "compound store under a handler")
            if _op(node) in {"~", "-", "+"}:
                nxt = self._effect(nxt)
        return super()._expr(node, nxt)

    def describe(self, file, node):
        declaration = self.bindings.resolve(node, write=True)
        self.bindings.eligible(declaration)
        result = super().describe(file, node)
        conditions = set(self.conditional)
        if self.bindings.module:
            conditions.add("reads confined to the supplied source unit")
        if result.pop("_crossed_effect", False):
            conditions.add("ordinary completion of intervening evaluations")
        if conditions:
            result["assumptions"] = sorted(conditions)
        return result


def _owner(unit, node):
    if unit.node.type == "program":
        current = node
        for _ in range(96):
            if current is None or current == unit.node:
                break
            if current.type == "class_static_block":
                return current
            current = current.parent
    return unit.node


def describe(flow, file, node, unit):
    """Only direct lexical accesses count. Unknown calls cannot capture a local by spelling."""
    try:
        _require(unit.lang in LANGUAGES and node and node.type in NAMES
                 and flow.ev.language_of(file) == unit.lang
                 and flow.ev.exact_node(file, *node.byte_range) == node
                 and (unit.node == flow.ev.root_of(file)
                      or flow.ev.exact_node(file, *unit.node.byte_range) == unit.node),
                 "expected a local destination")
        if not hasattr(unit, "_ecma_paths"):
            unit._ecma_paths = {}
        cache = unit._ecma_paths
        owner = _owner(unit, node)
        if owner not in cache:
            if len(cache) >= 8:
                del cache[next(iter(cache))]
            try:
                cache[owner] = _Paths(owner)
            except _Unknown as exc:
                cache[owner] = str(exc)
        graph = cache[owner]
        if isinstance(graph, str):
            raise _Unknown(graph)
        return graph.describe(file, node)
    except RecursionError:
        reason = _LIMIT
    except _Unknown as exc:
        reason = str(exc)
    return dict(kind="local-write-uses", status="unknown", complete=False, reasons=[reason],
                definition=None, firstUses=[], stops=[])
