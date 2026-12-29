"""Exact source roles for calls between plain scalar C functions.

This front end consumes a local data slice. It never assumes an evaluation
order among arguments or interprets integer widths of the host machine.
"""
from __future__ import annotations

from tree_sitter import Node

from .argument_origins import OriginContract, _check_site, _standalone, _verdict
from .arguments import _at, _atom
from .direct_calls import DirectCalls, Unresolved, _c_function, _require, arguments, parameters
from .model import children
from .structure import enclosing, position


_BODY = {
    "compound_statement", "expression_statement", "return_statement", "if_statement", "else_clause",
    "declaration", "init_declarator", "identifier", "assignment_expression", "type_qualifier",
    "primitive_type", "sized_type_specifier", "type_identifier", "type_descriptor", "number_literal",
    "argument_list", "call_expression", "parenthesized_expression", "cast_expression",
    "conditional_expression", "binary_expression", "unary_expression",
}
_PRIMITIVES = {
    b"int", b"char", b"signed char", b"unsigned char", b"unsigned int", b"_Bool",
    b"long int", b"long long int", b"short int", b"unsigned short int", b"unsigned long int",
    b"unsigned long long int", b"float", b"double", b"long double",
}


def _token(hint):
    _require(hint and hint.end_byte - hint.start_byte <= 32
             and hint.type in {"primitive_type", "sized_type_specifier", "type_identifier"},
             "expected an explicit scalar type")
    name = b" ".join(hint.text.split())
    if name == b"signed" or name == b"signed int":
        return b"int"
    if name.startswith(b"signed ") and name != b"signed char":
        name = name[7:]
    if name == b"unsigned" or name.endswith((b"short", b"long")):
        name += b" int"
    _require(name in _PRIMITIVES, "unsupported scalar type")
    return name


def _signature(method):
    signature = method.child_by_field_name("declarator")
    hint = method.child_by_field_name("type")
    name = signature.child_by_field_name("declarator") if signature else None
    formals = signature.child_by_field_name("parameters") if signature else None
    _require(signature and signature.type == "function_declarator" and hint
             and name and name.type == "identifier" and formals and children(formals)
             and children(signature) == [name, formals]
             and all(c in {signature, hint, method.child_by_field_name("body")}
                     or c.type == "storage_class_specifier" and c.text in {b"static", b"extern"}
                     for c in children(method)), "expected a simple function definition")
    if hint.text != b"void":
        _token(hint)
    params = parameters(method, "c")
    _require(len(params) <= 16
             and all(p.parent.type == "parameter_declaration"
                     and p.parent.child_by_field_name("declarator") == p for p in params),
             "expected a prototype with direct scalar parameters")
    return params


def _storage(name):
    parent = name.parent
    decl = parent.parent if parent.type == "init_declarator" else parent
    _require(decl.type in {"declaration", "parameter_declaration"} and all(
        item.type in {"identifier", "init_declarator", "primitive_type", "type_identifier",
                      "sized_type_specifier"} or item.type == "type_qualifier" and item.text == b"const"
        for item in children(decl)), "unsupported scalar storage")
    return _token(decl.child_by_field_name("type"))


def _body(method, call):
    stack = [method.child_by_field_name("body")]
    while stack:
        node = stack.pop()
        _require(node.type in _BODY, "unsupported statement or storage in scalar caller")
        if node.type == "call_expression":
            _require(node == call, "another call in the scalar caller")
        elif node.type == "assignment_expression":
            _require(node.parent.type == "expression_statement"
                     and node.child_by_field_name("left").type == "identifier"
                     and node.child_by_field_name("operator").type == "=", "unsupported nested write")
        elif node.type == "type_qualifier":
            _require(node.text == b"const", "unsupported type qualifier")
        stack.extend(children(node))


def _literal(node, token):
    _require(token == b"int" and node.type == "number_literal" and node.end_byte - node.start_byte <= 5,
             "expected a portable int literal")
    raw = node.text
    _require(raw.isdigit() and (raw == b"0" or raw[:1] != b"0") and int(raw) <= 32767,
             "unproven literal type")


