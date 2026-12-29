"""Static Java boxing and unboxing positions. Never infer execution or cost."""
from __future__ import annotations

from dataclasses import dataclass
import re

from tree_sitter import Node

from .model import children
from .predicates import parts
from .structure import position


@dataclass(frozen=True, slots=True, repr=False)
class BoxingContract:
    """Mark this method as performance-critical and cap its written conversion sites."""

    file: str
    method: Node
    maximum: int


_BOX = {"boolean": "Boolean", "byte": "Byte", "short": "Short", "char": "Character",
        "int": "Integer", "long": "Long", "float": "Float", "double": "Double"}
_UNBOX = {boxed: primitive for primitive, boxed in _BOX.items()}
_REFERENCE = _UNBOX.keys() | {"Object"}
_WIDER = {
    "byte": {"short", "int", "long", "float", "double"},
    "short": {"int", "long", "float", "double"},
    "char": {"int", "long", "float", "double"},
    "int": {"long", "float", "double"},
    "long": {"float", "double"},
    "float": {"double"},
}
_LIMIT = "Java conversion budget exceeded"
_ACCESS = {"public", "private", "protected"}


class _Unknown(Exception):
    pass


def _need(ok, reason="unsupported Java conversion context"):
    if not ok:
        raise _Unknown(reason)


def _type(node, *, result=False):
    _need(node and node.end_byte - node.start_byte <= 32, "unsupported Java type")
    token = node.text.decode()
    if node.type in {"boolean_type", "integral_type", "floating_point_type"} and token in _BOX:
        return token
    if result and node.type == "void_type":
        return "void"
    token = token.removeprefix("java.lang.")
    _need(node.type in {"type_identifier", "scoped_type_identifier"} and token in _REFERENCE,
          "expected a primitive or a standard Java wrapper or Object")
    return token


def _name(node):
    _need(node and node.type == "identifier" and re.fullmatch(rb"[A-Za-z][A-Za-z0-9_]{0,62}", node.text),
          "expected a simple Java name")
    return node.text.decode()


def _method(root, node):
    declarations = children(root)
    _need(len(declarations) == 1 and declarations[0].type == "class_declaration",
          "expected one ordinary class without imports")
    owner = declarations[0]
    shape = parts(owner)
    if shape[0].type == "modifiers":
        _need([n.type for n in parts(shape.pop(0))] == ["final"])
    _need([n.type for n in shape] == ["class", "identifier", "class_body"]
          and _name(shape[1]) not in _REFERENCE | {"java", "var", "record", "sealed", "permits", "yield"}
          and children(shape[2]) == [node], "ambiguous Java class or wrapper binding")
    signature = parts(node)
    if signature[0].type == "modifiers":
        flags = [n.type for n in parts(signature.pop(0))]
        _need(set(flags) <= _ACCESS | {"static", "final"} and len(set(flags)) == len(flags)
              and len(_ACCESS.intersection(flags)) <= 1, "unsupported method modifiers")
    _need(len(signature) == 4 and signature[2].type == "formal_parameters" and signature[3].type == "block",
          "expected a non-generic method with a body")
    result, name, params, body = signature
    _need(_name(name) not in {"equals", "clone", "hashCode", "finalize", "getClass", "wait",
                              "notify", "notifyAll", "toString"}, "unsupported inherited method")
    return _type(result, result=True), children(params), children(body)


