"""Source-only, ordered exception transfers within one Java or Python function.

Normal, return and exceptional transfers remain separate until a handler or
cleanup changes them. A throw site identifies a fresh exception only in this
acyclic fragment. Re-throwing preserves that identity.
"""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass

from tree_sitter import Node

from .arguments import _at, _atom
from .binding_paths import _Locals
from .control_plus import _clause_body
from .direct_calls import Unresolved, _require
from .model import children, text
from .py_bindings import _Scope, _Unknown, _name as _py_name
from .structure import enclosing, position
from .symbols import Owner


# Closed subsets of the Java SE 25 and Python 3.12 hierarchies. Unrecognized
# types are not negative matches. No host-runtime exception lookup is used.
_JAVA = {
    "Throwable": None, "Exception": "Throwable", "Error": "Throwable",
    "AssertionError": "Error", "RuntimeException": "Exception",
    "NumberFormatException": "IllegalArgumentException",
    "ArrayIndexOutOfBoundsException": "IndexOutOfBoundsException",
    "StringIndexOutOfBoundsException": "IndexOutOfBoundsException",
    **dict.fromkeys(("IllegalArgumentException", "IllegalStateException", "ArithmeticException",
                     "NullPointerException", "ClassCastException", "UnsupportedOperationException",
                     "IndexOutOfBoundsException"), "RuntimeException"),
}
_PYTHON = {
    "BaseException": None, "Exception": "BaseException", "KeyboardInterrupt": "BaseException",
    "SystemExit": "BaseException", "ZeroDivisionError": "ArithmeticError", "OverflowError": "ArithmeticError",
    "FloatingPointError": "ArithmeticError", "IndexError": "LookupError", "KeyError": "LookupError",
    "NotImplementedError": "RuntimeError", "UnboundLocalError": "NameError",
    **dict.fromkeys(("AssertionError", "ValueError", "TypeError", "ArithmeticError", "LookupError",
                     "RuntimeError", "AttributeError", "NameError", "EOFError"), "Exception"),
}
_THROWS = {"java": "throw_statement", "python": "raise_statement"}
_LITERALS = {"true", "false", "null_literal", "none", "decimal_integer_literal", "integer",
             "decimal_floating_point_literal", "float", "character_literal", "string_literal"}


def _field(node, role):
    item = node.child_by_field_name(role)
    _require(item, "missing syntax field")
    return item


def _one(node):
    items = children(node)
    _require(len(items) == 1, "expected a single expression")
    return items[0]


def _plain(node):
    if node.type in _LITERALS:
        return True
    return node.type == "string" and all(c.type != "interpolation" for c in children(node))


def _base(node):
    result = dict(kind="exception-route", scope="current-function", complete=False,
                  selectedStep=None, selectedException=None, outgoingException=None,
                  selectedEscapes=None, exitsExceptionally=None, completion="unknown", steps=[], assumptions=[])
    if isinstance(node, Node):
        result.update(position(node))
    return result


@dataclass(frozen=True, slots=True)
class _Exception:
    name: str
    origin: Node


@dataclass(frozen=True, slots=True)
class _Exit:
    kind: str
    exception: _Exception | None = None


_NORMAL, _RETURN = _Exit("normal"), _Exit("return")


