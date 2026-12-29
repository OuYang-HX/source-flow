"""Truth of a selected expression, separate from the path to that expression.

Evaluate only demanded operands. Keep exact primitives distinct from summaries
of truth and nullishness. Unsupported demanded evaluation aborts the proof,
including when an enclosing expression would discard the result. Function
creation evaluates Python defaults, never a return expression.
"""
from __future__ import annotations

from enum import Enum, auto
from fractions import Fraction
import re

from .guard_values import (Collection, DYNAMIC, UNDEFINED, boolean, bounded, expect,
                           js_type, operation, to_number)
from .predicates import parts
from .scalar import _JS, _NUMBER, scalar
from .structure import position

_MAX_STEPS = 2048
_MAX_ALTERNATIVES = 16
_MAX_DEPTH = 32
_MAX_EVIDENCE = 64
_BINARY = {"binary_expression", "binary_operator", "comparison_operator", "boolean_operator"}
_UNARY = {"unary_expression", "unary_operator", "not_operator"}


class _Atom(Enum):
    FUNCTION = auto()
    OPEN_TRUE = auto()
    OPEN_FALSE = auto()
    OPEN_NULLISH = auto()
    BIG_ZERO = auto()
    BIG_OTHER = auto()
    TYPE_NAME = auto()


_OPEN = (_Atom.OPEN_TRUE, _Atom.OPEN_FALSE, _Atom.OPEN_NULLISH)
_BIG = (_Atom.BIG_ZERO, _Atom.BIG_OTHER)


def _one(value):
    # A typed key is necessary for strict equality after a join of true and 1.
    return {(type(value), value)}


def _truth(x, lang):
    if isinstance(x, _Atom):
        return x not in {_Atom.OPEN_FALSE, _Atom.OPEN_NULLISH, _Atom.BIG_ZERO}
    return boolean(x, lang)


def _typeof(x):
    if x in _OPEN:
        return _Atom.TYPE_NAME
    if x in _BIG:
        return "bigint"
    if x is _Atom.FUNCTION:
        return "function"
    if x is _Atom.TYPE_NAME:
        return "string"
    return js_type(x)


def _hashable(values):
    expect(all(not isinstance(v, Collection) and v not in _OPEN for _, v in values),
           "unproven collection key")


