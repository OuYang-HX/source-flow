"""Reference identity and optional full-copy requirements for Java primitive arrays."""
from __future__ import annotations

from dataclasses import dataclass

from tree_sitter import Node

from .direct_calls import Unresolved, _require
from .model import children, text
from .object_syntax import unwrap
from .predicates import parts
from .structure import enclosing, position
from .symbols import _modifiers


@dataclass(frozen=True, slots=True)
class IndependentCopy:
    """Bind one return or field assignment to a declaration's name in this tree."""
    file: str
    site: Node
    source: Node


@dataclass(frozen=True, slots=True)
class _Ref:
    """Distinct entry names may alias. A fresh allocation cannot alias an older one."""
    component: str
    site: Node
    fresh: bool = False
    ancestors: frozenset[Node] = frozenset()


_PRIMITIVES = {b"byte", b"short", b"int", b"long", b"char", b"boolean", b"float", b"double"}
_LITERALS = {"decimal_integer_literal", "hex_integer_literal", "binary_integer_literal",
             "octal_integer_literal", "decimal_floating_point_literal", "hex_floating_point_literal",
             "true", "false", "character_literal"}


def _name(node):
    _require(node and node.type == "identifier" and node.end_byte - node.start_byte <= 128,
             "expected a simple array name")
    return text(node)


def _element(hint):
    if hint and hint.end_byte - hint.start_byte <= 8 and hint.text in _PRIMITIVES:
        return hint.text.decode()
    return None


def _component(hint, after=None):
    # In Java brackets can follow either the type or the declarator.
    if hint and hint.type == "array_type":
        if after:
            return None
        after = hint.child_by_field_name("dimensions")
        hint = hint.child_by_field_name("element")
    if after and [c.type for c in parts(after)] == ["[", "]"]:
        return _element(hint)
    return None


def _one(node):
    items = children(node)
    _require(len(items) == 1, "expected one array expression")
    return items[0]


def _literal(node):
    if node.type == "unary_expression":
        terms = parts(node)
        _require(len(terms) == 2 and terms[0].type in {"+", "-"}, "unsupported initializer expression")
        node = terms[1]
    _require(node.type in _LITERALS, "expected a primitive literal")


