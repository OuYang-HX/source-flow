"""Truth tables for one primitive predicate on a supplied finite input box."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from keyword import iskeyword
from pathlib import PurePath
import re

from tree_sitter import Node

from . import acceptance, guards
from .direct_calls import parameters
from .guard_values import expect, operation
from .int_summaries import _MATH, _RESERVED
from .predicates import c_bool_context, declared, parts
from .scalar import _JS, _NUMBER
from .structure import position


@dataclass(frozen=True, slots=True, repr=False)
class PredicateContract:
    """Closed integer intervals in formal order. Boolean axes use integer codes 0 and 1."""
    file: str
    node: Node
    intervals: tuple[tuple[int, int], ...]
    accepted: str | None = None


_C = {"c", "cpp"}
_SUPPORTED = _JS | _C | {"python", "java", "rust", "go"}
_SHAPE = "expected a single ordinary predicate function"
_TYPE = "unsupported primitive predicate declaration"
_DOMAIN = "expected one nonempty closed interval per primitive parameter"
_EXPR = "unsupported predicate expression"
_SORT = "incompatible predicate operand sorts"
_RANGE = "integer outside the supported exact range"
_BUDGET = "predicate table limit exceeded"
_IDENTIFIER = "unsupported or ambiguous predicate name"
_EQUAL = {"==", "!=", "===", "!=="}
_ORDER = {"<", "<=", ">", ">="}
_CONDITIONAL = {"ternary_expression", "conditional_expression", "if_expression"}
_JS_RESERVED = frozenset(b"""arguments eval undefined await yield debugger delete export function in let
of typeof var with implements interface package private protected public static super""".split())
_NATIVE_RESERVED = {
    "go": frozenset(b"true false nil int bool init main func defer select chan range map go fallthrough".split()),
    "rust": frozenset(b"""as async await bool crate dyn fn impl in let loop match mod move mut pub ref self
Self trait type unsafe use where yield main super i32 const extern false gen abstract become box
do final macro override priv typeof unsized virtual try union""".split()),
    "c": frozenset(b"auto inline extern register restrict signed sizeof struct typedef union unsigned main".split()),
    "cpp": frozenset(b"""alignas alignof and and_eq asm auto bitand bitor bool char8_t char16_t char32_t
