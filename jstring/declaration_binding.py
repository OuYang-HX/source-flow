"""Resolve an imported Python declaration in a flat source-only environment."""
from __future__ import annotations

from collections import OrderedDict
from unicodedata import normalize

from tree_sitter import Node

from . import call_binding as shape
from .arity import _identifier
from .direct_calls import Unresolved, _POSITIONAL_LIMIT, _require, _scope
from .model import children
from .python_links import _Import, _bindings, _imports
from .snapshot import Paths
from .structure import position


_IMPORTS = {"import_statement", "import_from_statement"}
_BUILTINS = {"classmethod": "class-method", "staticmethod": "static-method"}


def _key(node):
    return _identifier(node, "python")


def _plain_statement(stmt):
    if stmt.type in {"pass_statement", "future_import_statement"}:
        return True
    if stmt.type != "expression_statement":
        return False
    expr = shape._one(stmt)
    # An interpolated expression can bind a class or method name.
    return expr.type == "string" and all(part.type != "interpolation" for part in children(expr))


def _check(root):
    _require(root and not root.has_error, "missing or incomplete Python source")
    _require(root.descendant_count <= 8192 and root.end_byte <= 512 * 1024, "module limit exceeded")
    shape._module(root)
    # Cover writes through aliases, including assignment patterns and deletion.
    pending = [(root, False, 0)]
    imports = []
    while pending:
        node, write, depth = pending.pop()
        _require(depth <= 128, "source nesting limit exceeded")
        _require(node.type not in {"global_statement", "nonlocal_statement", "wildcard_import"},
                 "dynamic module binding")
        if node.type in _IMPORTS:
            imports.append(node)
        if node.type == "future_import_statement":
            _require(node.parent == root and not any(c.type == "aliased_import" for c in children(node)),
                     "unsupported future import")
        if node.type == "identifier":
            _require(_key(node) not in {
                "globals", "locals", "vars", "setattr", "delattr", "__getattr__", "__getattribute__",
                "__setattr__", "__delattr__", "__builtins__", "__import__",
            }, "dynamic namespace access")
        if write:
            _require(node.type not in {"attribute", "subscript"}, "possible indirect replacement")
        if node.type in {"delete_statement", "as_pattern_target"}:
            write = True
        left = node.child_by_field_name("left") if node.type in {
            "assignment", "augmented_assignment", "for_statement", "for_in_clause"} else None
        pending.extend((c, write or c == left, depth + 1) for c in children(node))
    return imports


def _checked(cache, key, compute, *, limit=None):
    """Cache immutable source facts or stable reasons, never exceptions or returned answers."""
    if key not in cache:
        if limit and len(cache) >= limit:
            cache.popitem(last=False)
        try:
            cache[key] = compute()
        except Unresolved as exc:
            cache[key] = str(exc)
    if limit:
        cache.move_to_end(key)
    result = cache[key]
    if isinstance(result, str):
        raise Unresolved(result)
    return result


