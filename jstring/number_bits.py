"""Number bit operations in a straight-line prefix or an isolated literal expression.

Track a separate optional mathematical integer through the same dependencies.
The source fact never infers an intention to preserve that integer.
"""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction
import re

from tree_sitter import Node

from .arguments import _at
from .decision_errors import Exhausted, InvalidSource, Unsupported, is_strict
from .direct_calls import Unresolved, _require, parameters
from .model import children
from .predicates import parts
from .representation import _DECIMAL, _Unknown as _UnsupportedLiteral, _integer
from .structure import enclosing, position


@dataclass(frozen=True, slots=True, repr=False)
class NumberBitsContract:
    file: str
    node: Node
    required: str = "mathematical-integer"
    scope: str | None = None


_SAFE = (1 << 53) - 1
_VISITS = 384
_MASK = (1 << 32) - 1
_SIGN = 1 << 31
_SHIFTS = {"<<", ">>", ">>>"}
_BITS = _SHIFTS | {"&", "|", "^", "~"}
_DOMAINS = {"int32": (-_SIGN, _SIGN - 1), "uint32": (0, _MASK), "safe-integer": (-_SAFE, _SAFE)}
_LANGS = {"javascript", "typescript", "tsx", "arkts"}
_MODEL = "mathematical-integer"
_NUMERIC = "unconfirmed exact Number"
_WRITE = "expected a direct mutable local"
# A parsed identifier may still be an early error. Keep one conservative
# lexical subset across ordinary scripts, strict modules and methods.
_RESTRICTED = frozenset("""
    await break case catch class const continue debugger default delete do else enum export extends
    false finally for function if import in instanceof new null return super switch this throw true
    try typeof var void while with yield let static implements interface package private protected
    public arguments eval
""".split())


@dataclass(frozen=True, slots=True)
class _Value:
    actual: int | float
    model: int | None
    trace: int
    domain: str = "safe-integer"


class _Budget(Unresolved):
    """Preserve legacy diagnostics while distinguishing a resource limit."""


def _budget(condition, reason):
    if not condition:
        raise _Budget(reason)


def _literal(node, lang):
    """A finite safe integer or a small exactly representable dyadic literal."""
    _budget(node.end_byte - node.start_byte <= 80, "numeric literal limit exceeded")
    raw = node.text.decode("ascii")
    _require(not raw.endswith("n"), "BigInt outside the Number model")
    if raw[:2].lower() in {"0x", "0o", "0b"} or not any(c in raw for c in ".eE"):
        return _integer(raw, lang)["value"]
    _require(lang != "arkts" and not re.search(r"(?<![0-9])_|_(?![0-9])", raw), _NUMERIC)
    raw = raw.replace("_", "")
    match = _DECIMAL.fullmatch(raw)
    _require(match and not re.match(r"0[0-9]", raw) and abs(int(match[1] or 0)) <= 24, _NUMERIC)
    number = Fraction(raw)
    _require(number <= _SAFE and number.denominator <= 2**32, _NUMERIC)
    if number.denominator == 1:
        return number.numerator
    _require(not (number.denominator & (number.denominator - 1))
             and number.numerator.bit_length() <= 53 and Fraction.from_float(float(number)) == number,
             "decimal requires rounding")
    return float(number)


def _convert(value, unsigned):
    # All inputs are finite and exact. int truncates toward zero.
    bits = int(value) & _MASK
    return bits if unsigned or bits < _SIGN else bits - (_MASK + 1)


