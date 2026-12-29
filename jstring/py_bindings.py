"""Bounded Python lexical reads, independent of the generic flow model."""
from __future__ import annotations

import builtins
import sys
from copy import deepcopy
from unicodedata import normalize

from tree_sitter import Node

_MISSING, _ASSIGNED = 1, 2
_STATUS = {_MISSING: "missing", _ASSIGNED: "assigned", 3: "mixed"}
_BUILTINS = frozenset(vars(builtins))
_SCOPES = {"function_definition", "class_definition", "module"}
_UNSUPPORTED = {
    "lambda", "list_comprehension", "set_comprehension",
    "dictionary_comprehension", "generator_expression", "match_statement",
    "type_alias_statement", "type_parameter", "yield", "await", "wildcard_import",
    "break_statement", "continue_statement", "finally_clause", "while_statement",
}
_TARGETS = {
    "tuple", "list", "tuple_pattern", "list_pattern", "pattern_list", "expression_list",
    "list_splat_pattern", "dictionary_splat_pattern", "as_pattern_target", "parenthesized_expression",
}
_MAX_DEPTH = 48
_MAX_EVIDENCE = 32


class _Unknown(Exception):
    pass


def _field(node, name):
    result = node.child_by_field_name(name)
    if result is None:
        raise _Unknown("missing syntax field")
    return result


def _name(node):
    if node.type != "identifier" or node.end_byte - node.start_byte > 256 or node.text is None:
        raise _Unknown("unsupported name")
    return normalize("NFKC", node.text.decode("utf-8"))


def _children(node):
    return [child for child in node.named_children if child.type != "comment"]


def _inside(node, point):
    return node.start_byte <= point.start_byte and point.end_byte <= node.end_byte


def _label(node):
    parent = node.parent
    field = {"attribute": "attribute", "keyword_argument": "name"}.get(parent.type)
    return bool(field and parent.child_by_field_name(field) == node)


def _truth(node):
    if node.type == "true":
        return True
    if node.type in ("false", "none"):
        return False
    if node.type == "integer" and node.end_byte - node.start_byte <= 32:
        return bool(int(node.text, 0))
    if node.type in ("parenthesized_expression", "not_operator"):
        value = _truth(_children(node)[0])
        if value is not None:
            return not value if node.type == "not_operator" else value
    return None


def _targets(node, depth=0):
    if depth > _MAX_DEPTH:
        raise _Unknown("target depth limit")
    if node.type == "identifier":
        yield node
    elif node.type in _TARGETS:
        for child in _children(node):
            yield from _targets(child, depth + 1)
    elif node.type not in ("attribute", "subscript"):
        raise _Unknown("unsupported binding target")


def _parameters(node):
    for param in _children(node):
        if param.type in ("positional_separator", "keyword_separator"):
            continue
        if param.type in ("default_parameter", "typed_default_parameter"):
            param = _field(param, "name")
        elif param.type == "typed_parameter":
            param = _children(param)[0]
        yield from _targets(param)


def _import_names(node):
    for item in node.children_by_field_name("name"):
        if item.type == "aliased_import":
            yield _field(item, "alias")
        elif item.type == "dotted_name":
            yield _children(item)[0]
        else:
            raise _Unknown("unsupported import")


def _scope_of(root, point):
    """Require the exact snapshot and an ordinary value position."""
    node = point
    owner = None
    for _ in range(_MAX_DEPTH):
        parent = node.parent
        if parent is None:
            if node != root:
                raise _Unknown("foreign syntax tree")
            return owner if owner is not None else root
        if parent.type == "class_definition":
            prefix = "_" + _name(_field(parent, "name")).lstrip("_") + "__"
            if _name(point).startswith(("__", prefix)):
                raise _Unknown("possible private-name mangling")
        if owner is None:
            kind = parent.type
            if kind in _SCOPES:
                if kind == "class_definition":
                    raise _Unknown("class namespace")
                if kind == "function_definition" and parent.child_by_field_name("body") != node:
                    raise _Unknown("function header")
                owner = parent
            if kind in ("type", "decorator", "lambda", "as_pattern_target", "dotted_name") or _label(node):
                raise _Unknown("not an ordinary name read")
        node = parent
    raise _Unknown("scope depth limit")


