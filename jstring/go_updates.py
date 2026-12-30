"""Exact local Go integer updates in a bounded straight-line function."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
import operator
import re

from tree_sitter import Node

from .conversions import _GO, _Input, _merge
from .go_integers import _ALIASES, _Integers, _Kind, _names, _one, _parts
from .go_scope import directory
from .structure import enclosing, position


@dataclass(frozen=True, slots=True, repr=False)
class GoUpdateContract:
    """Closed decimal bounds on a nonempty subset of this function's formals."""
    file: str
    node: Node
    inputs: tuple[tuple[Node, str, str], ...]


class _Unknown(ValueError):
    pass


def _check(ok, message):
    if not ok:
        raise _Unknown(message)


def _number(s):
    _check(type(s) is str and len(s) <= 20 and re.fullmatch(r"0|-?[1-9][0-9]*", s),
           "expected a canonical decimal bound")
    return int(s)


def _range(a, b):
    return dict(lower=str(a), upper=str(b))


def _location(file, node):
    return dict(file=file, **position(node))


def _quotient(a, b):
    _check(b != 0, "possible zero divisor")
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


_OPERATORS = {"+": operator.add, "-": operator.sub, "*": operator.mul,
              "/": _quotient, "%": lambda a, b: a - _quotient(a, b) * b}
_UPDATE = {"inc_statement": "++", "dec_statement": "--"}
_TYPE = "expected compatible fixed-width Go integers"
_STMT = "expected a straight-line local integer update"
_SCOPE = "unconfirmed Go declaration or scope"
_PARAMS = "expected distinct bounds on this function's parameters"


@dataclass(frozen=True, slots=True)
class _Image:
    """Exact image. Rows, when present, share one Cartesian order for the query."""
    spans: tuple[tuple[int, int], ...]
    rows: tuple[int, ...] | None
    origins: frozenset[Node] = frozenset()

    def extent(self):
        return _range(self.spans[0][0], self.spans[-1][1])

    def project(self, kind, constant):
        if kind is None:
            _check(constant, _TYPE)
            return self
        typ = _GO[kind.base]
        image = _Input(None, self.spans, False, constant)
        if image.preservation(typ) == "all":
            return self
        _check(not constant, "unrepresentable Go constant")
        if self.rows is not None:
            # Preserve row identity even when conversion merges values.
            lo, period = typ.lower, 1 << typ.bits
            return _table(tuple((x - lo) % period + lo for x in self.rows))
        return _intervals(image.cast(typ).spans, self.origins)


def _point(value):
    _check(value.bit_length() <= 256, "Go constant size limit exceeded")
    return _Image(((value, value),), (value,))


def _table(rows):
    numbers = sorted(set(rows))
    if len(numbers) == 1:
        return _point(numbers[0])
    runs = []
    for x in numbers:
        if runs and runs[-1][1] == x - 1:
            runs[-1] = runs[-1][0], x
        else:
            runs.append((x, x))
    return _Image(tuple(runs), rows)


def _intervals(spans, origins):
    if len(spans) == 1 and spans[0][0] == spans[0][1]:
        return _point(spans[0][0])
    return _Image(spans, None, origins)


@dataclass(frozen=True, slots=True)
class _Term:
    kind: _Kind | None
    value: _Image
    constant: bool = False
    raw: _Image | None = None
    operation: str = "copy"

    def accepts(self, target):
        if self.kind:
            _check(self.kind.identity == target.identity, _TYPE)
        else:
            # Untyped constants take the operand type before the operation.
            self.value.project(target, self.constant)

    def binding(self, kind, constant=False):
        _check(not constant or self.constant, "expected a Go constant")
        if kind:
            self.accepts(kind)
        else:
            kind = self.kind
        _check(kind or constant, "inferred machine-sized Go integer")
        return _Term(kind, self.value, constant)