def _operation(file, node, symbol, a, b, ark):
    op = symbol.removesuffix("=")
    operands = []
    for i, value in enumerate((a,) if b is None else (a, b)):
        unsigned = op == ">>>" or (i == 1 and op in _SHIFTS)
        operands.append(dict(value=value, conversion="ToUint32" if unsigned else "ToInt32",
                             converted=_convert(value, unsigned)))
    left = operands[0]["converted"]
    right = None if b is None else operands[1]["converted"]
    count = (right & 31) if op in _SHIFTS else None
    if ark and op in _SHIFTS:
        _require(0 <= b < 32 and (op != ">>>" or a >= 0), "uncertain ArkTS shift semantics")
    if op == "<<":
        exact = left << count
        value = _convert(exact, False)
        _require(not ark or value == exact, "width-dependent ArkTS shift")
    elif op in {">>", ">>>"}:
        value = left >> count
    elif op == "~":
        value = ~left
    elif op == "^":
        value = left ^ right
    elif op == "|":
        value = left | right
    else:
        _require(op == "&", "unsupported bit operator")
        value = left & right
    return dict(site=_at(file, node), operator=symbol, operands=operands, effectiveCount=count, value=value)


def _reference(op, a, b=0):
    """The requested convention has no unsigned infinite word for negative a."""
    if a is None or b is None:
        return None
    if op in _SHIFTS:
        if not 0 <= b <= 127 or op == ">>>" and a < 0:
            return None
        n = a << b if op == "<<" else a >> b
    elif op == "~":
        n = ~a
    elif op == "&":
        n = a & b
    elif op == "|":
        n = a | b
    elif op == "^":
        n = a ^ b
    elif op == "+":
        n = a + b
    elif op == "-":
        n = a - b
    else:
        _require(op == "*", "unsupported reference arithmetic")
        n = a * b
    return n if n.bit_length() <= 192 else None


def _hint(hint):
    return bool(hint and hint.type == "type_annotation" and len(children(hint)) == 1
                and children(hint)[0].type == "predefined_type" and children(hint)[0].text == b"number")


def _check_bindings(unit):
    fn = unit.node
    name = fn.child_by_field_name("name")
    if name and name.type == "identifier":
        _require(name.end_byte - name.start_byte <= 256 and b"\\" not in name.text
                 and name.text.decode() not in _RESTRICTED, "uncertain function identifier")
    for target, key, scope, _ in unit.bindings.locals_in_order():
        _require(key not in _RESTRICTED, "restricted binding identifier")
        if scope.type == "program":
            _require(key not in {"NaN", "Infinity", "undefined"}, "uncertain global lexical binding")
        item = target.parent
        if item and item.type == "variable_declarator" and not item.child_by_field_name("value"):
            kind = item.parent.child_by_field_name("kind")
            _require(not kind or kind.type != "const", "missing constant initializer")