class _Analysis:
    def __init__(self, flow, file, unit):
        self.file, self.unit = file, unit
        self.java = unit.lang == "java"
        self.parents = _JAVA if self.java else _PYTHON
        self.steps, self.throws, self.aliases = [], {}, {}
        self.remaining = 8192
        root, method = flow.ev.root_of(file), unit.node
        _require(root and not root.has_error and root.descendant_count <= 8192 and root.end_byte <= 262144
                 and method.descendant_count <= 2048 and not method.has_error, "incomplete or excessive syntax")
        self.assumptions = ["valid supplied source", "normal evaluation of supported statements and constructors",
                            "no implicit or asynchronous exceptions"]
        if self.java:
            _require(method.type == "method_declaration", "expected a Java method")
            self.index = flow.resolver.types._java_index()
            self.owner = self.index.owner(file, method)
            _require(isinstance(self.owner, Owner) and self.owner.node.type == "class_declaration",
                     "unconfirmed Java type scope")
            self.assumptions.extend(["standard java.lang hierarchy",
                                     "complete Java type and import context in the supplied snapshot"])
        else:
            _require(method.type == "function_definition" and method.parent == root
                     and not method.child_by_field_name("type_parameters")
                     and not any(c.type == "async" for c in method.children), "expected a top-level Python function")
            module = _Scope(root, 8192)
            local = _Locals(method)
            _require(not module.effects and not module.external and not local.external,
                     "uncertain Python module or external binding")
            self.shadowed = module.locals.keys() | local.locals.keys()
            self.assumptions.extend(["standard Python builtins", "stable module namespace"])

    def charge(self, depth=0):
        self.remaining -= 1
        _require(self.remaining >= 0 and depth <= 16, "exception route work or depth limit exceeded")

    def event(self, kind, site, **values):
        _require(len(self.steps) < 96, "exception route evidence limit exceeded")
        step = dict(kind=kind, site=_at(self.file, site), **values)
        self.steps.append(step)
        return step

    def describe_exception(self, ex):
        if ex is None:
            return None
        namespace = "java.lang." if self.java else "builtins."
        return dict(type=namespace + ex.name, origin=_at(self.file, ex.origin))

    def name(self, node):
        if not self.java:
            return _py_name(node)
        _require(node.type == "identifier" and node.end_byte - node.start_byte <= 256
                 and text(node) == node.text.decode(), "uncertain Java name")
        return text(node)

    def exception_type(self, node):
        self.charge()
        if self.java:
            _require(node.type in {"type_identifier", "scoped_type_identifier"}
                     and node.end_byte - node.start_byte <= 256, "unsupported Java exception syntax")
            token = node.text.decode()
            name = token.removeprefix("java.lang.")
            _require(name in self.parents and self.index._jdk_type(self.owner, token, name),
                     "unresolved or shadowed Java exception type")
        else:
            name = self.name(node)
            _require(name in self.parents and name not in self.shadowed, "unresolved or shadowed Python exception")
        return name

    def fresh(self, node, expr):
        if self.java and expr.type == "null_literal":
            # JLS 14.18 creates the platform exception independently of names
            # that happen to be visible to the method.
            return _Exception("NullPointerException", node)
        if not self.java and expr.type == "identifier":
            return _Exception(self.exception_type(expr), node)
        _require(expr.type == ("object_creation_expression" if self.java else "call"),
                 "expected a direct exception constructor")
        name = _field(expr, "type" if self.java else "function")
        args = _field(expr, "arguments")
        values = children(args)
        _require(children(expr) == [name, args] and len(values) <= 1 and all(_plain(v) for v in values),
                 "unsupported exception constructor arguments")
        return _Exception(self.exception_type(name), node)

    def raise_at(self, node, active):
        items = children(node)
        _require(len(items) <= 1 and not node.child_by_field_name("cause"), "explicit cause outside scope")
        if not items:
            # A bare raise outside a locally established active exception
            # can depend on an enclosing caller. Do not invent RuntimeError.
            _require(not self.java and active is not None, "no proven active exception")
            exception = active
        else:
            expr = _atom(items[0])
            exception = self.aliases.get(self.name(expr)) if expr.type == "identifier" else None
            if exception is None:
                exception = self.fresh(node, expr)
        _require(node not in self.throws, "repeated throw site")
        self.throws[node] = len(self.steps), exception
        self.event("throw" if exception.origin == node else "rethrow", node,
                   exception=self.describe_exception(exception))
        return _Exit("throw", exception)

    def pattern(self, clause):
        if self.java:
            parameter = next((c for c in children(clause) if c.type == "catch_formal_parameter"), None)
            _require(parameter, "missing catch parameter")
            group = next((c for c in children(parameter) if c.type == "catch_type"), None)
            _require(group, "unknown Java catch type")
            values = children(group)
            alias = self.name(_field(parameter, "name"))
        else:
            value = clause.child_by_field_name("value")
            if value is None:
                return None, None
            alias = None
            if value.type == "as_pattern":
                alias = self.name(_one(_field(value, "alias")))
                value = children(value)[0]
            value = _atom(value)
            values = children(value) if value.type == "tuple" else [value]
        # A Python tuple must itself evaluate successfully, even if the
        # first element already matches the current exception.
        _require(0 < len(values) <= 8, "unconfirmed or excessive handler alternatives")
        return {self.exception_type(n) for n in values}, alias

    def handle(self, clause, alias, ex, depth):
        step = self.event("handler", clause, exception=self.describe_exception(ex))
        if alias:
            _require(not self.java or alias not in self.aliases, "ambiguous catch parameter")
            self.aliases[alias] = ex
        result = self.block(_clause_body(clause), ex, depth)
        if alias:
            # Python deletes the alias even if it reused a previous name.
            self.aliases.pop(alias, None)
        effect = "handle" if result.exception is None else "rethrow" if result.exception == ex else "replace"
        step.update(completion=result.kind, effect=effect)
        return result

    def cleanup(self, clause, pending, active, depth):
        step = self.event("finally", clause, pending=pending.kind,
                          pendingException=self.describe_exception(pending.exception))
        result = self.block(_clause_body(clause), pending.exception or active, depth)
        if result == _NORMAL:
            effect = "resume"
        elif pending == _NORMAL:
            effect = "transfer"
        elif pending.exception and pending.exception == result.exception:
            effect = "rethrow"
        elif pending.exception and result == _RETURN:
            effect = "suppress"
        else:
            effect = "override"
        step.update(completion=result.kind, effect=effect)
        return pending if result == _NORMAL else result

    def protect(self, node, active, depth):
        body = _field(node, "body")
        handlers, other, final = [], None, None
        for clause in children(node):
            if clause == body:
                continue
            if clause.type in {"except_clause", "catch_clause"}:
                _require(len(handlers) < 16 and not any(c.type == "*" for c in clause.children),
                         "unsupported handler group")
                # Newer parsers can accept Python 3.14's unparenthesized
                # lists as several 'value' fields. Never inspect just one.
                _require(self.java or len(clause.children_by_field_name("value")) <= 1,
                         "unsupported multiple Python handler expressions")
                handlers.append(clause)
            elif clause.type == "else_clause":
                other = clause
            elif clause.type == "finally_clause":
                final = clause
            else:
                raise Unresolved("unsupported protected region")
        pending = self.block(body, active, depth)
        if pending.exception:
            ex, ancestors = pending.exception, set()
            name = ex.name
            while name:
                ancestors.add(name)
                name = self.parents[name]
            for clause in handlers:
                accepted, alias = self.pattern(clause)
                if accepted is None or not accepted.isdisjoint(ancestors):
                    pending = self.handle(clause, alias, ex, depth)
                    break
        elif pending == _NORMAL and other:
            self.event("else", other)
            pending = self.block(_clause_body(other), active, depth)
        return self.cleanup(final, pending, active, depth) if final else pending

    def simple_write(self, node):
        if self.java and node.type == "local_variable_declaration":
            _require(_field(node, "type").type in {"integral_type", "floating_point_type", "boolean_type"}
                     and all(not d.child_by_field_name("dimensions") and _plain(_field(d, "value"))
                             for d in node.children_by_field_name("declarator")), "unproved local initialization")
        else:
            assignment = _one(node)
            _require(assignment.type == ("assignment_expression" if self.java else "assignment")
                     and _plain(_field(assignment, "right")), "unproved statement completion")
            target = _field(assignment, "left")
            name = self.name(target)
            if self.java:
                decl = self.unit.bindings.declaration(target)
                _require(_field(assignment, "operator").type == "=" and decl and name not in self.aliases
                         and decl.parent.type == "variable_declarator"
                         and decl.parent.parent.type == "local_variable_declaration"
                         and _field(decl.parent.parent, "type").type in {
                             "integral_type", "floating_point_type", "boolean_type"}, "unproved primitive write")
            else:
                self.aliases.pop(name, None)
        self.event("write", node)

    def statement(self, node, active, depth):
        self.charge(depth)
        kind = node.type
        if kind == _THROWS[self.unit.lang]:
            return self.raise_at(node, active)
        if kind == "try_statement":
            return self.protect(node, active, depth + 1)
        if kind == "return_statement":
            parts = children(node)
            _require(len(parts) <= 1, "unproved return expression")
            if parts:
                value = _atom(parts[0])
                _require(_plain(value) or value.type == "identifier" and self.name(value) in self.aliases,
                         "unproved return expression")
            self.event("return", node)
            return _RETURN
        if kind == "block":
            return self.block(node, active, depth + 1)
        if kind == "if_statement":
            flag = _atom(_field(node, "condition"))
            _require(flag.type in {"true", "false"}, "undetermined branch")
            parts = node.children_by_field_name("alternative")
            _require(len(parts) <= 1, "unsupported alternatives")
            target = _field(node, "consequence") if flag.type == "true" else next(iter(parts), None)
            if target is None:
                return _NORMAL
            if target.type == "else_clause":
                target = _clause_body(target)
                _require(target, "missing else body")
            return self.statement(target, active, depth + 1)
        if kind in {"local_variable_declaration", "expression_statement"}:
            self.simple_write(node)
        else:
            _require(kind in {"pass_statement", "empty_statement"}, "unsupported control or effects")
        return _NORMAL

    def block(self, node, active, depth):
        self.charge(depth)
        _require(node and node.type == "block", "missing statement block")
        for statement in children(node):
            result = self.statement(statement, active, depth)
            if result != _NORMAL:
                return result
        return _NORMAL

    def trace(self):
        result = self.block(_field(self.unit.node, "body"), None, 0)
        origins = {site: (index, self.describe_exception(ex), result.exception == ex)
                   for site, (index, ex) in self.throws.items()}
        details = dict(steps=self.steps, assumptions=self.assumptions, complete=True, reasons=[],
                       completion="fallthrough" if result == _NORMAL else result.kind,
                       exitsExceptionally=result.kind == "throw",
                       outgoingException=self.describe_exception(result.exception))
        return origins, details


