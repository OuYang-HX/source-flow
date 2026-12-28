"""Prove a small set of builtin names without importing anything from a target."""
from __future__ import annotations

from os.path import dirname, normpath
from unicodedata import normalize

from tree_sitter import Node

from .engine import Evaluator
from .model import children
from .symbols import Owner

_FUNCTIONS = {"function_definition", "function_declaration", "method_declaration"}
_DYNAMIC = {"eval", "exec", "globals", "locals", "vars", "setattr", "delattr", "builtins",
            "__builtins__", "__dict__", "__globals__", "__import__"}


def _shadows(root: Node, python: bool) -> set[Node]:
    """Overapproximate bindings. Only a direct read in len(...) is exempt."""
    blocked = set()
    pending = [(root, root)]
    while pending:
        node, scope = pending.pop()
        kind = node.type
        if kind in _FUNCTIONS:
            name = node.child_by_field_name("name")
            if (name and name.end_byte - name.start_byte <= 256
                    and (normalize("NFKC", name.text.decode()) if python else name.text.decode()) == "len"):
                blocked.add(scope)
            scope = node
        elif python and kind in {"global_statement", "nonlocal_statement", "wildcard_import", "named_expression"}:
            return {root}
        elif kind in {"identifier", "type_identifier", "package_identifier"}:
            if node.end_byte - node.start_byte > 256:
                return {root}
            key = node.text.decode()
            if python:
                key = normalize("NFKC", key)
                if key in _DYNAMIC:
                    return {root}
            if key == "len":
                parent = node.parent
                if parent.type not in {"call", "call_expression"} or parent.child_by_field_name("function") != node:
                    blocked.add(scope)
        pending.extend((child, scope) for child in node.named_children)
    return blocked


def _go_imports_clear(root: Node) -> bool:
    pending = [c for c in root.named_children if c.type == "import_declaration"]
    while pending:
        node = pending.pop()
        if node.type == "import_spec":
            name = node.child_by_field_name("name")
            # The package's declared name need not equal the import path's suffix.
            if not name or name.text in {b".", b"len"}:
                return False
        else:
            pending.extend(node.named_children)
    return True


class BuiltinNames:
    """Index only the requested family. Errors and missing package files fail closed."""

    def __init__(self, ev: Evaluator):
        self.ev = ev
        self._blocked = {}
        self._go = None
        self._java_ok = None
        self._collections = {}

    def _family(self, lang):
        files = self.ev.files()
        if len(files) > 4096:
            return None
        roots = {file: self.ev.root_of(file) for file in files if self.ev.language_of(file) == lang}
        if sum(root.descendant_count for root in roots.values() if root) > 200_000:
            return None
        return roots

    def _go_files(self):
        roots = self._family("go")
        if roots is None:
            return set()
        bad_dirs, blocked, packages = set(), set(), {}
        for file, root in roots.items():
            directory = dirname(normpath(file))
            package = next((c for c in root.named_children if c.type == "package_clause"), None) if root else None
            if not package or package.named_child_count != 1 or package.end_byte - package.start_byte > 256:
                bad_dirs.add(directory)
                continue
            key = directory, package.named_child(0).text
            self._blocked[root] = _shadows(root, False)
            if root in self._blocked[root]:
                blocked.add(key)
            if _go_imports_clear(root):
                packages[file] = key
        return {file for file, key in packages.items() if key not in blocked and key[0] not in bad_dirs}

    def builtin(self, file: str, unit: Node, name: str) -> bool:
        root = self.ev.root_of(file)
        lang = self.ev.language_of(file)
        if name != "len" or lang not in {"go", "python"} or not root or not isinstance(unit, Node):
            return False
        if unit != root:
            if unit.type not in _FUNCTIONS or self.ev.exact_node(file, *unit.byte_range) != unit:
                return False
            parent = unit.parent
            if lang == "python" and parent.type == "block" and parent.parent.type == "class_definition":
                parent = parent.parent.parent
            if parent != root:
                return False  # A closure can capture a different binding.
        if lang == "go":
            if self._go is None:
                self._go = self._go_files()
            if file not in self._go:
                return False
        elif root not in self._blocked:
            if root.descendant_count > 32_768 or len(self._blocked) >= 4096:
                return False
            self._blocked[root] = _shadows(root, True)
        return root not in self._blocked[root] and unit not in self._blocked[root]

    def java_collection(self, file: str, node: Node) -> str | None:
        if (self.ev.language_of(file) != "java" or not isinstance(node, Node)
                or node.type != "object_creation_expression" or node.end_byte - node.start_byte > 512):
            return None
        key = file, node
        if key in self._collections:
            return self._collections[key]
        if self.ev.exact_node(file, *node.byte_range) != node:
            return None
        if self._java_ok is None:
            roots = self._family("java")
            self._java_ok = bool(roots and all(roots.values()))
        if not self._java_ok:
            return None
        result = self._collection(file, node)
        if len(self._collections) < 4096:
            self._collections[key] = result
        return result

    def _collection(self, file, node):
        kind = node.child_by_field_name("type")
        args = node.child_by_field_name("arguments")
        if not kind or not args or children(node) != [kind, args] or children(args):
            return None
        if kind.type == "generic_type":
            parts = children(kind)
            if len(parts) != 2 or parts[1].type != "type_arguments":
                return None
            kind, parameters = parts
            args = children(parameters)
            arity = 1 if kind.text.endswith(b"ArrayList") else 2
            if args and (len(args) != arity or any(arg.type == "wildcard" for arg in args)):
                return None
        if kind.type not in {"type_identifier", "scoped_type_identifier"}:
            return None
        spelling = kind.text.decode()
        symbols = self.ev.java_symbols
        owner = symbols.owner(file, node)
        if not isinstance(owner, Owner) or not symbols.is_util_collection(owner, spelling):
            return None
        return "list" if spelling.endswith("ArrayList") else "map"
