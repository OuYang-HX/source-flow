"""Restricted, file-local imports and declarations for the native adapter.

Only a unique definition with an explicit string signature can be used.
Unsupported overloads deliberately occupy their name in the index.
"""
from __future__ import annotations

from dataclasses import dataclass
from os.path import basename
from unicodedata import normalize

from tree_sitter import Node

from .model import children, text
from .go_scope import directory as go_directory, package_of
from .snapshot import Paths


@dataclass(frozen=True)
class Item:
    file: str
    expr: Node
    params: tuple[str, ...] | None = None
    public: bool = False


def name(node: Node, language: str) -> str:
    raw = node.text.decode()
    return normalize("NFC", raw.removeprefix("r#")) if language == "rust" else raw


def _put(table, key, value):
    table[key] = None if key in table else value


def _type(node, field="type"):
    ty = node.child_by_field_name(field)
    return text(ty) if ty else ""


def _only(node):
    parts = children(node) if node else []
    return parts[0] if len(parts) == 1 else None


def _visible(node):
    return any(text(p) in {"pub", "pub(crate)", "pub(super)"}
               for p in children(node) if p.type == "visibility_modifier")


def _qualifiers(n):
    return {text(p) for p in children(n) if p.type == "type_qualifier"}


def _c_unit(nodes):
    """Accept only an entire #ifndef NAME / #define NAME / #endif envelope."""
    guard = None
    if len(nodes) == 1 and nodes[0].type == "preproc_ifdef":
        wrapped = nodes[0]
        body = children(wrapped)
        if (wrapped.children[0].type != "#ifndef" or len(body) < 2
                or body[1].type != "preproc_def" or wrapped.child_by_field_name("alternative")
                or body[1].child_by_field_name("value") or not _only(body[1])
                or _only(body[1]).text != body[0].text):
            return None, None
        guard, nodes = text(body[0]), body[2:]
    for node in nodes:
        if node.type == "preproc_include" or (node.type == "preproc_call" and text(node).strip() == "#pragma once"):
            continue
        if node.type.startswith("preproc_"):
            return None, None
        if b"#" in node.text:
            pending = [node]
            while pending:
                part = pending.pop()
                if part.type.startswith("preproc_"):
                    return None, None
                pending.extend(children(part))
    return nodes, guard


def _rust_str(t):
    return t in ("&str", "&'static str")


def _function(file, lang, node, declarator):
    if node.child_by_field_name("type_parameters"):
        return None
    params = []
    scope = declarator if lang in {"c", "cpp"} else node
    param_list = scope.child_by_field_name("parameters")
    if not param_list or any(x.type == "..." for x in param_list.children):
        return None
    for param in children(param_list):
        if lang == "go":
            names = param.children_by_field_name("name")
            if param.type != "parameter_declaration" or not names or _type(param) != "string":
                return None
            params.extend(name(n, lang) for n in names)
            continue
        if lang == "rust":
            if param.type != "parameter" or not _rust_str(_type(param)):
                return None
            ident = param.child_by_field_name("pattern")
        else:
            if param.type != "parameter_declaration":
                return None
            ident = param.child_by_field_name("declarator")
            if _type(param) == "void" and not ident and len(children(param_list)) == 1:
                continue
            if not ident:
                return None
            if _type(param) == "char" and "const" in _qualifiers(param) and ident.type == "pointer_declarator":
                ident = ident.child_by_field_name("declarator")
            elif _type(param) == "std::string" and lang == "cpp":
                if ident.type == "reference_declarator" and "const" in _qualifiers(param):
                    ident = _only(ident)
            else:
                return None
        if not ident or ident.type != "identifier":
            return None
        params.append(name(ident, lang))
    if len(params) != len(set(params)):
        return None

    body = _only(node.child_by_field_name("body"))
    if lang == "go":
        if _type(node, "result") != "string":
            return None
        body = _only(body) if body and body.type == "statement_list" else body
        expr = _only(_only(body)) if body and body.type == "return_statement" else None
    elif lang == "rust":
        if not _rust_str(_type(node, "return_type")):
            return None
        if body and body.type == "expression_statement":
            body = _only(body)
        expr = _only(body) if body and body.type == "return_expression" else body
    else:
        ptr = node.child_by_field_name("declarator")
        if not ((_type(node) == "char" and "const" in _qualifiers(node)
                 and ptr.type == "pointer_declarator" and ptr.child_by_field_name("declarator") == declarator)
                or (lang == "cpp" and _type(node) == "std::string" and ptr == declarator)):
            return None
        expr = _only(body) if body and body.type == "return_statement" else None
    if expr is None:
        return None
    return Item(file, expr, tuple(params), _visible(node))