class _Prefix:
    """Record provenance using bounded bitsets of statement-local evidence."""

    def __init__(self, file, unit):
        self.file, self.unit, self.lang = file, unit, unit.lang
        self.ark = unit.lang == "arkts"
        self.records, self.values = [], {}
        self.mutable, self.env = set(), {}
        self.remaining = _VISITS
        fn = unit.node
        _require(not fn.has_error and fn.descendant_count <= 2048 and not unit.bindings.issues,
                 "incomplete or excessive local bindings")
        _check_bindings(unit)
        if fn.type == "program":
            _require(not self.ark, "expected an explicitly typed ArkTS function")
            self.body = fn
        else:
            _require(fn.type in {"function_declaration", "method_definition", "arrow_function", "function_expression"}
                     and not any(t.type in {"*", "async", "get", "set"} for t in fn.children),
                     "expected an ordinary numeric function")
            parameters(fn, unit.lang)
            self.body = fn.child_by_field_name("body")
            _require(self.body and self.body.type == "statement_block", "expected a statement body")
            result = fn.child_by_field_name("return_type")
            if self.ark or result:
                _require(_hint(result), "expected explicit number result")

    def note(self, role, site, operation=None):
        _budget(len(self.records) < _VISITS, "Number evidence budget exceeded")
        tag = 1 << len(self.records)
        self.records.append((dict(role=role, **_at(self.file, site)), operation))
        return tag

    def check(self, actual):
        _require(abs(actual) <= _SAFE, "outside exact integer range")
        if self.ark:
            _require(type(actual) is int and -_SIGN <= actual < _SIGN, "uncertain ArkTS numeric width")

    def slot(self, node):
        _require(node.type == "identifier" and node.end_byte - node.start_byte <= 256
                 and b"\\" not in node.text, "expected a scalar local")
        key = self.unit.bindings.declaration(node)
        _require(key is not None, "unresolved Number binding")
        return key

    def load(self, node):
        key = self.slot(node)
        _require(key in self.env, "uninitialized or nonlocal Number")
        x = self.env[key]
        return _Value(x.actual, x.model, x.trace | self.note("read", node), x.domain)

    def store(self, key, site, x):
        trace = x.trace | self.note("binding", key) | self.note("write", site)
        self.env[key] = _Value(x.actual, x.model, trace, x.domain)
        return self.env[key]

    def apply(self, node, token, x, y=None):
        symbol = token.type
        op = symbol.removesuffix("=")
        a, b = x.actual, y.actual if y else None
        trace = x.trace | (y.trace if y else 0)
        domain = "safe-integer"
        step = None
        if op in _BITS:
            step = _operation(self.file, node, symbol, a, b, self.ark)
            actual = step["value"]
            domain = "uint32" if op == ">>>" else "int32"
        else:
            _require(op in {"+", "-", "*"} and type(a) is int and type(b) is int, _NUMERIC)
            _require(op != "*" or a != 0 and b != 0 or a >= 0 and b >= 0, "negative zero outside integer model")
            actual = a + b if op == "+" else a - b if op == "-" else a * b
        self.check(actual)
        reference = _reference(op, x.model, y.model if y else 0)
        return _Value(actual, reference, trace | self.note("operator", token, step), domain)

    def read(self, node, depth=0, *, writes=False):
        self.remaining -= 1
        _budget(node and self.remaining >= 0 and depth <= 24 and node.child_count <= 24,
                "Number expression or depth limit exceeded")
        kind = node.type
        stored = None
        if kind == "number":
            actual = _literal(node, self.lang)
            self.check(actual)
            value = _Value(actual, actual if type(actual) is int else None, self.note("literal", node))
        elif kind == "identifier":
            value = self.load(node)
        else:
            tokens = parts(node)
            if kind == "parenthesized_expression" and len(tokens) == 3:
                value = self.read(tokens[1], depth + 1, writes=writes)
                stored = self.pending[tokens[1]][1]
            elif kind == "unary_expression" and len(tokens) == 2:
                token, inner = tokens
                x = self.read(inner, depth + 1)
                if token.type == "~":
                    value = self.apply(node, token, x)
                else:
                    _require(token.type in {"+", "-"}, _NUMERIC)
                    negate = token.type == "-"
                    _require(not negate or x.actual != 0, "negative zero outside integer model")
                    actual = -x.actual if negate else x.actual
                    self.check(actual)
                    model = -x.model if negate and x.model is not None else x.model
                    value = _Value(actual, model, x.trace | self.note("operator", token))
            elif kind == "binary_expression" and len(tokens) == 3:
                x = self.read(tokens[0], depth + 1)
                y = self.read(tokens[2], depth + 1)
                value = self.apply(node, tokens[1], x, y)
            elif writes and kind in {"assignment_expression", "augmented_assignment_expression"} and len(tokens) == 3:
                left, token, right = tokens
                key = self.slot(left)
                _require(key in self.mutable, _WRITE)
                x = None if token.type == "=" else self.load(left)
                y = self.read(right, depth + 1)
                value = self.store(key, node, y if x is None else self.apply(node, token, x, y))
                stored = value.actual
            elif writes and kind == "update_expression" and len(tokens) == 2:
                prefix = tokens[0].type in {"++", "--"}
                token, target = tokens if prefix else reversed(tokens)
                key = self.slot(target)
                _require(key in self.mutable and token.type in {"++", "--"}, _WRITE)
                x = self.load(target)
                _require(type(x.actual) is int, _NUMERIC)
                delta = 1 if token.type == "++" else -1
                self.check(x.actual + delta)
                trace = x.trace | self.note("operator", token)
                changed = _Value(x.actual + delta, _reference("+", x.model, delta), trace)
                written = self.store(key, node, changed)
                stored = written.actual
                value = written if prefix else _Value(x.actual, x.model, written.trace, x.domain)
            else:
                raise Unresolved("unsupported Number expression or nested effect")
        self.pending[node] = value, stored
        return value

    def declaration(self, statement):
        mutable = statement.child_by_field_name("kind")
        _require(mutable and mutable.type in {"const", "let"}, "expected lexical declaration")
        for item in children(statement):
            _require(item.type == "variable_declarator", "unsupported local declaration")
            slot = item.child_by_field_name("name")
            _require(slot and self.slot(slot) == slot, "ambiguous local declaration")
            hint = item.child_by_field_name("type")
            _require(not (self.ark or hint) or _hint(hint), "expected explicit number declaration")
            init = item.child_by_field_name("value")
            if init:
                value = self.read(init, writes=True)
                self.store(slot, item, value)
            else:
                _require(mutable.type == "let", "missing constant initializer")
            # The binding cannot be assigned inside its own initializer.
            if mutable.type == "let":
                self.mutable.add(slot)

    def run(self):
        for i, statement in enumerate(children(self.body)):
            _require(i < 128, "Number statement budget exceeded")
            self.pending = {}
            if statement.type == "lexical_declaration":
                self.declaration(statement)
            elif statement.type in {"expression_statement", "return_statement"}:
                _require(statement.type != "return_statement" or self.body.type != "program",
                         "unexpected return in script")
                items = children(statement)
                _require(len(items) == 1, "expected one expression")
                self.read(items[0], writes=True)
            else:
                raise Unresolved("unsupported control flow or effects")
            # A partial result inside a failed statement must never leak.
            self.values.update(self.pending)
            if statement.type == "return_statement":
                break



