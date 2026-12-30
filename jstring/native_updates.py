"""Exact integer counter updates in a bounded C11 or C++17 source fragment."""
from __future__ import annotations

from dataclasses import dataclass
import re

from tree_sitter import Node

from . import promotions as p
from .conversions import _Input, _Type, _merge
from .direct_calls import _require, parameters
from .model import children
from .predicates import parts
from .structure import enclosing, position
from .type_facts import _Inference
from .typed_calls import TypedCalls


@dataclass(frozen=True, slots=True, repr=False)
class NativeUpdateContract:
    """An explicit integer model and optional bounds on parameter declarations."""

    file: str
    node: Node
    model: str
    inputs: tuple[tuple[Node, str, str], ...] = ()


_LITERAL = re.compile(rb"(-?)(0|[1-9][0-9]{0,19})([uU](?:ll|LL|[lL])?|(?:ll|LL|[lL])[uU]?)?")
_LIMIT = "native update budget exceeded"
_UPDATES = {"assignment_expression", "update_expression"}


def _type(token, widths):
    return _Type(token, widths[p._base(token)], not p._unsigned(token))


def _point(typ, value):
    return _Input(typ, ((value, value),), False).checked()


def _convert(image, target):
    # The shared image routine implements a modular cast. For signed targets
    # decline out-of-range conversions, even on two's complement machines.
    if target.signed:
        _require(image.preservation(target) == "all", "implementation-dependent signed conversion")
        return _Input(target, image.spans, False)
    return image.cast(target)


def _bounds(span):
    return dict(lower=str(span[0]), upper=str(span[1]))


def _extent(image):
    return _bounds((image.spans[0][0], image.spans[-1][1]))


def _location(file, node):
    return dict(file=file, **position(node))


def _decimal(token):
    _require(type(token) is str and len(token) <= 21 and re.fullmatch(r"0|-?[1-9][0-9]{0,19}", token),
             "expected a canonical integer bound")
    return int(token)


def _literal(node, widths):
    """Type the positive decimal magnitude before applying the unary sign."""
    _require(node.end_byte - node.start_byte <= 64, _LIMIT)
    outer = node.type == "unary_expression"
    negative = False
    if outer:
        items = parts(node)
        _require(len(items) == 2 and items[0].type in {"+", "-"}, "unsupported unary operand")
        negative, node = items[0].type == "-", items[1]
    match = _LITERAL.fullmatch(node.text) if node.type == "number_literal" else None
    _require(match and not (outer and match[1]), "expected a simple decimal integer")
    number = int(match[2])
    suffix = (match[3] or b"").lower()
    sign = "unsigned " if b"u" in suffix else ""
    negative = negative or bool(match[1])
    _require(not (sign and negative), "unsupported negated unsigned constant")
    for token in ("int", "long", "long long")[suffix.count(b"l"):]:
        typ = _type(sign + token, widths)
        if number <= typ.upper:
            return _point(typ, -number if negative else number)
    raise ValueError("decimal magnitude outside standard integer candidates")


@dataclass(frozen=True, slots=True)
class _Value:
    image: _Input
    origins: frozenset[Node] = frozenset()

    def converted(self, target):
        return _Value(_convert(self.image, target), self.origins)

    def dependencies(self):
        spans = self.image.spans
        return self.origins if spans[0][0] != spans[-1][1] else frozenset()


def _arithmetic(left, op, right, widths):
    """Return the mathematical image, then the actual common-type image."""
    _require(op in {"+", "-"}, "unsupported integer arithmetic")
    a, b = left.dependencies(), right.dependencies()
    _require(not a.intersection(b), "correlated operands outside independent intervals")
    x, y = left.image, right.image
    promoted = p._promote(x.typ.name, widths)
    common = _type(p._common(promoted, p._promote(y.typ.name, widths), widths), widths)
    spans = _merge((l + u, h + v) if op == "+" else (l - v, h - u)
                   for l, h in x.spans for u, v in y.spans)
    math = _Input(None, spans, False)
    if common.signed:
        _require(math.preservation(common) == "all", "possible signed arithmetic overflow")
    # For unsigned + and -, reducing operands and then reducing the operation
    # is equivalent to reducing the mathematical result once.
    return promoted, math, _Value(_convert(math, common), a | b)


@dataclass(slots=True)
class _Slot:
    typ: _Type
    readonly: bool
    value: _Value | None
    definition: Node


def _name(node):
    _require(node.type == "identifier" and node.end_byte - node.start_byte <= 63
             and re.fullmatch(rb"[a-zA-Z][a-zA-Z0-9_]*", node.text) and b"__" not in node.text,
             "expected a plain local identifier")