def _c_fields(file, lang, node, table):
    quals = _qualifiers(node)
    frozen = lang == "cpp" and "constexpr" in quals
    for var in node.children_by_field_name("declarator"):
        initialized = var.type == "init_declarator"
        d = var.child_by_field_name("declarator") if initialized else var
        expr = var.child_by_field_name("value") if initialized else None
        if not d:
            continue
        ident = d
        supported = frozen and _type(node) == "auto"
        if d.type in {"array_declarator", "pointer_declarator"}:
            ident = d.child_by_field_name("declarator")
            immutable = "const" in quals or frozen
            if d.type == "pointer_declarator":
                immutable = "const" in quals and (frozen or "const" in _qualifiers(d))
            supported = _type(node) == "char" and immutable and not d.child_by_field_name("size")
        while ident and ident.type != "identifier":
            ident = ident.child_by_field_name("declarator")
        if ident:
            _put(table, name(ident, lang), Item(file, expr) if expr and supported else None)


def _declarations(file, lang, nodes):
    table = {}
    for n in nodes:
        field = n.child_by_field_name
        if n.type == "template_declaration":
            inner = _declarations(file, lang, children(n))
            for key in inner:
                _put(table, key, None)
        elif n.type in {"function_definition", "function_item", "function_declaration"}:
            decl = field("declarator")
            while decl and decl.type in {"pointer_declarator", "reference_declarator"}:
                decl = decl.child_by_field_name("declarator") or _only(decl)
            ident = decl.child_by_field_name("declarator") if decl else field("name")
            if ident and ident.type == "identifier":
                _put(table, name(ident, lang), _function(file, lang, n, decl))
        elif n.type == "declaration":
            _c_fields(file, lang, n, table)
        elif n.type == "const_declaration":
            for spec in children(n):
                names = spec.children_by_field_name("name")
                expr = _only(spec.child_by_field_name("value"))
                valid = expr and len(names) == 1 and _type(spec) in {"", "string"}
                for ident in names:
                    _put(table, name(ident, lang), Item(file, expr) if valid else None)
        elif n.type == "const_item":
            expr = field("value")
            item = Item(file, expr, public=_visible(n)) if expr and _rust_str(_type(n)) else None
            _put(table, name(field("name"), lang), item)
    return table


def _use(argument):
    """Direct imports and one-level use groups, optionally with aliases."""
    if argument.type == "scoped_use_list":
        base = argument.child_by_field_name("path")
        listing = argument.child_by_field_name("list")
        if not base or not listing:
            return
        prefix = text(base) + "::"
        items = children(listing)
    else:
        prefix = ""
        items = [argument]
    for entry in items:
        path = entry.child_by_field_name("path") if entry.type == "use_as_clause" else entry
        alias = entry.child_by_field_name("alias")
        if not path:
            continue
        full = (prefix + text(path)).removeprefix("self::")
        key = name(alias, "rust") if alias else full.split("::")[-1]
        yield key, full


