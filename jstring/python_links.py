"""Resolve explicit Python declarations inside one source snapshot only."""
from __future__ import annotations

from dataclasses import dataclass
from unicodedata import normalize

from tree_sitter import Node

from .model import children, text
from .snapshot import Memo, Paths


def name(node: Node) -> str:
    return normalize("NFKC", node.text.decode())


def _walk(node: Node):
    todo = [node]
    while todo:
        part = todo.pop()
        yield part
        todo.extend(children(part))


def _ids(node: Node) -> set[str]:
    return {name(n) for n in _walk(node) if n.type == "identifier"}


@dataclass(frozen=True)
class _Import:
    stmt: Node
    file: str
    member: str | None
    prefix: tuple[str, ...] = ()
    package: tuple[str, str] | None = None


_Binding = Node | _Import | None
_IMPORTS = {"import_statement", "import_from_statement"}


def _parts(node: Node) -> tuple[str, ...]:
    return tuple(name(p) for p in children(node) if p.type == "identifier")


def _imports(stmt: Node, paths: Paths, file: str):
    source = stmt.child_by_field_name("module_name")
    dots, module = 0, ()
    if source is not None:
        if source.type == "relative_import":
            pieces = children(source)
            dots = text(pieces[0]).count(".")
            if len(pieces) > 1:
                module = _parts(pieces[1])
        else:
            module = _parts(source)
    for item in stmt.children_by_field_name("name"):
        alias = item.child_by_field_name("alias")
        parts = _parts(item.child_by_field_name("name") or item)
        if not parts:
            continue
        local = name(alias) if alias else parts[0]
        member = parts[0] if module else None
        prefix = parts[1:] if not alias and source is None else ()
        folder = "../" * max(0, dots - 1)
        base = folder + "/".join(module or parts)
        target = paths.select(file, (base + ".py", base + "/__init__.py", base + ".pyi"))
        if target is None or target.endswith(".pyi") or (module and len(parts) > 1):
            yield local, None
        else:
            # "from . import themes" may pick an attribute already set by
            # the package initializer rather than the sibling module.
            package = None
            if dots and not module:
                init = paths.relative(file, folder + "__init__.py")
                if init and init != file:
                    package = init, parts[0]
            yield local, _Import(stmt, target, member, prefix, package)


def _bindings(scope: Node, paths: Paths, file: str) -> dict[str, _Binding]:
    """Index direct imports and unique module definitions. Locals shadow
    globals throughout a function, including reads before their first write.
    """
    bindings: dict[str, _Binding] = {}
    module = scope.type == "module"

    def bind(key: str, value: _Binding = None):
        bindings[key] = None if key in bindings else value

    if not module:
        for key in _ids(scope.parent.child_by_field_name("parameters")):
            bind(key)
    pending = list(children(scope))
    while pending:
        node = pending.pop()
        kind = node.type
        direct = node.parent == scope
        field = node.child_by_field_name
        if kind in _IMPORTS:
            for key, link in _imports(node, paths, file):
                bind(key, link if direct else None)
            continue
        if kind in {"function_definition", "class_definition"}:
            bind(name(field("name")), node if module and direct and kind == "function_definition" else None)
            # Defaults and bases can contain writes in the enclosing scope.
            pending.extend(part for part in children(node) if part != field("body"))
            continue
        if kind in {"assignment", "augmented_assignment", "for_statement", "delete_statement",
                    "named_expression", "as_pattern_target", "case_pattern", "type_alias_statement"}:
            target = field("left") or field("name") or node
            stable = (kind == "assignment" and module and node.parent.type == "expression_statement"
                      and node.parent.parent == scope and target.type == "identifier"
                      and name(target).isupper() and field("right") is not None)
            for key in _ids(target):
                bind(key, node if stable else None)
        pending.extend(children(node))
    return bindings


