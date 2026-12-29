"""Backward lookup of stable local inputs used by the expression truth query.

A lookup produces entry storage and a bounded sequence of preceding writes.
Read a right hand side at its own source position. A later lexical binding
can prevent access to an outer name even if no earlier value is available.
"""
from __future__ import annotations

from typing import NamedTuple
from unicodedata import normalize

from .bindings import Bindings
from .guard_values import expect
from .structure import FUNCTIONS


class NeedsStore(ValueError):
    """The nearest definition alone cannot establish a read's value."""


def _contains(parent, child):
    return parent.start_byte <= child.start_byte and child.end_byte <= parent.end_byte


def _name(node):
    expect(node.end_byte - node.start_byte <= 256 and b"\\" not in node.text, "unproven name")
    return node.text.decode()


def _entry(decl, lang):
    if lang != "python" and decl.parent.type == "rest_pattern":
        return "rest"
    return "parameter"


class Write(NamedTuple):
    target: object
    value: object
    guards: tuple
    action: str


class Plan(NamedTuple):
    entry: str
    declaration: object
    writes: tuple = ()
    fresh: bool = False


def _guards(statement, point):
    # A prior straight-line statement dominates the selected expression
    # within this block. For earlier branches pair each write with its test.
    conditions = []
    ancestor = statement.parent
    for _ in range(16):
        expect(ancestor is not None, "unsupported enclosing statement")
        if ancestor.type in {"block", "statement_block", "module", "program"}:
            if _contains(ancestor, point):
                return tuple(reversed(conditions))
            statement, ancestor = ancestor, ancestor.parent
            continue
        if ancestor.type == "else_clause":
            statement, ancestor = ancestor, ancestor.parent
        expect(ancestor and ancestor.type == "if_statement" and ancestor.end_byte <= point.start_byte,
               "unproven conditional write")
        condition = ancestor.child_by_field_name("condition")
        yes, no = ancestor.child_by_field_name("consequence"), ancestor.child_by_field_name("alternative")
        expect(condition and statement in (yes, no), "unproven conditional arm")
        conditions.append((condition, statement == yes))
        statement, ancestor = ancestor, ancestor.parent
    raise ValueError("conditional write depth limit exceeded")