class Links:
    def __init__(self, files, languages):
        self.paths = Paths(languages)
        self.languages = languages
        self.nodes = {f: children(root) for f, root in files.items()}
        self.guards = {}
        self.blocked = set()
        for f, units in self.nodes.items():
            if languages[f] in {"c", "cpp"}:
                parsed, self.guards[f] = _c_unit(units)
                if parsed is None:
                    self.blocked.add(f)
                self.nodes[f] = parsed or []
        self.items = {f: _declarations(f, languages[f], nodes) for f, nodes in self.nodes.items()}
        self.packages = {f: package_of(nodes) for f, nodes in self.nodes.items() if languages[f] == "go"}
        self.go_files = {}
        for file, language in languages.items():
            if language == "go":
                self.go_files.setdefault(go_directory(file), []).append(file)
        self.scopes = {}
        self.headers = {}
        self.rust_children = set()
        for f, units in self.nodes.items():
            if languages[f] == "rust":
                for node in units:
                    if node.type == "mod_item" and not node.child_by_field_name("body"):
                        module = name(node.child_by_field_name("name"), "rust")
                        for prefix in ("", basename(f).removesuffix(".rs") + "/"):
                            child = self.paths.relative(f, prefix + module + ".rs")
                            if child and child != f:
                                self.rust_children.add(child)

    def _go(self, file):
        package = self.packages.get(file)
        key = go_directory(file), package
        if key not in self.scopes:
            result = {}
            for sibling in self.go_files.get(key[0], ()):
                if sibling not in self.nodes or not package or not self.packages[sibling]:
                    result = {}
                    break
                if self.packages[sibling] == package:
                    for ident, item in self.items[sibling].items():
                        _put(result, ident, item)
            self.scopes[key] = result
        return self.scopes[key]

    def _rust(self, file):
        if file in self.scopes:
            return self.scopes[file]
        result = self.items[file].copy()
        nodes = self.nodes[file]
        for node in nodes:
            if node.type == "attribute_item":
                return {}
            if node.type != "mod_item" or node.child_by_field_name("body"):
                continue
            module = name(node.child_by_field_name("name"), "rust")
            # In a non-root foo.rs, submodules live in foo/, while in
            # foo/mod.rs and the crate root they live next to the source.
            stem = basename(file).removesuffix(".rs")
            path = stem + "/" + module if file in self.rust_children and stem != "mod" else module
            src = self.paths.select(file, (path + ".rs", path + "/mod.rs"))
            if not src or src not in self.nodes or self.languages[src] != "rust":
                continue
            if any(n.type == "attribute_item" for n in self.nodes[src]):
                continue
            for key, item in self.items[src].items():
                if item and item.public:
                    _put(result, module + "::" + key, item)
        for node in nodes:
            if node.type == "use_declaration":
                for key, full in _use(node.child_by_field_name("argument")):
                    if basename(file) in {"main.rs", "lib.rs"}:
                        full = full.removeprefix("crate::")
                    _put(result, key, result.get(full))
        self.scopes[file] = result
        return result

    def _header(self, file, active):
        if file in self.blocked or file in active or len(active) >= 32:
            return None
        if file in self.headers:
            return self.headers[file]
        self.headers[file] = None
        result = self.items[file].copy()
        guard = self.guards[file]
        guards = {guard: file} if guard else {}
        for node in self.nodes[file]:
            if node.type == "preproc_include":
                path = node.child_by_field_name("path")
                if path.type == "system_lib_string":
                    continue
                if path.type != "string_literal":
                    return None
                sibling = self.paths.relative(file, text(path)[1:-1])
                if sibling not in self.nodes or self.languages[sibling] != self.languages[file]:
                    return None
                nested = self._header(sibling, active | {file})
                if nested is None:
                    return None
                items, inherited = nested
                for macro, source in inherited.items():
                    if macro in guards and guards[macro] != source:
                        return None
                    guards[macro] = source
                for ident, item in items.items():
                    _put(result, ident, item)
        if guards.keys() & result.keys():
            return None
        self.headers[file] = result, guards
        return self.headers[file]

    def lookup(self, file, ident):
        lang = self.languages[file]
        if lang == "go":
            scope = self._go(file)
        elif lang == "rust":
            scope = self._rust(file)
            if basename(file) in {"main.rs", "lib.rs"}:
                ident = ident.removeprefix("crate::")
        else:
            package = self._header(file, set())
            scope = package[0] if package else {}
        return scope.get(ident)
