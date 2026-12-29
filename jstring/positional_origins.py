"""OriginContract projection for simple Go package and Rust module functions."""
from __future__ import annotations

from tree_sitter import Node

from .argument_origins import _Call, _check_site, _verdict
from .arguments import _DECIMAL, _at, _atom, _declared, _fits, _integer
from .direct_calls import Unresolved, _require, arguments, parameters
from .go_scope import directory, package_of
from .model import children
from .structure import enclosing, position
from .type_facts import _Inference, _PRIMITIVES
from .typed_calls import TypedCalls


_METHODS = {"go": "function_declaration", "rust": "function_item"}
_LABELS = {"go": "Go", "rust": "Rust"}
_BODY = {
    "block", "statement_list", "expression_statement", "empty_statement", "return_statement",
    "return_expression", "if_expression", "if_statement", "else_clause", "identifier",
    "expression_list", "assignment_statement", "assignment_expression", "var_declaration",
    "var_spec", "short_var_declaration", "let_declaration", "mutable_specifier", "type_identifier",
    "primitive_type", "parenthesized_expression", "call_expression", "argument_list", "arguments",
    "int_literal", "integer_literal", "true", "false", "boolean_literal", "binary_expression",
}


def _scope(ev, file, lang):
    files = ev.files()
    _require(0 < len(files) <= (8 if lang == "go" else 1) and file in files,
             "expected a small supplied package or a single Rust module")
    package, size = None, 0
    for path in files:
        tree = ev.root_of(path)
        _require(len(path) <= 1024 and ev.language_of(path) == lang and tree and not tree.has_error
                 and tree.end_byte <= 262144, "unsupported source or parse error")
        size += tree.descendant_count
        _require(size <= 8192, "argument package limit exceeded")
        nodes = children(tree)
        if lang == "go":
            name = package_of(nodes)
            _require(name and directory(path) == directory(file) and (package is None or package == name)
                     and b"//go:" not in tree.text and b"// +build" not in tree.text,
                     "expected an ordinary supplied Go package")
            package = name
            nodes = nodes[1:]
        _require(all(n.type == _METHODS[lang] for n in nodes), "expected only ordinary function declarations")


def _standalone(call, body):
    """Select a whole call statement, return or final Rust expression."""
    for _ in range(10):
        parent = call.parent
        if parent == body or parent and parent.type == "statement_list" and parent.parent == body:
            return
        _require(parent and parent.type in {"expression_statement", "return_statement", "return_expression",
                                           "expression_list", "parenthesized_expression"}
                 and children(parent) == [call], "expected a standalone top-level call")
        call = parent
    raise Unresolved("excessive call nesting")


def _caller(body, call):
    stack = [body]
    while stack:
        node = stack.pop()
        _require(node.type in _BODY, "unsupported storage, control or expression in caller")
        if node.type == "call_expression":
            _require(node == call, "other calls in origin scope")
        elif node.type == "assignment_expression":
            left = node.child_by_field_name("left")
            _require(node.parent.type == "expression_statement" and left and left.type == "identifier"
                     and not (call.start_byte <= node.start_byte < call.end_byte),
                     "expected a direct scalar write outside the arguments")
        elif node.type in {"assignment_statement", "short_var_declaration"}:
            left, right = (children(node.child_by_field_name(k)) for k in ("left", "right"))
            _require(len(left) == len(right) == 1 and left[0].type == "identifier"
                     and (node.type == "short_var_declaration" or node.child_by_field_name("operator").type == "="),
                     "expected one simple write")
        elif node.type == "identifier":
            _require(node.end_byte - node.start_byte <= 256 and node.text.isascii()
                     and not node.text.startswith(b"r#"), "unsupported local spelling")
        stack.extend(children(node))


def _scalar(query, file, decl, lang):
    token = _declared(query, file, decl, lang)
    _require(token == "bool" or _fits(lang, token, 0), "expected a primitive integer or boolean")
    return token