class _Method:
    """One normal, straight-line prefix. Update slots, never the identity they point at."""

    def __init__(self, flow, file, node, unit):
        ev = flow.ev
        _require(type(file) is str and len(file) <= 1024 and ev.language_of(file) == "java"
                 and unit and unit.lang == "java" and ev.exact_node(file, *node.byte_range) == node
                 and enclosing(node) == unit.node, "expected an in-snapshot Java array site")
        root, method = ev.root_of(file), unit.node
        _require(root and not root.has_error and root.descendant_count <= 4096 and root.end_byte <= 262144
                 and method.descendant_count <= 2048, "array scope limit exceeded")
        flags = _modifiers(method)
        _require(method.type in {"method_declaration", "constructor_declaration"} and "public" in flags
                 and "static" not in flags and not method.child_by_field_name("type_parameters")
                 and method.child_by_field_name("body"), "expected a public instance member")
        cls = method.parent.parent
        _require(cls and cls.type == "class_declaration" and cls.parent == root
                 and not any(cls.child_by_field_name(k) for k in ("type_parameters", "superclass", "interfaces"))
                 and all(item == cls or item.type in {"package_declaration", "import_declaration"}
                         for item in children(root)), "expected a single ordinary class")
        self.ev, self.file, self.cls, self.method = ev, file, cls, method
        self.fields, self.locals, self.types = {}, {}, {}
        self.values, self.inputs = {}, {}
        self.private = set()
        self.evidence = []
        self.remaining = 256
        self.note("site", node)
        self.note("member", method)
        for member in children(method.parent):
            if member.type == "field_declaration":
                modifiers = _modifiers(member)
                for decl in member.children_by_field_name("declarator"):
                    name = decl.child_by_field_name("name")
                    self.declare(self.fields, name, member, decl)
                    initial = decl.child_by_field_name("value")
                    if ((initial and unwrap(initial).type == "null_literal")
                            or (not initial and method.type == "constructor_declaration")):
                        self.values[name] = None
                    if "private" in modifiers and "static" not in modifiers and self.types[name]:
                        self.private.add(name)
            else:
                _require(member.type in {"method_declaration", "constructor_declaration"},
                         "unsupported class member")
        for param in children(method.child_by_field_name("parameters")):
            _require(param.type == "formal_parameter", "expected plain parameters")
            name = param.child_by_field_name("name")
            self.declare(self.locals, name, param, param)
            if self.values[name]:
                self.inputs[name] = self.values[name]

    def note(self, role, node):
        _require(len(self.evidence) < 64, "array evidence limit exceeded")
        self.evidence.append(dict(role=role, file=self.file, **position(node)))

    def declare(self, table, name, statement, decl):
        key = _name(name)
        _require(len(self.values) < 64 and key not in table, "ambiguous binding or array slot limit exceeded")
        component = _component(statement.child_by_field_name("type"), decl.child_by_field_name("dimensions"))
        table[key] = name
        self.types[name] = component
        self.values[name] = _Ref(component, name) if component else None

    def slot(self, ref):
        if ref.type == "identifier":
            key = _name(ref)
            return self.locals.get(key, self.fields.get(key))
        _require(ref.type == "field_access" and ref.child_by_field_name("object").type == "this",
                 "expected a local or own field")
        return self.fields.get(_name(ref.child_by_field_name("field")))

    def length(self, expr, depth):
        _require(expr.type == "field_access" and _name(expr.child_by_field_name("field")) == "length",
                 "expected an array length")
        return self.read(expr.child_by_field_name("object"), depth + 1)

    def standard_arrays(self, receiver):
        # Do not recognize a helper by its method name. Limit lookup to an
        # isolated class and an explicit standard import or qualified name.
        _require(self.ev.files() == (self.file,) and receiver.end_byte - receiver.start_byte <= 32
                 and receiver.text in {b"Arrays", b"java.util.Arrays"}, "unproven copy provider")
        first = "Arrays" if receiver.type == "identifier" else "java"
        _require(first not in self.fields and first not in self.locals
                 and first != _name(self.cls.child_by_field_name("name")), "shadowed copy provider")
        imports = [n for n in children(self.cls.parent) if n.type == "import_declaration"]
        _require(len(imports) <= 1 and all(n.end_byte - n.start_byte <= 64
                 and n.text == b"import java.util.Arrays;" for n in imports)
                 and (first == "java" or imports), "unverified standard array import")
        self.note("standard provider", receiver)

    def copy(self, node, depth):
        receiver = node.child_by_field_name("object")
        _require(receiver and not node.child_by_field_name("type_arguments"), "unsupported array call")
        name = _name(node.child_by_field_name("name"))
        args = children(node.child_by_field_name("arguments"))
        if name == "clone" and not args:
            source = self.read(receiver, depth + 1)
        elif name == "copyOf" and len(args) == 2:
            self.standard_arrays(receiver)
            source = self.read(args[0], depth + 1)
            size = self.length(args[1], depth)
            _require(source.site == size.site, "unproven full array length")
        else:
            raise Unresolved("unproven array operation")
        self.note("copy", node)
        return _Ref(source.component, node, True, source.ancestors | {source.site})

    def allocation(self, node, depth, component=None):
        if node.type == "array_creation_expression":
            component = _element(node.child_by_field_name("type"))
            dims = node.children_by_field_name("dimensions")
            _require(len(dims) == 1, "expected a one-dimensional allocation")
            if dims[0].type == "dimensions_expr":
                length = _one(dims[0])
                if length.type == "field_access":
                    self.length(length, depth)
                else:
                    _require(length.type == "decimal_integer_literal"
                             and length.end_byte - length.start_byte <= 32, "unproven array length")
                    digits = length.text.replace(b"_", b"")
                    _require(digits.isdigit() and int(digits) <= 2**31 - 1, "unproven array length")
            else:
                _require([c.type for c in parts(dims[0])] == ["[", "]"],
                         "expected a single array dimension")
            initial = node.child_by_field_name("value")
        else:
            initial = node
        _require(component, "expected a primitive array allocation")
        if initial:
            _require(initial.type == "array_initializer" and initial.child_count <= 128,
                     "unsupported array initializer")
            for expr in children(initial):
                _literal(expr)
        self.note("allocation", node)
        return _Ref(component, node, True)

    def read(self, node, depth=0):
        self.remaining -= 1
        _require(node and self.remaining >= 0 and depth <= 16, "array expression limit exceeded")
        if node.type == "parenthesized_expression":
            return self.read(_one(node), depth + 1)
        if node.type == "method_invocation":
            return self.copy(node, depth)
        if node.type == "array_creation_expression":
            return self.allocation(node, depth)
        slot = self.slot(node)
        value = self.values.get(slot)
        _require(value, "unknown or unsupported array source")
        self.note("read", node)
        return value

    def local(self, stmt):
        hint = stmt.child_by_field_name("type")
        inferred = hint.type == "type_identifier" and text(hint) == "var"
        for decl in stmt.children_by_field_name("declarator"):
            name, initial = decl.child_by_field_name("name"), decl.child_by_field_name("value")
            self.declare(self.locals, name, stmt, decl)
            kind = self.types[name]
            _require(kind or (inferred and initial and not decl.child_by_field_name("dimensions")),
                     "expected an array local")
            # A declarator is already in scope in its initializer.
            self.values[name] = None
            if initial:
                value = (self.allocation(initial, 0, kind) if initial.type == "array_initializer"
                         else self.read(initial))
                _require(inferred or value.component == kind, "array component mismatch")
                self.types[name] = value.component
                self.values[name] = value
            self.note("local", name)

    def write(self, expr):
        _require(expr.type == "assignment_expression" and expr.child_by_field_name("operator").type == "=",
                 "expected a simple reference assignment")
        lhs = expr.child_by_field_name("left")
        slot = self.slot(lhs)
        component = self.types.get(slot)
        _require(component, "unsupported array target")
        value = self.read(expr.child_by_field_name("right"))
        _require(component == value.component, "array component mismatch")
        self.values[slot] = value
        self.note("write", lhs)
        return slot, value

    def observe(self, node):
        for number, stmt in enumerate(children(self.method.child_by_field_name("body"))):
            _require(number < 64, "array statement limit exceeded")
            if stmt == node and stmt.type == "return_statement":
                component = _component(self.method.child_by_field_name("type"),
                                       self.method.child_by_field_name("dimensions"))
                _require(component, "expected a primitive array return type")
                value = self.read(_one(stmt))
                _require(value.component == component, "unsupported return conversion")
                return None, value
            if stmt.type == "local_variable_declaration":
                self.local(stmt)
            elif stmt.type == "expression_statement":
                expr = _one(stmt)
                slot, value = self.write(expr)
                if expr == node:
                    _require(slot in self.private, "expected a private instance field assignment")
                    return slot, value
            else:
                raise Unresolved("unsupported prior statement or control transfer")
        raise Unresolved("site outside the straight-line method prefix")

    def source(self, node, field, value, contract):
        # Returns use the field's current reference. Stores use the parameter's
        # original entry reference even after a parameter has been reassigned.
        available = self.inputs if field else {n: self.values[n] for n in self.private}
        candidates = [n for n in available if self.types[n] == value.component]
        if contract is None:
            _require(len(candidates) == 1, "expected one matching array source")
            selected = candidates[0]
        else:
            _require(type(contract) is IndependentCopy and type(contract.file) is str
                     and contract.file == self.file and isinstance(contract.site, Node)
                     and contract.site == node and isinstance(contract.source, Node)
                     and contract.source in candidates, "invalid or stale array requirement")
            selected = contract.source
        _require(available[selected], "unproven array reference")
        self.note("parameter" if field else "field", selected)
        return selected, available[selected]