def _scope(flow, file, node, unit, spec):
    _require(type(spec) is NativeUpdateContract and type(file) is str and len(file) <= 512
             and type(spec.file) is str and spec.file == file and isinstance(node, Node)
             and isinstance(spec.node, Node) and spec.node == node and node.type in _UPDATES,
             "expected an explicit contract on this update expression")
    ev, resolver = flow.ev, flow.resolver
    _require(isinstance(resolver, TypedCalls) and resolver.ev is ev and unit and unit.lang in {"c", "cpp"}
             and ev.language_of(file) == unit.lang and len(ev._roots) == 1 and not ev._errors
             and ev.exact_node(file, *node.byte_range) == node, "expected one parsed C or C++ source")
    root, data = ev.root_of(file), ev._data[file]
    _require(len(data) <= 16384 and root.descendant_count <= 2048 and node.descendant_count <= 128
             and node.end_byte - node.start_byte <= 1024, _LIMIT)
    _require(not any(s in data for s in (b"#", b"%:", b"??", b"\\", b"\0", b"\x1a"))
             and b"\r" not in data.replace(b"\r\n", b""), "unsupported source translation")
    fn = unit.node
    _require(not root.has_error and children(root) == [fn] and fn.type == "function_definition"
             and fn == enclosing(node), "expected one isolated function")
    items = parts(fn)
    _require(len(items) == 3 and items[1].type == "function_declarator"
             and items[2].type == "compound_statement", "expected an ordinary function")
    declarator = parts(items[1])
    _require(len(declarator) == 2 and declarator[1].type == "parameter_list", "unsupported declarator")
    _name(declarator[0])
    _require(declarator[0].text != b"main", "unsupported entry function")
    params = parameters(fn, unit.lang)
    _require(len(params) <= 16 and not unit.bindings.issues and not unit.bindings.external_writes(),
             "unsupported or excessive local bindings")
    _require(type(spec.model) is str and len(spec.model) <= 16, "explicit integer width model required")
    _, widths = p._model(unit.lang, spec.model)
    _require(type(spec.inputs) is tuple and len(spec.inputs) <= len(params), "invalid parameter domains")
    limits = {}
    for row in spec.inputs:
        _require(type(row) is tuple and len(row) == 3 and isinstance(row[0], Node)
                 and row[0] in params and row[0] not in limits, "expected a distinct parameter declaration")
        limits[row[0]] = _decimal(row[1]), _decimal(row[2])
    return widths, params, limits, items[0], children(items[2])


