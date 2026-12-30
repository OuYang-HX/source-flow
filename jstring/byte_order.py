"""Exact input-bit origins for small integers assembled with shifts and OR."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath
import re

from tree_sitter import Node

from . import predicate_table as plain, promotions
from .conversions import _GO, _JAVA, _TYPES, _Type, _number, _require
from .direct_calls import parameters
from .number_formats import _CODING
from .predicates import parts
from .scalar import _NUMBER
from .structure import enclosing, position


@dataclass(frozen=True, slots=True, repr=False)
class ByteOrderContract:
    """External channel order. Every name node denotes one independent integer from 0 to 255."""
    file: str
    node: Node
    channels: tuple[Node, ...]
    required: str
    number_inputs: bool = False


_C = {"c", "cpp"}
_JS = {"javascript", "typescript", "tsx", "arkts"}
_LANGS = _C | _JS | {"java", "rust", "go", "python"}
_NUMBER32 = _Type("number", 32, True)
_UNSIGNED32 = _Type("number", 32, False)
_POSITIVE = _Type("int", 64, False)
_SCOPE = "expected one ordinary typed function and its complete returned expression"
_DOMAIN = "expected two or four distinct parameter declarations in external order"
_KIND = "unsupported or ambiguous scalar type"
_BUDGET = "byte order analysis limit exceeded"
_EXPR = "unsupported channel expression"
_RANGE = "operation depends on width or exceeds the supported value range"


def _native(token):
    return _Type(token, promotions._MIN_BITS[promotions._base(token)], not promotions._unsigned(token))


def _type(lang, hint):
    _require(hint is not None and hint.end_byte - hint.start_byte <= 48, _KIND)
    if lang in _C:
        if hint.type == "primitive_type" and hint.text == b"int":
            return _native("int")
        return _native(promotions._native(hint))
    if lang in _JS:
        _require(plain._annotation(hint) == b"number", _KIND)
        return _NUMBER32
    if lang == "python":
        _require(hint.type == "type" and hint.text == b"int", _KIND)
        return _POSITIVE
    token = hint.text.decode()
    if lang == "go":
        token = {"byte": "uint8", "rune": "int32"}.get(token, token)
    t = _TYPES[lang].get(token)
    _require(t and t.bits <= 64, _KIND)
    return t


def _signature(file, root, fn, lang):
    top, fields = parts(root), parts(fn)
    if lang == "java":
        _require(len(top) == 1 and top[0].type == "class_declaration", _SCOPE)
        shape = parts(top[0])
        flags = plain._kinds(parts(shape.pop(0))) if shape and shape[0].type == "modifiers" else []
        _require(plain._kinds(shape) == ["class", "identifier", "class_body"]
                 and len(flags) == len(set(flags)) and set(flags) <= {"public", "final"}, _SCOPE)
        owner = plain._name(shape[1], lang)
        _require(owner not in {b"record", b"var", b"permits", b"sealed", b"yield", b"Object"}
                 and ("public" not in flags or PurePath(file).name == owner.decode() + ".java")
                 and plain._inside(shape[2]) == fn and fn.type == "method_declaration"
                 and plain._kinds(fields) == ["modifiers", "integral_type", "identifier", "formal_parameters", "block"],
                 _SCOPE)
        flags = plain._kinds(parts(fields[0]))
        _require("static" in flags and len(set(flags)) == len(flags)
                 and set(flags) <= {"static", "final", "private", "public", "protected"}
                 and len(set(flags) - {"static", "final"}) <= 1
                 and fields[2].text not in b"wait notify notifyAll equals finalize toString hashCode getClass clone".split(),
                 _SCOPE)
        return fields[2], fields[3], fields[1]
    if lang == "go":
        if len(top) == 3 and top[1].type == ";":
            top.pop(1)
        _require(len(top) == 2 and top[0].type == "package_clause" and top[1] == fn
                 and fn.type == "function_declaration" and plain._kinds(fields) == [
                     "func", "identifier", "parameter_list", "type_identifier", "block"], _SCOPE)
        package = parts(top[0])
        _require(plain._kinds(package) == ["package", "package_identifier"] and package[1].text != b"_", _SCOPE)
        return fields[1], fields[2], fields[3]
    _require(top == [fn], _SCOPE)
    if lang in _C:
        if fields and fields[0].type == "storage_class_specifier":
            _require(fields.pop(0).text == b"static", _SCOPE)
        _require(fn.type == "function_definition" and len(fields) == 3 and fields[1].type == "function_declarator"
                 and fields[2].type == "compound_statement", _SCOPE)
        group = parts(fields[1])
        _require(plain._kinds(group) == ["identifier", "parameter_list"], _SCOPE)
        return group[0], group[1], fields[0]
    if lang == "rust":
        if fields and fields[0].type == "visibility_modifier":
            _require(fields.pop(0).text == b"pub", _SCOPE)
        _require(fn.type == "function_item" and plain._kinds(fields) == [
            "fn", "identifier", "parameters", "->", "primitive_type", "block"], _SCOPE)
    elif lang == "python":
        _require(fn.type == "function_definition" and plain._kinds(fields) == [
            "def", "identifier", "parameters", "->", "type", ":", "block"], _SCOPE)
    elif lang == "javascript":
        _require(fn.type == "function_declaration" and plain._kinds(fields) == [
            "function", "identifier", "formal_parameters", "statement_block"], _SCOPE)
        return fields[1], fields[2], None
    else:
        _require(fn.type == "function_declaration" and plain._kinds(fields) == [
            "function", "identifier", "formal_parameters", "type_annotation", "statement_block"], _SCOPE)
        return fields[1], fields[2], fields[3]
    return fields[1], fields[2], fields[4]


def _parameter(lang, slot):
    owner = slot.parent
    fields = parts(owner)
    if lang == "go":
        _require(len(fields) >= 2 and len(fields) % 2 == 0 and fields[-1].type == "type_identifier"
                 and all(p.type == ("identifier" if i % 2 == 0 else ",") for i, p in enumerate(fields[:-1])), _KIND)
    elif lang in _JS:
        _require(plain._kinds(fields) == ["identifier", "type_annotation"], _KIND)
    elif lang in {"python", "rust"}:
        _require(plain._kinds(fields) == ["identifier", ":", "type" if lang == "python" else "primitive_type"], _KIND)
        _require(lang != "rust" or slot.text not in {b"None", b"Some", b"Ok", b"Err"}, _KIND)
    else:
        if fields and fields[0].type in {"type_qualifier", "modifiers"}:
            _require(fields.pop(0).text == (b"final" if lang == "java" else b"const"), _KIND)
        _require(len(fields) == 2 and fields[1] == slot, _KIND)
    typ = _type(lang, owner.child_by_field_name("type"))
    _require(typ.upper >= 255, "channel cannot represent the complete 0 through 255 domain")
    return typ


def _bind(flow, file, node, unit, contract):
    _require(type(contract) is ByteOrderContract and isinstance(node, Node)
             and type(file) is type(contract.file) is str and 0 < len(file) <= 512 and file == contract.file
             and isinstance(contract.node, Node) and contract.node == node
             and type(contract.required) is str and contract.required in {"little", "big"},
             "explicit byte order contract at this expression required")
    channels = contract.channels
    _require(type(channels) is tuple and len(channels) in {2, 4} and all(isinstance(c, Node) for c in channels)
             and len(set(channels)) == len(channels), _DOMAIN)
    ev = flow.ev
    root, lang = ev.root_of(file), ev.language_of(file)
    _require(type(contract.number_inputs) is bool and contract.number_inputs == (lang == "javascript"),
             "only JavaScript requires an explicit primitive Number input contract")
    _require(root and not root.has_error and not ev._errors and len(ev._roots) == 1
             and lang in _LANGS and unit and lang == unit.lang, _SCOPE)
    raw = ev._data[file]
    _require(len(raw) <= 16384 and root.descendant_count <= 1024 and node.descendant_count <= 256, _BUDGET)
    _require(not any(p in raw for p in (b"\\", b"\0", b"\x1a")) and b"\r" not in raw.replace(b"\r\n", b"")
             and (lang not in _C or not any(p in raw for p in (b"??", b"%:", b"#")))
             and ev.exact_node(file, *node.byte_range) == node and enclosing(node) == unit.node, _SCOPE)
    if lang == "python":
        for line in raw.removeprefix(b"\xef\xbb\xbf").split(b"\n", 2)[:2]:
            cookie = _CODING.match(line)
            _require(not cookie or cookie[1].lower() in {b"utf-8", b"utf8"}, "unsupported Python encoding")
    name, params, result = _signature(file, root, unit.node, lang)
    formals = parameters(unit.node, lang)
    _require(set(formals) == set(channels) and len(formals) == len(channels), _DOMAIN)
    fields = parts(params)
    groups = list(formals) if lang == "javascript" else list(dict.fromkeys(c.parent for c in formals))
    _require(len(fields) == 2 * len(groups) + 1 and fields[0].type == "(" and fields[-1].type == ")"
             and fields[1:-1:2] == groups and all(p.type == "," for p in fields[2:-1:2]), _SCOPE)
    keys = [plain._name(n, lang) for n in (name, *formals)]
    _require(len(keys) == len(set(keys)) and (lang != "go" or not any(k.decode() in _GO for k in keys)), _SCOPE)
    _require(plain._return(unit.node, lang) == node and not unit.bindings.issues, _SCOPE)
    if lang == "javascript":
        return dict.fromkeys(channels, _NUMBER32), _NUMBER32
    return {c: _parameter(lang, c) for c in channels}, _type(lang, result)


def _digit(index):
    return tuple(1 << k for k in range(8 * index, 8 * index + 8))


def _fits(typ, bits):
    _require(not any(bits[typ.bits - int(typ.signed):]), _RANGE)


@dataclass(frozen=True, slots=True)
class _Word:
    typ: _Type
    origins: tuple[int, ...]
    # Counterfactual zero extension tracks which sign copies survive
    # masking, later truncation, or OR with the same original source.
    clean: tuple[int, ...]

    def convert(self, typ, *, portable=False):
        if portable:
            _fits(typ, self.origins)
        if self.typ == typ:
            return self
        extra = max(0, typ.bits - self.typ.bits)
        sign = self.origins[-1] if self.typ.signed else 0
        return _Word(typ, self.origins[:typ.bits] + (sign,) * extra, self.clean[:typ.bits] + (0,) * extra)

    def shift(self, n, *, checked=False):
        pad = (0,) * n
        if checked:
            _fits(self.typ, pad + self.origins)
        return _Word(self.typ, (pad + self.origins)[:self.typ.bits], (pad + self.clean)[:self.typ.bits])

    def mask(self, value):
        def keep(bits):
            return tuple(digit if value & (1 << i) else 0 for i, digit in enumerate(bits))
        return _Word(self.typ, keep(self.origins), keep(self.clean))


def _convertible(lang, node):
    fields = parts(node)
    if lang == "rust":
        _require(node.type == "type_cast_expression" and len(fields) == 3 and fields[1].type == "as"
                 and fields[2].type == "primitive_type", _EXPR)
        return fields[2], fields[0]
    if lang in {"go", "cpp"} and node.type == "call_expression":
        _require(len(fields) == 2 and fields[1].type == "argument_list", _EXPR)
        args = parts(fields[1])
        _require(len(args) == 3 and args[0].type == "(" and args[2].type == ")", _EXPR)
        if lang == "go":
            # All package and parameter declarations were checked for shadowing.
            _require(fields[0].type == "identifier" and fields[0].text.decode() in _GO, _KIND)
            return fields[0], args[1]
        callee = parts(fields[0])
        _require(fields[0].type == "template_function" and len(callee) == 2 and callee[0].text == b"static_cast"
                 and callee[1].type == "template_argument_list", _EXPR)
        group = parts(callee[1])
        _require(plain._kinds(group) == ["<", "type_descriptor", ">"], _EXPR)
        descriptor, value = group[1], args[1]
    else:
        _require(lang in _C | {"java"} and node.type == "cast_expression" and len(fields) == 4
                 and fields[0].type == "(" and fields[2].type == ")", _EXPR)
        if lang == "java":
            _require(fields[1].type == "integral_type", _KIND)
            return fields[1], fields[3]
        descriptor, value = fields[1], fields[3]
    children = parts(descriptor)
    _require(descriptor.type == "type_descriptor" and len(children) == 1, _EXPR)
    return children[0], value


def _literal(lang, node):
    _require(node.type in _NUMBER and node.end_byte - node.start_byte <= 12, _EXPR)
    token = node.text
    wide = lang == "java" and token.endswith((b"L", b"l"))
    if wide:
        token = token[:-1]
    _require(re.fullmatch(rb"0|[1-9][0-9]{0,9}|0x[0-9a-fA-F]{1,8}", token), _EXPR)
    value = int(token, 0)
    if lang == "java":
        _require(value <= _JAVA["long" if wide else "int"].upper, _RANGE)
    elif lang in _C:
        _require(value <= 32767, _RANGE)
    else:
        _require(value <= 0xffffffff, _RANGE)
    return value, wide


def _promote(lang, typ):
    if lang == "java":
        return _JAVA["long" if typ.bits == 64 else "int"]
    if lang in _C:
        return _native(promotions._promote(typ.name, None))
    return _NUMBER32 if lang in _JS else typ


def _common(lang, left, right):
    a, b = _promote(lang, left), _promote(lang, right)
    if lang == "java":
        return max(a, b, key=lambda t: t.bits)
    if lang in _C:
        return _native(promotions._common(a.name, b.name, None))
    _require(a == b, "different primitive operand types")
    return a


class _Proof:
    def __init__(self, unit, types):
        self.unit, self.lang = unit, unit.lang
        self.words, self.reads = {}, {}
        for index, (slot, t) in enumerate(types.items()):
            bits = _digit(index) + (0,) * (t.bits - 8)
            self.words[slot] = _Word(t, bits, bits)
            self.reads[slot] = []

    def combine(self, left, op, right):
        t = _common(self.lang, left.typ, right.typ)
        a, b = (w.convert(t, portable=self.lang in _C) for w in (left, right))
        if op == "+":
            _require(not any(x and y for x, y in zip(a.origins, b.origins)), "possible carry between channels")
        origins = tuple(x | y for x, y in zip(a.origins, b.origins))
        clean = tuple(x | y for x, y in zip(a.clean, b.clean))
        if self.lang in _C or op == "+" and self.lang in _JS | {"rust"}:
            _fits(t, origins)
        return _Word(t, origins, clean)

    def scale(self, left, op, literal):
        lang = self.lang
        value, wide = _literal(lang, literal)
        if op in {"<<", ">>>"}:
            _require(value < 64, _BUDGET)
            if op == ">>>":
                _require(lang in _JS and value == 0, _EXPR)
                return left.convert(_UNSIGNED32)
            t = _promote(lang, left.typ)
            if lang in _JS | {"java"}:
                value %= t.bits
            elif lang != "go":
                _require(value < t.bits, _RANGE)
            return left.convert(t).shift(value, checked=lang in _C | {"python"})
        if lang == "java":
            t = _common(lang, left.typ, _JAVA["long" if wide else "int"])
        elif lang in _C:
            t = _common(lang, left.typ, _native("int"))
        else:
            t = _promote(lang, left.typ)
            if lang in {"go", "rust"}:
                _require(value <= t.upper, _RANGE)
        word = left.convert(t, portable=lang in _C)
        if op == "&":
            return word.mask(value)
        _require(op == "*" and value in {1, 256, 65536, 16777216}, _EXPR)
        return word.shift(value.bit_length() - 1, checked=True)

    def walk(self, node, depth=0):
        _require(depth <= 24 and node.child_count <= 12, _BUDGET)
        if node.type == "identifier":
            slot = self.unit.bindings.declaration(node)
            _require(slot in self.words and slot.text == node.text, "unconfirmed channel reference")
            self.reads[slot].append(position(node))
            return self.words[slot]
        fields = parts(node)
        if node.type == "parenthesized_expression":
            _require(len(fields) == 3 and fields[0].type == "(" and fields[2].type == ")", _EXPR)
            return self.walk(fields[1], depth + 1)
        if node.type in {"cast_expression", "call_expression", "type_cast_expression"}:
            hint, operand = _convertible(self.lang, node)
            typ = _type(self.lang, hint)
            return self.walk(operand, depth + 1).convert(typ, portable=self.lang in _C)
        _require(node.type in {"binary_expression", "binary_operator"} and len(fields) == 3, _EXPR)
        a, op, b = fields[0], fields[1].type, fields[2]
        _require(op in {"|", "+", "&", "<<", ">>>", "*"}, _EXPR)
        if self.lang == "rust" and op == "<<":
            # A trailing cast type can start generic arguments at '<'.
            # Require explicit grouping to separate that type from a shift.
            end = a.named_descendant_for_byte_range(a.end_byte - 1, a.end_byte)
            _require(end and end.type != "primitive_type", "ambiguous Rust cast before shift")
        if op in {"&", "*"} and a.type in _NUMBER:
            a, b = b, a
        left = self.walk(a, depth + 1)
        if op in {"|", "+"}:
            return self.combine(left, op, self.walk(b, depth + 1))
        return self.scale(left, op, b)

    def returned(self, node, target):
        w = self.walk(node)
        if self.lang in _JS:
            return w
        if self.lang in _C:
            return w.convert(target, portable=True)
        if self.lang == "java" and w.typ != target:
            _require(target.name == "long" or target.name == "int" and w.typ.bits < 32
                     or target.name == "short" and w.typ.name == "byte", "unconfirmed Java return conversion")
            return w.convert(target)
        _require(w.typ == target, "different declared return type")
        return w


def _witness(word, size, required):
    # All supported transfers preserve OR and zero, including disjoint
    # addition. A single source bit therefore witnesses every inequivalence.
    sequence = range(size) if required == "little" else reversed(range(size))
    desired = tuple(bit for i in sequence for bit in _digit(i))
    bad = word.origins[-1] if word.typ.signed else 0
    for i in range(max(len(desired), word.typ.bits)):
        src = word.origins[i] if i < word.typ.bits else 0
        bad |= src ^ (desired[i] if i < len(desired) else 0)
    if not bad:
        return None
    one = bad & -bad
    channel, digit = divmod(one.bit_length() - 1, 8)
    inputs = [0] * size
    inputs[channel] = 1 << digit
    expected = 1 << desired.index(one)
    actual = sum(1 << k for k, mask in enumerate(word.origins) if mask & one)
    if word.typ.signed and word.origins[-1] & one:
        actual -= 1 << word.typ.bits
    _require(actual != expected, "incomplete channel counterexample")
    return dict(inputs=inputs, expected=expected, actual=_number(actual))


def _report(proof, word, required):
    n, t = len(proof.words), word.typ
    witness = _witness(word, n, required)
    slots, parents = [], []
    groups = [_digit(i) for i in range(n)]
    weights = [[] for _ in groups]
    for i in range(n):
        bits = word.origins[8 * i:8 * i + 8]
        parent = groups.index(bits) if bits in groups else None
        present = [j for j in range(n) if any(x & (255 << (8 * j)) for x in bits)]
        parents.append(parent)
        if parent is not None:
            weights[parent].append(256**i)
        slots.append(dict(index=i, weight=256**i, channel=parent, channels=present,
                          kind="whole" if parent is not None else "mixed" if present else "empty"))
    indices = list(range(n))
    order = ("little" if parents == indices else "big" if parents == indices[::-1]
             else "permuted" if set(parents) == set(indices) else "irregular")
    channels = [dict(index=i, declaration=position(s), reads=proof.reads[s], weights=weights[i])
                for i, s in enumerate(proof.words)]
    mode = ("minimum" if proof.lang in _C else "bounded" if proof.lang == "python"
            else "number" if proof.lang in _JS else "fixed")
    return dict(status="exact", comparison="different" if witness else "equivalent", order=order,
                inputs=256**n, required=required, witness=witness, result=dict(bits=t.bits, signed=t.signed, widthKind=mode),
                channels=channels, slots=slots, bitSources=list(word.origins),
                signCopyBits=[j for j, x in enumerate(word.origins) if x != word.clean[j]],
                mayBeNegative=t.signed and bool(word.origins[-1]),
                repeatedChannels=[i for i in indices if len(weights[i]) > 1],
                missingChannels=[i for i in indices if not any(x & (255 << (8 * i)) for x in word.origins)],
                emptySlots=[s["index"] for s in slots if not s["channels"]],
                higherBits=[k for k in range(8 * n, t.bits) if word.origins[k]])


def describe(flow, file: str, node: Node, unit, *, contract: ByteOrderContract | None = None) -> dict:
    """Compare numeric place values after the declared return conversion."""
    data = dict(kind="byte-order", **(position(node) if isinstance(node, Node) else {}))
    try:
        types, target = _bind(flow, file, node, unit, contract)
        proof = _Proof(unit, types)
        answer = _report(proof, proof.returned(node, target), contract.required)
    except (ValueError, RecursionError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else _BUDGET
        return dict(data, complete=False, status="unknown", reasons=[reason], assumptions=[],
                    comparison="unknown", required=None, inputs=None, order=None, result=None,
                    channels=[], slots=[], emptySlots=[], missingChannels=[], repeatedChannels=[],
                    higherBits=[], signCopyBits=[], bitSources=[], mayBeNegative=None, witness=None)
    assumptions = ["one well-formed isolated function with standard primitive types and no external preprocessing",
                   "independent integers 0 through 255 in the supplied channel order",
                   "unsigned base-256 mathematical target compared after return conversion"]
    if unit.lang in _C:
        assumptions.append("only portable minimum precision, no particular ABI")
    elif unit.lang == "python":
        assumptions.append("ordinary built-in integers without operator hooks")
    elif unit.lang in _JS:
        assumptions.append("primitive Number operations with signed or unsigned 32-bit bitwise conversion")
        if unit.lang == "javascript":
            assumptions.append("caller supplies a primitive Number for every JavaScript parameter")
    return dict(data, complete=True, reasons=[], assumptions=assumptions, **answer)
