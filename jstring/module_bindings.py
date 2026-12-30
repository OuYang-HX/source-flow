"""Source-only lookup at a Python module read, including the builtin fallback."""
from __future__ import annotations

from collections import OrderedDict
from typing import NamedTuple

from tree_sitter import Node

from .binding_paths import _Analysis, _LIMIT, _Locals, _Paths, _SIMPLE, _one, _require
from .call_binding import _formals, _plain_header
from .py_bindings import _BUILTINS, _TARGETS, _Unknown, _children, _field, _name, _scope_of
from .structure import position


# Ordinary module execution, not a REPL or a site-customized namespace.
_OPTIONAL = {"_", "quit", "exit", "help", "credits", "copyright", "license",
             "WindowsError", "PythonFinalizationError"}
_DYNAMIC = {"__builtins__", "__dict__", "__import__", "__annotations__", "__debug__", "globals", "locals", "vars",
            "exec", "eval", "setattr", "delattr", "__setattr__", "__delattr__"}


def _builtin(key):
    _require(not key.startswith("__") and key not in _OPTIONAL, "unspecified initial or builtin name")
    return key in _BUILTINS


def _literal(node):
    return node.type in _SIMPLE or (
        node.type == "string" and all(c.type != "interpolation" for c in _children(node)))


def _annotation(node):
    if node:
        item = _one(node)
        _require(item.type == "none" or item.type == "identifier" and _builtin(_name(item)),
                 "unverified annotation expression")


def _function(node):
    _require(not node.child_by_field_name("type_parameters"), "generic function header")
    _plain_header(node)
    params = _field(node, "parameters")
    for param in _formals(params):
        _require(param.default is None or _literal(param.default), "unverified default expression")
    for part in _children(params):
        _annotation(part.child_by_field_name("type"))
    _annotation(node.child_by_field_name("return_type"))


def _class(node):
    _require(not node.child_by_field_name("superclasses") and not node.child_by_field_name("type_parameters"),
             "custom class construction")
    for item in _children(_field(node, "body")):
        if item.type == "pass_statement":
            continue
        if item.type == "function_definition":
            _function(item)
            continue
        _require(item.type == "expression_statement", "unverified class statement")
        value = _one(item)
        if value.type == "assignment":
            _require(_field(value, "left").type == "identifier" and not value.child_by_field_name("type"),
                     "unverified class target")
            value = _field(value, "right")
        _require(_literal(value), "unverified class expression")


def _indirect_write(node):
    # A function can hold an alias to its own module or to the builtins
    # module. Deferred bodies do not pass through the ordinary store transfer.
    parent = node.parent
    while parent and parent.type in _TARGETS and parent.type != "as_pattern_target":
        node, parent = parent, parent.parent
    return parent and (parent.type in {"delete_statement", "as_pattern_target"} or
                       parent.type in {"assignment", "augmented_assignment", "for_statement", "for_in_clause"}
                       and parent.child_by_field_name("left") == node)


class _Prefix(NamedTuple):
    end: int
    mask: int
    remaining: int
    evidence: tuple


class _Module(_Locals):
    def __init__(self, root):
        super().__init__(root)
        self.statements = tuple(_children(root))
        self.prefixes = OrderedDict()

    def _scan(self, node, depth, nested):
        if node.type == "identifier":
            _require(_name(node) not in _DYNAMIC, "dynamic namespace access")
        if nested and node.type in {"attribute", "subscript"}:
            _require(not _indirect_write(node), "possible indirect namespace modification")
        if node.type in {"for_statement", "with_statement", "function_definition"}:
            _require(not any(c.type == "async" for c in node.children), "asynchronous declaration or control")
        super()._scan(node, depth, nested)


def _scope(flow, root):
    """Retain immutable lexical data on this flow only. Each read gets fresh path sets."""
    cache = getattr(flow, "_module_binding_scopes", None)
    if cache is None:
        cache = flow._module_binding_scopes = OrderedDict()
    if root not in cache:
        if len(cache) >= 16:
            cache.popitem(last=False)
        try:
            cache[root] = _Module(root)
        except _Unknown as exc:
            cache[root] = str(exc)
    cache.move_to_end(root)
    result = cache[root]
    if isinstance(result, str):
        raise _Unknown(result)
    return result