class Links:
    """Conservative lookup with no sys.path, import hooks, or disk access."""

    def __init__(self, files: dict[str, Node], languages: dict[str, str]):
        self.files = files
        self.paths = Paths(languages)
        self.memo = Memo()
        self._tables: dict[Node, dict[str, _Binding]] = {}
        self._disabled: set[str] = set()
        self._changed: set[str] = set()
        for file, root in files.items():
            dynamic_receivers = set()
            for n in _walk(root):
                if n.type in {"global_statement", "nonlocal_statement", "wildcard_import"}:
                    self._disabled.add(file)
                elif n.type == "call":
                    func = n.child_by_field_name("function")
                    if func.type == "identifier" and name(func) in {
                        "globals", "locals", "vars", "setattr", "delattr", "exec"
                    }:
                        self._disabled.add(file)
                        args = children(n.child_by_field_name("arguments"))
                        if args and name(func) in {"vars", "setattr", "delattr"}:
                            dynamic_receivers.update(_ids(args[0]))
                elif n.type == "attribute" and name(n.child_by_field_name("attribute")) == "__dict__":
                    dynamic_receivers.update(_ids(n.child_by_field_name("object")))
                elif n.type in {"assignment", "augmented_assignment", "delete_statement", "for_statement"}:
                    target = n.child_by_field_name("left") or n
                    for part in _walk(target):
                        if part.type == "attribute":
                            self._changed.add(name(part.child_by_field_name("attribute")))
            if dynamic_receivers:
                for n in _walk(root):
                    if n.type in _IMPORTS:
                        for key, link in _imports(n, self.paths, file):
                            if link and key in dynamic_receivers:
                                self._disabled.add(link.file)

    def _table(self, file: str, scope: Node) -> dict[str, _Binding]:
        if scope not in self._tables:
            self._tables[scope] = _bindings(scope, self.paths, file)
        return self._tables[scope]

    def introduced(self, file: str, stmt: Node) -> set[str]:
        if stmt.type == "function_definition":
            return {name(stmt.child_by_field_name("name"))}
        return {key for key, _ in _imports(stmt, self.paths, file)}

    def lookup(self, file: str, scope: Node, node: Node, env: dict) -> tuple[str, Node] | None:
        """Resolve a name or imported member, refusing uncertain redirections."""
        attrs = []
        while node.type == "attribute":
            attrs.append(name(node.child_by_field_name("attribute")))
            node = node.child_by_field_name("object")
        if node.type != "identifier" or name(node) in env:
            return None
        key = name(node)
        attrs = tuple(reversed(attrs))
        position = node.start_byte
        if scope.type != "module":
            # Nested functions can capture enclosing bindings that are not in
            # this function's local table. Do not skip a closure boundary.
            owner = scope.parent.parent
            if owner.type == "decorated_definition":
                owner = owner.parent
            if owner.type == "block" and owner.parent.type == "class_definition":
                owner = owner.parent.parent
            if owner.type != "module":
                return None
            if key not in self._table(file, scope):
                scope = self.files[file]
                position = None
        seen = set()
        while file not in seen and len(seen) < 40:
            if file in self._disabled or file not in self.files or key in self._changed:
                return None
            seen.add(file)
            item = self._table(file, scope).get(key)
            if item is None:
                return None
            decl = item.stmt if isinstance(item, _Import) else item
            if position is not None and decl.end_byte > position:
                return None
            if not isinstance(item, _Import):
                return (file, item) if not attrs else None
            if item.package is not None:
                init, member = item.package
                if (init not in self.files or init in self._disabled
                        or member in self._table(init, self.files[init])):
                    return None
            if item.member:
                key = item.member
            elif attrs[:len(item.prefix)] == item.prefix and len(attrs) > len(item.prefix):
                key, *rest = attrs[len(item.prefix):]
                attrs = tuple(rest)
            else:
                return None
            file, position = item.file, None
            scope = self.files.get(file)
        return None