class _Truth:
    def __init__(self, file, lang):
        self.file, self.lang = file, lang
        self.proof = []
        self.assumptions = []
        self.remaining = _MAX_STEPS

    def note(self, node, role):
        expect(len(self.proof) < _MAX_EVIDENCE, "truth evidence limit exceeded")
        self.proof.append(dict(file=self.file, role=role, **position(node)))

    def spend(self, n=1):
        self.remaining -= n
        expect(self.remaining >= 0, "truth work limit exceeded")

    def evaluate(self, node, depth=0):
        self.spend()
        expect(node and not node.has_error and not node.is_missing, "invalid expression")
        expect(depth <= _MAX_DEPTH and node.child_count <= 64, "truth expression limit exceeded")
        values = self.visit(node, depth + 1)
        expect(values and len(values) <= _MAX_ALTERNATIVES, "truth alternative limit exceeded")
        return values

    def literal(self, node):
        if self.lang in _JS and node.type == "number" and node.end_byte - node.start_byte <= 80:
            if re.fullmatch(rb"(?:0|[1-9][0-9]*)n", node.text):
                return _one(_Atom.BIG_ZERO if node.text == b"0n" else _Atom.BIG_OTHER)
        token = scalar(node, self.lang)
        expect(token["complete"] and token["kind"] in {"integer", "float", "boolean", "null", "string"},
               "unsupported truth literal")
        x = Fraction(token["value"]) if token["kind"] == "float" else token["value"]
        return _one(bounded(x, self.lang))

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
        return _one(Collection.NONEMPTY if elements else Collection.EMPTY)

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
        return _one(_Atom.FUNCTION)

    def unary(self, op, arg):
        result = set()
        for _, x in arg:
            self.spend()
            if op in {"not", "!"}:
                value = not _truth(x, self.lang)
            elif self.lang in _JS and op == "void":
                value = UNDEFINED
            elif self.lang in _JS and op == "typeof":
                value = _typeof(x)
            elif op == "-" and x in _BIG:
                value = x
            else:
                expect(op in {"+", "-"}, "unsupported truth operator")
                n = to_number(x, self.lang)
                value = bounded(n if op == "+" else -n, self.lang)
            result.update(_one(value))
        return result

    def combine(self, left, op, right):
        self.spend(len(left) * len(right))
        result = set()
        for _, x in left:
            for _, y in right:
                expect(not isinstance(x, _Atom) and not isinstance(y, _Atom),
                       "non-scalar operands")
                result.update(_one(operation(op, x, y, self.lang)))
        return result

    def logical(self, left, op, right, depth):
        result = set()
        for entry in left:
            x = entry[1]
            if op == "??":
                take = x is None or x is UNDEFINED or x is _Atom.OPEN_NULLISH
            else:
                take = _truth(x, self.lang) == (op in {"&&", "and"})
            if not take:
                result.add(entry)
        if len(result) < len(left):
            result.update(self.evaluate(right, depth))
        else:
            self.note(right, "short-circuited")
        return result

    def compare(self, items, depth):
        expect(len(items) >= 3 and len(items) % 2, "malformed comparison chain")
        left = self.evaluate(items[0], depth)
        result = set()
        for i in range(1, len(items), 2):
            right = self.evaluate(items[i + 1], depth)
            options = self.combine(left, items[i].type, right)
            if (bool, False) in options:
                result.update(_one(False))
            if (bool, True) not in options:
                return result
            left = right
        return result | _one(True)

    def visit(self, node, depth):
        kind = node.type
        if kind in _NUMBER or kind in {"true", "false", "boolean_literal", "null", "none", "string"}:
            return self.literal(node)
        if kind == "identifier" or self.lang in _JS and kind == "undefined":
            self.note(node, "open name")
            if not self.assumptions:
                self.assumptions.append("normal evaluation")
            return {(_Atom, x) for x in _OPEN}
        if kind in {"parenthesized_expression", "non_null_expression"}:
            children = [n for n in node.named_children if not n.is_extra]
            expect(len(children) == 1, "ambiguous expression")
            return self.evaluate(children[0], depth)
        if kind in {"array", "object", "list", "tuple", "set", "dictionary"}:
            return self.collection(node, depth)
        if kind in {"lambda", "arrow_function", "function_expression", "generator_function"}:
            return self.function(node, depth)
        if kind == "sequence_expression" and self.lang in _JS:
            result = None
            for child in node.named_children:
                if not child.is_extra:
                    result = self.evaluate(child, depth)
            return result
        if kind in {"ternary_expression", "conditional_expression"}:
            if self.lang == "python":
                args = [n for n in node.named_children if not n.is_extra]
                expect(len(args) == 3, "malformed conditional expression")
                yes, test, no = args
            else:
                test = node.child_by_field_name("condition")
                yes, no = node.child_by_field_name("consequence"), node.child_by_field_name("alternative")
            options = {_truth(x, self.lang) for _, x in self.evaluate(test, depth)}
            result = set()
            for bit, arm in ((True, yes), (False, no)):
                if bit in options:
                    result.update(self.evaluate(arm, depth))
                else:
                    self.note(arm, "unselected arm")
            return result
        items = parts(node)
        if kind in _UNARY and len(items) == 2:
            return self.unary(items[0].type, self.evaluate(items[1], depth))
        if kind == "comparison_operator" and self.lang == "python":
            return self.compare(items, depth)
        expect(kind in _BINARY and len(items) == 3, "unsupported demanded expression")
        left, token, right = items
        a = self.evaluate(left, depth)
        if token.type in {"&&", "||", "and", "or", "??"}:
            return self.logical(a, token.type, right, depth)
        return self.combine(a, token.type, self.evaluate(right, depth))

    def solve(self, node):
        self.note(node, "selected expression")
        expect(self.lang in DYNAMIC, "unsupported expression truth language")
        expect(node.descendant_count <= 512 and node.end_byte - node.start_byte <= 16384,
               "truth syntax limit exceeded")
        directions = {_truth(v, self.lang) for _, v in self.evaluate(node)}
        expect(len(directions) == 1, "both truth directions possible")
        return "always-true" if True in directions else "always-false"


def describe(flow, file, node, unit):
    proof = _Truth(file, unit.lang)
    result = dict(kind="expression-truth", domain="ordinary-values", **position(node))
    try:
        result.update(verdict=proof.solve(node), complete=True, reasons=[])
    except ValueError as err:
        result.update(verdict="unknown", complete=False, reasons=[str(err)])
    return dict(result, assumptions=proof.assumptions, evidence=proof.proof, steps=_MAX_STEPS - proof.remaining)