def _prepare(file, unit):
    run = None
    reason = "expected a reached expression in the numeric prefix"
    try:
        run = _Prefix(file, unit)
        run.run()
    except (Unresolved, _UnsupportedLiteral) as exc:
        reason = str(exc)
    except (ValueError, ArithmeticError, RecursionError):
        reason = "unsupported Number expression"
    # Keep only completed statements. No tree traversal or resolver is retained.
    return (run.values, run.records, reason) if run else ({}, [], reason)


class _Cache:
    """Snapshot local. Every entry, expression result and evidence site costs a slot."""

    def __init__(self):
        self.entries = OrderedDict()
        self.size = 0

    def select(self, file, node, unit):
        key = file, unit.node
        if key not in self.entries:
            values, records, reason = _prepare(file, unit)
            weight = len(values) + len(records) + 1
            while self.entries and (self.size + weight > 4096 or len(self.entries) >= 64):
                self.size -= self.entries.popitem(last=False)[1][3]
            self.entries[key] = values, records, reason, weight
            self.size += weight
        self.entries.move_to_end(key)
        values, records, reason, _ = self.entries[key]
        _require(node in values, reason)
        x, stored = values[node]
        return _result(x, stored, records)


class _Expression(_Prefix):
    """Use only the numeric reader. Never enter a prefix or resolve bindings."""

    def __init__(self, file, lang):
        _require(lang != "arkts", "expression scope requires ECMAScript Number semantics")
        self.file, self.lang = file, lang
        self.ark = False
        self.records, self.pending = [], {}
        self.remaining = _VISITS

    def load(self, node):
        raise Unresolved("names outside literal Number expression")

    def check(self, actual):
        _require(type(actual) is int, "expected integer operands")
        super().check(actual)

    def select(self, node):
        _budget(node.descendant_count <= 2048, "excessive Number expression")
        return _result(self.read(node, writes=False), None, self.records)


def _result(x, stored, records):
    if type(x.actual) is not int or x.trace.bit_count() > 96:
        error = _Budget if type(x.actual) is int else Unresolved
        raise error("expected a bounded integer result and trace")
    evidence, steps = [], []
    trace = x.trace
    while trace:
        tag = trace & -trace
        site, step = records[tag.bit_length() - 1]
        evidence.append(site)
        if step:
            steps.append(step)
        trace ^= tag
    _require(steps, "expected a contributing Number bit operation")
    _budget(len(steps) <= 16, "bit operation evidence limit exceeded")
    return x, stored, deepcopy(evidence), deepcopy(steps)


