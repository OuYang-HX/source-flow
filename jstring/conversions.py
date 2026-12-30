"""Source-backed images of explicitly selected fixed-width integer casts.

The input is a set of mathematical integers. A finite set or a union of
closed intervals may overapproximate reachable values. Conversion is exact
on that set. No cast is erased and no result feeds back into scalar state.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import product
import operator
import re

from tree_sitter import Node

from .domain import MAX_ALTERNATIVES, MAX_EVIDENCE
from .predicates import parts
from .structure import position
from .type_facts import _parts


def _require(test, reason):
    if not test:
        raise ValueError(reason)


def _number(value):
    """Keep large bounds exact across JSON parsers that read binary64 numbers."""
    return value if abs(value) < 2**53 else str(value)


def _range(low, high):
    return dict(lower=_number(low), upper=_number(high))


@dataclass(frozen=True, slots=True)
class _Type:
    name: str
    bits: int
    signed: bool

    @property
    def lower(self):
        return -(1 << (self.bits - 1)) if self.signed else 0

    @property
    def upper(self):
        return self.lower + (1 << self.bits) - 1

    def render(self):
        return dict(name=self.name, bits=self.bits, signed=self.signed, **_range(self.lower, self.upper))


_JAVA = {name: _Type(name, size, name != "char") for name, size in (
    ("byte", 8), ("short", 16), ("char", 16), ("int", 32), ("long", 64))}
_RUST = {f"{p}{n}": _Type(f"{p}{n}", n, p == "i") for p in ("i", "u") for n in (8, 16, 32, 64, 128)}
_GO = {f"{p}{n}": _Type(f"{p}{n}", n, p == "int") for p in ("int", "uint") for n in (8, 16, 32, 64)}
_GO.update(byte=_Type("byte", 8, False), rune=_Type("rune", 32, True))
_TYPES = {"java": _JAVA, "rust": _RUST, "go": _GO}
_CAST = {"java": "cast_expression", "rust": "type_cast_expression", "go": "call_expression"}
_INTEGERS = {"decimal_integer_literal", "binary_integer_literal", "octal_integer_literal",
             "hex_integer_literal", "int_literal", "integer_literal"}
_ARITHMETIC = {"+": operator.add, "-": operator.sub, "*": operator.mul}


def _merge(spans):
    merged = []
    for low, high in sorted(spans):
        if merged and low <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(high, merged[-1][1]))
        else:
            merged.append((low, high))
    _require(len(merged) <= MAX_ALTERNATIVES, "integer interval limit exceeded")
    return tuple(merged)


@dataclass(frozen=True, slots=True)
class _Input:
    typ: _Type | None
    spans: tuple[tuple[int, int], ...]
    finite: bool
    constant: bool = False  # Go converts constants only if representable.

    def render(self):
        if self.finite:
            return dict(values=[_number(n) for n, _ in self.spans])
        return dict(intervals=[_range(*pair) for pair in self.spans])

    def preservation(self, target):
        if target.lower <= self.spans[0][0] and self.spans[-1][1] <= target.upper:
            return "all"
        if any(lo <= target.upper and target.lower <= hi for lo, hi in self.spans):
            return "some"
        return "none"

    def checked(self):
        if self.typ is not None:
            _require(self.preservation(self.typ) == "all", "input exceeds its integer type")
        return self

    def fits_i32(self):
        # The portable subset of Go's int and Rust's default integer literal.
        return -(1 << 31) <= self.spans[0][0] and self.spans[-1][1] < 1 << 31

    def cast(self, target):
        if self.constant:
            _require(self.preservation(target) == "all", "unrepresentable integer constant")
        # Translate the signed or unsigned target range to [0, period).
        # A shorter interval can cross the wrap point at most once.
        start, end, period = target.lower, target.upper, 1 << target.bits
        image = []
        for low, high in self.spans:
            if high - low + 1 >= period:
                image = [(start, end)]
                break
            first = (low - start) % period + start
            last = first + high - low
            if last > end:
                image.extend(((first, end), (start, last - period)))
            else:
                image.append((first, last))
        spans = tuple(sorted(set(image))) if self.finite else _merge(image)
        return _Input(target, spans, self.finite, self.constant)


def _points(typ, values, constant=False):
    spans = tuple((n, n) for n in sorted(set(values)))
    _require(0 < len(spans) <= MAX_ALTERNATIVES, "integer alternative limit exceeded")
    return _Input(typ, spans, True, constant).checked()


def _literal(lang, node, negative):
    _require(node.end_byte - node.start_byte <= 160, "integer literal length limit exceeded")
    token = node.text.decode().replace("_", "")
    typ = None
    if lang == "java":
        typ = _JAVA["long" if token.endswith(("l", "L")) else "int"]
        token = token.rstrip("Ll")
    elif lang == "rust":
        suffix = re.search(r"[iu](?:8|16|32|64|128)$", token)
        if suffix:
            typ = _RUST[suffix.group()]
            token = token[:suffix.start()]
    # Python int accepts some syntax (including whitespace and signs) outside
    # these lexers. Restrict it to a single bounded integer token.
    _require(re.fullmatch(r"(?:0[xX][0-9A-Fa-f]+|0[bB][01]+|0[oO][0-7]+|[0-9]+)", token),
             "unsupported integer literal")
    radix = 0 if token[:2].lower() in {"0x", "0o", "0b"} else 10
    if radix == 10 and len(token) > 1 and token[0] == "0" and lang != "rust":
        radix = 8
        _require(re.fullmatch("[0-7]+", token), "invalid octal integer")
    value = int(token, radix)
    if lang == "java" and radix != 10:
        _require(value < 1 << typ.bits, "integer literal exceeds its width")
        if value > typ.upper:
            value -= 1 << typ.bits
    return _points(typ, [-value if negative else value], constant=lang == "go")


def java_offset(node):
    """One signed Java integral token including its promoted operation width."""
    negative = False
    if node.type == "unary_expression" and node.child_count <= 6:
        pair = parts(node)
        if len(pair) != 2 or pair[0].type not in {"+", "-"}:
            return None
        negative, node = pair[0].type == "-", pair[1]
    if not node.type.endswith("_integer_literal"):
        return None
    try:
        item = _literal("java", node, negative)
    except ValueError:
        return None
    return item.spans[0][0], item.typ.bits


class _Observation:
    def __init__(self, flow, file, unit):
        self.flow, self.file, self.unit = flow, file, unit
        self.lang = unit.lang
        self.remaining = 128
        self.steps = {}
        self.checked_names = set()

    def record(self, row):
        offset = row["byteOffset"]
        key = (row["file"], offset["start"], offset["end"], row["role"])
        _require(key in self.steps or len(self.steps) < MAX_EVIDENCE, "conversion evidence limit exceeded")
        self.steps[key] = row

    def note(self, node, role):
        self.record(dict(file=self.file, role=role, **position(node)))

    def go_names(self):
        """Supplement package lookup for grouped variables and implicit imports."""
        names = {name for _, name, *_ in self.unit.bindings.locals_in_order()}
        from .go_scope import directory as go_directory
        directory = go_directory(self.file)
        remaining = 8192
        for file in self.flow.resolver._index("go").imports:
            if go_directory(file) != directory:
                continue
            root = self.flow.ev.root_of(file)
            remaining -= root.child_count
            _require(remaining >= 0, "Go conversion declaration limit exceeded")
            pending = list(root.named_children)
            while pending:
                part = pending.pop()
                if part.type in {"var_declaration", "var_spec_list", "import_declaration", "import_spec_list"}:
                    remaining -= part.child_count
                    _require(remaining >= 0, "Go conversion declaration limit exceeded")
                    pending.extend(part.named_children)
                elif part.type == "var_spec":
                    remaining -= part.child_count
                    _require(remaining >= 0, "Go conversion declaration limit exceeded")
                    names.update(n.text.decode() for n in part.children_by_field_name("name")
                                 if n.end_byte - n.start_byte <= 16)
                elif part.type == "import_spec" and file == self.file:
                    _require(part.child_by_field_name("name"), "uncertain implicit Go import name")
        return names

    def context(self):
        unit = self.unit.node
        _require(not unit.has_error, "invalid conversion context")
        if self.lang == "java":
            return
        root = self.flow.ev.root_of(self.file)
        # A call-shaped Go conversion or a Rust primitive spelling can denote
        # a user binding. Stay within simple, non-generic standalone functions.
        _require(root and not root.has_error and unit.parent == root and not self.unit.bindings.issues
                 and not unit.child_by_field_name("type_parameters"), "uncertain primitive context")
        if self.lang == "go":
            _require(unit.type == "function_declaration", "uncertain Go conversion scope")
            self.local_names = self.go_names()
        else:
            _require(unit.type == "function_item" and root.child_count <= 4096
                     and unit.descendant_count <= 4096, "uncertain Rust conversion scope")
            _require(all(item.is_extra or item.type in {"function_item", "type_item", "struct_item",
                                                        "enum_item", "const_item"}
                         for item in root.named_children), "uncertain Rust primitive imports")
            pending = [unit]
            while pending:
                item = pending.pop()
                _require(item.type not in {"type_item", "struct_item", "enum_item", "union_item", "mod_item",
                                           "use_declaration", "attribute_item", "macro_invocation"},
                         "local Rust type or macro context")
                pending.extend(item.named_children)

    def integer_type(self, hint):
        _require(hint and hint.end_byte - hint.start_byte <= 16, "missing or unsupported integer type")
        name = hint.text.decode()
        typ = _TYPES[self.lang].get(name)
        _require(typ, "expected a fixed-width integer type")
        if name not in self.checked_names:
            types = self.flow.resolver.types
            if self.lang == "go":
                types._go_builtin(self.file, name)
                _require(name not in self.local_names, "shadowed Go integer type")
            elif self.lang == "rust":
                table = types._table(self.file)
                _require(hint.text not in table and b"r#" + hint.text not in table, "shadowed Rust integer type")
            self.checked_names.add(name)
        return typ

    def split(self, node):
        _require(node.type == _CAST.get(self.lang) and node.child_count <= 16,
                 "expected an explicit fixed-width integer conversion")
        if self.lang == "go":
            hint = node.child_by_field_name("function")
            args = node.child_by_field_name("arguments")
            _require(hint and hint.type == "identifier" and not node.child_by_field_name("type_arguments")
                     and args and args.child_count <= 16, "unsupported Go conversion")
            operands = [n for n in args.named_children if not n.is_extra]
            _require(len(operands) == 1, "expected one Go conversion operand")
            operand = operands[0]
        else:
            hint = node.child_by_field_name("type")
            operand = node.child_by_field_name("value")
            _require(hint and operand and hint.type == ("integral_type" if self.lang == "java" else "primitive_type"),
                     "expected a primitive integer cast")
        target = self.integer_type(hint)
        self.note(hint, "target")
        self.note(operand, "operand")
        return target, operand

    def observed(self, node, typ):
        """Query only the operand's own location. Ignore a cast's scalar result."""
        state = self.flow.describe("state", self.file, node, self.unit)
        if state["complete"] and state.get("elementKind", state["kind"]) == "integer":
            values = state["value"] if state["kind"] == "finite" else [state["value"]]
            value = _points(typ, values)
        else:
            state = self.flow.describe("constraints", self.file, node, self.unit)
            if not state["complete"] or "interval" not in state:
                return None
            bounds = state["interval"]
            low = typ.lower if bounds["lower"] is None else bounds["lower"]
            high = typ.upper if bounds["upper"] is None else bounds["upper"]
            _require(low <= high, "inconsistent integer bounds")
            value = _Input(typ, ((low, high),), False).checked()
        for row in state["evidence"]:
            self.record(row)
        return value

    def local(self, node, depth):
        bindings = self.unit.bindings
        decl = bindings.declaration(node)
        _require(not bindings.issues and decl and decl.start_byte < node.start_byte,
                 "missing or uncertain integer binding")
        hint, _ = _parts(decl, self.lang)
        if self.lang == "java" and hint and hint.type == "type_identifier" and hint.text == b"var":
            hint = None
        typ = self.integer_type(hint) if hint else None
        self.note(decl, "binding")
        if hint:
            self.note(hint, "declared")
        if self.lang == "java" and typ == _JAVA["int"]:
            # The existing flow domain models Java int storage. Other widths
            # need their own initializer or declared parameter proof.
            if value := self.observed(node, typ):
                return value
        if typ and bindings.unchanged_parameter(node):
            self.note(decl, "parameter")
            return _Input(typ, ((typ.lower, typ.upper),), False)
        initial = bindings.initializer(node)
        _require(initial and initial.end_byte <= node.start_byte, "no unique stable integer initializer")
        self.note(initial, "initializer")
        value = self.read(initial, depth + 1)
        if typ and self.lang != "java" and value.typ:
            _require((typ.bits, typ.signed) == (value.typ.bits, value.typ.signed),
                     "unexpected implicit integer conversion")
        constant = self.lang == "go" and decl.parent.type == "const_spec"
        _require(not constant or value.constant, "unproven Go constant")
        if typ is None and value.typ is None and not constant:
            _require(value.fits_i32(), "uncertain inferred integer width")
        return replace(value, typ=typ or value.typ, constant=constant).checked()

    def arithmetic(self, op, left, right):
        _require(op in _ARITHMETIC, "unsupported integer operator")
        if self.lang == "java":
            typ = _JAVA["long"] if _JAVA["long"] in (left.typ, right.typ) else _JAVA["int"]
        else:
            typ = left.typ or right.typ
            # Later uses can infer a narrower type even for an unsuffixed
            # initializer. Overflow behavior then depends on build settings.
            _require(self.lang != "rust" or typ, "uncertain Rust arithmetic width")
            if typ:
                for part in (left, right):
                    _require((part.typ is None or (part.typ.bits, part.typ.signed) == (typ.bits, typ.signed))
                             and part.preservation(typ) == "all", "uncertain arithmetic operand type")
        constant = left.constant and right.constant
        _require(len(left.spans) * len(right.spans) <= 32, "integer arithmetic limit exceeded")
        apply = _ARITHMETIC[op]
        pairs = product(left.spans, right.spans)
        if left.finite and right.finite:
            result = _points(typ, [apply(x[0], y[0]) for x, y in pairs], constant)
        else:
            spans = []
            for x, y in pairs:
                bounds = [apply(a, b) for a, b in product(x, y)]
                spans.append((min(bounds), max(bounds)))
            result = _Input(typ, _merge(spans), False, constant).checked()
        if typ is None:
            _require(result.fits_i32(), "uncertain arithmetic width")
        return result

    def read(self, node, depth):
        self.remaining -= 1
        _require(depth <= 16 and self.remaining >= 0 and node.child_count <= 32
                 and node.end_byte - node.start_byte <= 8192, "conversion expression limit exceeded")
        kind = node.type
        if kind == "identifier":
            return self.local(node, depth)
        if kind in _INTEGERS:
            return _literal(self.lang, node, False)
        if kind == "character_literal" and self.lang == "java" and node.end_byte - node.start_byte <= 5:
            text = node.text.decode()
            _require(len(text) == 3 and ord(text[1]) < 65536, "unsupported Java character")
            return _points(_JAVA["char"], [ord(text[1])])
        if kind == _CAST[self.lang]:
            target, operand = self.split(node)
            return self.operand(operand, depth + 1).cast(target)
        parts = [n for n in node.children if not n.is_extra]
        if kind == "parenthesized_expression" and len(parts) == 3:
            return self.read(parts[1], depth + 1)
        if kind == "unary_expression" and len(parts) == 2 and parts[0].type in {"-", "+"}:
            negative = parts[0].type == "-"
            if parts[1].type in _INTEGERS:
                return _literal(self.lang, parts[1], negative)
            value = self.read(parts[1], depth + 1)
            return self.arithmetic(parts[0].type, _points(None, [0], constant=True), value)
        if kind == "binary_expression" and len(parts) == 3:
            return self.arithmetic(parts[1].type, self.read(parts[0], depth + 1), self.read(parts[2], depth + 1))
        if self.lang == "java" and kind == "ternary_expression":
            for branch in ("consequence", "alternative"):
                fact = self.flow.resolver.types.describe(self.file, node.child_by_field_name(branch))
                _require(fact["complete"] and fact.get("type") == "int", "uncertain conditional conversion")
            if value := self.observed(node, _JAVA["int"]):
                return value
        raise ValueError("unsupported or non-integer conversion operand")

    def operand(self, node, depth):
        value = self.read(node, depth)
        if self.lang == "rust" and value.typ is None:
            _require(value.fits_i32(), "uncertain Rust literal width")
        return value

    def describe(self, node):
        result = dict(complete=False, reasons=[], preservation="unknown")
        try:
            _require(self.lang in _CAST and node.type == _CAST[self.lang],
                     "expected an explicit fixed-width integer conversion")
            self.context()
            target, operand = self.split(node)
            result["target"] = target.render()
            value = self.operand(operand, 0)
            output = value.cast(target)
            if value.typ:
                result["source"] = value.typ.render()
            result.update(complete=True, preservation=value.preservation(target),
                          input=value.render(), output=output.render())
        except ValueError as exc:
            result["reasons"] = [str(exc)]
        result["evidence"] = list(self.steps.values())
        return result


def describe(flow, file: str, node: Node, unit) -> dict:
    """Describe only this expression, independently of downstream uses."""
    return _Observation(flow, file, unit).describe(node)
