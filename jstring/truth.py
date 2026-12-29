"""Local expression truth, independent of reachability or function returns.

Free names denote stable ordinary values within this expression. Split a name
on first demand into truthy, non-null falsy and nullish, and reuse that tag.
These classes support control decisions, never numeric or string coercion.
Only a proved abrupt completion can remove a path from the normal join.
"""
from __future__ import annotations

from unicodedata import normalize

from .guard_values import DYNAMIC, UNDEFINED, expect
from .predicates import parts
from .scalar import _JS, _NUMBER
from .structure import FUNCTIONS, position
from .truth_scope import Lexical, NeedsStore
from .truth_values import OPEN, Abrupt, Abstract, Big, Object, combine, literal, own_property, truth, unary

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
    def __init__(self, file, unit):
        self.file, self.lang, self.unit = file, unit.lang, unit
        self.proof = {}
        self.assumptions = []
        self.remaining = _MAX_STEPS
        self.env = {}
        self.literals = {}
        self.bound = {}
        self.scope = Lexical(unit)
        self.store = None
        self.states = _MAX_STATES

    def note(self, node, role):
        if (node, role) not in self.proof:
            expect(len(self.proof) < _MAX_EVIDENCE, "truth evidence limit exceeded")
            self.proof[node, role] = dict(file=self.file, role=role, **position(node))

    def evaluate(self, node, depth=0):
        expect(self.remaining > 0, "truth work limit exceeded")
        self.remaining -= 1
        expect(node and not node.has_error and not node.is_missing, "invalid expression")
        expect(depth <= _MAX_DEPTH and node.child_count <= 64, "truth expression limit exceeded")
        value = self.visit(node, depth + 1)
        return self.store.current(value) if self.store is not None else value

    def collection(self, node, depth):
        elements = [n for n in node.named_children if not n.is_extra]
        values = []
        if node.type == "array":
            # Keep sparse literals out of the own-property domain.
            expect(not any(a.type in {"[", ","} and b.type == ","
                           for a, b in zip(parts(node), parts(node)[1:])), "sparse literal")
        for child in elements:
            value = child
            key = None
            if node.type in {"object", "dictionary"}:
                expect(child.type == "pair" and child.child_count <= 8, "unsupported collection entry")
                key, value = child.child_by_field_name("key"), child.child_by_field_name("value")
                if self.lang == "python":
                    key = self.evaluate(key, depth)
                    _hashable(key)
                else:
                    expect(key and key.type in {"property_identifier", "string", "number"},
                           "unsupported property key")
                    key = (self.property_name(key) if key.type == "property_identifier"
                           else self.property_key(self.evaluate(key, depth)))
                    expect(key != "__proto__", "object prototype not modeled")
            result = self.evaluate(value, depth)
            if node.type == "set":
                _hashable(result)
            values.append((key, result) if node.type in {"object", "dictionary"} else result)
        return Object(node.type, bool(elements), tuple(values), node)

    def property_name(self, token):
        expect(token and token.type == "property_identifier" and token.end_byte - token.start_byte <= 256
               and b"\\" not in token.text, "unproven property name")
        return token.text.decode()

    def property_key(self, key):
        if type(key) is str:
            return key
        expect(type(key) is float and key.is_integer() and abs(key) <= 2**31, "unproven property key")
        return str(int(key))

    def select(self, node, depth):
        py = self.lang == "python"
        expect(not node.child_by_field_name("optional_chain"), "optional chain not modeled")
        receiver = node.child_by_field_name("value" if py else "object")
        base = self.evaluate(receiver, depth)
        if node.type == "member_expression":
            key = self.property_name(node.child_by_field_name("property"))
        else:
            expect(len(parts(node)) == 4, "unsupported subscript")
            key = self.evaluate(node.child_by_field_name("subscript" if py else "index"), depth)
        if base is None or base is UNDEFINED or base is Abstract.NULLISH:
            raise Abrupt
        if not py:
            key = self.property_key(key)
            if isinstance(base, Object):
                return own_property(base, key)[1]
        if isinstance(base, Object) and base.kind == "dictionary":
            expect(type(key) in {str, bytes, int, bool, type(None)}
                   and all(type(k) in {str, bytes, int, bool, type(None)} for k, _ in base.contents),
                   "unsupported dictionary key identity")
            for k, value in reversed(base.contents):
                if k == key:
                    return value
            raise Abrupt
        if isinstance(base, Object) and base.kind in {"array", "list", "tuple"}:
            sequence = base.contents
        elif type(base) in {bytes, str}:
            sequence = base
        else:
            raise ValueError("unproven subscript receiver")
        if py:
            expect(type(key) in {int, bool}, "unproven sequence index")
            if not -len(sequence) <= key < len(sequence):
                raise Abrupt
            return sequence[key]
        if isinstance(sequence, str):
            # The selected character would be a UTF-16 code unit. Do not
            # manufacture Python strings containing surrogate code points.
            if key == "length":
                return float(len(sequence.encode("utf-16-le")) // 2)
            expect(sequence.isascii(), "non-ASCII string index")
        if key == "length":
            return float(len(sequence))
        expect(len(key) <= 9 and key.isascii() and key.isdecimal() and str(int(key)) == key,
               "unproven sequence property")
        return sequence[int(key)] if int(key) < len(sequence) else UNDEFINED

    def template(self, node, depth):
        fixed, dynamic = [], False
        for part in node.named_children:
            if part.type == "string_fragment":
                expect(part.end_byte - part.start_byte <= 1024 and b"\r" not in part.text,
                       "unproven template literal")
                fixed.append(part.text.decode())
            elif part.type == "template_substitution":
                expressions = [n for n in part.named_children if not n.is_extra]
                expect(len(expressions) == 1, "ambiguous substitution")
                value = self.evaluate(expressions[0], depth)
                if type(value) is str:
                    fixed.append(value)
                elif value in OPEN:
                    self.conditional()
                    dynamic = True
                else:
                    expect(value is None or value is UNDEFINED or type(value) in {float, bool, Big}
                           or value in (Abstract.TYPE_NAME, Abstract.NONEMPTY_TEXT),
                           "unproven template conversion")
                    fixed.append(None)
            else:
                raise ValueError("unsupported template syntax")
        if dynamic or None in fixed:
            expect(None in fixed or any(fixed), "unknown template length")
            return Abstract.NONEMPTY_TEXT
        return "".join(fixed)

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
        return Object("function", origin=node)

    def conditional(self):
        if not self.assumptions:
            self.assumptions.append("normal evaluation")

    def parameter(self, node):
        if node not in self.bound:
            fn = self.unit.node
            if (fn.type in FUNCTIONS and fn.descendant_count <= 4096
                    and self.unit.bindings.unchanged_parameter(node)):
                self.bound[node] = self.unit.bindings.declaration(node)
            else:
                self.bound[node] = None
        return self.bound[node]

    def name(self, node, depth):
        expect(node.end_byte - node.start_byte <= 256, "unproven name")
        if self.lang in _JS and node.text == b"arguments":
            raise ValueError("implicit arguments binding")
        if self.store is not None:
            return self.store.read(node)
        plan = self.scope.lookup(node)
        for write in reversed(plan.writes):
            if not all(truth(self.evaluate(test, depth), self.lang) == positive
                       for test, positive in write.guards):
                continue
            self.note(write.target, write.action)
            if write.action == "delete":
                expect(self.unit.node.type != "module", "possible builtin after module deletion")
                raise Abrupt
            if write.action == "undefined":
                return UNDEFINED
            if (write.value.type in {"assignment", "assignment_expression", "expression_list"}
                    or not plan.fresh and write.value.type in {"array", "object", "list", "dictionary", "set"}):
                raise NeedsStore("shared allocation")
            x = self.evaluate(write.value, depth)
            if isinstance(x, Object) and (not plan.fresh or write.value != x.origin):
                raise NeedsStore("possible alias or prior mutation")
            return x
        if plan.entry == "missing":
            expect(self.unit.node.type != "module", "possible builtin in module scope")
            self.note(plan.declaration, "binding unavailable")
            raise Abrupt
        if plan.entry == "undefined":
            self.note(plan.declaration, "hoisted binding")
            return UNDEFINED
        if plan.entry == "rest":
            self.note(plan.declaration, "rest array")
            return Object("rest", origin=plan.declaration)
        if plan.entry == "self":
            self.note(plan.declaration, "function expression name")
            return Object("function", origin=plan.declaration.parent)
        if plan.entry == "parameter":
            self.note(plan.declaration, "entry parameter")
            key = plan.declaration
        else:
            self.note(node, "open name")
            self.conditional()
            key = node.text.decode()
            if self.lang == "python":
                key = normalize("NFKC", key)
        return self.input(key)

    def input(self, key, tags=OPEN):
        if key not in self.env:
            raise _Split(key, tags)
        return self.env[key]

    def compare(self, items, depth):
        expect(len(items) >= 3 and len(items) % 2, "malformed comparison chain")
        left = self.evaluate(items[0], depth)
        for i in range(1, len(items), 2):
            right = self.evaluate(items[i + 1], depth)
            op = items[i].type
            if (op in {"is", "is not"} and items[i-1].type == items[i+1].type == "identifier"
                    and self.parameter(items[i-1]) is not None
                    and self.parameter(items[i-1]) == self.parameter(items[i+1])):
                if op == "is not":
                    return False
            elif not combine(op, left, right, self.lang):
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
            return self.name(node, depth)
        if kind in {"parenthesized_expression", "non_null_expression"}:
            children = [n for n in node.named_children if not n.is_extra]
            expect(len(children) == 1, "ambiguous expression")
            return self.evaluate(children[0], depth)
        if kind in {"array", "object", "list", "tuple", "set", "dictionary"}:
            return self.collection(node, depth)
        if kind in {"subscript", "subscript_expression", "member_expression"}:
            return self.select(node, depth)
        if kind == "template_string" and self.lang in _JS:
            return self.template(node, depth)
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
        b = self.evaluate(right, depth)
        if op == "in" and self.lang in _JS:
            if b is None or b is UNDEFINED:
                raise Abrupt
            return own_property(b, self.property_key(a))[0]
        return combine(op, a, b, self.lang, origin=node)

    def solve(self, node):
        self.note(node, "selected expression")
        expect(self.lang in DYNAMIC, "unsupported expression truth language")
        expect(node.descendant_count <= 512 and node.end_byte - node.start_byte <= 16384,
               "truth syntax limit exceeded")
        try:
            return self._join(node)
        except NeedsStore:
            from .truth_store import Store
            # Re-evaluate every path with one consistent model. Keep the work
            # already spent against the same query budget.
            self.proof.clear()
            self.note(node, "selected expression")
            self.assumptions.clear()
            self.store = Store(self, node)
            return self._join(node)

    def _join(self, node):
        pending, directions = [{}], set()
        while pending:
            self.states -= 1
            expect(self.states >= 0, "truth state limit exceeded")
            self.env = pending.pop()
            try:
                if self.store is not None:
                    self.store.prepare()
                value = self.evaluate(node)
                if self.store is not None:
                    self.store.check_escape(value)
                directions.add(truth(value, self.lang))
                expect(len(directions) < 2, "both truth directions possible")
            except _Split as split:
                name, tags = split.args
                pending.extend({**self.env, name: tag} for tag in tags)
            except Abrupt:
                self.note(node, "abrupt completion on a path")
                self.conditional()
        expect(directions, "no normal expression result")
        return "always-true" if True in directions else "always-false"


def describe(flow, file, node, unit):
    proof = _Truth(file, unit)
    result = dict(kind="expression-truth", domain="ordinary-values", **position(node))
    try:
        result.update(verdict=proof.solve(node), complete=True, reasons=[])
    except ValueError as err:
        result.update(verdict="unknown", complete=False, reasons=[str(err)])
    return dict(result, assumptions=proof.assumptions, evidence=list(proof.proof.values()),
                steps=_MAX_STEPS - proof.remaining)