class _Scope:
    """Collect locals over the whole block, including stores after a return."""

    def __init__(self, owner, max_nodes):
        if owner.descendant_count > max_nodes or owner.end_byte - owner.start_byte > 131072:
            raise _Unknown("scope size limit")
        self.module = owner.type == "module"
        self.body = owner if self.module else _field(owner, "body")
        self.parameters = {}
        self.locals = {}
        self.sites = {}
        self.not_reads = set()
        self.external = set()
        self.effects = []
        self.mentions = {}
        if not self.module:
            for param in _parameters(_field(owner, "parameters")):
                key = _name(param)
                if key in self.parameters:
                    raise _Unknown("duplicate parameter")
                self.parameters[key] = self.locals[key] = param
        self._scan(self.body, 0, False)

    def _scan(self, node, depth, nested):
        if depth > _MAX_DEPTH:
            raise _Unknown("syntax depth limit")
        kind = node.type
        if kind == "named_expression":
            # Even an inner definition's default may write the enclosing scope.
            raise _Unknown("assignment expression")
        if kind in ("nonlocal_statement", "global_statement"):
            self.external.update(_name(item) for item in _children(node))
        if not nested:
            if kind in _UNSUPPORTED or self.module and kind == "return_statement":
                raise _Unknown("unsupported binding or control")
            if kind == "identifier" and node not in self.not_reads and not _label(node):
                self.mentions.setdefault(_name(node), []).append(node)
            if kind == "call":
                callee = _field(node, "function")
                if callee.type == "identifier" and _name(callee) in {"exec", "eval", "locals", "globals", "vars"}:
                    raise _Unknown("dynamic namespace")
                self.effects.append(node)
            names = ()
            if kind in ("assignment", "augmented_assignment", "for_statement"):
                names = _targets(_field(node, "left"))
            elif kind == "delete_statement":
                names = _targets(_children(node)[0])
            elif kind in ("import_statement", "import_from_statement"):
                names = _import_names(node)
                self.effects.append(node)
            elif kind == "as_pattern":
                names = _targets(_field(node, "alias"))
            elif kind in ("function_definition", "class_definition"):
                names = (_field(node, "name"),)
                nested = True
                if (kind == "class_definition" or node.parent.type == "decorated_definition"
                        or any(p.type.endswith("default_parameter")
                               for p in _children(_field(node, "parameters")))):
                    self.effects.append(node)
            for item in names:
                key = _name(item)
                self.locals.setdefault(key, item)
                self.sites.setdefault(node, {})[key] = item
                if kind != "augmented_assignment":
                    self.not_reads.add(item)
        for child in _children(node):
            self._scan(child, depth + 1, nested)


class _Found(Exception):
    pass