compl concept consteval constexpr constinit const_cast co_await co_return co_yield decltype delete
dynamic_cast explicit export extern friend inline mutable namespace noexcept not not_eq nullptr
operator or or_eq reinterpret_cast requires signed sizeof static_assert static_cast struct template
thread_local typeid typename union unsigned using virtual wchar_t xor xor_eq main""".split()),
}


def _name(node, lang):
    expect(node.type == "identifier" and re.fullmatch(rb"[a-zA-Z][a-zA-Z0-9_]{0,62}", node.text), _IDENTIFIER)
    name = node.text
    if lang == "python":
        expect(not iskeyword(name.decode()) and name not in {b"bool", b"int", b"__debug__"}, _IDENTIFIER)
    else:
        expect(name not in _RESERVED and name not in (_JS_RESERVED if lang in _JS else
               _NATIVE_RESERVED.get(lang, ())) and not (lang == "cpp" and b"__" in name), _IDENTIFIER)
    return name


def _kinds(nodes):
    return [n.type for n in nodes]


def _bind(flow, file, node, unit, contract):
    expect(type(contract) is PredicateContract and type(file) is str and 0 < len(file) <= 512
           and type(contract.file) is str and contract.file == file and isinstance(node, Node)
           and isinstance(contract.node, Node) and node == contract.node,
           "explicit predicate contract at the selected function required")
    ev = flow.ev
    root, lang = ev.root_of(file), ev.language_of(file)
    expect(root and lang in _SUPPORTED and not root.has_error and len(ev._roots) == 1 and not ev._errors
           and unit and unit.node == node and unit.lang == lang, _SHAPE)
    source = ev._data[file]
    expect(len(source) <= 16384 and root.descendant_count <= 1024, _BUDGET)
    expect(ev.exact_node(file, *node.byte_range) == node and not any(x in source for x in (b"\\", b"\0", b"\x1a"))
           and (lang not in _C or b"??" not in source), _SHAPE)
    return root, lang


def _java(file, top, fn, fields):
    expect(len(top) == 1 and top[0].type == "class_declaration" and fn.type == "method_declaration", _SHAPE)
    owner = parts(top[0])
    flags = _kinds(parts(owner.pop(0))) if owner and owner[0].type == "modifiers" else []
    expect(_kinds(owner) == ["class", "identifier", "class_body"]
           and len(flags) == len(set(flags)) and set(flags) <= {"public", "final"}, _SHAPE)
    name = _name(owner[1], "java")
    expect(name not in {b"record", b"var", b"permits", b"sealed", b"yield", b"Object"}
           and ("public" not in flags or PurePath(file).name == name.decode() + ".java"), _SHAPE)
    members = parts(owner[2])
    expect(len(members) == 3 and members[1] == fn and _kinds(fields) == [
        "modifiers", "boolean_type", "identifier", "formal_parameters", "block"], _SHAPE)
    flags = _kinds(parts(fields[0]))
    expect(len(set(flags)) == len(flags) and "static" in flags
           and set(flags) <= {"public", "private", "protected", "static", "final"}
           and len(set(flags) - {"static", "final"}) <= 1 and fields[2].text != name
           and fields[2].text not in b"wait notify notifyAll equals finalize toString hashCode getClass clone".split(),
           _SHAPE)
    return fields[2], fields[3]


def _annotation(node):
    fields = parts(node)
    expect(node.type == "type_annotation" and _kinds(fields) == [":", "predefined_type"], _TYPE)
    return fields[1].text


def _signature(file, root, fn, lang):
    top, fields = parts(root), parts(fn)
    if lang == "java":
        return _java(file, top, fn, fields)
    if lang == "go":
        if len(top) == 3 and top[1].type == ";":
            top.pop(1)
        expect(len(top) == 2 and top[0].type == "package_clause" and top[1] == fn
               and fn.type == "function_declaration" and _kinds(fields) == [
                   "func", "identifier", "parameter_list", "type_identifier", "block"]
               and fields[3].text == b"bool", _SHAPE)
        package = parts(top[0])
        expect(_kinds(package) == ["package", "package_identifier"] and package[1].text != b"_", _SHAPE)
        return fields[1], fields[2]
    expect(top == [fn], _SHAPE)
    if lang in _C:
        if fields and fields[0].type == "storage_class_specifier":
            expect(fields.pop(0).text == b"static", _SHAPE)
        expect(fn.type == "function_definition" and len(fields) == 3 and fields[1].type == "function_declarator"
               and fields[0].text in ({b"_Bool", b"int"} if lang == "c" else {b"bool"}), _TYPE)
        pair = parts(fields[1])
        expect(_kinds(pair) == ["identifier", "parameter_list"], _SHAPE)
        return pair[0], pair[1]
    if lang == "rust":
        if fields and fields[0].type == "visibility_modifier":
            expect(fields.pop(0).text == b"pub", _SHAPE)
        expect(fn.type == "function_item" and _kinds(fields) == [
            "fn", "identifier", "parameters", "->", "primitive_type", "block"] and fields[4].text == b"bool", _TYPE)
    elif lang == "python":
        if len(fields) == 7:
            expect(_kinds(fields[3:5]) == ["->", "type"] and fields[4].text == b"bool", _TYPE)
            del fields[3:5]
        expect(fn.type == "function_definition" and _kinds(fields) == [
            "def", "identifier", "parameters", ":", "block"], _SHAPE)
    else:
        if len(fields) == 5:
            expect(lang != "javascript" and _annotation(fields.pop(3)) == b"boolean", _TYPE)
        expect(fn.type == "function_declaration" and _kinds(fields) == [
            "function", "identifier", "formal_parameters", "statement_block"], _SHAPE)
    return fields[1], fields[2]


def _sort(slot, group, lang, c_bool):
    if slot == group:
        expect(lang in {"javascript", "python"}, _TYPE)
        return "integer"
    fields = parts(group)
    if lang == "python" or lang in _JS:
        if lang == "python":
            expect(group.type == "typed_parameter" and _kinds(fields) == ["identifier", ":", "type"], _TYPE)
            hint = fields[-1].text
            expect(hint in {b"int", b"bool"}, _TYPE)
        else:
            expect(group.type == "required_parameter" and _kinds(fields) == ["identifier", "type_annotation"], _TYPE)
            hint = _annotation(fields[1])
            expect(hint in {b"number", b"boolean"}, _TYPE)
        return "boolean" if hint in {b"bool", b"boolean"} else "integer"
    if lang == "rust":
        # Prelude enum variants can be path patterns instead of bindings.
        expect(slot.text not in {b"None", b"Some", b"Ok", b"Err"}, _IDENTIFIER)
        expect(_kinds(fields) == ["identifier", ":", "primitive_type"], _TYPE)
    elif lang == "go":
        expect(len(fields) >= 2 and len(fields) % 2 == 0 and fields[-1].type == "type_identifier"
               and all(f.type == ("identifier" if i % 2 == 0 else ",") for i, f in enumerate(fields[:-1])), _TYPE)
    else:
        if fields and fields[0].type == "modifiers" and lang == "java":
            expect(_kinds(parts(fields.pop(0))) == ["final"], _TYPE)
        if fields and fields[0].type == "type_qualifier" and lang in _C:
            expect(fields.pop(0).text == b"const", _TYPE)
        expect(len(fields) == 2 and fields[1] == slot, _TYPE)
    sort = declared(slot, lang, c_bool=c_bool)
    expect(sort in {"integer", "boolean"}, _TYPE)
    return sort


def _formals(file, root, fn, lang):
    name, formal = _signature(file, root, fn, lang)
    function = _name(name, lang)
    slots = parameters(fn, lang)
    expect(1 <= len(slots) <= 4, _DOMAIN)
    fields = parts(formal)
    groups = [s if s.parent == formal else s.parent for s in slots]
    distinct = list(dict.fromkeys(groups))
    expect(len(fields) == 2 * len(distinct) + 1 and fields[0].type == "(" and fields[-1].type == ")"
           and fields[1:-1:2] == distinct and all(n.type == "," for n in fields[2:-1:2]), _TYPE)
    c_bool = c_bool_context(root).__contains__ if lang == "c" else None
    sorts = {}
    for slot, group in zip(slots, groups, strict=True):
        expect(_name(slot, lang) != function, _IDENTIFIER)
        sorts[slot] = _sort(slot, group, lang, c_bool)
    return sorts


def _box(contract, sorts, limit):
    pairs = contract.intervals
    expect(type(pairs) is tuple and len(pairs) == len(sorts), _DOMAIN)
    ranges, axes, size = [], [], 1
    for i, (slot, sort) in enumerate(sorts.items()):
        p = pairs[i]
        expect(type(p) is tuple and len(p) == 2 and type(p[0]) is type(p[1]) is int
               and -limit <= p[0] <= p[1] <= limit, _DOMAIN)
        expect(sort != "boolean" or 0 <= p[0] <= p[1] <= 1, "Boolean input codes must be 0 or 1")
        size *= p[1] - p[0] + 1
        expect(size <= 256, "predicate input product exceeds 256 points")
        ranges.append(range(p[0], p[1] + 1))
        axes.append(dict(index=i, declaration=position(slot), sort=sort, interval=list(p)))
    return list(product(*ranges)), axes


def _inside(node):
    fields = parts(node)
    expect(len(fields) == 3 and fields[0].type == "{" and fields[-1].type == "}", _SHAPE)
    return fields[1]


def _return(fn, lang):
    body = fn.child_by_field_name("body")
    if lang == "python":
        fields = parts(body)
        expect(len(fields) == 1, _SHAPE)
        stmt = fields[0]
    else:
        stmt = _inside(body)
    if lang == "rust":
        if stmt.type == "expression_statement":
            fields = parts(stmt)
            if len(fields) == 1 and fields[0].type == "if_expression":
                return fields[0]
            expect(_kinds(fields) == ["return_expression", ";"], _SHAPE)
            stmt = fields[0]
        if stmt.type != "return_expression":
            return stmt
    elif lang == "go":
        entries = parts(stmt)
        expect(stmt.type == "statement_list" and _kinds(entries) in (
            ["return_statement"], ["return_statement", ";"]), _SHAPE)
        stmt = entries[0]
    expect(stmt.type in {"return_statement", "return_expression"}, _SHAPE)
    fields = parts(stmt)
    if lang in _JS | _C | {"java"} and fields[-1].type == ";":
        fields.pop()
    expect(len(fields) == 2 and fields[0].type == "return", _SHAPE)
    expr = fields[1]
    if lang in _JS:
        gap = stmt.text[fields[0].end_byte - stmt.start_byte:expr.start_byte - stmt.start_byte]
        expect(not any(s in gap for s in (b"\n", b"\r", b"\xe2\x80\xa8", b"\xe2\x80\xa9")), _SHAPE)
    if lang == "go":
        items = parts(expr)
        expect(expr.type == "expression_list" and len(items) == 1, _SHAPE)
        return items[0]
    return expr


def _arms(lang, fields):
    if lang == "rust":
        expect(len(fields) == 4 and fields[0].type == "if" and _kinds(fields[2:]) == ["block", "else_clause"], _EXPR)
        other = parts(fields[3])
        expect(_kinds(other) == ["else", "block"], _EXPR)
        return fields[1], _inside(fields[2]), _inside(other[1])
    if lang == "python":
        expect(len(fields) == 5 and _kinds(fields[1::2]) == ["if", "else"], _EXPR)
        return fields[2], fields[0], fields[4]
    expect(len(fields) == 5 and _kinds(fields[1::2]) == ["?", ":"], _EXPR)
    return fields[0], fields[2], fields[4]


def _bits(groups):
    for (_, value), active in groups.items():
        while active:
            one = active & -active
            yield one, value
            active ^= one


class _Table(guards._Paths):
    """Preflight both arms, then reuse the correlated finite expression evaluator."""

    def prepare(self, root, sorts, points, limit):
        self.sorts, self.limit = sorts, limit
        self.choices, self.negations = {}, {}
        self.spend(root.descendant_count + len(sorts) * len(points))
        env = {slot: {} for slot in sorts}
        for i, values in enumerate(points):
            for slot, x in zip(sorts, values, strict=True):
                value = bool(x) if sorts[slot] == "boolean" else x
                guards._merge(env[slot], guards._constant(value, 1 << i))
        return env

    def integer(self, value):
        expect(-self.limit <= value <= self.limit, _RANGE)
        return value

    def test(self, sort):
        expect(sort == "boolean" or self.lang in _C, _SORT)

    def check(self, node, depth=0):
        """Verify syntax and sorts even for empty masks. Do not evaluate variable arithmetic here."""
        self.spend()
        expect(depth <= 24 and node.child_count <= 16, _BUDGET)
        kind, fields = node.type, parts(node)
        if kind == "parenthesized_expression":
            expect(len(fields) == 3 and fields[0].type == "(" and fields[2].type == ")", _EXPR)
            sort = self.check(fields[1], depth + 1)
            if fields[1] in self.literals:
                self.literals[node] = self.literals[fields[1]]
            return sort
        if kind == "identifier":
            slot = self.unit.bindings.declaration(node)
            expect(slot in self.sorts and node.text == slot.text, "unconfirmed predicate parameter read")
            self.slots[node] = slot
            return self.sorts[slot]
        if kind in _NUMBER:
            expect(re.fullmatch(rb"-?(0|[1-9][0-9]{0,9})", node.text), "expected plain decimal integers")
            self.literals[node] = self.integer(int(node.text))
            return "integer"
        if kind in {"true", "false", "boolean_literal"}:
            expect(self.lang != "c" and node.text in ({b"True", b"False"} if self.lang == "python"
                                                    else {b"true", b"false"}), _TYPE)
            self.literals[node] = node.text in {b"true", b"True"}
            return "boolean"
        if kind in _CONDITIONAL:
            test, yes, no = self.choices[node] = _arms(self.lang, fields)
            self.test(self.check(test, depth + 1))
            sort = self.check(yes, depth + 1)
            expect(self.check(no, depth + 1) == sort, _SORT)
            return sort
        if kind in guards._UNARY:
            expect(len(fields) == 2, _EXPR)
            op, child = fields
            sort = self.check(child, depth + 1)
            if op.type in {"not", "!"}:
                self.test(sort)
                return "boolean"
            expect(op.type == "-" and sort == "integer", _SORT)
            self.negations[node] = child
            if child in self.literals:
                self.literals[node] = -self.literals[child]
            return sort
        expect(kind in guards._BINARY and (len(fields) == 3 or self.lang == "python"
               and kind == "comparison_operator" and len(fields) >= 5 and len(fields) % 2 == 1), _EXPR)
        sorts = [self.check(child, depth + 1) for child in fields[::2]]
        op = fields[1].type
        if op in guards._AND | guards._OR:
            for sort in sorts:
                self.test(sort)
        elif op in _MATH:
            expect(sorts == ["integer", "integer"], _SORT)
            if fields[0] in self.literals and fields[2] in self.literals:
                # Constant arithmetic can be invalid even in a skipped operand.
                self.literals[node] = self.integer(_MATH[op](self.literals[fields[0]], self.literals[fields[2]]))
            return "integer"
        else:
            for i, token in enumerate(fields[1::2]):
                expect(token.type in _EQUAL | _ORDER, _EXPR)
                expect(sorts[i] == sorts[i + 1] and (token.type in _EQUAL or sorts[i] == "integer"), _SORT)
            if self.lang == "rust":
                # Rust requires parentheses around comparison subexpressions.
                expect(all(child.type != "binary_expression" or parts(child)[1].type not in _EQUAL | _ORDER
                           for child in fields[::2]), _EXPR)
        return "boolean"

    def evaluate(self, node, env, active, depth=0):
        if not active:
            return {}
        node = guards._strip(node)
        if node in self.choices:
            self.spend()
            test, yes, no = self.choices[node]
            t, f = guards._partition(self.evaluate(test, env, active, depth + 1), self.lang)
            return guards._merge(self.evaluate(yes, env, t, depth + 1), self.evaluate(no, env, f, depth + 1))
        if node in self.negations:
            values = self.evaluate(self.negations[node], env, active, depth + 1)
            self.spend(len(values))
            return {(int, -x): mask for (_, x), mask in values.items()}
        return super().evaluate(node, env, active, depth)

    def combine(self, a, op, b):
        # A repeated read can have 256 distinct values in each operand but
        # only 256 actual pairs. Match by point instead of spending 256².
        pairs = len(a) * len(b)
        if pairs <= 256:
            self.spend(pairs)
            joint = ((u & v, x, y) for (_, x), u in a.items() for (_, y), v in b.items() if u & v)
        else:
            self.spend(sum(mask.bit_count() for mask in a.values()) + sum(mask.bit_count() for mask in b.values()))
            left = dict(_bits(a))
            joint = ((bit, left[bit], y) for bit, y in _bits(b) if bit in left)
        out = {}
        for both, x, y in joint:
            # Every numeric operand now has the one signed sort fixed by the
            # declaration model, including Rust's explicitly signed i32.
            value = self.integer(_MATH[op](x, y)) if op in _MATH else operation(op, x, y, self.lang)
            key = type(value), value
            out[key] = out.get(key, 0) | both
        return out


def _assumptions(lang):
    return [
        "one isolated well-formed function with standard primitive types and no preprocessing",
        "all inputs are exactly the Cartesian product of the supplied closed intervals",
        "ordinary primitive values in parameter order, Boolean axes encode false as 0 and true as 1",
        {"c": "C11 portable int and _Bool, logical results use 0 and 1",
         "cpp": "C++ portable int and bool",
         "java": "Java primitive int and boolean",
         "rust": "Rust i32 and bool",
         "go": "Go predeclared int and bool in a closed package",
         "python": "Python built-in int and bool only, unannotated arguments are integers",
         "javascript": "JavaScript arguments are integer-valued primitive Numbers",
         "typescript": "TypeScript primitive number arguments are integers, boolean arguments are primitive",
         "tsx": "TSX primitive number arguments are integers, boolean arguments are primitive",
         "arkts": "ArkTS primitive number arguments are integers, boolean arguments are primitive"}[lang],
    ]


def _witness(points, mask):
    return list(points[(mask & -mask).bit_length() - 1]) if mask else None


def describe(flow, file: str, node: Node, unit, *, contract: PredicateContract | None = None) -> dict:
    """Each bit is one complete input, in ascending lexicographic order."""
    data = dict(kind="predicate-table", **(position(node) if isinstance(node, Node) else {}))
    try:
        root, lang = _bind(flow, file, node, unit, contract)
        sorts = _formals(file, root, node, lang)
        limit = 32767 if lang in _C else 2147483647
        points, axes = _box(contract, sorts, limit)
        if contract.accepted is not None:
            expect(acceptance.valid(contract.accepted, len(points)), "expected one acceptance bit per input")
        expr = _return(node, lang)
        table = _Table(file, unit, flow)
        env = table.prepare(root, sorts, points, limit)
        expect(table.check(expr) == "boolean", "expected a predicate result")
        n = len(points)
        all_rows = (1 << n) - 1
        outputs = table.evaluate(expr, env, all_rows)
        expect(all(kind is bool for kind, _ in outputs), _SORT)
        yes, no = guards._partition(outputs, lang)
        expect(yes | no == all_rows and not yes & no, "incomplete predicate partition")
        if contract.accepted is not None:
            data["acceptance"] = acceptance.compare(points, yes, contract.accepted)
    except (ValueError, RecursionError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else _BUDGET
        return dict(data, complete=False, status="unknown", verdict="unknown", reasons=[reason], assumptions=[],
                    inputs=None, counts=None, parameters=[], trueBits=None, falseBits=None,
                    trueWitness=None, falseWitness=None)
    return dict(data, complete=True, status="exact", reasons=[], assumptions=_assumptions(lang),
                verdict="mixed" if yes and no else "always-true" if yes else "always-false",
                inputs=n, counts=dict(true=yes.bit_count(), false=no.bit_count()), parameters=axes,
                trueBits=format(yes, f"0{n}b")[::-1], falseBits=format(no, f"0{n}b")[::-1],
                trueWitness=_witness(points, yes), falseWitness=_witness(points, no))