def _contract(spec, file, selected, params):
    if spec is None:
        return {}
    _check(type(spec) is GoUpdateContract and type(spec.file) is str and spec.file == file
           and isinstance(spec.node, Node) and spec.node == selected and type(spec.inputs) is tuple
           and 1 <= len(spec.inputs) <= len(params), _PARAMS)
    supplied = {}
    for row in spec.inputs:
        _check(type(row) is tuple and len(row) == 3, _PARAMS)
        name, a, b = row
        _check(isinstance(name, Node) and name in params and name not in supplied, _PARAMS)
        lo, hi = _number(a), _number(b)
        typ = _GO[params[name].base]
        _check(typ.lower <= lo <= hi <= typ.upper, "bounds outside Go parameter type")
        supplied[name] = (lo, hi)
    return supplied


class _Updates(_Integers):
    """Share only the Go binding index. Every value and assumption is local."""
    def _type(self, file, hint, depth):
        kind = super()._type(file, hint, depth)
        _check(kind.base in _GO, "platform-dependent Go integer")
        return kind

    def _scope(self, selected):
        ev, fn = self.flow.ev, self.unit.node
        _check(self.lang == "go" and ev.language_of(self.file) == "go"
               and selected.type in {*_UPDATE, "assignment_statement"}
               and ev.exact_node(self.file, *selected.byte_range) == selected
               and enclosing(selected) == fn and fn.type == "function_declaration"
               and not fn.child_by_field_name("type_parameters"), _STMT)
        _check(len(ev._roots) + len(ev._errors) <= 64 and not ev._errors, "incomplete Go snapshot")
        folder, left = directory(self.file), 32768
        for file in ev.files():
            if ev.language_of(file) != "go" or directory(file) != folder:
                continue
            root = ev.root_of(file)
            left -= len(ev._data[file])
            _check(root and not root.has_error and root.descendant_count <= 4096 and left >= 0
                   and not re.search(rb"//[ \t]*(?:go:build|\+build)\b", ev._data[file])
                   and all(p.type in {"package_clause", "function_declaration", "type_declaration",
                                      "const_declaration", "var_declaration"} for p in _parts(root)),
                   "conditional, incomplete or oversized Go package")
        self._package()
        for declarations in self.declarations.values():
            _check(len({d.scope for d in declarations}) == len(declarations), "duplicate Go declaration")
        self.values, self.answer = {}, None
        self.work = 8192

    def _parameters(self, selected, spec):
        fn = self.unit.node
        params = {}
        for decl in _parts(fn.child_by_field_name("parameters")):
            names = _names(decl)
            _check(decl.type == "parameter_declaration" and names and len(params) + len(names) <= 4, _PARAMS)
            kind = self._type(self.file, decl.child_by_field_name("type"), 0)
            for name in names:
                _check(name.text != b"_", _PARAMS)
                params[name] = kind
                self.note(name, "parameter")
        supplied = _contract(spec, self.file, selected, params)
        bounds, count = [], 1
        for name, kind in params.items():
            typ = _GO[kind.base]
            lo, hi = supplied.get(name, (typ.lower, typ.upper))
            bounds.append((lo, hi))
            count *= hi - lo + 1
        # Never construct an iterator over an unconstrained wide type.
        rows = list(product(*(range(a, b + 1) for a, b in bounds))) if count <= 256 else None
        for index, ((name, kind), span) in enumerate(zip(params.items(), bounds, strict=True)):
            image = (_table(tuple(r[index] for r in rows)) if rows is not None else
                     _intervals((span,), frozenset({name})))
            self.values[name] = _Term(kind, image)
        result = fn.child_by_field_name("result")
        self.result = self._type(self.file, result, 0) if result else None

    def _combine(self, op, a, b):
        if a.rows is not None and b.rows is not None:
            n = max(len(a.rows), len(b.rows))
            self.work -= n
            _check(self.work >= 0, "Go update work limit exceeded")
            x = a.rows * n if len(a.rows) == 1 else a.rows
            y = b.rows * n if len(b.rows) == 1 else b.rows
            apply = _OPERATORS[op]
            return _table(tuple(apply(i, j) for i, j in zip(x, y, strict=True)))
        # Full integer intervals are closed under independent addition and
        # subtraction. Multiplication can introduce holes. Repeated uses of
        # a non-singleton input can introduce correlations.
        _check(op in {"+", "-"} and a.origins.isdisjoint(b.origins),
               "unproved wide or correlated Go update")
        self.work -= len(a.spans) * len(b.spans)
        _check(self.work >= 0, "Go update work limit exceeded")
        spans = [(i + k, j + l) if op == "+" else (i - l, j - k)
                 for (i, j), (k, l) in product(a.spans, b.spans)]
        return _intervals(_merge(spans), a.origins | b.origins)

    def _binary(self, op, left, right):
        _check(op in _OPERATORS, "unsupported Go arithmetic")
        kind = left.kind or right.kind
        if kind:
            left.accepts(kind)
            right.accepts(kind)
        raw = self._combine(op, left.value, right.value)
        constant = left.constant and right.constant
        return _Term(kind, raw.project(kind, constant), constant, raw, op)

    def _constant(self, node, depth=0):
        literal = self._read(self.file, node, depth)
        _check(literal.constant and literal.exact is not None, _TYPE)
        return _Term(literal.kind, _point(literal.exact), True)

    def _expr(self, node, depth=0):
        self._step(depth)
        _check(node and node.child_count <= 32 and node.end_byte - node.start_byte <= 8192, _STMT)
        tag, get = node.type, node.child_by_field_name
        if tag == "identifier":
            decl = self._lookup(self.file, node)
            _check(decl, _SCOPE)
            if decl.name in self.values:
                self.note(decl.name, "binding")
                return self.values[decl.name]
            _check(decl.scope is None and decl.spec.type == "const_spec", _SCOPE)
        if tag in {"identifier", "int_literal"}:
            return self._constant(node, depth)
        if tag == "parenthesized_expression":
            return self._expr(_one(node), depth + 1)
        if tag == "unary_expression":
            op = get("operator").type
            _check(op in {"+", "-"}, "unsupported Go unary operand")
            part = self._expr(get("operand"), depth + 1)
            return self._binary(op, _Term(None, _point(0), True), part)
        if tag == "binary_expression":
            return self._binary(get("operator").type, self._expr(get("left"), depth + 1),
                                self._expr(get("right"), depth + 1))
        _check(tag == "call_expression" and not get("type_arguments"), "unsupported Go expression")
        kind = self._type(self.file, get("function"), depth + 1)
        part = self._expr(_one(get("arguments")), depth + 1)
        self.note(node, "conversion")
        return _Term(kind, part.value.project(kind, part.constant), part.constant, part.value, "conversion")

    def _declare_local(self, spec):
        self._step(0)
        short = spec.type == "short_var_declaration"
        names = [_one(spec.child_by_field_name("left"))] if short else _names(spec)
        _check(len(names) == 1 and names[0].text != b"_", _SCOPE)
        name = names[0]
        hint = spec.child_by_field_name("type")
        kind = self._type(self.file, hint, 0) if hint else None
        if spec.type in {"type_spec", "type_alias"}:
            _check(kind and not spec.child_by_field_name("type_parameters"), _TYPE)
            return
        _check(short or spec.type in {"var_spec", "const_spec"}, _SCOPE)
        initial = spec.child_by_field_name("right" if short else "value")
        if initial:
            self.note(initial, "initializer")
            if spec.type == "const_spec":
                # Share the existing bounded Go constant rules with package
                # constants, including exact constant shifts and complements.
                value = self._constant(_one(initial)).binding(kind, constant=True)
            else:
                value = self._expr(_one(initial)).binding(kind)
        else:
            _check(kind and spec.type == "var_spec", _SCOPE)
            self.note(name, "zero initialization")
            value = _Term(kind, _point(0))
        self.values[name] = value

    def _write(self, stmt, selected):
        get = stmt.child_by_field_name
        if stmt.type in _UPDATE:
            left, op = _one(stmt), _UPDATE[stmt.type]
            right = _Term(None, _point(1), True)
            form = "postfix"
        else:
            left, op = _one(get("left")), get("operator").type
            right = self._expr(_one(get("right")))
            form = "simple" if op == "=" else "compound"
        while left.type == "parenthesized_expression":
            self._step(0)
            left = _one(left)
        _check(left.type == "identifier", _STMT)
        binding = self._lookup(self.file, left)
        _check(binding and binding.scope is not None and binding.name in self.values, _SCOPE)
        slot = binding.name
        before = self.values[slot]
        _check(before.kind and not before.constant, "expected a variable target")
        if form != "simple":
            _check(form == "postfix" or op in {"+=", "-=", "*=", "/=", "%="}, _STMT)
            right = self._binary(op[0], before, right)
        self.values[slot] = stored = right.binding(before.kind)
        self.note(stmt, "update")
        if stmt != selected:
            return
        self.note(left, "target")
        self.note(slot, "declaration")
        raw = right.raw or right.value
        primitive = _ALIASES.get(before.kind.base, before.kind.base)
        typ = _GO[primitive]
        self.answer = dict(target=_location(self.file, left), declaration=_location(self.file, slot),
                           form=form, operator=op, operationKind=right.operation,
                           storageType=primitive, storageBits=typ.bits,
                           before=before.value.extent(), mathematical=raw.extent(), stored=stored.value.extent(),
                           storedIntervals=[_range(a, b) for a, b in stored.value.spans],
                           preservation=_Input(None, raw.spans, False).preservation(typ),
                           evidence=list(self.steps.values()))

    def _statements(self, block, depth=0):
        _check(depth <= 12, "Go block nesting limit exceeded")
        for child in _parts(block):
            if child.type in {"block", "statement_list"}:
                yield from self._statements(child, depth + 1)
            else:
                yield child

    def analyze(self, selected, spec):
        self._scope(selected)
        self._parameters(selected, spec)
        returned = False
        for i, stmt in enumerate(self._statements(self.unit.node.child_by_field_name("body"))):
            _check(i < 64 and not returned, "unsupported or excessive Go statements")
            self._step(0)
            tag = stmt.type
            if tag in _UPDATE or tag == "assignment_statement":
                self._write(stmt, selected)
            elif tag == "short_var_declaration":
                self._declare_local(stmt)
            elif tag in {"type_declaration", "const_declaration", "var_declaration"}:
                for part in _parts(stmt):
                    if part.type in {"const_spec_list", "var_spec_list"}:
                        for decl in _parts(part):
                            self._declare_local(decl)
                    else:
                        self._declare_local(part)
            elif tag == "return_statement":
                returned = True
                if self.result:
                    self._expr(_one(_one(stmt))).accepts(self.result)
                else:
                    _check(not _parts(stmt), _STMT)
            else:
                raise _Unknown(_STMT)
        _check(self.answer and (returned or not self.result), _STMT)
        return self.answer


def describe(flow, file: str, node: Node, unit, *, contract: GoUpdateContract | None = None) -> dict:
    """Return the selected update only. Never seed a subsequent data-flow query."""
    location = position(node) if isinstance(node, Node) else {}
    try:
        _check(type(file) is str and len(file) <= 512 and unit and isinstance(node, Node), _STMT)
        result = _Updates(flow, file, unit).analyze(node, contract)
    except (ValueError, RecursionError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, _Unknown) else "unconfirmed Go type, constant or binding"
        return dict(kind="go-updates", **location, complete=False, reasons=[reason], assumptions=[],
                    target=None, declaration=None, form=None, operator=None, operationKind=None, storageType=None,
                    storageBits=None, before=None, mathematical=None, stored=None, storedIntervals=[],
                    preservation=None, evidence=[])
    return dict(kind="go-updates", **location, complete=True, reasons=[],
                assumptions=["supplied Go parameter intervals"] if contract else [], **result)
