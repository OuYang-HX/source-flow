"""Bounded return-category agreement for well-typed, closed Java declarations.

The supplied owner index must cover all competing declarations. The implicit
root contributes no overloads. No attempt is made to rank conversions.
"""

from __future__ import annotations

from types import MappingProxyType

from tree_sitter import Node

from .direct_calls import Unresolved, arguments, parameters
from .java_scopes import JavaScopes
from .model import children
from .result_shapes import _TYPES, _name, _simple
from .symbols import _modifiers


class _Unknown(Exception):
    pass


def _require(ok, reason):
    if not ok:
        raise _Unknown(reason)


def _unknown(reason):
    return "unknown", (), reason


class ConsensusResults:
    """A single method's bounded, lazily populated declaration and call caches."""

    def __init__(self, owners, file: str, method: Node):
        self._owners = owners
        self._file = file
        self._method = method
        self._ready = False
        self._failure = None
        self._remaining = 32768
        self._answers = {}
        self._classes = {}
        self._lines = {}
        self._names = {}
        self._signatures = {}

    def _charge(self, amount):
        self._remaining -= amount
        _require(self._remaining >= 0, "budget")

    def _reuse(self, cache, limit, key, build):
        saved = cache.get(key)
        if saved is not None:
            costs, result = saved
            for amount in costs:
                self._charge(amount)
            return result
        costs = []

        def charge(amount):
            self._charge(amount)
            costs.append(amount)

        result = build(key, charge)
        if len(cache) < limit:
            cache[key] = tuple(costs), result
        return result

    @staticmethod
    def _build_members(owner, charge):
        body = owner.child_by_field_name("body")
        _require(body and body.child_count <= 512, "budget")
        charge(body.child_count + 1)
        fields, methods = set(), {}
        for member in children(body):
            _require(member.type not in _TYPES, "nested-type")
            if member.type == "field_declaration":
                charge(member.child_count)
                for decl in member.children_by_field_name("declarator"):
                    fields.add(_name(decl.child_by_field_name("name")))
            elif member.type == "method_declaration":
                name = _name(member.child_by_field_name("name"))
                methods.setdefault(name, []).append(member)
        return frozenset(fields), MappingProxyType({k: tuple(v) for k, v in methods.items()})

    def _members(self, owner):
        if owner not in self._classes:
            _require(len(self._classes) < 48, "budget")
            self._classes[owner] = self._reuse(self._owners._member_cache, 256, owner, self._build_members)
        return self._classes[owner]

    def _line(self, owner):
        if owner not in self._lines:
            self._charge(32)
            chain = self._owners.lineage(owner)
            _require(0 < len(chain) <= 16, "budget")
            _require(chain[0] == owner and len(set(chain)) == len(chain), "hierarchy")
            self._lines[owner] = chain
        return self._lines[owner]

    def _prepare(self):
        method = self._method
        _require(isinstance(method, Node) and method.type in {"method_declaration", "constructor_declaration"}
                 and method.child_by_field_name("body") and not method.has_error, "method")
        _require(method.descendant_count <= 8192, "budget")
        self._charge(method.descendant_count)
        self._owner = self._owners.owner(self._file, method)
        parameters(method, "java")
        self._static = "static" in _modifiers(method)
        # Return shape needs only the declaration visible here, not a full
        # value and write index. Keep the same nested-declaration boundary.
        self._body = method.child_by_field_name("body")
        self._lexical = JavaScopes(method)
        _require(not self._lexical.has_nested, "nested-scope")
        self._caller = self._line(self._owner)
        self._fields = set()
        for owner in self._caller:
            self._fields.update(self._members(owner)[0])
        self._ready = True

    def _resolve(self, spelling):
        if spelling not in self._names:
            self._charge(32)
            self._names[spelling] = self._owners.resolve(self._owner, spelling.decode())
        return self._names[spelling]

    def _local(self, base, decl):
        definition = decl.parent
        _require(not definition.child_by_field_name("dimensions"), "receiver-type")
        if definition.type == "variable_declarator":
            _require(definition.end_byte <= base.start_byte, "receiver-scope")
            definition = definition.parent
            _require(definition.type == "local_variable_declaration", "receiver-type")
        elif definition.type == "resource":
            _require(definition.end_byte <= base.start_byte, "receiver-scope")
        else:
            _require(definition.type in {"formal_parameter","catch_formal_parameter","enhanced_for_statement"},
                     "receiver-type")
        if definition.type == "catch_formal_parameter":
            options = [n for n in children(definition) if n.type == "catch_type"]
            _require(len(options) == 1 and len(children(options[0])) == 1, "receiver-type")
            hint = _simple(children(options[0])[0])
        else:
            hint = _simple(definition.child_by_field_name("type"))
        _require(hint != _name(base), "shadowed")
        return self._resolve(hint)

    def _receiver(self, base):
        if base is None:
            return self._caller, self._static
        if base.type in {"this", "super"}:
            _require(not self._static, "static-context")
            chain = self._caller if base.type == "this" else self._caller[1:]
            _require(chain, "hierarchy")
            return chain, False
        if base.type == "object_creation_expression":
            hint = base.child_by_field_name("type")
            args = base.child_by_field_name("arguments")
            _require(base.child_count <= 16 and args and children(base) == [hint, args], "receiver-form")
            return self._line(self._resolve(_simple(hint))), False
        _require(base.type == "identifier", "receiver-form")
        name = _name(base)
        _require(name not in self._fields, "shadowed")
        decl = self._lexical.lookup(base)
        if decl is not None:
            return self._line(self._local(base, decl)), False
        return self._line(self._resolve(name)), True

    @staticmethod
    def _build_signature(method, charge):
        charge(1 + method.child_count)
        params = method.child_by_field_name("parameters")
        _require(params and not method.child_by_field_name("type_parameters"), "signature")
        charge(params.descendant_count)
        names = parameters(method, "java", declaration=True)
        hint = method.child_by_field_name("type")
        _require(hint and not method.child_by_field_name("dimensions"), "signature")
        for item in children(method):
            if item.type == "modifiers":
                charge(item.child_count)
        mods = _modifiers(method)
        _require(method.child_by_field_name("body") or "abstract" in mods, "signature")
        return len(names), frozenset(mods), hint

    def _signature(self, method):
        if method not in self._signatures:
            self._signatures[method] = self._reuse(
                self._owners._signature_cache, 2048, method, self._build_signature)
        return self._signatures[method]

    def _lookup(self, invocation):
        current = invocation
        for _ in range(96):
            self._charge(1)
            if current == self._body:
                break
            _require(current and current.type not in _TYPES and current.type not in {
                "class_body", "method_declaration", "constructor_declaration", "lambda_expression",
            }, "call-scope")
            current = current.parent
        else:
            raise _Unknown("budget")
        args = arguments(invocation, "java")
        base = invocation.child_by_field_name("object")
        ident = invocation.child_by_field_name("name")
        actuals = invocation.child_by_field_name("arguments")
        _require(children(invocation) == ([base] if base else []) + [ident, actuals], "call-form")
        name = _name(ident)
        chain, static_only = self._receiver(base)
        hints = []
        for owner in chain:
            self._charge(1)
            for method in self._members(owner)[1].get(name, ()):
                self._charge(1)
                arity, mods, hint = self._signature(method)
                if arity != len(args):
                    continue
                if "private" in mods and (owner != self._owner or owner != chain[0]):
                    continue
                if static_only and "static" not in mods:
                    continue
                _require(len(hints) < 16, "evidence-limit")
                hints.append(hint)
        _require(hints, "no-candidate")
        kinds = {"void" if hint.type == "void_type" else "value" for hint in hints}
        _require(len(kinds) == 1, "mixed-results")
        return kinds.pop(), tuple(hints), None

    def classify(self, invocation: Node) -> tuple[str, tuple[Node, ...], str | None]:
        if not isinstance(invocation, Node) or invocation.type != "method_invocation":
            return _unknown("call-form")
        if self._failure:
            return _unknown(self._failure)
        if invocation in self._answers:
            return self._answers[invocation]
        if len(self._answers) >= 256 or self._remaining <= 0:
            return _unknown("budget")
        try:
            if not self._ready:
                self._prepare()
            answer = self._lookup(invocation)
        except _Unknown as exc:
            answer = _unknown(exc.args[0])
        except (Unresolved, UnicodeError):
            answer = _unknown("unresolved")
        if not self._ready:
            self._failure = answer[2]
        self._answers[invocation] = answer
        return answer