def describe(flow, file: str, node: Node, unit, *, contract=None) -> dict:
    """Observe the selected reference. Ownership policy requires an explicit source."""
    mode = {"return_statement": "return", "assignment_expression": "store"}
    direction = mode.get(node.type, "unknown") if isinstance(node, Node) else "unknown"
    result = dict(kind="array-ownership", direction=direction, identity="unknown", copy="unproven",
                  complete=False, assumptions=[], evidence=[])
    if isinstance(node, Node):
        result.update(position(node))
    if contract is not None:
        result["verdict"] = "unknown"
    try:
        _require(direction != "unknown", "expected a return statement or assignment expression")
        method = _Method(flow, file, node, unit)
        field, observed = method.observe(node)
        selected, source = method.source(node, field, observed, contract)
        if field:
            method.note("field", field)
            result["parameter"] = dict(file=file, **position(selected))
        result["field"] = dict(file=file, **position(field or selected))
        result["evidence"] = method.evidence
        result["assumptions"] = ["valid Java and normal evaluation", "non-null array references",
                                 "no external modification of observed arrays or fields"]
        if any(e["role"] == "standard provider" for e in method.evidence):
            result["assumptions"].append("standard java.util.Arrays")
        if source.site == observed.site:
            result.update(identity="same", copy="not-independent")
        else:
            _require(source.fresh or observed.fresh, "entry references may alias")
            result["identity"] = "distinct"
            if source.site in observed.ancestors:
                result["copy"] = "proven"
        if contract is not None:
            _require(result["copy"] != "unproven", "distinct storage without full-copy evidence")
            result["verdict"] = "shared" if result["identity"] == "same" else "satisfied"
        return dict(result, complete=True, reasons=[])
    except Unresolved as exc:
        reason = str(exc)
    except (ValueError, RecursionError, OverflowError):
        reason = "unsupported array structure"
    return dict(result, reasons=[reason])