class _Positional(_Call):
    """Share the Java front end's contract validation and per-argument row construction."""

    def __init__(self, flow, file, call, unit):
        ev, resolver = flow.ev, flow.resolver
        lang = getattr(unit, "lang", None)
        _require(lang in _METHODS and isinstance(resolver, TypedCalls) and resolver.ev is ev
                 and type(file) is str and len(file) <= 1024 and ev.language_of(file) == lang
                 and unit.node.type == _METHODS[lang] and isinstance(call, Node)
                 and ev.exact_node(file, *call.byte_range) == call and enclosing(call) == unit.node,
                 "expected an in-snapshot Go or Rust function call")
        _scope(ev, file, lang)
        _require(unit.node.descendant_count <= 2048 and call.descendant_count <= 256,
                 "argument scope limit exceeded")
        body = unit.node.child_by_field_name("body")
        _standalone(call, body)
        _caller(body, call)
        actual = arguments(call, lang)
        _require(0 < len(actual) <= 16, "expected one to sixteen positional arguments")
        resolved = resolver.resolve(file, call)
        _require(resolved.unit.type == _METHODS[lang] and resolved.unit.parent == ev.root_of(resolved.file)
                 and resolved.arguments == actual and resolved.params == parameters(resolved.unit, lang),
                 "ambiguous function or parameters")
        self.caller = parameters(unit.node, lang)
        _require(len(self.caller) <= 16 and not unit.bindings.issues, "unsupported caller bindings")
        self.graph = unit.data_slice
        _require(not self.graph.reasons and unit.ir.bindings is unit.bindings and len(unit.ir.slots) <= 64
                 and all(n in unit.ir.slots for n in self.caller), "incomplete or excessive local slice")
        _check_site(unit, call)
        self.ev, self.file, self.lang, self.call, self.unit = ev, file, lang, call, unit
        self.target_file, self.target = resolved.file, resolved.unit.child_by_field_name("name")
        self.params, self.args = resolved.params, actual
        self.type_view = resolver.types
        query = _Inference(self.type_view)
        self.expected_types = tuple(_scalar(query, resolved.file, n, lang) for n in self.params)
        self.types = {}
        seen = set()
        for decl in sorted(unit.ir.slots, key=lambda n: n.start_byte):
            _require(decl.text not in seen and decl.text not in {b"_", b"true", b"false"}
                     and decl.text.decode() not in _PRIMITIVES[lang], "ambiguous or shadowed local name")
            seen.add(decl.text)
            if decl.parent.child_by_field_name("type"):
                self.types[decl] = _scalar(query, file, decl, lang)
            else:
                self.types[decl] = self._copy_type(decl)

    def _copy_type(self, decl):
        """Only infer a new local's type from an earlier plain scalar binding."""
        if decl.parent.type == "expression_list":
            assignment = decl.parent.parent
            _require(assignment.type == "short_var_declaration", "expected a simple Go declaration")
            value, = children(assignment.child_by_field_name("right"))
        else:
            _require(decl.parent.type == "let_declaration", "expected a direct Rust local")
            value = decl.parent.child_by_field_name("value")
        _require(value and _atom(value).type == "identifier", "unproven inferred scalar storage")
        source = self.unit.bindings.declaration(_atom(value))
        _require(source in self.types, "unsupported or shadowed initializer")
        return self.types[source]

    def literal(self, atom, token):
        if token == "bool":
            _require(atom.type in {"true", "false", "boolean_literal"} and atom.text in {b"true", b"false"},
                     "expected a fixed boolean")
            if self.lang == "go":
                self.type_view._go_builtin(self.file, atom.text.decode())
        else:
            _require(atom.type == _DECIMAL[self.lang] and _fits(self.lang, token, _integer(atom, self.lang)),
                     "expected a representable unsuffixed integer")

    def reference(self, source, token):
        if source in self.caller:
            _require(self.types[source] == token, "entry role type mismatch")
            return
        _require(self.ev.exact_node(self.file, *source.byte_range) == source, "unrelated fixed source")
        self.literal(source, token)
        for arg, hint in zip(self.args, self.expected_types, strict=True):
            if source == _atom(arg):
                _require(token == hint, "fixed role type mismatch")
                return
        for index, value in self.graph.rhs.items():
            if source == _atom(value) and value.end_byte <= self.call.start_byte:
                definition = self.graph.reaching.defs[index]
                decl = self.unit.bindings.declaration(self.graph.reaching.def_nodes[index])
                _require(definition["reachable"] and definition["kind"] == "assignment"
                         and self.types.get(decl) == token, "unverified fixed source")
                return
        raise Unresolved("unrelated fixed source")

    def trace(self, expr, token):
        """Walk the existing read/write slice. A join requires identical source nodes."""
        graph, reaching = self.graph, self.graph.reaching
        pending = [expr]
        seen, sources, path = set(), set(), []
        links = 0
        while pending:
            value = _atom(pending.pop())
            if value in seen:
                continue
            seen.add(value)
            if value.type != "identifier":
                self.literal(value, token)
                path.append(dict(role="fixed", **_at(self.file, value)))
                sources.add(value)
                continue
            ids = graph.index.get(value, ())
            decl = self.unit.bindings.declaration(value)
            _require(len(ids) == 1 and self.types.get(decl) == token, "unresolved or converted read")
            read = reaching.uses[ids[0]]
            indices = read["definitions"]
            links += len(indices)
            _require(not read["mayBeUnassigned"] and 0 < len(indices) <= 16 and links <= 128,
                     "missing or excessive reaching writes")
            path.append(dict(role="read", **_at(self.file, value)))
            for index in indices:
                row, write = reaching.defs[index], reaching.def_nodes[index]
                _require(row["reachable"] and self.unit.bindings.declaration(write) == decl,
                         "inconsistent reaching declaration")
                if write in seen:
                    continue
                seen.add(write)
                if row["kind"] == "parameter":
                    _require(write in self.caller, "unrecognized entry parameter")
                    sources.add(write)
                    path.append(dict(role="parameter", **_at(self.file, write)))
                else:
                    rhs = graph.rhs.get(index)
                    _require(row["kind"] == "assignment" and rhs and rhs.end_byte <= value.start_byte,
                             "non-copy or overlapping update")
                    path.append(dict(role="write", **_at(self.file, write)))
                    pending.append(rhs)
            _require(len(path) <= 64, "source evidence limit exceeded")
        _require(len(sources) == 1 and len(path) <= 64, "different or missing argument sources")
        return next(iter(sources)), path