class _Lookup(_Analysis):
    """Keep dictionary membership in the mask. A builtin never sets a module bit."""
    def __init__(self, scope, point):
        self.scope, self.point, self.key = scope, point, _name(point)
        _require(not scope.external and point not in scope.not_reads and point in scope.mentions.get(self.key, ()),
                 "expected an ordinary module read")
        _require(len(scope.locals) <= _LIMIT and len(scope.mentions[self.key]) <= 128, "binding name limit")
        self.bits = {key: 1 << i for i, key in enumerate(scope.locals)}
        self.remaining = 32768
        self.evidence, self.sources = {}, set()
        self.conditional = False

    def load(self, node, states):
        key = _name(node)
        bit = self.bits.get(key)
        if bit is None:
            _require(key == "__name__" or _builtin(key), "name outside the supplied declaration environment")
            bound = states if key == "__name__" else set()
        else:
            bound = {s for s in states if s & bit}
        unbound = states - bound
        fallback = bool(unbound) and _builtin(key)
        if node == self.point:
            self.note("read", node)
            if bound:
                self.sources.add("module")
            if unbound:
                self.sources.add("builtin" if fallback else "absent")
        return _Paths(states) if fallback else _Paths(bound, unbound)

    def assignment(self, node, states, depth):
        # A simple annotation can be evaluated in a module, unlike the same
        # spelling inside a function. Do not assume an arbitrary annotation succeeds.
        _annotation(node.child_by_field_name("type"))
        return super().assignment(node, states, depth)

    def statement(self, node, states, depth):
        _require(node.type != "decorated_definition", "unverified decorator effect")
        if node.type == "function_definition":
            _function(node)
        elif node.type == "class_definition":
            _class(node)
        return super().statement(node, states, depth)

    def _resume(self):
        # Before this read, transfers and recorded writes depend on the
        # normalized key, not the particular occurrence selected in the suffix.
        start, prefix = 0, None
        for (key, index), saved in self.scope.prefixes.items():
            if key == self.key and index > start and saved.end <= self.point.start_byte:
                start, prefix = index, saved
        if prefix is not None:
            self.scope.prefixes.move_to_end((self.key, start))
            self.remaining = prefix.remaining
            self.evidence = dict.fromkeys(prefix.evidence)
            return start, {prefix.mask}
        if self.key in self.scope.locals:
            self.note("lexical-binding", self.scope.locals[self.key])
        return 0, {self.bits.get("__name__", 0)}

    def run(self):
        start, states = self._resume()
        statements = self.scope.statements
        stable = True
        # The outer module sequence cannot resume after an unhandled failure.
        # Handle the entire containing statement so loops can revisit the read.
        for i in range(start, len(statements)):
            if not states or self.sources:
                break
            statement = statements[i]
            result = self.statement(statement, states, 1)
            _require(not result.returned and not result.broken and not result.continued,
                     "invalid module transfer")
            states = result.normal
            stable = (stable and not self.conditional and not result.error and len(states) == 1
                      and statement.end_byte <= self.point.start_byte)
            if stable and (i + 1) % 8 == 0:
                cache = self.scope.prefixes
                if len(cache) >= 16:
                    cache.popitem(last=False)
                cache[self.key, i + 1] = _Prefix(statement.end_byte, next(iter(states)), self.remaining,
                                                tuple(self.evidence))
        _require(self.sources, "no reachable selected read")
        dictionary = ("missing" if "module" not in self.sources else
                      "assigned" if self.sources == {"module"} else "mixed")
        lookup = ("assigned" if "absent" not in self.sources else
                  "missing" if self.sources == {"absent"} else "mixed")
        return lookup, dictionary


def describe(flow, file: str, node: Node, unit) -> dict:
    """Read status and namespace presence under a first-execution module contract."""
    out = dict(kind="module-bindings", scope=None, complete=False, status="unknown", namespaceStatus="unknown",
               sourceKinds=[], assumptions=[], conditional=False, opaqueControl=False, evidence=[])
    if isinstance(node, Node):
        out.update(position(node))
    try:
        ev = flow.ev
        _require(type(file) is str and len(file) <= 1024 and ev.language_of(file) == "python"
                 and isinstance(node, Node) and node.type == "identifier"
                 and ev.exact_node(file, *node.byte_range) == node, "expected an in-snapshot Python name")
        root = ev.root_of(file)
        _require(root and root.type == "module" and not root.has_error and _scope_of(root, node) == root
                 and unit and unit.lang == "python" and unit.node == root, "expected a module-level read")
        out["scope"] = "module"
        analysis = _Lookup(_scope(flow, root), node)
        status, dictionary = analysis.run()
        evidence = [dict(file=file, role=role, **position(site)) for role, site in analysis.evidence]
        assumptions = ["first execution of a valid Python source module with __name__ initialized",
                       "ordinary host Python builtins without site additions",
                       "external operations do not mutate the module or builtin namespaces",
                       "no asynchronous or resource exhaustion exceptions",
                       "selected read reached on a structural path"]
        if analysis.conditional:
            assumptions.append("opaque control and exceptional exits may have multiple outcomes")
        return dict(out, complete=True, reasons=[], status=status, namespaceStatus=dictionary,
                    sourceKinds=sorted(analysis.sources), evidence=evidence, assumptions=assumptions,
                    conditional=True, opaqueControl=analysis.conditional)
    except _Unknown as exc:
        reason = str(exc)
    except (ValueError, IndexError, OverflowError, RecursionError):
        reason = "unsupported module binding syntax"
    return dict(out, reasons=[reason])