class _ScalarCall:
    def __init__(self, flow, file, call, unit):
        ev, resolver = flow.ev, flow.resolver
        _require(isinstance(resolver, DirectCalls) and resolver.ev is ev and type(file) is str
                 and len(file) <= 1024 and ev.language_of(file) == "c" and ev.files() == (file,)
                 and unit and unit.lang == "c" and unit.node.type == "function_definition"
                 and isinstance(call, Node) and ev.exact_node(file, *call.byte_range) == call
                 and enclosing(call) == unit.node, "expected an in-snapshot C call")
        root = ev.root_of(file)
        _require(root and not root.has_error and root.end_byte <= 262144 and root.descendant_count <= 4096
                 and unit.node.descendant_count <= 2048 and call.descendant_count <= 256,
                 "scalar caller scope limit exceeded")
        raw = root.text
        _require(all(n.type == "function_definition" for n in children(root))
                 and not any(t in raw for t in (b"#", b"%:", b"??", b"\\")),
                 "unsupported translation unit or preprocessing")
        _standalone(call, unit.node)
        args = arguments(call, "c")
        _require(0 < len(args) <= 16, "expected one to sixteen arguments")
        _body(unit.node, call)
        self.caller = _signature(unit.node)
        target = resolver.resolve(file, call)
        _require(target.file == file and target.unit.parent == root and target.unit.end_byte <= unit.node.start_byte
                 and target.params == _signature(target.unit) and target.arguments == args,
                 "expected a preceding unambiguous definition")
        self.ev, self.file, self.call, self.unit = ev, file, call, unit
        self.args, self.params = args, target.params
        self.target = _c_function(target.unit)
        self.graph = unit.data_slice
        _require(not self.graph.reasons and not unit.bindings.issues, "incomplete local data slice")
        _check_site(unit, call)
        self.reaching = unit.reaching
        slots = tuple(unit.ir.slots)
        _require(len(slots) <= 64 and all(p in slots for p in self.caller), "scalar binding limit exceeded")
        self.types = {decl: _storage(decl) for decl in (*slots, *self.params)}

    def fixed(self, source, token):
        _require(self.ev.exact_node(self.file, *source.byte_range) == source,
                 "unrelated fixed source")
        _literal(source, token)
        outer = source
        for _ in range(8):
            if not outer.parent or outer.parent.type != "parenthesized_expression":
                break
            outer = outer.parent
        if outer in self.args:
            return
        for index, value in self.graph.rhs.items():
            if value == outer and value.end_byte <= self.call.start_byte:
                row = self.reaching.defs[index]
                decl = self.unit.bindings.declaration(self.reaching.def_nodes[index])
                _require(row["reachable"] and row["kind"] == "assignment" and self.types.get(decl) == token,
                         "unverified fixed source")
                return
        raise Unresolved("unrelated fixed source")

    def contract(self, rule):
        _require(type(rule) is OriginContract and type(rule.file) is str and rule.file == self.file
                 and isinstance(rule.call, Node) and rule.call == self.call
                 and isinstance(rule.target, Node) and rule.target == self.target
                 and type(rule.pairs) is tuple and len(rule.pairs) == len(self.params),
                 "invalid or stale argument contract")
        roles = {}
        for pair in rule.pairs:
            _require(type(pair) is tuple and len(pair) == 2 and all(isinstance(n, Node) for n in pair),
                     "invalid role pair")
            param, source = pair
            _require(param in self.params and param not in roles, "invalid target parameter")
            if source in self.caller:
                _require(self.types[source] == self.types[param], "entry role type mismatch")
            else:
                self.fixed(source, self.types[param])
            roles[param] = source
        return tuple(roles[p] for p in self.params)

    def trace(self, expr, token):
        """Require the entire use/definition closure to consist of type-preserving copies."""
        atom = _atom(expr)
        if atom.type == "number_literal":
            _literal(atom, token)
            return atom, [dict(role="fixed", **_at(self.file, atom))]
        _require(atom.type == "identifier", "expected a direct scalar copy")
        graph = self.graph.describe(atom)
        _require(graph["complete"] and len(graph["roots"]) == 1 and not graph["unassignedUses"],
                 "unproven input read")
        _require(len(graph["definitions"]) + len(graph["uses"]) <= 64 and graph["links"] <= 128,
                 "source slice limit exceeded")
        path, origins = [], set()
        for row in graph["uses"]:
            read = self.reaching.use_nodes[row["id"]]
            decl = self.unit.bindings.declaration(read)
            _require(self.types.get(decl) == token and row["definitions"], "missing or converted input")
            path.append(dict(role="read", **_at(self.file, read)))
        for row in graph["definitions"]:
            index = row["id"]
            write = self.reaching.def_nodes[index]
            decl = self.unit.bindings.declaration(write)
            _require(row["reachable"] and self.types.get(decl) == token, "unproven copy storage")
            if row["kind"] == "parameter":
                _require(write in self.caller, "unrecognized entry")
                origins.add(write)
                path.append(dict(role="parameter", **_at(self.file, write)))
                continue
            rhs = self.graph.rhs.get(index)
            _require(row["kind"] == "assignment" and rhs and row["uses"]
                     and all(rhs.end_byte <= self.reaching.use_nodes[i].start_byte for i in row["uses"]),
                     "expected a preceding direct assignment")
            path.append(dict(role="write", **_at(self.file, write)))
            value = _atom(rhs)
            inputs = row["inputUses"]
            if value.type == "identifier":
                _require(len(inputs) == 1 and self.reaching.use_nodes[inputs[0]] == value, "unbound copy")
            else:
                _literal(value, token)
                _require(not inputs, "nonconstant source")
                path.append(dict(role="fixed", **_at(self.file, value)))
                origins.add(value)
        _require(len(origins) == 1, "different or missing reaching sources")
        _require(len(path) <= 64, "source evidence limit exceeded")
        return next(iter(origins)), path

    def compare(self, result, expected):
        actual = []
        for i, (param, arg) in enumerate(zip(self.params, self.args, strict=True)):
            row = dict(index=i, argument=_at(self.file, arg), parameter=_at(self.file, param))
            try:
                source, path = self.trace(arg, self.types[param])
                row.update(complete=True, reasons=[], origin=_at(self.file, source), path=path)
            except Unresolved as exc:
                source = None
                row.update(complete=False, reasons=[str(exc)], origin=None, path=[])
            if expected is not None:
                row.update(expected=_at(self.file, expected[i]),
                           matches=None if source is None else source == expected[i])
            result["arguments"].append(row)
            actual.append(source)
        reasons = list(dict.fromkeys(r for row in result["arguments"] for r in row["reasons"]))
        result.update(complete=not reasons, reasons=reasons, target=_at(self.file, self.target),
                      caller=_at(self.file, _c_function(self.unit.node)),
                      assumptions=["valid C11 with no external preprocessing changes",
                                   "defined evaluation of the selected call arguments"])
        if expected is not None and not reasons:
            result["verdict"] = _verdict(tuple(actual), expected)
        return result


def describe(flow, file: str, node: Node, unit, *, contract=None) -> dict:
    """Return source positions and, only on request, compare them with declared roles."""
    result = dict(kind="argument-origins", complete=False, arguments=[], caller=None,
                  target=None, call=None, assumptions=[])
    if isinstance(node, Node) and type(file) is str and len(file) <= 1024:
        result.update(call=_at(file, node), **position(node))
    if contract is not None:
        result["verdict"] = "unknown"
    try:
        call = _ScalarCall(flow, file, node, unit)
        expected = call.contract(contract) if contract is not None else None
        return call.compare(result, expected)
    except Unresolved as exc:
        reason = str(exc)
    except (ValueError, OverflowError, RecursionError):
        reason = "unsupported argument source context"
    return dict(result, reasons=[reason], arguments=[])