class _Module:
    def __init__(self, paths, file, root):
        imports = _check(root)
        self.paths, self.file, self.root = paths, file, root
        self.names = _bindings(root, paths, file)
        self.scopes = OrderedDict()
        self.owners = {}
        self.headers = OrderedDict()
        self.dependencies = {link.file for item in imports
                             for _, link in _imports(item, paths, file) if link}

    def parameters(self, function):
        def header():
            shape._plain_header(function)
            return tuple(shape._formals(function.child_by_field_name("parameters")))
        return _checked(self.headers, function, header, limit=64)

    def imported(self, scope, node, key):
        if scope != self.root:
            self.parameters(scope)
            body = scope.child_by_field_name("body")
            local = _checked(self.scopes, scope, lambda: _bindings(body, self.paths, self.file), limit=32)
            _require(key not in local, "shadowed import")
        entry = self.names.get(key)
        _require(isinstance(entry, _Import) and entry.file != self.file
                 and entry.stmt.end_byte <= (node if scope == self.root else scope).start_byte,
                 "expected a unique preceding direct import")
        source = entry.stmt.child_by_field_name("module_name")
        _require(not entry.prefix and not entry.package and (not source or source.type != "relative_import"),
                 "expected a flat absolute import")
        return entry

    def _classes(self):
        """The shared link table treats classes as opaque. Require an isolated class binding."""
        owners = {}
        for item in children(self.root):
            if item.type in _IMPORTS:
                for name, _ in _imports(item, self.paths, self.file):
                    owners[name] = None
            elif item.type == "function_definition":
                shape._plain_header(item)
                owners[_key(item.child_by_field_name("name"))] = None
            elif item.type == "class_definition":
                _require(not item.child_by_field_name("superclasses")
                         and not item.child_by_field_name("type_parameters"), "nonordinary class declaration")
                name = _key(item.child_by_field_name("name"))
                owners[name] = None if name in owners else item
            else:
                _require(_plain_statement(item), "open class binding environment")
        return owners

    def _methods(self, owner):
        methods = {}
        for item in children(owner.child_by_field_name("body")):
            if _plain_statement(item):
                continue
            function, decorator, kind = item, None, None
            if item.type == "decorated_definition":
                function = item.child_by_field_name("definition")
                marks = [n for n in children(item) if n.type == "decorator"]
                _require(len(marks) == 1, "expected one ordinary method decorator")
                decorator = marks[0]
                label = _key(shape._one(decorator))
                _require(label in _BUILTINS and label not in self.names, "unresolved method decorator")
                kind = _BUILTINS[label]
            _require(function.type == "function_definition", "open class namespace")
            shape._plain_header(function)
            name = _key(function.child_by_field_name("name"))
            _require(name not in methods and name not in _BUILTINS and not name.startswith("__"),
                     "ambiguous or special method")
            methods[name] = function, decorator, kind
        return owner, methods

    def methods(self, key):
        owner = _checked(self.owners, None, self._classes).get(key)
        _require(owner is not None, "expected a direct class declaration")
        return _checked(self.owners, owner, lambda: self._methods(owner))


class _Snapshot:
    """Only path names are global. Bound the per-resolver source checks independently."""
    def __init__(self, ev):
        self.ev = ev
        self.modules = OrderedDict()
        self.paths = None
        files = ev.files()
        if (len(files) > 4096 or any(len(f) > 4096 or "\0" in f for f in files)
                or sum(map(len, files)) > 1024 * 1024):
            return
        self.paths = Paths(files)
        self.unique = {}
        for file in files:
            parts = normalize("NFKC", file).casefold().replace("\\", "/").split("/")
            stem, _, suffix = parts[-1].rpartition(".")
            if suffix not in {"py", "pyi"}:
                continue
            # Never identify a module by a basename search. Other matching
            # basenames and package paths can only invalidate an exact root.
            for directory in parts[:-1]:
                self.unique[directory] = None
            self.unique[stem] = None if stem in self.unique else file

    def module(self, file):
        _require(self.paths is not None, "snapshot path limit exceeded")
        _require(file.endswith(".py") and file[:-3].isidentifier()
                 and self.unique.get(file[:-3].casefold()) == file and self.ev.language_of(file) == "python",
                 "ambiguous or missing root Python file")
        return _checked(self.modules, file, lambda: _Module(self.paths, file, self.ev.root_of(file)), limit=32)