class _Sites:
    def __init__(self, bindings):
        self.bindings = bindings
        self.types = {}
        self.sites = []

    def declare(self, name, kind):
        _name(name)
        _need(self.bindings.declaration(name) == name, "unconfirmed declaration")
        self.types[name] = kind

    def read(self, name):
        _name(name)
        target = self.bindings.declaration(name)
        _need(target in self.types, "expected a parameter or previously initialized local")
        return self.types[target]

    def mark(self, node, role, context):
        _need(len(self.sites) < 64, _LIMIT)
        self.sites.append(dict(role=role, context=context, **position(node)))

    def primitive(self, node, kind, context):
        if kind in _UNBOX:
            self.mark(node, "unboxing", context)
            return _UNBOX[kind]
        _need(kind in _BOX, "unsupported primitive conversion")
        return kind

    def assign(self, expr, target, context):
        source = self.expression(expr, 0)
        if source == target:
            return
        if target in _REFERENCE:
            if source == "null" or (target == "Object" and source in _REFERENCE):
                return
            # No constant narrowing or implicit widening before boxing.
            _need(source in _BOX and target in {_BOX[source], "Object"}, "unsupported boxing target")
            self.mark(expr, "boxing", context)
        else:
            value = self.primitive(expr, source, context)
            _need(target == value or target in _WIDER.get(value, ()), "unsupported numeric assignment")

    def expression(self, node, depth):
        _need(depth <= 16, _LIMIT)
        if node.type == "identifier":
            return self.read(node)
        if node.type == "parenthesized_expression":
            items = children(node)
            _need(len(items) == 1)
            return self.expression(items[0], depth + 1)
        if node.type == "binary_expression":
            items = parts(node)
            _need(len(items) == 3)
            left, op, right = items
            a = self.expression(left, depth + 1)
            b = self.expression(right, depth + 1)
            # Equality between references uses identity. With a primitive
            # operand the same spelling can instead require unboxing.
            equality = op.type in {"==", "!="}
            if equality and a not in _BOX and b not in _BOX:
                _need(a == b or {a, b} & {"null", "Object"}, "incomparable reference types")
                return "boolean"
            a = self.primitive(left, a, "operand")
            b = self.primitive(right, b, "operand")
            if "boolean" in {a, b}:
                _need(a == b and (equality or op.type in {"&&", "||"}))
                return "boolean"
            if equality or op.type in {"<", "<=", ">", ">="}:
                return "boolean"
            _need(op.type in {"+", "-", "*"}, "unsupported arithmetic expression")
            return next((t for t in ("double", "float", "long") if t in {a, b}), "int")
        if node.type in {"true", "false"}:
            return "boolean"
        if node.type == "null_literal":
            return "null"
        if node.type == "decimal_integer_literal" and node.end_byte - node.start_byte <= 20:
            number = re.fullmatch(rb"(0|[1-9][0-9]*)([lL]?)", node.text)
            _need(number and int(number[1]) < 1 << (63 if number[2] else 31), "unsupported integer literal")
            return "long" if number[2] else "int"
        raise _Unknown("unsupported conversion expression")

    def measure(self, result, params, statements):
        _need(len(params) <= 16 and len(statements) <= 128, _LIMIT)
        for param in params:
            pair = parts(param)
            _need(param.type == "formal_parameter" and len(pair) == 2, "expected a plain parameter")
            self.declare(pair[1], _type(pair[0]))
        for i, statement in enumerate(statements):
            items = children(statement)
            if statement.type == "local_variable_declaration":
                _need(len(items) == 2 and items[1].type == "variable_declarator",
                      "expected one initialized local")
                target = _type(items[0])
                assignment = parts(items[1])
                _need(len(assignment) == 3 and assignment[1].type == "=")
                self.assign(assignment[2], target, "initializer")
                self.declare(assignment[0], target)
            elif statement.type == "expression_statement":
                _need(len(items) == 1 and items[0].type == "assignment_expression")
                assignment = parts(items[0])
                _need(len(assignment) == 3 and assignment[1].type == "=")
                self.assign(assignment[2], self.read(assignment[0]), "assignment")
            elif statement.type == "return_statement":
                _need(i == len(statements) - 1 and len(items) == int(result != "void"))
                if items:
                    self.assign(items[0], result, "return")
            else:
                raise _Unknown("expected direct declarations, assignments and a terminal return")
        _need(result == "void" or statements and statements[-1].type == "return_statement",
              "missing terminal return")
        return sorted(self.sites, key=lambda e: (e["byteOffset"]["start"], e["byteOffset"]["end"]))


def describe(flow, file: str, node: Node, unit, *, contract: BoxingContract | None = None) -> dict:
    """Count implicit conversions in a closed method. Every site must be supported."""
    result = dict(kind="java-boxing-sites", complete=False, assumptions=[], reasons=[], evidence=[])
    if contract is not None:
        result["comparison"] = "unknown"
    try:
        ev = flow.ev
        _need(type(file) is str and len(file) <= 512 and isinstance(node, Node)
              and node.type == "method_declaration" and getattr(unit, "node", None) == node
              and unit.lang == ev.language_of(file) == "java" and len(ev._roots) == 1 and not ev._errors
              and ev.exact_node(file, *node.byte_range) == node, "expected an exact single-file Java method")
        if contract is not None:
            _need(type(contract) is BoxingContract and type(contract.file) is str and contract.file == file
                  and isinstance(contract.method, Node) and contract.method == node
                  and type(contract.maximum) is int and 0 <= contract.maximum < 2 ** 53,
                  "invalid critical-method contract")
        root = ev.root_of(file)
        _need(len(ev._data[file]) <= 32768 and root.descendant_count <= 4096, _LIMIT)
        _need(b"\0" not in ev._data[file] and b"\x1a" not in ev._data[file], "unsupported Java source spelling")
        signature = _method(root, node)
        _need(not unit.bindings.issues, "uncertain lexical binding")
        sites = _Sites(unit.bindings).measure(*signature)
        boxes = sum(site["role"] == "boxing" for site in sites)
        result.update(complete=True, assumptions=["closed Java 21 source unit", "standard java.lang types"],
                      byteOffset=position(node)["byteOffset"], count=len(sites), boxing=boxes,
                      unboxing=len(sites) - boxes, evidence=sites)
        if contract is not None:
            result["comparison"] = "over-limit" if len(sites) > contract.maximum else "within-limit"
    except _Unknown as exc:
        result["reasons"] = [str(exc)]
    return result