class _Flow:
    """Walk paths to one selected read. The two bits describe structural paths."""

    def __init__(self, scope, point, standard_module):
        self.scope = scope
        self.point = point
        self.key = _name(point)
        self.standard_module = standard_module
        self.evidence = []
        self.steps = 0

    def _record(self, role, node):
        if len(self.evidence) >= _MAX_EVIDENCE:
            raise _Unknown("evidence limit")
        self.evidence.append((role, node))

    def run(self):
        scope, key = self.scope, self.key
        if self.point in scope.not_reads or key in scope.external or key not in scope.locals:
            raise _Unknown("no ordinary local read")
        if len(scope.mentions.get(key, ())) > 128:
            raise _Unknown("name use limit")
        if scope.module:
            for effect in scope.effects:
                if effect.end_byte <= self.point.start_byte and key not in scope.sites.get(effect, {}):
                    raise _Unknown("possible module namespace change")
        state = _MISSING
        if key in scope.parameters:
            state = _ASSIGNED
            self._record("parameter", scope.parameters[key])
        else:
            self._record("lexical-binding", scope.locals[key])
        try:
            self._block(scope.body, state)
        except _Found as found:
            state = found.args[0]
            if scope.module and state & _MISSING:
                if not self.standard_module or key in _BUILTINS or key.startswith("__"):
                    raise _Unknown("module or builtins fallback")
            self._record("read", self.point)
            return _STATUS[state]
        raise _Unknown("no reachable ordinary read")

    def _read(self, node, state):
        if not state or node is None:
            return
        selected = _inside(node, self.point)
        if state & _MISSING:
            end = self.point.start_byte if selected else node.end_byte
            if any(node.start_byte <= ref.start_byte < end for ref in self.scope.mentions.get(self.key, ())):
                raise _Unknown("earlier name load may fail")
        if selected:
            raise _Found(state)

    def _write(self, node, state, role):
        item = self.scope.sites.get(node, {}).get(self.key)
        if item is None or not state:
            return state
        self._record(role, item)
        if role == "delete":
            return _MISSING if state & _ASSIGNED else 0
        if role == "update" and not state & _ASSIGNED:
            return 0
        return _ASSIGNED

    def _changes(self, block):
        return any(self.key in names and _inside(block, node)
                   for node, names in self.scope.sites.items())

    def _block(self, block, state):
        for statement in _children(block):
            if not state:
                break
            self.steps += 1
            if self.steps > 2048:
                raise _Unknown("statement budget")
            state = self._statement(statement, state)
        return state

    def _statement(self, node, state):
        kind = node.type
        if kind == "expression_statement":
            for expr in _children(node):
                if expr.type in ("assignment", "augmented_assignment"):
                    right = expr.child_by_field_name("right")
                    if right is None:  # a bare annotation has no value
                        continue
                    if right.type == "assignment":
                        raise _Unknown("chained assignment")
                    self._read(expr, state)
                    role = "update" if expr.type == "augmented_assignment" else "assignment"
                    state = self._write(expr, state, role)
                else:
                    self._read(expr, state)
            return state
        if kind == "delete_statement":
            self._read(node, state)
            return self._write(node, state, "delete")
        if kind in ("import_statement", "import_from_statement"):
            return self._write(node, state, "import")
        if kind == "decorated_definition":
            node = _field(node, "definition")
            kind = node.type
        if kind in ("function_definition", "class_definition"):
            return self._write(node, state, "definition")
        if kind in ("return_statement", "raise_statement"):
            self._read(node, state)
            return 0
        if kind == "if_statement":
            return self._conditional(node, state)
        if kind == "for_statement":
            return self._loop(node, state)
        if kind == "with_statement":
            return self._with(node, state)
        if kind == "try_statement":
            return self._try(node, state)
        if kind in ("pass_statement", "global_statement", "nonlocal_statement", "future_import_statement"):
            return state
        raise _Unknown("unsupported statement")

    def _conditional(self, node, state):
        result = 0
        for clause in (node, *node.children_by_field_name("alternative")):
            if clause.type == "else_clause":
                return result | self._block(_field(clause, "body"), state)
            condition = _field(clause, "condition")
            self._read(condition, state)
            self._record("guard", condition)
            test = _truth(condition)
            if test is not False:
                result |= self._block(_field(clause, "consequence"), state)
            if test is True:
                return result
        return result | state

    def _loop(self, node, state):
        if node.child_by_field_name("alternative") is not None:
            raise _Unknown("loop else")
        source, body = _field(node, "right"), _field(node, "body")
        self._read(source, state)
        fixed = source.type in ("list", "tuple") and not any(
            item.type == "list_splat" for item in _children(source))
        if fixed and not _children(source):
            return state
        if (self.key not in self.scope.sites.get(node, {}) and self._changes(body)
                and _inside(body, self.point)):
            raise _Unknown("loop-carried read")
        self._record("iteration", source)
        entered = self._write(node, state, "for-target")
        after = self._block(body, entered)
        return after if fixed else state | after

    def _with(self, node, state):
        clause, body = _children(node)
        items = _children(clause)
        if len(items) != 1:
            raise _Unknown("multiple context managers")
        value = _field(items[0], "value")
        self._read(value, state)
        if value.type == "as_pattern":
            alias = _field(value, "alias")
            if len(_children(alias)) != 1 or _children(alias)[0].type != "identifier":
                raise _Unknown("context unpacking")
            state = self._write(value, state, "context")
        if not _inside(body, self.point) and self._changes(body):
            raise _Unknown("possible suppressed failure")
        return self._block(body, state)

    def _try(self, node, state):
        body = _field(node, "body")
        normal = self._block(body, state)
        clauses = [x for x in _children(node) if x != body]
        if len(clauses) != 1 or clauses[0].type != "except_clause":
            raise _Unknown("complex exception flow")
        handler = clauses[0]
        if any(c.type == "*" for c in handler.children):
            raise _Unknown("exception group")
        value = handler.child_by_field_name("value")
        binds = self.key in self.scope.sites.get(value, {})
        if self._changes(body) and (not binds or _inside(value, self.point)):
            raise _Unknown("partial exception flow")
        if not any(_inside(body, effect) for effect in self.scope.effects) and not any(
                s.type == "raise_statement" for s in _children(body)):
            raise _Unknown("no modeled handler entry")
        self._read(value, state)
        caught = self._write(value, state, "exception") if binds else state
        out = self._block(_children(handler)[-1], caught)
        if binds and out:
            self._record("exception-cleanup", self.scope.sites[value][self.key])
            out = _MISSING
        return normal | out