class Lexical:
    def __init__(self, unit):
        self.unit, self.owner, self.lang = unit, unit.node, unit.lang
        self.plans = {}
        self.outer = {}
        self.ecma_effects = {}
        self.python_scope = None
        self.remaining = 16384

    def _charge(self, amount):
        self.remaining -= amount
        expect(self.remaining >= 0, "binding work limit exceeded")

    def _ecma_effects(self, model, key):
        """Do not correlate an entry value across an unmodeled name store.

        Ordinary non-strict functions can share storage between parameters
        and the arguments object. Neither strictness nor escapes of that
        object can be inferred from a single later reference.
        """
        if model.unit not in self.ecma_effects:
            self._charge(model.body.descendant_count)
            writes = frozenset(_name(n) for n in model.external_writes())
            pending = [model.body]
            while pending:
                node = pending.pop()
                if node.type in {"identifier", "shorthand_property_identifier"}:
                    expect(_name(node) != "arguments", "possible mapped arguments object")
                elif node.type not in {"comment", "string", "type_annotation"}:
                    pending.extend(node.named_children)
            self.ecma_effects[model.unit] = writes
        expect(key not in self.ecma_effects[model.unit], "possible write to captured or free name")

    def _outside(self, point, key):
        owner = self.owner
        if self.lang != "python" and owner.type in {"function_expression", "generator_function"}:
            name = owner.child_by_field_name("name")
            if name and _name(name) == key:
                return Plan("self", name)
        for _ in range(48):
            owner = owner.parent
            if owner is None:
                return Plan("free", point)
            if owner.type in {"class_definition", "class_body", "with_statement"}:
                raise ValueError("uncertain enclosing namespace")
            if owner.type not in FUNCTIONS | {"program", "module"}:
                continue
            if owner not in self.outer:
                self._charge(owner.descendant_count)
                expect(owner.descendant_count <= 4096, "enclosing binding size limit exceeded")
                self.outer[owner] = Bindings(owner, self.lang, max_nodes=4096)
            model = self.outer[owner]
            if self.lang != "python":
                self._ecma_effects(model, key)
            if not model.issues <= {"nested declaration omitted"}:
                raise NeedsStore("uncertain enclosing bindings")
            self._charge(len(model.locals_in_order()) + 1)
            for decl, kind, _, writes in model.references():
                spelling = _name(decl)
                if (normalize("NFKC", spelling) if self.lang == "python" else spelling) != key:
                    continue
                if kind != "parameter" or writes or owner.type not in FUNCTIONS:
                    raise NeedsStore("uncertain captured value")
                # No mutable sibling closures or shadowing declarations.
                pending = [model.body]
                self._charge(model.body.descendant_count)
                while pending:
                    n = pending.pop()
                    if n.type in FUNCTIONS:
                        expect(n == self.owner, "uncertain sibling closure")
                        continue
                    pending.extend(n.named_children)
                return Plan(_entry(decl, self.lang), decl)
        raise ValueError("enclosing binding depth limit exceeded")

    def _python(self, node, key):
        from . import py_bindings as py
        try:
            if self.python_scope is None:
                if self.owner.type == "lambda":
                    raise NeedsStore("lambda body capture")
                expect(self.owner.type in {"module", "function_definition"}, "unsupported Python scope")
                self.python_scope = py._Scope(self.owner, 4096)
            model = self.python_scope
            expect(key not in model.external and node not in model.not_reads and _contains(model.body, node),
                   "uncertain Python name context")
            if key not in model.locals:
                return self._outside(node, key)
            initial = "parameter" if key in model.parameters else "missing"
            decl = model.locals[key]
            writes = []
            self._charge(len(model.sites))
            for site, targets in model.sites.items():
                if key not in targets or site.end_byte > node.start_byte:
                    continue
                target = targets[key]
                if site.type == "delete_statement":
                    expect(site.named_child_count == 1 and site.named_child(0) == target,
                           "unsupported deletion target")
                    writes.append(Write(target, None, _guards(site, node), "delete"))
                else:
                    if (site.type != "assignment" or site.parent.type != "expression_statement"
                            or target != site.child_by_field_name("left") or not site.child_by_field_name("right")):
                        raise NeedsStore("unsupported Python definition")
                    writes.append(Write(target, site.child_by_field_name("right"),
                                        _guards(site.parent, node), "write"))
            if initial == "missing" and model.module and not writes:
                raise ValueError("unproven module initialization")
            return Plan(initial, decl, tuple(writes), len(model.mentions.get(key, ())) == 1)
        except py._Unknown as error:
            raise ValueError("unsupported Python binding scope") from error

    def _ecma(self, node, key):
        model = self.unit.bindings
        if model.issues & {"unsupported write target", "unsupported binding pattern"}:
            raise NeedsStore("uncertain destructuring or assignment")
        expect(not model.issues and node.type == "identifier" and _contains(model.body, node),
               "unproven ECMAScript scope")
        decl = model.declaration(node)
        if decl is None:
            return self._outside(node, key)
        self._charge(len(model.locals_in_order()) + 1)
        symbol = next((s for s in model.references() if s[0] == decl), None)
        expect(symbol is not None and node != decl, "not a local read")
        _, kind, reads, targets = symbol
        writes = []
        if kind == "parameter":
            initial = _entry(decl, self.lang)
        else:
            item = decl.parent
            expect(item.type == "variable_declarator" and item.parent.type in {
                "variable_declaration", "lexical_declaration"}, "unsupported local declaration")
            stmt = item.parent
            initial = "missing"
            if stmt.type == "variable_declaration":
                expect(self.owner.type in FUNCTIONS, "unproven script variable")
                initial = "undefined"
            if item.end_byte <= node.start_byte:
                value = item.child_by_field_name("value")
                if value is not None:
                    writes.append(Write(decl, value, _guards(stmt, node), "write"))
                elif stmt.type == "lexical_declaration":
                    expect(stmt.child_by_field_name("kind").type == "let", "missing local initializer")
                    writes.append(Write(decl, None, _guards(stmt, node), "undefined"))
        self._charge(len(targets))
        for target in targets:
            if target == decl or target.start_byte >= node.start_byte:
                continue
            assignment = target.parent
            expect(assignment.type == "assignment_expression" and assignment.parent.type == "expression_statement"
                   and assignment.child_by_field_name("left") == target,
                   "unsupported update of local name")
            if assignment.end_byte > node.start_byte:
                expect(_contains(assignment.child_by_field_name("right"), node), "unproven update order")
                continue
            if kind != "parameter":
                mode = decl.parent.parent.child_by_field_name("kind")
                expect(not mode or mode.type != "const", "assignment to immutable name")
            expect(kind == "parameter" or decl.parent.parent.type == "variable_declaration"
                   or decl.parent.end_byte <= target.start_byte, "assignment before initialization")
            writes.append(Write(target, assignment.child_by_field_name("right"),
                                _guards(assignment.parent, node), "write"))
        writes.sort(key=lambda w: w.target.start_byte)
        return Plan(initial, decl, tuple(writes), reads == (node,))

    def lookup(self, node):
        if node in self.plans:
            return self.plans[node]
        expect(len(self.plans) < 64 and self.owner.descendant_count <= 4096 and not self.owner.has_error,
               "binding context limit exceeded")
        key = _name(node)
        if self.lang != "python":
            self._ecma_effects(self.unit.bindings, key)
        # A Python default executes while creating the function. Looking it
        # up in the callee frame could accidentally resolve its own parameter.
        params = self.owner.child_by_field_name("parameters")
        if self.lang == "python" and params and _contains(params, node):
            plan = self._outside(node, normalize("NFKC", key))
        elif params and _contains(params, node):
            raise NeedsStore("parameter initialization environment")
        elif self.unit.bindings.unchanged_parameter(node):
            decl = self.unit.bindings.declaration(node)
            plan = Plan(_entry(decl, self.lang), decl)
        else:
            parent = node.parent
            for _ in range(64):
                if parent == self.owner:
                    break
                expect(parent and parent.type not in {"while_statement", "for_statement", "for_in_statement",
                       "do_statement", "with_statement", "catch_clause", "except_clause"},
                       "unsupported repeated or exceptional binding")
                parent = parent.parent
            else:
                raise ValueError("binding depth limit exceeded")
            if self.lang == "python":
                plan = self._python(node, normalize("NFKC", key))
            else:
                plan = self._ecma(node, key)
        expect(len(plan.writes) <= 16, "prior write limit exceeded")
        self.plans[node] = plan
        return plan
