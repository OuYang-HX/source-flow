"""Local expression truth, independent of reachability or function returns.

Names are free, stable ordinary values within this expression. Split a name
on first demand into truthy, non-null falsy and nullish, and reuse that tag.
These classes support control decisions, never numeric or string coercion.
Only a proved abrupt completion can remove a path from the normal join.
"""
from __future__ import annotations

from unicodedata import normalize

from .guard_values import DYNAMIC, UNDEFINED, expect
from .predicates import parts
from .scalar import _JS, _NUMBER
from .structure import position
from .truth_values import OPEN, Abrupt, Abstract, Object, combine, literal, truth, unary

_MAX_STEPS = 2048
_MAX_STATES = 128
_MAX_DEPTH = 32
_MAX_EVIDENCE = 64
_BINARY = {"binary_expression", "binary_operator", "comparison_operator", "boolean_operator"}
_UNARY = {"unary_expression", "unary_operator", "not_operator"}


class _Split(Exception):
    pass


def _hashable(x):
    expect(x not in OPEN and (not isinstance(x, Object) or x.kind == "function"),
           "unproven collection key")


class _Truth:
    def __init__(self, file, lang):
        self.file, self.lang = file, lang
        self.proof = {}
        self.assumptions = []
        self.remaining = _MAX_STEPS
        self.env = {}
        self.literals = {}

    def note(self, node, role):
        if (node, role) not in self.proof:
            expect(len(self.proof) < _MAX_EVIDENCE, "truth evidence limit exceeded")
            self.proof[node, role] = dict(file=self.file, role=role, **position(node))

    def evaluate(self, node, depth=0):
        self.remaining -= 1
        expect(self.remaining >= 0, "truth work limit exceeded")
        expect(node and not node.has_error and not node.is_missing, "invalid expression")
        expect(depth <= _MAX_DEPTH and node.child_count <= 64, "truth expression limit exceeded")
        return self.visit(node, depth + 1)

    def collection(self, node, depth):
        elements = [n for n in node.named_children if not n.is_extra]
        for child in elements:
            value = child
            if node.type in {"object", "dictionary"}:
                expect(child.type == "pair" and child.child_count <= 8, "unsupported collection entry")
                key, value = child.child_by_field_name("key"), child.child_by_field_name("value")
                if self.lang == "python":
                    _hashable(self.evaluate(key, depth))
                else:
                    expect(key and key.type in {"property_identifier", "string", "number"},
                           "unsupported property key")
            result = self.evaluate(value, depth)
            if node.type == "set":
                _hashable(result)
        return Object(node.type, bool(elements))

    def function(self, node, depth):
        self.note(node, "function creation")
        if node.type == "lambda" and (params := node.child_by_field_name("parameters")):
            expect(params.child_count <= 64, "parameter list limit exceeded")
            for p in params.named_children:
                if p.type == "default_parameter":
                    self.note(p, "evaluated default")
                    self.evaluate(p.child_by_field_name("value"), depth)
                else:
                    expect(p.is_extra or p.type in {"identifier", "list_splat_pattern",
                           "dictionary_splat_pattern", "keyword_separator", "positional_separator"},
                           "unsupported default evaluation")
        return Object("function")

    def name(self, node):
        expect(node.end_byte - node.start_byte <= 256 and b"\\" not in node.text, "unproven name")
        self.note(node, "open name")
        if not self.assumptions:
            self.assumptions.append("normal evaluation")
        key = node.text.decode()
        if self.lang == "python":
            key = normalize("NFKC", key)
        if key not in self.env:
            raise _Split(key)
        return self.env[key]

    def compare(self, items, depth):
        expect(len(items) >= 3 and len(items) % 2, "malformed comparison chain")
        left = self.evaluate(items[0], depth)
        for i in range(1, len(items), 2):
            right = self.evaluate(items[i + 1], depth)
            if not combine(items[i].type, left, right, self.lang):
                return False
            left = right
        return True

    def visit(self, node, depth):
        kind = node.type
        if kind in _NUMBER or kind in {"true", "false", "boolean_literal", "null", "none", "string"}:
            if node not in self.literals:
                self.literals[node] = literal(node, self.lang)
            return self.literals[node]
        if kind == "identifier" or self.lang in _JS and kind == "undefined":
            return self.name(node)
        if kind in {"parenthesized_expression", "non_null_expression"}:
            children = [n for n in node.named_children if not n.is_extra]
            expect(len(children) == 1, "ambiguous expression")
            return self.evaluate(children[0], depth)
        if kind in {"array", "object", "list", "tuple", "set", "dictionary"}:
            return self.collection(node, depth)
        if kind in {"lambda", "arrow_function", "function_expression", "generator_function"}:
            return self.function(node, depth)
        if kind == "sequence_expression" and self.lang in _JS:
            expressions = [n for n in node.named_children if not n.is_extra]
            expect(expressions, "empty sequence")
            for child in expressions[:-1]:
                self.evaluate(child, depth)
            return self.evaluate(expressions[-1], depth)
        if kind in {"ternary_expression", "conditional_expression"}:
            if self.lang == "python":
                args = [n for n in node.named_children if not n.is_extra]
                expect(len(args) == 3, "malformed conditional expression")
                yes, test, no = args
            else:
                test = node.child_by_field_name("condition")
                yes, no = node.child_by_field_name("consequence"), node.child_by_field_name("alternative")
            positive = truth(self.evaluate(test, depth), self.lang)
            self.note(no if positive else yes, "skipped arm on a path")
            return self.evaluate(yes if positive else no, depth)
        items = parts(node)
        if kind in _UNARY and len(items) == 2:
            return unary(items[0].type, self.evaluate(items[1], depth), self.lang)
        if kind == "comparison_operator" and self.lang == "python":
            return self.compare(items, depth)
        expect(kind in _BINARY and len(items) == 3, "unsupported demanded expression")
        left, token, right = items
        a = self.evaluate(left, depth)
        op = token.type
        if op in {"&&", "||", "and", "or", "??"}:
            if op == "??":
                take = a is None or a is UNDEFINED or a is Abstract.NULLISH
            else:
                take = truth(a, self.lang) == (op in {"&&", "and"})
            if take:
                return self.evaluate(right, depth)
            self.note(right, "short-circuited on a path")
            return a
        return combine(op, a, self.evaluate(right, depth), self.lang)

    def solve(self, node):
        self.note(node, "selected expression")
        expect(self.lang in DYNAMIC, "unsupported expression truth language")
        expect(node.descendant_count <= 512 and node.end_byte - node.start_byte <= 16384,
               "truth syntax limit exceeded")
        pending, directions = [{}], set()
        remaining = _MAX_STATES
        while pending:
            remaining -= 1
            expect(remaining >= 0, "truth state limit exceeded")
            self.env = pending.pop()
            try:
                directions.add(truth(self.evaluate(node), self.lang))
                expect(len(directions) < 2, "both truth directions possible")
            except _Split as split:
                name, = split.args
                pending.extend({**self.env, name: tag} for tag in OPEN)
            except Abrupt:
                self.note(node, "abrupt completion on a path")
        expect(directions, "no normal expression result")
        return "always-true" if True in directions else "always-false"


def describe(flow, file, node, unit):
    proof = _Truth(file, unit.lang)
    result = dict(kind="expression-truth", domain="ordinary-values", **position(node))
    try:
        result.update(verdict=proof.solve(node), complete=True, reasons=[])
    except ValueError as err:
        result.update(verdict="unknown", complete=False, reasons=[str(err)])
    return dict(result, assumptions=proof.assumptions, evidence=list(proof.proof.values()),
                steps=_MAX_STEPS - proof.remaining)
