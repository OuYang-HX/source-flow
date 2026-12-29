"""Small path-local store for demands that need actual assignment order.

A cell stores a scalar or an allocation site. Heap versions are visible to all
copies of that site. Each site runs at most once per valuation: no loops, calls
or re-entry. A path that exceeds the domain prevents a definite answer.
"""
from __future__ import annotations

from typing import NamedTuple
from unicodedata import normalize

from . import py_bindings
from .guard_values import UNDEFINED, expect
from .predicates import parts
from .structure import FUNCTIONS
from . import truth_closure as closure
from .truth_scope import _contains, _name
from .truth_values import _INHERITED, OPEN, Abrupt, Abstract, Object, truth

_MISSING = object()
_DELETE = object()
_PATTERN = {"array_pattern", "pattern_list", "tuple_pattern", "list_pattern"}
_DECLARATIONS = {"lexical_declaration", "variable_declaration"}
_BLOCKS = {"block", "statement_block", "program", "module"}
_MAX_STATEMENTS = 64
_MAX_OBJECTS = 32
_MAX_ITEMS = 64


def _children(node):
    return [n for n in node.named_children if not n.is_extra]


def _one(node):
    items = _children(node)
    expect(len(items) == 1, "expected one child")
    return items[0]


class _Input(NamedTuple):
    declaration: object


