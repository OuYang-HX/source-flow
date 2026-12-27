"""Lexical ES module references. Only the supplied parse trees are visible."""
from __future__ import annotations

from collections import ChainMap
from dataclasses import dataclass, field
from typing import Callable

from tree_sitter import Node

from .model import Value, cache_arg, children, step, unknown
from .snapshot import Memo, Paths

WRITES = {"assignment_expression", "augmented_assignment_expression",
           "update_expression", "for_in_statement"}
_SUFFIXES = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx", ".ets", ".arkts")
_WRAPPERS = {"function_declaration", "function_expression", "arrow_function"}
_UNRESOLVED = unknown("unresolved ES module binding")
_AMBIGUOUS = unknown("ambiguous ES module binding")


def _name(node: Node) -> str:
    return node.text.decode()


def _token(node: Node, token: str) -> bool:
    return any(c.type == token for c in node.children)


def _put(mapping: dict, key: str, value) -> None:
    mapping[key] = _AMBIGUOUS if key in mapping else value


def signature(n: Node) -> tuple[tuple[str, ...], Node] | None:
    """Only synchronous single-expression functions with plain parameters."""
    if (_token(n, "async") or n.child_by_field_name("type_parameters")
            or (n.type == "function_expression" and n.child_by_field_name("name"))):
        return None
    params = n.child_by_field_name("parameters")
    nodes = children(params) if params else [n.child_by_field_name("parameter")]
    names = []
    for param in nodes:
        if param and param.type == "required_parameter" and not param.child_by_field_name("value"):
            param = param.child_by_field_name("pattern")
        if not param or param.type != "identifier" or _name(param) in names:
            return None
        names.append(_name(param))
    body = n.child_by_field_name("body")
    if body and body.type == "statement_block":
        stmts = children(body)
        if len(stmts) != 1 or stmts[0].type != "return_statement":
            return None
        parts = children(stmts[0])
        body = parts[0] if len(parts) == 1 else None
    if body is None:
        return None
    return tuple(names), body


@dataclass(frozen=True, slots=True)
class Reference:
    # A local definition carries a node. A named import carries an export name.
    # A namespace import carries neither and can only be read via a member.
    graph: Modules
    file: str
    node: Node | None = None
    export: str | None = None

    def member(self, name: str) -> Reference | None:
        if self.node is None and self.export is None:
            return Reference(self.graph, self.file, export=name)
        return None

    def read(self, args: tuple[Value, ...] | None = None) -> Value:
        key = (self, tuple(map(cache_arg, args))) if args else None
        return self.graph.memo.resolve((self, args), lambda: self.graph.resolve(self, args), cache_key=key)


@dataclass(slots=True)
class Module:
    scope: dict[str, Reference | Value] = field(default_factory=dict)
    exports: dict[str, str | Value | Reference] = field(default_factory=dict)
    functions: dict[Node, Reference] = field(default_factory=dict)
    signatures: dict[Node, tuple[tuple[str, ...], Node]] = field(default_factory=dict)
    imports: set[str] = field(default_factory=set)