class _Frame:
    """Straight-line value copies with declaration identities and no indirect stores."""

    def __init__(self, flow, file, node, unit, widths):
        self.file, self.selected, self.unit, self.widths = file, node, unit, widths
        self.query = _Inference(flow.resolver.types)
        self.slots = {}
        self.names = set()
        self.answer = None

    def _declare(self, stmt, item, name):
        _name(name)
        _require(name.text not in self.names, "ambiguous local name")
        self.names.add(name.text)
        token = p._declared(self.query, self.file, self.unit.lang, stmt, item)
        slot = _Slot(_type(token, self.widths), children(stmt)[0].type == "type_qualifier", None, name)
        self.slots[name] = slot
        return slot

    def parameter(self, name, limits):
        _require(name.parent.type == "parameter_declaration", "expected a by-value parameter")
        slot = self._declare(name.parent, name, name)
        typ = slot.typ
        domain = limits.get(name, (typ.lower, typ.upper))
        _require(typ.lower <= domain[0] <= domain[1] <= typ.upper, "invalid parameter interval")
        slot.value = _Value(_Input(typ, (domain,), False), frozenset((name,)))

    def _local(self, stmt):
        item = stmt.child_by_field_name("declarator")
        _require(item and item.type in {"identifier", "init_declarator"}, "unsupported local declaration")
        if item.type == "identifier":
            slot = self._declare(stmt, item, item)
            _require(not slot.readonly, "uninitialized constant")
            return
        tokens = parts(item)
        _require(len(tokens) == 3 and tokens[1].type == "=", "expected a simple initializer")
        slot = self._declare(stmt, item, tokens[0])
        slot.value = self._read(tokens[2]).converted(slot.typ)
        slot.definition = item

    def _declaration(self, token):
        _name(token)
        name = self.unit.bindings.declaration(token)
        _require(name in self.slots and name.start_byte < token.start_byte, "unresolved local object")
        return name

    def _read(self, expr, exclude=None, depth=0):
        _require(depth <= 8, _LIMIT)
        atom = p._atom(expr)
        if atom.type == "identifier":
            name = self._declaration(atom)
            value = self.slots[name].value
            _require(name != exclude and value is not None, "repeated target or uninitialized read")
            return value
        if atom.type == "binary_expression":
            tokens = parts(atom)
            _require(len(tokens) == 3 and tokens[1].type in {"+", "-"}, "unsupported integer expression")
            left = self._read(tokens[0], exclude, depth + 1)
            right = self._read(tokens[2], exclude, depth + 1)
            return _arithmetic(left, tokens[1].type, right, self.widths)[2]
        return _Value(_literal(atom, self.widths))

    def _terms(self, expr):
        tokens = parts(expr)
        if expr.type == "update_expression":
            _require(len(tokens) == 2, "unsupported unary update")
            first = tokens[0].type in {"++", "--"}
            op, identifier = (tokens if first else tokens[::-1])
            _require(op.type in {"++", "--"}, "unsupported update operator")
            step = _Value(_point(_type("int", self.widths), 1))
            return identifier, "prefix" if first else "postfix", op.type, op.type[0], step
        _require(expr.type == "assignment_expression" and len(tokens) == 3, "unsupported standalone expression")
        target, op, rhs = tokens
        name = self._declaration(target)
        if op.type in {"+=", "-="}:
            return target, "compound", op.type, op.type[0], self._read(rhs, name)
        _require(op.type == "=", "unsupported compound assignment")
        if expr != self.selected:
            return target, "overwrite", "=", None, self._read(rhs)
        rhs = p._atom(rhs)
        group = parts(rhs)
        _require(rhs.type == "binary_expression" and len(group) == 3 and group[1].type in {"+", "-"},
                 "expected a direct additive self-assignment")
        left, right = p._atom(group[0]), p._atom(group[2])
        if left.type == "identifier" and self._declaration(left) == name:
            step = self._read(right, name)
        else:
            _require(group[1].type == "+" and self._declaration(right) == name, "missing direct self-read")
            step = self._read(left, name)
        return target, "simple", "=", group[1].type, step

    def _write(self, expr):
        target, form, operator, op, step = self._terms(expr)
        name = self._declaration(target)
        slot = self.slots[name]
        _require(not slot.readonly, "update of a qualified object")
        if form == "overwrite":
            slot.value = step.converted(slot.typ)
            slot.definition = expr
            return slot.value
        before = slot.value
        _require(before is not None, "uninitialized update")
        promoted, math, actual = _arithmetic(before, op, step, self.widths)
        stored = actual.converted(slot.typ)
        result = before if form == "postfix" else stored
        if expr == self.selected:
            common = actual.image.typ
            # An unsigned destination's modulus divides any unsigned common
            # modulus here. A signed store is accepted only if it is exact.
            preserved = math.preservation(common if slot.typ.signed else slot.typ)
            self.answer = dict(
                form=form, operator=operator, storageType=slot.typ.name, storageBits=slot.typ.bits,
                promotedType=promoted, commonType=common.name, preservation=preserved,
                arithmeticPreservation=math.preservation(common),
                storagePreservation=actual.image.preservation(slot.typ),
                before=_extent(before.image), mathematical=_extent(math), operation=_extent(actual.image),
                stored=_extent(stored.image), expressionValue=_extent(result.image),
                storedIntervals=[_bounds(span) for span in stored.image.spans],
                declaration=_location(self.file, name), target=_location(self.file, target),
                definition=_location(self.file, slot.definition),
            )
        slot.value, slot.definition = stored, expr
        return result

    def statements(self, result, body):
        _require(1 <= len(body) <= 32, _LIMIT)
        if result.type == "primitive_type" and result.text == b"void":
            returned = None
        else:
            token = "int" if result.type == "primitive_type" and result.text == b"int" else p._native(result)
            returned = _type(token, self.widths)
            _require(body[-1].type == "return_statement", "expected an explicit final return")
        for stmt in body:
            if stmt.type == "declaration":
                self._local(stmt)
                continue
            values = children(stmt)
            if stmt.type == "return_statement":
                _require(stmt == body[-1] and len(values) == int(returned is not None), "unsupported return")
                if returned:
                    expr = p._atom(values[0])
                    value = self._write(expr) if expr.type in _UPDATES else self._read(expr)
                    value.converted(returned)
            else:
                _require(stmt.type == "expression_statement" and len(values) == 1,
                         "expected a straight-line scalar function")
                self._write(p._atom(values[0]))
        _require(self.answer is not None, "select a complete standalone update or returned update")
        return self.answer


def describe(flow, file: str, node: Node, unit, *, contract: NativeUpdateContract | None = None) -> dict:
    """Compare the exact mathematical image with the final store, under an explicit model."""
    try:
        widths, params, limits, result, body = _scope(flow, file, node, unit, contract)
        frame = _Frame(flow, file, node, unit, widths)
        for name in params:
            frame.parameter(name, limits)
        facts = frame.statements(result, body)
        lang = "C11" if unit.lang == "c" else "C++17"
        return dict(kind="native-updates", complete=True, reasons=[], model=contract.model,
                    assumptions=[lang + " isolated ordinary function with no external macros",
                                 "8-bit bytes, 16-bit short, two's complement, no padding or traps",
                                 "independent parameter intervals or full declared integer domains"],
                    **facts)
    except (ValueError, OverflowError, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else _LIMIT
        return dict(kind="native-updates", complete=False, reasons=[reason], assumptions=[], model=None,
                    form=None, operator=None, storageType=None, storageBits=None, promotedType=None,
                    commonType=None, preservation=None, arithmeticPreservation=None, storagePreservation=None,
                    before=None, mathematical=None, operation=None, stored=None, expressionValue=None,
                    storedIntervals=[], declaration=None, target=None, definition=None)