def describe(flow, file: str, node: Node, unit, *, contract=None) -> dict:
    """Trace positional sources without inferring intended roles from names."""
    result = dict(kind="argument-origins", complete=False, arguments=[], caller=None, target=None,
                  call=None, assumptions=[])
    if isinstance(node, Node) and type(file) is str and len(file) <= 1024:
        result.update(call=_at(file, node), **position(node))
    if contract is not None:
        result["verdict"] = "unknown"
    try:
        call = _Positional(flow, file, node, unit)
        expected = call.contract(contract) if contract is not None else None
        rows, actual = call.rows(expected)
        if call.target_file != file:
            for row, param in zip(rows, call.params, strict=True):
                row["parameter"] = _at(call.target_file, param)
        reasons = list(dict.fromkeys(reason for row in rows for reason in row["reasons"]))
        result.update(complete=not reasons, reasons=reasons, arguments=rows, target=_at(call.target_file, call.target),
                      caller=_at(file, unit.node.child_by_field_name("name")),
                      assumptions=[f"valid {_LABELS[call.lang]} in the supplied scope",
                                   "normal evaluation of the selected call arguments"])
        if not reasons and expected is not None:
            result["verdict"] = _verdict(actual, expected)
        return result
    except Unresolved as exc:
        reason = str(exc)
    except (ValueError, RecursionError, OverflowError):
        reason = "unsupported positional argument context"
    return dict(result, reasons=[reason])