def _resolve(resolver, file, node, unit):
    ev = resolver.ev
    _require(isinstance(node, Node) and node.type == "call" and unit.lang == "python"
             and ev.exact_node(file, *node.byte_range) == node, "expected a Python call in this snapshot")
    snapshot = getattr(resolver, "_declaration_snapshot", None)
    if snapshot is None or snapshot.ev is not ev:
        snapshot = resolver._declaration_snapshot = _Snapshot(ev)
    caller = snapshot.module(file)
    scope = _scope(node, caller.root, "python")
    _require(scope == unit.node and (scope == caller.root or scope.type == "function_definition"
             and scope.parent == caller.root and not scope.child_by_field_name("type_parameters")),
             "expected an ordinary caller scope")
    parent = node.parent
    while parent != scope:
        _require(parent.type != "type_alias_statement", "deferred alias expression")
        if scope == caller.root:
            _require(parent.type not in {"return_statement", "yield", "await"}, "function-only expression")
        parent = parent.parent
    fn = base = node.child_by_field_name("function")
    names = []
    while base.type == "attribute":
        _require(len(names) < 2, "expected a direct qualified name")
        names.insert(0, _key(base.child_by_field_name("attribute")))
        base = base.child_by_field_name("object")
    entry = caller.imported(scope, node, _key(base))
    if entry.member:
        names.insert(0, entry.member)
    callee = snapshot.module(entry.file)
    _require(callee.dependencies.isdisjoint({file, entry.file}), "direct import cycle")
    proof = [("import", file, entry.stmt)]
    if len(names) == 1:
        target = callee.names.get(names[0])
        _require(isinstance(target, Node) and target.type == "function_definition"
                 and target.parent == callee.root, "expected a unique module function")
        return callee, target, "function", None, proof
    _require(len(names) == 2, "expected a direct function or class method")
    owner, methods = callee.methods(names[0])
    _require(names[1] in methods, "missing declared method")
    target, decorator, kind = methods[names[1]]
    _require(kind is not None, "expected a static or class method")
    receiver = fn.child_by_field_name("object") if kind == "class-method" else None
    proof.extend((("owner", entry.file, owner.child_by_field_name("name")), ("decorator", entry.file, decorator)))
    return callee, target, kind, receiver, proof


def describe(resolver, file, node, unit):
    """Describe binding under an explicit flat declaration environment, without imports."""
    result = dict(kind="python-declaration-binding", complete=False, contract="unknown", stage="unknown",
                  reasons=[], assumptions=[], issues=[], parameters=[], arguments=[], evidence=[])
    try:
        callee, target, kind, receiver, proof = _resolve(resolver, file, node, unit)
        source = callee.file
        _require(not target.child_by_field_name("type_parameters")
                 and not any(c.type == "async" for c in target.children), "unsupported function declaration")
        params = callee.parameters(target)
        if kind != "function":
            _require(not any(p.name.startswith("__") and not p.name.endswith("__") for p in params),
                     "class-private parameter spelling")
        written, positional, actuals, replaced, stage = shape._actuals(node.child_by_field_name("arguments"))
        keywords = len(actuals) - positional
        if receiver is not None:
            _require(len(actuals) < _POSITIONAL_LIMIT, "implicit argument limit exceeded")
            actuals.insert(0, shape._Actual(None, "receiver", receiver))
        outputs, inputs, issues = shape._bind(file, params, actuals, stage)
        for param in outputs:
            param["file"] = source
        evidence = [dict(file=f, role=r, **position(site)) for r, f, site in (
            ("call", file, node), *proof, ("declaration", source, target.child_by_field_name("name")))]
        assumptions = ["supplied root Python files resolve these imports uniquely"]
        if stage == "syntax":
            assumptions.append("Python 3 call syntax before any initialization or evaluation")
        else:
            assumptions.extend(("normal initialization with unchanged bindings and declared signatures",
                                "argument expressions complete normally before binding"))
            if kind != "function":
                assumptions.append("ordinary class creation, builtin decorators and stable descriptor lookup")
        result.update(complete=True, stage=stage, issues=issues, evidence=evidence,
                      contract="incompatible" if issues else "compatible", targetKind=kind,
                      written=written, positional=positional, keywords=keywords,
                      implicit=int(receiver is not None), replaced=replaced, parameters=outputs,
                      arguments=inputs, assumptions=assumptions)
    except ValueError as exc:
        result["reasons"] = [str(exc)]
    return result
