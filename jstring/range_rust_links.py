"""Direct integer helpers in a Rust crate root and its file modules."""
from posixpath import basename

from .direct_calls import arguments
from .model import children
from .name_checks import _name
from .predicates import parts
from .range_program import limit, need
from .snapshot import Paths


def _qualified(node):
    need(node and node.type == "scoped_identifier"
         and [p.type for p in parts(node)] == ["identifier", "::", "identifier"],
         "expected a single Rust module qualifier")
    return _name(node.child_by_field_name("path")), _name(node.child_by_field_name("name"))


def _import(stmt):
    need([p.type for p in parts(stmt)] in (["use", "use_as_clause", ";"],
                                          ["use", "scoped_identifier", ";"]),
         "expected one direct Rust import")
    item = stmt.child_by_field_name("argument")
    need(item)
    if item.type == "use_as_clause":
        return _name(item.child_by_field_name("alias")), _qualified(item.child_by_field_name("path"))
    target = _qualified(item)
    return target[1], target


class Book:
    def __init__(self, ev, file, owner):
        need(basename(file) in ("lib.rs", "main.rs"), "expected a Rust crate root")
        files = ev.files()
        limit(len(files) <= 4096 and sum(map(len, files)) <= 262144)
        paths = Paths(files)
        self.root = file
        self.files, self.scopes, self.exports = {}, {}, {}
        scope = self.scopes[file] = {}
        names, imports = set(), []
        for stmt in self._items(ev, file):
            if stmt.type == "mod_item":
                need([p.type for p in parts(stmt)] == ["mod", "identifier", ";"],
                     "expected a file module")
                name = _name(stmt.child_by_field_name("name"))
                stem = name.decode("ascii")
                target = paths.select(file, (stem + ".rs", stem + "/mod.rs"))
                need(target and target not in self.scopes, "missing or ambiguous Rust module")
                limit(len(self.scopes) < 32)
                self.scopes[target] = {}
                for fn in self._items(ev, target):
                    key = self._function(target, fn)
                    if children(fn)[0].type == "visibility_modifier":
                        self.exports[name, key] = fn
            elif stmt.type == "use_declaration":
                name, key = _import(stmt)
                imports.append((name, key))
            else:
                name = self._function(file, stmt)
            need(name != b"_" and name not in names, "ambiguous Rust root binding")
            names.add(name)
        for alias, key in imports:
            need(key in self.exports, "missing public Rust import")
            scope[alias] = self.exports[key]
        need(self.file_of(owner) == file)

    @staticmethod
    def _items(ev, file):
        root = ev.root_of(file)
        need(ev.language_of(file) == "rust" and root and not root.has_error,
             "incomplete Rust module")
        limit(root.end_byte <= 262144 and root.descendant_count <= 8192)
        return children(root)

    def _function(self, file, fn):
        need(fn.type == "function_item" and fn.child_by_field_name("body")
             and not fn.child_by_field_name("type_parameters"), "expected ordinary Rust functions")
        name = _name(fn.child_by_field_name("name"))
        scope = self.scopes[file]
        need(name not in scope and name != b"_", "ambiguous Rust helper")
        pending = children(fn)
        while pending:
            item = pending.pop()
            need(not item.type.endswith("_item") and item.type not in
                 ("function_modifiers", "use_declaration", "macro_definition", "macro_invocation"),
                 "unsupported Rust configuration or nested declaration")
            if item.type == "visibility_modifier":
                need(item.text == b"pub", "expected unrestricted public visibility")
            pending.extend(children(item))
        scope[name] = fn
        self.files[fn] = file
        return name

    def file_of(self, fn):
        need(fn in self.files, "unknown Rust function")
        return self.files[fn]

    def resolve(self, owner, node, ids):
        file = self.file_of(owner)
        args = arguments(node, "rust")
        callee = node.child_by_field_name("function")
        need(callee and children(node) == [callee, node.child_by_field_name("arguments")])
        if callee.type == "identifier":
            name = _name(callee)
            fn = self.scopes[file].get(name)
        else:
            module, name = _qualified(callee)
            need(file == self.root and module not in ids, "unconfirmed Rust module binding")
            fn = self.exports.get((module, name))
        need(fn is not None and name not in ids, "missing, private or shadowed Rust helper")
        return fn, name, args