def _strict_expression(contract):
    return type(contract) is NumberBitsContract and contract.scope == "expression" and is_strict()


def describe(flow, file, node, unit, *, contract=None):
    """Inspect a selected bit expression, write, update or a dependent local read."""
    return _describe(flow.ev, file, node, contract, flow=flow, unit=unit)


def describe_subtree(ev, file, node, *, contract):
    """Isolate a selected expression without entering any enclosing statement."""
    return _describe(ev, file, node, contract, subtree=True)


def _describe(ev, file, node, contract, *, flow=None, unit=None, subtree=False):
    base = dict(kind="number-bits", **(position(node) if isinstance(node, Node) else {}))
    try:
        lang = ev.language_of(file)
        root = ev.root_of(file)
        _require(lang in _LANGS and (subtree or unit and lang == unit.lang) and isinstance(node, Node),
                 "expected a Number expression in a supported language")
        if not root or root.has_error:
            if _strict_expression(contract):
                raise InvalidSource("invalid Number source")
            raise Unresolved("invalid or excessive Number source")
        if subtree:
            _require(type(contract) is NumberBitsContract and contract.scope == "expression",
                     "expected an expression-only Number contract")
            _budget(node.end_byte - node.start_byte <= 262144, "excessive Number expression bytes")
        else:
            _budget(root.descendant_count <= 8192 and root.end_byte <= 262144,
                    "invalid or excessive Number source")
        _require(ev.exact_node(file, *node.byte_range) == node and (subtree or enclosing(node) == unit.node),
                 "Number expression outside this snapshot")
        _require(contract is None or type(contract) is NumberBitsContract and contract.file == file
                 and contract.node == node and contract.required == _MODEL, "unexpected Number contract")
        if contract is not None and contract.scope is not None:
            _require(type(contract.scope) is str and contract.scope == "expression", "unexpected Number scope")
            x, stored, evidence, operations = _Expression(file, lang).select(node)
            assumptions = ["valid program, conditional on evaluation of the selected expression",
                           "no assumption of entry into the enclosing code or reachability"]
        else:
            if not hasattr(flow, "_number_bits_cache"):
                flow._number_bits_cache = _Cache()
            x, stored, evidence, operations = flow._number_bits_cache.select(file, node, unit)
            assumptions = ["valid program and normal entry into the straight-line prefix"]
        if lang == "arkts":
            assumptions.append("explicit ArkTS number with common signed 32-bit bit operations")
        else:
            assumptions.append("ECMAScript Number operations")
        comparison = None
        if contract is not None:
            effect = "unknown" if x.model is None else "preserved" if x.actual == x.model else "changed"
            comparison = dict(required=_MODEL, effect=effect)
        lo, hi = _DOMAINS[x.domain]
        return dict(**base, complete=True, reasons=[], assumptions=assumptions,
                    value=x.actual, storedValue=stored, mathValue=None if x.model is None else str(x.model),
                    domain=dict(type="number", kind=x.domain, lower=lo, upper=hi),
                    evidence=evidence, operations=operations, comparison=comparison)
    except (Unresolved, _UnsupportedLiteral) as exc:
        if _strict_expression(contract):
            error = Exhausted if isinstance(exc, _Budget) else Unsupported
            raise error(str(exc)) from exc
        reason = str(exc)
    except (ValueError, ArithmeticError, RecursionError) as exc:
        if _strict_expression(contract):
            if isinstance(exc, RecursionError):
                raise Exhausted("nesting limit exceeded") from exc
            raise
        reason = "unsupported Number expression or scope"
    return dict(**base, complete=False, reasons=[reason], assumptions=[], value=None, storedValue=None,
                mathValue=None, domain=None, operations=[], evidence=[], comparison=None)
