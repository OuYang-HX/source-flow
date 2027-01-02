"""Bounded Python integer helper links within a supplied source snapshot."""

from . import handle_syntax
from .direct_calls import arguments, parameters
from .model import children
from .range_program import limit, need
from .ticket_returns import _signature


def _identifier(node):
    return handle_syntax.identifier(node, "python")


def _simple(node):
    need(node and node.type == "dotted_name", "expected a sibling module or member")
    parts = children(node)
    need(len(parts) == 1)
    return _identifier(parts[0])


def _import(stmt):
    source = stmt.child_by_field_name("module_name")
    names = stmt.children_by_field_name("name")
    need(len(names) == 1 and children(stmt) == ([source] if source else []) + names,
         "expected a single explicit Python import")
    item = names[0]
    alias = item.child_by_field_name("alias")
    name = _simple(item.child_by_field_name("name") if alias else item)
    local = _identifier(alias) if alias else name
    return local, _simple(source) if source else name, name if source else None


class Book:
    """Index only direct declarations and their explicit sibling imports."""

    def __init__(self, ev, file, owner):
        self.ev = ev
        files = ev.files()
        limit(len(files) <= 4096)
        self.files = set(files)
        self.modules = {}
        self.locations = {}
        self.active = set()
        self.checked = set()
        self._load(file)
        need(self.file_of(owner) == file)

    def declares(self, fn, name):
        return name in self.modules[self.file_of(fn)]

    def file_of(self, fn):
        need(fn in self.locations, "unlinked Python procedure")
        return self.locations[fn]

    def signature(self, stmt, result):
        _signature(stmt, "python", parameters(stmt, "python"),
                   procedure=bool(result and result.text == b"None"))

    def _load(self, file):
        if file in self.modules:
            return self.modules[file]
        need(file not in self.active, "circular Python import")
        limit(len(self.active) < 8 and len(self.active) + len(self.modules) < 24)
        need(file in self.files and self.ev.language_of(file) == "python",
             "missing Python module")
        root = self.ev.root_of(file)
        need(root and root.type == "module" and not root.has_error)
        limit(root.end_byte <= 262144 and root.descendant_count <= 8192)
        self.active.add(file)
        table = {}
        folder = file.rpartition("/")[0]
        prefix = folder + "/" if folder else ""
        for stmt in children(root):
            if stmt.type == "function_definition":
                name = _identifier(stmt.child_by_field_name("name"))
                # Defaults, decorators and evaluated annotations can run module code.
                result = stmt.child_by_field_name("return_type")
                self.signature(stmt, result)
                self.locations[stmt] = file
                target = stmt
            else:
                need(stmt.type in ("import_statement", "import_from_statement"),
                     "unmodelled Python module statement")
                name, module, member = _import(stmt)
                stem = prefix + module.decode("ascii")
                need(not any(stem + suffix in self.files for suffix in
                             (".pyi", "/__init__.py", "/__init__.pyi")),
                     "ambiguous Python module")
                path = stem + ".py"
                sibling = self._load(path)
                if member is None:
                    target = path
                else:
                    target = sibling.get(member)
                    need(self.file_of(target) == path, "missing direct Python export")
            need(name not in table, "rebound Python declaration")
            table[name] = target
            limit(len(table) <= 128)
        self.active.remove(file)
        self.modules[file] = table
        return table

    def _check_binding(self, owner, key, module):
        # A write anywhere in a function can shadow an earlier global read.
        if (owner, key) in self.checked:
            return
        limit(owner.descendant_count <= 2048 and len(self.checked) < 64)
        pending = [owner.child_by_field_name("body")]
        while pending:
            part = pending.pop()
            need(part.type not in ("global_statement", "nonlocal_statement", "import_statement",
                                   "import_from_statement", "function_definition", "class_definition",
                                   "lambda", "delete_statement"), "unconfirmed Python binding")
            if part.type == "identifier":
                need(part.text.isascii(), "unconfirmed Python spelling")
                need(part.text not in (b"__import__", b"exec", b"globals", b"locals", b"setattr",
                                       b"delattr", b"eval", b"vars"), "dynamic Python binding")
                if part.text == key:
                    parent = part.parent
                    if parent.type == "attribute" and parent.child_by_field_name("attribute") == part:
                        continue
                    if module:
                        need(parent.type == "attribute" and parent.child_by_field_name("object") == part,
                             "shadowed Python module")
                    callee = parent if module else part
                    call = callee.parent
                    need(call.type == "call" and call.child_by_field_name("function") == callee,
                         "shadowed Python helper")
            pending.extend(children(part))
        self.checked.add((owner, key))

    def resolve(self, owner, node, ids):
        file = self.file_of(owner)
        table = self.modules[file]
        fn = node.child_by_field_name("function")
        need(fn and node.type == "call")
        if fn.type == "attribute":
            key = _identifier(fn.child_by_field_name("object"))
            name = _identifier(fn.child_by_field_name("attribute"))
            module = table.get(key)
            need(isinstance(module, str), "expected an imported Python module")
            target = self.modules[module].get(name)
            need(self.file_of(target) == module, "missing direct Python export")
            args = arguments(node, "python")
        else:
            name, args = handle_syntax.call(node, "python")
            key = name
            target = table.get(key)
        need(key not in ids and target in self.locations,
             "missing or shadowed Python helper")
        self._check_binding(owner, key, fn.type == "attribute")
        need(len(args) == len(parameters(target, "python")), "helper arity mismatch")
        return target, name, args