class Store:
    def __init__(self, proof, point):
        self.proof, self.py = proof, proof.lang == "python"
        self.owner = proof.unit.node
        self.point = point
        self.phase = closure.phase(self.owner, point, self.py)
        self.boolean = set()
        self.prefix = []
        if self.phase != "body":
            self.initial, self.fixed = {}, set()
            if self.phase == "initialize":
                # Later parameters and the parameter under initialization
                # are not yet bound. Body declarations are not visible.
                prior = True
                for name, value in closure.parameters(self.owner):
                    key = self._key(name)
                    expect(key not in self.initial and len(self.initial) < _MAX_ITEMS,
                           "ambiguous parameter slot")
                    if value == point:
                        prior = False
                    self.initial[key] = _Input(name) if prior else _MISSING
            return
        self.initial, self.fixed = self._locals(self.owner)
        body = self._body(self.owner)
        if body == point:
            return
        for stmt in _children(body):
            if _contains(stmt, point):
                self._verify_selection(stmt, point)
                return
            self.prefix.append(stmt)
            expect(len(self.prefix) <= _MAX_STATEMENTS, "store statement limit exceeded")
        raise ValueError("unsupported selection in local store")

    @staticmethod
    def _body(owner):
        body = owner.child_by_field_name("body") if owner.type in FUNCTIONS else owner
        expect(body is not None, "missing local body")
        return body

    def _verify_selection(self, stmt, point):
        # Do not jump over earlier effects in the same statement.
        if stmt.type in {"return_statement", "expression_statement"}:
            expr = _one(stmt)
            if expr.type == "assignment" and expr.child_by_field_name("left").type == "identifier":
                expr = expr.child_by_field_name("right")
        elif stmt.type in _DECLARATIONS:
            expr = _one(stmt).child_by_field_name("value")
        elif stmt.type in {"if_statement", "while_statement"}:
            expect(stmt.type == "if_statement", "repeated selection")
            expr = stmt.child_by_field_name("condition")
        else:
            raise ValueError("unsupported enclosing statement in local store")
        while expr and expr != point and expr.type == "parenthesized_expression":
            expr = _one(expr)
        expect(expr == point, "selection after possible effect")

    def _key(self, node):
        expect(node and node.type == "identifier", "unsupported name in store")
        key = _name(node)
        return normalize("NFKC", key) if self.py else key

    def _targets(self, node, depth=0):
        expect(depth <= 8, "destructuring depth limit exceeded")
        if node.type not in _PATTERN:
            return [node]
        if not self.py:
            items = parts(node)
            expect(not any(a.type in {"[", ","} and b.type == "," for a, b in zip(items, items[1:])),
                   "sparse binding pattern")
        return [leaf for child in _children(node) for leaf in self._targets(child, depth+1)]

    def _locals(self, owner, child=None):
        self.proof.scope._charge(owner.descendant_count)
        expect(owner.descendant_count <= 4096 and not owner.has_error, "store scope limit exceeded")
        body = self._body(owner)
        if self.py and owner.type != "lambda":
            try:
                model = closure.EnclosingPython(owner, child)
            except py_bindings._Unknown as exc:
                raise ValueError("unsupported Python frame") from exc
            expect(not model.external and len(model.locals) <= _MAX_ITEMS,
                   "unproven Python frame")
            bindings = dict.fromkeys(model.locals, _MISSING)
            for key, decl in model.parameters.items():
                bindings[key] = _Input(decl)
            self._classify(body, bindings)
            return bindings, set()
        bindings, fixed = {}, set()
        if owner.type in FUNCTIONS:
            for name, _ in closure.parameters(owner):
                key = self._key(name)
                expect(key not in bindings and len(bindings) < _MAX_ITEMS,
                       "duplicate or excessive parameters")
                bindings[key] = _Input(name)
        if self.py:
            self._classify(body, bindings)
            return bindings, fixed
        # Use only a flat JS lexical frame. In particular a var hidden in an
        # unexecuted branch must never be mistaken for a captured binding.
        pending = [body]
        while pending:
            node = pending.pop()
            if node == child:
                if node.type == "function_declaration":
                    key = self._key(node.child_by_field_name("name"))
                    expect(key not in bindings and len(bindings) < _MAX_ITEMS, "ambiguous closure binding")
                    bindings[key] = _MISSING
                continue
            if node.type in _DECLARATIONS:
                expect(node.parent == body, "nested declarations in local store")
                expect(node.type != "variable_declaration" or owner.type in FUNCTIONS, "unproven script variable")
                mode = node.child_by_field_name("kind")
                for decl in _children(node):
                    expect(decl.type == "variable_declarator", "unsupported declaration")
                    for target in self._targets(decl.child_by_field_name("name")):
                        key = self._key(target)
                        expect(key not in bindings and len(bindings) < _MAX_ITEMS, "ambiguous local store")
                        bindings[key] = UNDEFINED if node.type == "variable_declaration" else _MISSING
                        if mode and mode.type == "const":
                            fixed.add(key)
            elif node.type in FUNCTIONS | {"class_declaration", "catch_clause", "with_statement",
                                           "for_in_statement", "import_statement"}:
                raise ValueError("unproven local store scope")
            pending.extend(node.named_children)
        self._classify(body, bindings)
        return bindings, fixed

    def _classify(self, body, bindings):
        # A parameter used exclusively as a condition never observes the
        # difference between nullish and ordinary falsy. Project it onto two
        # truth tags only after verifying *every* mention, including captures.
        names = {key: item.declaration for key, item in bindings.items() if isinstance(item, _Input)}
        pending = [body]
        while names and pending:
            node = pending.pop()
            if node.type == "identifier":
                key = self._key(node)
                if key not in names:
                    continue
                parent = node.parent
                if (parent.type == "not_operator" and self.py
                        or parent.type == "unary_expression" and not self.py
                        and parent.child_by_field_name("operator").type == "!"
                        or parent.type in {"if_statement", "ternary_expression"}
                        and parent.child_by_field_name("condition") == node):
                    continue
                del names[key]
            else:
                pending.extend(node.named_children)
        self.boolean.update(names.values())

    def current(self, x):
        return self.heap.get(x.origin, x) if isinstance(x, Object) else x

    def read(self, node):
        key = self._key(node)
        if key not in self.cells:
            expect(not self.outer, "unproven capture")
            return self._capture(node)
        value = self.cells[key]
        if value is _MISSING:
            expect(self.owner.type != "module", "possible builtin in module scope")
            raise Abrupt
        if isinstance(value, _Input):
            self.proof.note(value.declaration, "entry parameter")
            tags = (Abstract.TRUTHY, Abstract.FALSY) if value.declaration in self.boolean else OPEN
            return self.proof.input(value.declaration, tags)
        return value

    def _capture(self, node):
        child, key = self.owner, self._key(node)
        if child.type in {"function_expression", "generator_function"}:
            name = child.child_by_field_name("name")
            if name and self._key(name) == key:
                return Object("function", origin=child)
        if not hasattr(self, "enclosing"):
            self.plan = closure.plan(self, _MAX_STATEMENTS)
            self.enclosing = self._locals(self.plan.owner, child)
        outer, fixed = self.enclosing
        expect(key in outer and key != self.plan.binding, "unresolved outer binding")
        calling = self.cells, self.constants
        self.outer = True
        try:
            self.cells, self.constants = self.closed if self.closed is not None else outer.copy(), fixed
            if self.closed is None:
                for item in self.plan.steps:
                    self._step(item)
                self.closed = self.cells
            result = self.read(node)
            if isinstance(result, Object) and self.phase != "create":
                if self.plan.overwrite:
                    expect(not self.prefix_active or node == self.receiver, "read before closure overwrite")
                else:
                    expect(self.plan.private_read, "mutable closure capture")
                self.private = True
            self.proof.note(node, "definition-time value" if self.phase == "create" else "captured value")
            return result
        finally:
            self.cells, self.constants = calling
            self.outer = False

    def check_escape(self, result):
        expect(not self.private or not isinstance(result, Object), "possible captured object escape")

    def prepare(self):
        self.closed, self.private = None, False
        self.receiver, self.prefix_active = None, True
        self.heap, self.outer = {}, False
        self.cells, self.constants = self.initial.copy(), self.fixed
        self.statements = _MAX_STATEMENTS
        for node in self.prefix:
            self._step(node)
        self.prefix_active = False

    def _step(self, node, depth=0):
        expect(self.proof.remaining > 0, "truth work limit exceeded")
        self.statements -= 1
        self.proof.remaining -= 1
        expect(self.statements >= 0 and depth <= 16, "store statement limit exceeded")
        kind = node.type
        if kind in _BLOCKS or kind == "else_clause":
            for child in _children(node):
                self._step(child, depth+1)
        elif kind == "if_statement":
            test = node.child_by_field_name("condition")
            positive = truth(self.proof.evaluate(test), self.proof.lang)
            self.proof.note(test, "prior branch")
            alternative = node.children_by_field_name("alternative")
            expect(all(n.type == "else_clause" for n in alternative) and len(alternative) <= 1,
                   "unsupported branch chain")
            chosen = node.child_by_field_name("consequence" if positive else "alternative")
            if chosen:
                self._step(chosen, depth+1)
        elif kind in _DECLARATIONS:
            for decl in _children(node):
                target = decl.child_by_field_name("name")
                value = decl.child_by_field_name("value")
                if not value:
                    expect(target.type == "identifier" and self._key(target) not in self.constants,
                           "missing initialization")
                    if kind == "variable_declaration":
                        # var allocates a cell on entry. A declaration without
                        # an initializer does not overwrite an earlier store.
                        continue
                self._assign(target, self.proof.evaluate(value) if value else UNDEFINED, init=True)
        elif kind == "delete_statement":
            self._assign(_one(node), _DELETE)
        elif kind == "expression_statement":
            expr = _one(node)
            if expr.type in {"assignment", "assignment_expression"}:
                targets = []
                while expr and expr.type in {"assignment", "assignment_expression"}:
                    expect(len(targets) < 16, "chained assignment limit exceeded")
                    targets.append(expr.child_by_field_name("left"))
                    expr = expr.child_by_field_name("right")
                expect(self.py or len(targets) == 1 or all(t.type == "identifier" for t in targets),
                       "unsupported chained target")
                if expr and expr.type == "expression_list":
                    expect(expr.child_count <= 64, "expression list limit exceeded")
                    values = tuple(self.proof.evaluate(item) for item in _children(expr))
                    value = Object("tuple", bool(values), values, expr)
                else:
                    value = self.proof.evaluate(expr)
                for target in targets if self.py else reversed(targets):
                    self._assign(target, value)
            elif expr.type == "unary_expression" and expr.child_by_field_name("operator").type == "delete":
                self._assign(expr.child_by_field_name("argument"), _DELETE)
            else:
                self.proof.evaluate(expr)
        elif kind not in {"pass_statement", "empty_statement"}:
            raise ValueError("unsupported prior statement")

    def _assign(self, target, value, init=False, depth=0):
        expect(target and depth <= 8, "store target limit exceeded")
        if target.type == "identifier":
            key = self._key(target)
            expect(key in self.cells, "nonlocal assignment")
            if value is _DELETE:
                expect(self.py, "unsupported deletion")
                if self.cells[key] is _MISSING:
                    raise Abrupt
                value = _MISSING
            elif not self.py and not init:
                if key in self.constants or self.cells[key] is _MISSING:
                    raise Abrupt
            self.proof.note(target, "local binding")
            self.cells[key] = value
        elif target.type in _PATTERN:
            expect(isinstance(value, Object) and value.kind in {"tuple", "list", "array"},
                   "unproven destructuring source")
            self._targets(target)
            children = _children(target)
            values = self.current(value).contents
            expect(len(children) == len(values), "unsupported destructuring arity")
            for index, child in enumerate(children):
                expect(child.type in _PATTERN | {"identifier", "member_expression",
                       "subscript_expression", "subscript"} and (not init or child.type in _PATTERN | {"identifier"}),
                       "unmodeled destructuring target")
                # Python unpacks the whole level before the first store.
                # An ordinary JS array iterator reads each element in turn.
                # A preceding target may have written the next element.
                item = values[index] if self.py else self.current(value).contents[index]
                self._assign(child, item, init, depth+1)
        else:
            self._write(target, value)

    def _write(self, target, value):
        expect(target.type in {"member_expression", "subscript_expression", "subscript"}
               and not target.child_by_field_name("optional_chain"), "unsupported store target")
        receiver = target.child_by_field_name("value" if self.py else "object")
        previous, self.receiver = self.receiver, receiver
        try:
            base = self.proof.evaluate(receiver)
        finally:
            self.receiver = previous
        if not self.outer and hasattr(self, "plan") and self.plan.overwrite:
            expect(not isinstance(value, Object) and value is not _DELETE, "unstable captured write")
            self.proof.note(target, "overwritten on each invocation")
        if target.type == "member_expression":
            key = self.proof.property_name(target.child_by_field_name("property"))
        else:
            expect(len(parts(target)) == 4, "unsupported index form")
            key = self.proof.evaluate(target.child_by_field_name("subscript" if self.py else "index"))
        expect(isinstance(base, Object) and base.origin and base.kind in {"object", "dictionary", "list", "array"},
               "unproven allocation site")
        if not self.py:
            key = self.proof.property_key(key)
            expect(key not in _INHERITED, "inherited member write")
        if base.kind in {"list", "array"}:
            seq = list(base.contents)
            if self.py:
                expect(type(key) in {int, bool}, "unproven list index")
                if not -len(seq) <= key < len(seq):
                    raise Abrupt
            else:
                expect(len(key) <= 9 and key.isascii() and key.isdecimal() and str(int(key)) == key
                       and int(key) < len(seq) and value is not _DELETE, "sparse or resized array")
                key = int(key)
            if value is _DELETE:
                del seq[key]
            else:
                seq[key] = value
            items = tuple(seq)
        else:
            simple = {str, bytes, int, bool, type(None)}
            expect(type(key) in simple and all(type(k) in simple for k, _ in base.contents),
                   "unproven field key")
            fields = dict(base.contents)
            if value is _DELETE:
                if self.py and key not in fields:
                    raise Abrupt
                fields.pop(key, None)
            else:
                fields[key] = value
            items = tuple(fields.items())
        expect(len(items) <= _MAX_ITEMS and (base.origin in self.heap or len(self.heap) < _MAX_OBJECTS),
               "heap summary limit exceeded")
        self.proof.note(target, "deleted field" if value is _DELETE else "updated field")
        self.heap[base.origin] = Object(base.kind, bool(items), items, base.origin)
