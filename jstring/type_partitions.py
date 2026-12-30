"""Opt-in type partitions for one isolated primitive guard with an explicit domain."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from tree_sitter import Node

from . import acceptance
from .direct_calls import arguments, parameters
from .guard_values import expect
from .model import children
from .predicate_table import _kinds, _name, _return, _signature, _witness
from .predicates import parts
from .scalar import _JS
from .structure import position


@dataclass(frozen=True, slots=True, repr=False)
class TypePartitionContract:
    """Closed ordered type alternatives per parameter, optionally with acceptance bits."""

    file: str
    node: Node
    axes: tuple[tuple[str, ...], ...]
    accepted: str | None = None


_PY = {"bool", "int", "float", "str", "bytes", "NoneType"}
_ES = {"number", "string", "boolean", "null", "undefined", "bigint", "symbol"}
_ETS = _ES - {"bigint", "symbol"}
_TAGS = (_ES - {"null"}) | {"object", "function"}
_CLASSES = {name.encode(): name for name in _PY - {"NoneType"}}
_BUILTINS = set(_CLASSES) | {b"type", b"isinstance", b"object", b"NoneType"}
_MAX_WORK = 8192
_BOUND = "type partition limit exceeded"
_DOMAIN = "expected one ordered nonempty primitive type axis per parameter"
_DECL = "expected an isolated simple predicate with compatible declarations"
_CALL = "unsupported or uncertain type test"
_FORM = "unsupported Boolean guard expression"
_REF = "expected a direct parameter reference"
_INSTANCE = "instance"


def _allowed(lang):
    return _PY if lang == "python" else _ETS if lang == "arkts" else _ES


def _bind(flow, file, node, unit, contract):
    expect(
        type(contract) is TypePartitionContract
        and type(file) is str
        and 0 < len(file) <= 512
        and type(contract.file) is str
        and contract.file == file
        and isinstance(node, Node)
        and isinstance(contract.node, Node)
        and contract.node == node,
        "explicit type contract at this exact function required",
    )
    ev = flow.ev
    lang, root = ev.language_of(file), ev.root_of(file)
    expect(
        root
        and lang in _JS | {"python"}
        and len(ev._roots) == 1
        and not ev._errors
        and not root.has_error
        and unit
        and unit.node == node
        and unit.lang == lang
        and ev.exact_node(file, *node.byte_range) == node,
        _DECL,
    )
    source = ev._data[file]
    expect(len(source) <= 16384 and root.descendant_count <= 1024, _BOUND)
    expect(not any(c in source for c in (b"\\", b"\0", b"\x1a")), _DECL)
    return root, lang


def _typed_axis(node, lang, depth=0):
    """Only explicit named primitive atoms and literal nullish members."""
    expect(depth <= 7, _BOUND)
    if node.type == "union_type":
        items = parts(node)
        expect(len(items) == 3 and items[1].type == "|", _DECL)
        a = _typed_axis(items[0], lang, depth + 1)
        b = _typed_axis(items[2], lang, depth + 1)
        expect(a.isdisjoint(b), _DECL)
        return a | b
    label = node.text.decode()
    if node.type == "predefined_type" and label == "unknown":
        expect(depth == 0 and lang in {"typescript", "tsx"}, _DECL)
        return _ES
    expect(
        label in _allowed(lang)
        and (
            node.type == "predefined_type"
            or (node.type == "literal_type" and label in {"null", "undefined"})
            or (node.type == "type_identifier" and label == "bigint")
        ),
        _DECL,
    )
    return {label}


def _declared(slot, formal, lang, axis):
    if slot.parent == formal:
        expect(lang in {"python", "javascript"}, _DECL)
        return
    param = slot.parent
    fields = parts(param)
    if lang == "python":
        expect(
            param.type == "typed_parameter"
            and _kinds(fields) == ["identifier", ":", "type"]
            and fields[2].text == b"object",
            _DECL,
        )
        return
    expect(
        lang in _JS - {"javascript"}
        and param.type == "required_parameter"
        and _kinds(fields) == ["identifier", "type_annotation"],
        _DECL,
    )
    annotation = parts(fields[1])
    expect(len(annotation) == 2 and annotation[0].type == ":", _DECL)
    allowed = _typed_axis(annotation[1], lang)
    expect(set(axis) <= allowed, "input axis is outside the declared primitive types")


def _prepare(file, root, node, unit, lang, contract):
    ident, formal = _signature(file, root, node, lang)
    fn = _name(ident, lang)
    slots = parameters(node, lang)
    axes = contract.axes
    expect(type(axes) is tuple and 1 <= len(slots) == len(axes) <= 4, _DOMAIN)
    fields = parts(formal)
    expect(
        len(fields) == 2 * len(slots) + 1
        and fields[0].type == "("
        and fields[-1].type == ")"
        and all(t.type == "," for t in fields[2:-1:2]),
        _DECL,
    )
    bindings = unit.bindings
    expect(not bindings.issues and not bindings.external_writes(), _DECL)
    inputs = []
    size = 1
    for i, (slot, axis) in enumerate(zip(slots, axes, strict=True)):
        name = _name(slot, lang)
        expect(
            name != fn and (lang != "python" or not {fn, name} & _BUILTINS), "ambiguous or shadowed name"
        )
        expect(
            slot.parent == formal
            and fields[2 * i + 1] == slot
            or slot.parent.parent == formal
            and fields[2 * i + 1] == slot.parent,
            _DECL,
        )
        expect(bindings.declaration(slot) == slot, _REF)
        expect(
            type(axis) is tuple
            and 1 <= len(axis) <= len(_allowed(lang))
            and all(
                type(value) is str and 0 < len(value) <= 12 and value in _allowed(lang) for value in axis
            )
            and len(set(axis)) == len(axis),
            _DOMAIN,
        )
        size *= len(axis)
        expect(size <= 256, _BOUND)
        _declared(slot, formal, lang, axis)
        inputs.append(dict(index=i, declaration=position(slot), types=list(axis)))
    if contract.accepted is not None:
        expect(acceptance.valid(contract.accepted, size), "expected one acceptance bit per type tuple")
    return slots, inputs, list(product(*axes))


def _typeof(value):
    # The only object-tagged member of the closed primitive domain is null.
    return "object" if value == "null" else value


@dataclass(frozen=True, slots=True)
class _Probe:
    kind: str
    axes: tuple[int, ...]
    tests: tuple[str, ...] = ()
    negative: bool = False

    def test(self, row):
        first = row[self.axes[0]]
        if self.kind == "same-type":
            result = first == row[self.axes[1]]
        elif self.kind == "same-typeof":
            result = _typeof(first) == _typeof(row[self.axes[1]])
        elif self.kind == "typeof":
            result = _typeof(first) in self.tests
        elif self.kind == _INSTANCE:
            result = first in self.tests or (first == "bool" and "int" in self.tests)
        else:
            result = first in self.tests
        return result != self.negative


def _call(node, name, arity):
    expect(node.type == "call", _CALL)
    callee = node.child_by_field_name("function")
    expect(callee and callee.type == "identifier" and callee.text == name, _CALL)
    args = arguments(node, "python")
    expect(len(args) == arity, _CALL)
    return args


def _class(node):
    if node.type == "identifier":
        expect(node.text in _CLASSES, _CALL)
        return _CLASSES[node.text]
    (arg,) = _call(node, b"type", 1)
    expect(arg.type == "none", _CALL)
    return "NoneType"


def _bits(n, mask):
    return format(mask, f"0{n}b")[::-1]


class _Table:
    def __init__(self, limit):
        self.limit = limit
        self.work = 0
        self.evidence = []

    def charge(self, n=1):
        expect(n <= self.limit - self.work, _BOUND)
        self.work += n

    def slot(self, node):
        expect(node.type == "identifier", _REF)
        decl = self.bindings.declaration(node)
        expect(decl in self.indices, _REF)
        return self.indices[decl]

    def python(self, node):
        if node.type == "call":
            value, classes = _call(node, b"isinstance", 2)
            choices = children(classes) if classes.type == "tuple" else [classes]
            expect(1 <= len(choices) <= 8, _CALL)
            return _Probe(_INSTANCE, (self.slot(value),), tuple(_class(c) for c in choices))
        p = parts(node)
        expect(node.type == "comparison_operator" and len(p) == 3 and p[1].type in {"is", "is not"}, _FORM)
        a, op, b = p
        neg = op.type == "is not"
        if a.type == "none" or b.type == "none":
            other = b if a.type == "none" else a
            return _Probe("none", (self.slot(other),), ("NoneType",), neg)
        (arg,) = _call(a, b"type", 1)
        index = self.slot(arg)
        if b.type == "call":
            (target,) = _call(b, b"type", 1)
            if target.type != "none":
                return _Probe("same-type", (index, self.slot(target)), negative=neg)
        return _Probe("exact-type", (index,), (_class(b),), neg)

    def typeof_slot(self, node):
        fields = parts(node)
        expect(node.type == "unary_expression" and len(fields) == 2 and fields[0].type == "typeof", _FORM)
        return self.slot(fields[1])

    def ecma(self, node):
        p = parts(node)
        expect(node.type == "binary_expression" and len(p) == 3 and p[1].type in {"===", "!=="}, _FORM)
        a, op, b = p
        neg = op.type == "!=="
        if a.type in {"null", "undefined", "string"}:
            a, b = b, a
        if b.type in {"null", "undefined"}:
            return _Probe("nullish", (self.slot(a),), (b.type,), neg)
        left = self.typeof_slot(a)
        if b.type == "unary_expression":
            return _Probe("same-typeof", (left, self.typeof_slot(b)), negative=neg)
        expect(
            b.type == "string"
            and 2 <= len(b.text) <= 11
            and b.text[0] == b.text[-1]
            and b.text[:1] in {b"'", b'"'},
            _FORM,
        )
        label = b.text[1:-1].decode()
        expect(label in _TAGS, _FORM)
        return _Probe("typeof", (left,), (label,), neg)

    def visit(self, node, reached, depth=0):
        self.charge()
        expect(depth <= 24 and node.child_count <= 32, _BOUND)
        fields = parts(node)
        if node.type == "parenthesized_expression":
            expect(len(fields) == 3 and fields[0].type == "(" and fields[2].type == ")", _FORM)
            return self.visit(fields[1], reached, depth + 1)
        if node.type in ("true", "false"):
            return reached if node.type == "true" else 0
        py = self.lang == "python"
        if node.type == ("not_operator" if py else "unary_expression"):
            expect(len(fields) == 2 and fields[0].type == ("not" if py else "!"), _FORM)
            return reached ^ self.visit(fields[1], reached, depth + 1)
        if node.type == ("boolean_operator" if py else "binary_expression") and len(fields) == 3:
            op = fields[1].type
            conjunction = "and" if py else "&&"
            if op in (conjunction, "or" if py else "||"):
                left = self.visit(fields[0], reached, depth + 1)
                # Even an always-skipped expression must be structurally safe.
                # Its reached set is empty, so it contributes no value.
                right = self.visit(fields[2], left if op == conjunction else reached ^ left, depth + 1)
                return right if op == conjunction else left | right
        expect(len(self.evidence) < 32, _BOUND)
        probe = self.python(node) if py else self.ecma(node)
        self.charge(reached.bit_count())
        remaining, yes = reached, 0
        while remaining:
            bit = remaining & -remaining
            if probe.test(self.points[bit.bit_length() - 1]):
                yes |= bit
            remaining ^= bit
        n = len(self.points)
        self.evidence.append(
            dict(
                kind=probe.kind,
                axes=list(probe.axes),
                tests=list(probe.tests),
                negative=probe.negative,
                reachedBits=_bits(n, reached),
                trueBits=_bits(n, yes),
                falseBits=_bits(n, reached ^ yes),
                **position(node),
            )
        )
        return yes


def _assumptions(lang):
    claims = [
        "one isolated well-formed predicate and the supplied closed type axes in formal order",
        "each input tuple denotes ordinary values of exactly the indicated primitive runtime types",
    ]
    if lang == "python":
        claims.append("standard unshadowed Python built-ins without hooks or user-defined subclasses")
    else:
        claims.append("ordinary ECMAScript primitive semantics and the standard global undefined binding")
        if lang == "arkts":
            claims.append(
                "only the ECMAScript-compatible ArkTS source fragment with the stated primitive annotations"
            )
    return claims


def describe(
    flow, file, node, unit, *, contract: TypePartitionContract | None = None, max_work: int = _MAX_WORK
):
    """Partition full type tuples, preserving left-to-right short-circuit reach masks."""
    data = dict(kind="type-partitions", **(position(node) if isinstance(node, Node) else {}))
    table = _Table(max_work)
    try:
        expect(type(max_work) is int and 0 < max_work <= _MAX_WORK, "invalid type partition work limit")
        root, lang = _bind(flow, file, node, unit, contract)
        table.charge(node.descendant_count)
        slots, axes, points = _prepare(file, root, node, unit, lang, contract)
        count = len(points)
        table.charge(count * len(axes))
        table.points = points
        table.lang = lang
        table.indices = {decl: i for i, decl in enumerate(slots)}
        table.bindings = unit.bindings
        expr = _return(node, lang)
        domain = (1 << count) - 1
        yes = table.visit(expr, domain)
        expect(table.evidence, "expected at least one primitive type probe")
        no = domain ^ yes
        comparison = (
            None if contract.accepted is None else acceptance.compare(points, yes, contract.accepted)
        )
    except (ValueError, RecursionError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else _BOUND
        return dict(
            data,
            complete=False,
            status="unknown",
            verdict="unknown",
            reasons=[reason],
            assumptions=[],
            inputs=None,
            counts=None,
            trueBits=None,
            falseBits=None,
            trueWitness=None,
            falseWitness=None,
            parameters=[],
            probes=[],
            work=table.work,
            acceptance=None,
        )
    return dict(
        data,
        complete=True,
        status="exact",
        verdict="mixed" if yes and no else "always-true" if yes else "always-false",
        reasons=[],
        assumptions=_assumptions(lang),
        inputs=count,
        counts=dict(true=yes.bit_count(), false=no.bit_count()),
        parameters=axes,
        trueBits=_bits(count, yes),
        falseBits=_bits(count, no),
        trueWitness=_witness(points, yes),
        falseWitness=_witness(points, no),
        acceptance=comparison,
        probes=table.evidence,
        work=table.work,
        expression=position(expr),
    )