class _Cache:
    """One detached trace per snapshot and function, shared across throw sites."""

    def __init__(self):
        self.results = OrderedDict()
        self.weight = 0

    def query(self, flow, file, node, unit):
        key = file, unit.node
        if key not in self.results:
            try:
                origins, details = _Analysis(flow, file, unit).trace()
            except (Unresolved, _Unknown) as exc:
                origins, details = {}, dict(reasons=[str(exc)], steps=[])
            size = 1 + len(origins) + len(details["steps"])
            self.results[key] = origins, details, size
            self.weight += size
            while self.weight > 2048 or len(self.results) > 64:
                self.weight -= self.results.popitem(last=False)[1][2]
        self.results.move_to_end(key)
        origins, details, _ = self.results[key]
        if node not in origins:
            reason = details["reasons"] or ["selected throw not reached in the supported fragment"]
            return dict(_base(node), reasons=list(reason))
        index, exception, escapes = origins[node]
        result = _base(node)
        result.update(details, selectedStep=index, selectedException=exception, selectedEscapes=escapes)
        return deepcopy(result)


def describe(flow, file: str, node: Node, unit) -> dict:
    """Describe only a full, reached explicit throw in the current function."""
    try:
        _require(type(file) is str and len(file) <= 1024 and isinstance(node, Node) and unit
                 and _THROWS.get(unit.lang) == node.type and flow.ev.language_of(file) == unit.lang
                 and flow.ev.exact_node(file, *node.byte_range) == node and unit.node == enclosing(node),
                 "expected a current Java throw or Python raise statement")
        cache = getattr(flow, "_exception_route_cache", None)
        if cache is None:
            cache = flow._exception_route_cache = _Cache()
        return cache.query(flow, file, node, unit)
    except Unresolved as exc:
        reason = str(exc)
    except (ValueError, OverflowError, RecursionError):
        reason = "incomplete or excessive exception route"
    return dict(_base(node), reasons=[reason])