def _offset(node):
    return {"start": node.start_byte, "end": node.end_byte}


class PythonBindings:
    """Own one immutable parsed file. No lookup outside this syntax tree.

    A module's missing-name proof requires an explicit opt-in to the ordinary
    first-execution namespace and the running interpreter's builtin names.
    """

    def __init__(self, file: str, root: Node, *, standard_module: bool = False, max_nodes: int = 4096):
        self.file = file
        self.root = root
        self.standard_module = standard_module
        self.max_nodes = min(max_nodes, 4096)
        self._scopes = {}
        self._answers = {}

    def describe(self, node: Node) -> dict:
        if node in self._answers:
            return deepcopy(self._answers[node])
        result = {"complete": False, "status": "unknown", "reasons": [],
                  "scope": None, "byteOffset": _offset(node), "evidence": []}
        owner = None
        try:
            if self.root.type != "module" or self.root.has_error or node.type != "identifier":
                raise _Unknown("requires parsed Python identifier")
            owner = _scope_of(self.root, node)
            result["scope"] = "module" if owner == self.root else "function"
            if owner == self.root:
                model = (f"standard builtins of Python {sys.version_info.major}.{sys.version_info.minor}"
                         if self.standard_module else "unspecified builtin namespace")
                result["assumptions"] = [model, "ordinary module initialization"]
            if owner not in self._scopes:
                if len(self._scopes) >= 32:
                    self._scopes.pop(next(iter(self._scopes)))
                try:
                    self._scopes[owner] = _Scope(owner, self.max_nodes)
                except _Unknown as error:
                    self._scopes[owner] = str(error)
            if isinstance(self._scopes[owner], str):
                raise _Unknown(self._scopes[owner])
            flow = _Flow(self._scopes[owner], node, self.standard_module)
            status = flow.run()
            evidence = [{"file": self.file, "role": role, "line": item.start_point.row + 1,
                         "byteOffset": _offset(item)} for role, item in flow.evidence]
            result.update(complete=True, status=status, evidence=evidence)
        except _Unknown as error:
            result["reasons"] = [str(error)]
        except (IndexError, ValueError):
            result["reasons"] = ["unsupported Python syntax"]
        if owner is None:
            return result
        if len(self._answers) >= 256:
            self._answers.pop(next(iter(self._answers)))
        self._answers[node] = deepcopy(result)
        return result
