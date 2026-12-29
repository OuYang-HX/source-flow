"""Describe a binary shift's count, independently of its result or uses.

The input set may overapproximate runtime values. Compare that set with
the promoted left operand's width, then apply the language's count rules.
Never perform a shift by a source-supplied distance.
"""
from __future__ import annotations

from dataclasses import replace

from tree_sitter import Node

from .conversions import _Input, _Observation, _Type, _points, _require
from .scalar import _JS
from .structure import FUNCTIONS
from .type_facts import _parts


def _fraction(any_match, any_other):
    return "none" if not any_match else "some" if any_other else "all"


def _classify(lang, bits, count):
    lo, hi = count.spans[0][0], count.spans[-1][1]
    negative = _fraction(lo < 0, hi >= 0)
    wide = _fraction(bits is not None and hi >= bits, bits is None or lo < bits)
    # Test the complement over individual intervals. {-1, bits} contains
    # no in-range count even though neither individual condition is "all".
    inside = any(b >= 0 and (bits is None or a < bits) for a, b in count.spans)
    outside = _fraction(negative != "none" or wide != "none", inside)
    result = dict(count=count.render(), negative=negative, atLeastWidth=wide, outside=outside)
    if lang == "java" or lang in _JS:
        result["behavior"] = dict(negative="mask", atLeastWidth="mask")
        # Mapping to an unsigned five- or six-bit domain also handles
        # intervals crossing zero or covering an entire masking period.
        mask = _Type("distance", bits.bit_length() - 1, False)
        result["effectiveCount"] = count.cast(mask).render()
    else:
        neg, high = {"rust": ("overflow", "overflow"), "go": ("panic", "defined"),
                     "python": ("ValueError", "unbounded")}[lang]
        result["behavior"] = dict(negative=neg, atLeastWidth=high)
        if outside == "none" or lang == "go" and negative == "none":
            result["effectiveCount"] = count.render()
    return result