class Modules:
    def __init__(self, files: dict[str, Node], languages: dict[str, str], evaluate: Callable,
                 writes: Callable):
        self.paths = Paths(languages)
        self.memo = Memo()
        self.modules = {}
        self.evaluate = evaluate
        for file, root in files.items():
            if root.has_error:
                continue
            mod = Module()
            self.modules[file] = mod
            # Do not fold reassignable functions or escaped shadowing names.
            touched = set()
            stack = [root]
            while stack:
                n = stack.pop()
                kind = n.type
                if (kind in {"identifier", "type_identifier", "shorthand_property_identifier_pattern"}
                        and (b"\\" in (raw := n.text) or raw == b"eval")):
                    break
                if kind in WRITES:
                    touched.update(writes(n))
                if n.named_child_count:
                    stack.extend(children(n))
            else:
                for stmt in children(root):
                    self._statement(file, mod, stmt, touched)
                # Duplicate names or signatures invalidate direct local calls too.
                mod.functions = {ref.node: ref for ref in mod.scope.values()
                                 if isinstance(ref, Reference) and ref.node in mod.signatures}

    def _module(self, file: str, stmt: Node) -> str | None:
        source = stmt.child_by_field_name("source")
        if not source or source.type != "string":
            return None
        path = _name(source)[1:-1]
        if not path.startswith(("./", "../")) or any(c in path for c in "\\?#"):
            return None
        candidates = [path]
        if not path.endswith(_SUFFIXES):
            candidates += [base + suffix for base in (path, path + "/index") for suffix in _SUFFIXES]
        return self.paths.select(file, candidates)

    def _import(self, file: str, mod: Module, stmt: Node) -> None:
        if _token(stmt, "type"):
            return
        source = self._module(file, stmt)
        clause = next((c for c in children(stmt) if c.type == "import_clause"), None)
        if not clause:
            return

        def bind(local: Node, name: str | None) -> None:
            mod.imports.add(_name(local))
            ref = Reference(self, source, export=name) if source else _UNRESOLVED
            _put(mod.scope, _name(local), ref)

        for item in children(clause):
            if item.type == "identifier":
                bind(item, "default")
            elif item.type == "namespace_import":
                bind(children(item)[0], None)
            elif item.type == "named_imports":
                for spec in children(item):
                    if _token(spec, "type"):
                        continue
                    name = spec.child_by_field_name("name")
                    if name and name.type == "identifier":
                        bind(spec.child_by_field_name("alias") or name, _name(name))

    def _definition(self, file: str, mod: Module, node: Node | None) -> Reference | Value:
        if node is None:
            return _UNRESOLVED
        if node.type in _WRAPPERS:
            sig = signature(node)
            if sig is None:
                return unknown("unsupported function signature or body")
            mod.signatures[node] = sig
        return Reference(self, file, node=node)

    def _statement(self, file: str, mod: Module, stmt: Node, touched: set[str]) -> None:
        if stmt.type == "import_statement":
            self._import(file, mod, stmt)
            return
        exported = stmt.type == "export_statement"
        default = exported and _token(stmt, "default")
        decl = stmt.child_by_field_name("declaration") if exported else stmt
        if decl is None:
            value = stmt.child_by_field_name("value")
            if default and value is not None:
                ref = _name(value) if value.type == "identifier" else self._definition(file, mod, value)
                _put(mod.exports, "default", ref)
            elif not _token(stmt, "type") and not stmt.child_by_field_name("source"):
                for clause in children(stmt):
                    if clause.type == "export_clause":
                        for spec in children(clause):
                            name = spec.child_by_field_name("name")
                            if name and name.type == "identifier" and not _token(spec, "type"):
                                alias = spec.child_by_field_name("alias") or name
                                _put(mod.exports, _name(alias), _name(name))
            return

        def add(key: str, value: Node | None) -> None:
            # Immutable module constants are unaffected by writes to a
            # same-named local. A declared function itself is reassignable.
            mutable = value is not None and value.type == "function_declaration"
            ref = _UNRESOLVED if mutable and key in touched else self._definition(file, mod, value)
            _put(mod.scope, key, ref)
            if exported:
                _put(mod.exports, "default" if default else key, key)

        if decl.type in {"lexical_declaration", "variable_declaration"}:
            const = _token(decl, "const")
            for item in children(decl):
                if item.type == "variable_declarator":
                    name = item.child_by_field_name("name")
                    if name and name.type == "identifier":
                        add(_name(name), item.child_by_field_name("value") if const else None)
        elif name := decl.child_by_field_name("name"):
            add(_name(name), decl if decl.type == "function_declaration" else None)

    def resolve(self, ref: Reference, args: tuple[Value, ...] | None) -> Value:
        mod = self.modules.get(ref.file)
        if mod is None:
            return _UNRESOLVED
        if ref.node is None:
            target = mod.exports.get(ref.export, _UNRESOLVED)
            if isinstance(target, str):
                target = mod.scope.get(target, _UNRESOLVED)
            return target.read(args) if isinstance(target, Reference) else target
        if args is None:
            if ref.node.type in _WRAPPERS:
                return unknown("function is not a string")
            return step("field", ref.node.parent, self.evaluate(ref.node, mod.scope))
        sig = mod.signatures.get(ref.node)
        if sig is None or len(args) != len(sig[0]):
            return unknown("unsupported or ambiguous function call")
        names, expr = sig
        # Resolve free names in the declaration's module, never the caller.
        local = dict(zip(names, args, strict=True))
        if ref.node.type != "arrow_function":
            local.setdefault("arguments", _UNRESOLVED)
        return step("return", expr, self.evaluate(expr, ChainMap(local, mod.scope)))
