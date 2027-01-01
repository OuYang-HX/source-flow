"""Bounded top-level Java class lookup for opt-in result-shape queries.

Assumes type-correct sources, all competing visible types and overloads supplied,
and no competing members on the implicit root. No classpath is consulted.
"""
from __future__ import annotations

from tree_sitter import Node

from .direct_calls import Unresolved
from .model import children, text


_FILES = 256
_NAMES = 20_000
_DEPTH = 8
_LENGTH = 1024


def _require(ok, reason="unsupported Java class"):
    if not ok:
        raise Unresolved(reason)


def _name(spelling):
    _require(type(spelling) is str and 0 < len(spelling) <= _LENGTH
             and all(part.replace("$", "_").isidentifier() for part in spelling.split(".")),
             "unsupported Java type name")
    return spelling


class ResultOwners:
    """One lazy view of the evaluator's existing snapshot-local declaration index."""

    def __init__(self, ev):
        self._ev = ev
        self._ready = None
        self._chains = {}
        self._checked = set()
        self._public = set()
        self._scopes = {}
        self._by_name = {}
        # Successful immutable declaration facts and their original charge steps.
        # Never retain a query, a bound builder, or a rejection in this snapshot.
        self._member_cache = {}
        self._signature_cache = {}

    def _load(self):
        if self._ready is not None:
            _require(self._ready, "Java declaration index unavailable")
            return
        self._ready = False
        count = nodes = 0
        for file in self._ev.files():
            if self._ev.language_of(file) == "java":
                count += 1
                _require(count <= _FILES, "Java file limit exceeded")
                root = self._ev.root_of(file)
                _require(root is not None and not root.has_error, "incomplete Java source")
                nodes += root.descendant_count
                _require(nodes <= 1_000_000, "Java syntax index limit exceeded")
        symbols = self._ev.java_symbols
        _require(not symbols._incomplete, "incomplete Java declarations")
        _require(symbols.declaration_cost <= _NAMES, "Java declaration limit exceeded")
        self._symbols = symbols
        self._static_roots = {root for root, _ in symbols._static}
        for path in symbols._types:
            package, _, name = path.rpartition(".")
            self._by_name.setdefault(name, {})[package] = path
        self._ready = True

    def _package(self, path):
        # No prefix of a package may resolve to an ordinary or nested type.
        while path:
            _require(path not in self._symbols._types, "ambiguous Java package")
            path = path.rpartition(".")[0]

    def _scope(self, root):
        if root not in self._scopes:
            _require(root not in self._static_roots, "unsupported Java static import")
            packages = self._symbols._imports.get((root, "*"), set())
            for package in packages:
                self._package(_name(package))
            self._scopes[root] = packages | {"java.lang"}
        return self._scopes[root]

    def _check(self, owner):
        self._load()
        _require(isinstance(owner, Node) and owner.type == "class_declaration")
        if owner in self._checked:
            return
        symbols = self._symbols
        path = symbols._paths.get(owner)
        _require(path and len(symbols._types[path]) == 1, "missing or duplicate Java owner")
        self._package(_name(path).rpartition(".")[0])
        self._scope(owner.parent)
        header = children(owner)
        _require(not any(c.type in {"type_parameters", "super_interfaces", "permits"}
                         for c in header), "unsupported Java class header")
        if any(t.type == "public" for c in header if c.type == "modifiers" for t in c.children):
            self._public.add(owner)
        self._checked.add(owner)

    def _simple(self, owner, name):
        symbols = self._symbols
        root = owner.parent
        direct = symbols._imports.get((root, name), set())
        package = symbols._paths[owner].rpartition(".")[0]
        available = self._by_name.get(name, {})
        local = available.get(package)
        if direct or local:
            return direct | ({local} if local else set())
        # Iterate the smaller set. Only supplied declarations can participate.
        packages = self._scope(root)
        return {available[p] for p in available.keys() & packages}

    def _lookup(self, owner, spelling, scope):
        first, dot, _ = _name(spelling).partition(".")
        _require(not any((node, first) in self._symbols._nested for node in scope),
                 "shadowed Java type")
        choices = self._simple(owner, first)
        if dot:
            _require(not choices, "ambiguous Java qualifier")
            path = spelling
        else:
            _require(len(choices) == 1, "missing or ambiguous Java type")
            path, = choices
        matches = self._symbols._types.get(path, ())
        _require(len(matches) == 1, "missing or duplicate Java type")
        target = matches[0]
        self._check(target)
        _require(target in self._public or
                 path.rpartition(".")[0] == self._symbols._paths[owner].rpartition(".")[0],
                 "inaccessible Java type")
        return target

    def owner(self, file: str, method: Node) -> Node:
        """Return the direct declaring class, rejecting nested or generic methods."""
        _require(type(file) is str and isinstance(method, Node)
                 and method.type in {"method_declaration", "constructor_declaration"}
                 and not method.child_by_field_name("type_parameters")
                 and method.parent and method.parent.type == "class_body",
                 "unsupported Java member")
        owner = method.parent.parent
        _require(self.file_of(owner) == file, "Java member outside selected file")
        return owner

    def file_of(self, owner: Node) -> str:
        self._check(owner)
        return self._symbols.locations[owner.parent]

    def lineage(self, owner: Node) -> tuple[Node, ...]:
        """Include the starting class and all explicit superclasses, closest first."""
        self._check(owner)
        current = owner
        trail = []
        while current not in self._chains:
            _require(current not in trail, "cyclic Java inheritance")
            _require(len(trail) < _DEPTH, "Java inheritance limit exceeded")
            trail.append(current)
            clause = current.child_by_field_name("superclass")
            if clause is None:
                suffix = ()
                break
            parts = children(clause)
            _require(len(parts) == 1 and parts[0].type in {"type_identifier", "scoped_type_identifier"}
                     and parts[0].end_byte - parts[0].start_byte <= _LENGTH,
                     "unsupported Java superclass")
            current = self._lookup(current, text(parts[0]), (current,))
        else:
            suffix = self._chains[current]
        _require(len(trail) + len(suffix) <= _DEPTH, "Java inheritance limit exceeded")
        for node in reversed(trail):
            suffix = (node,) + suffix
            self._chains[node] = suffix
        return suffix

    def resolve(self, owner: Node, spelling: str) -> Node:
        """Resolve a plain class spelling in a class member's type context."""
        target = self._lookup(owner, spelling, self.lineage(owner))
        self.lineage(target)
        return target