class _Shift(_Observation):
    """Use the checked integer reader and evidence budget shared with casts."""

    def dynamic(self, node, depth=0):
        """Require concrete built-in integers on both sides, including in TS."""
        _require(depth <= 16 and node.child_count <= 32 and node.end_byte - node.start_byte <= 8192,
                 "shift operand limit exceeded")
        if node.type == "identifier":
            bindings = self.unit.bindings
            initial = bindings.initializer(node)
            _require(initial and initial.end_byte <= node.start_byte and self.unit.node.type in FUNCTIONS,
                     "no stable local integer initializer")
            self.note(bindings.declaration(node), "binding")
            self.note(initial, "initializer")
            return self.dynamic(initial, depth + 1)
        if node.type == "parenthesized_expression" and node.named_child_count == 1:
            return self.dynamic(node.named_child(0), depth + 1)
        _require(node.type in {"integer", "number", "unary_operator", "unary_expression",
                               "binary_operator", "binary_expression"}, "expected a numeric constant")
        value = self.flow.constant(node, self.lang)
        _require(value.exact and value.kind == "integer", "unproven built-in integer")
        return _points(None, value.values)

    def go_int(self, node, decl, depth):
        """Go int is platform-sized. Never invent a missing endpoint."""
        self.flow.resolver.types._go_builtin(self.file, "int")
        _require("int" not in self.local_names, "shadowed Go int")
        initial = self.unit.bindings.initializer(node)
        if initial and initial.end_byte <= node.start_byte:
            self.note(initial, "initializer")
            value = self.read(initial, depth + 1)
            _require(value.typ is None and value.fits_i32(), "uncertain Go int initializer")
            constant = decl.parent.type == "const_spec"
            _require(not constant or value.constant, "unproven Go constant")
            return replace(value, constant=constant)
        _require(self.unit.bindings.unchanged_parameter(node), "uncertain Go int count")
        row = self.flow.describe("constraints", self.file, node, self.unit)
        bounds = row.get("interval")
        _require(row["complete"] and bounds and None not in bounds.values(), "unbounded Go int count")
        lo, hi = bounds["lower"], bounds["upper"]
        _require(lo <= hi, "inconsistent Go int bounds")
        for step in row["evidence"]:
            self.record(step)
        return _points(None, [lo]) if lo == hi else _Input(None, ((lo, hi),), False)

    def local(self, node, depth):
        # In these languages the existing guard domain models i32 and int
        # respectively. Java int is already handled by the shared reader.
        if self.lang in {"rust", "go"}:
            decl = self.unit.bindings.declaration(node)
            _require(decl and decl.start_byte < node.start_byte, "missing integer binding")
            hint, _ = _parts(decl, self.lang)
            if hint and hint.end_byte - hint.start_byte <= 4 and (
                    self.lang == "go" and hint.text == b"int" or self.lang == "rust" and hint.text == b"i32"):
                self.note(decl, "binding")
                self.note(hint, "declared")
                if self.lang == "go":
                    return self.go_int(node, decl, depth)
                if value := self.observed(node, self.integer_type(hint)):
                    return value
        value = super().local(node, depth)
        _require(self.lang != "rust" or value.typ, "uncertain inferred Rust integer")
        return value

    def left_type(self, node):
        # The type of a declared primitive remains fixed across assignments.
        # No proof of its numeric value is needed for the count comparison.
        if node.type == "identifier":
            bindings = self.unit.bindings
            decl = bindings.declaration(node)
            _require(not bindings.issues and decl and decl.start_byte < node.start_byte,
                     "missing or uncertain shift operand binding")
            hint, _ = _parts(decl, self.lang)
            _require(decl.parent.type != "const_spec", "Go constant shift requires result context")
            if hint and not (self.lang == "java" and hint.type == "type_identifier"
                             and hint.end_byte - hint.start_byte == 3 and hint.text == b"var"):
                self.note(decl, "binding")
                self.note(hint, "declared")
                return self.integer_type(hint)
        value = self.operand(node, 0)
        _require(value.typ, "unproven shift operand width")
        _require(not value.constant, "Go constant shift requires result context")
        return value.typ

    def left(self, node):
        if self.lang in _JS or self.lang == "python":
            self.dynamic(node)
            return ("int", None) if self.lang == "python" else ("number", 32)
        typ = self.left_type(node)
        if self.lang == "java" and typ.name != "long":
            return "int", 32
        return typ.name, typ.bits

    def count(self, node):
        if self.lang in _JS or self.lang == "python":
            return self.dynamic(node)
        value = self.operand(node, 0)
        if value.constant:
            _require(value.spans[0][0] >= 0, "negative Go constant shift count")
            _require(value.typ or value.spans[-1][1] < 2**32, "platform-dependent Go constant count")
        return value

    def describe(self, node):
        result = dict(complete=False, reasons=[], negative="unknown", atLeastWidth="unknown", outside="unknown")
        try:
            _require(node.type in {"binary_expression", "binary_operator"} and node.child_count <= 32
                     and not self.unit.node.has_error, "expected a binary shift expression")
            left, op, right = (node.child_by_field_name(k) for k in ("left", "operator", "right"))
            _require(left and right and op and op.type in {"<<", ">>", ">>>"},
                     "expected a binary shift operator")
            result["operator"] = op.type
            self.note(left, "operand")
            self.note(op, "operator")
            self.note(right, "count")
            if self.lang in {"c", "cpp"}:
                raise ValueError("unproven built-in shift or ABI-dependent promoted width")
            if self.lang not in _JS and self.lang != "python":
                _require(self.lang in {"java", "rust", "go"}, "unsupported shift language")
                self.context()
            typ, bits = self.left(left)
            result["operand"] = dict(type=typ, bits=bits)
            result.update(complete=True, **_classify(self.lang, bits, self.count(right)))
        except ValueError as exc:
            result["reasons"] = [str(exc)]
        result["evidence"] = [dict(row, byteOffset=dict(row["byteOffset"])) for row in self.steps.values()]
        return result


def describe(flow, file: str, node: Node, unit) -> dict:
    """Describe only the selected expression. Leave existing scalar facts intact."""
    return _Shift(flow, file, unit).describe(node)
