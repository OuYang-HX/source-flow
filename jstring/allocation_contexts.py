"""Direct call strings with a proven Java allocation as the receiver.

An exact, ordinary new expression has a known run-time class even if
another class in the snapshot overrides the same method. An arbitrary
expression of the declared type does not have this property.
"""
from __future__ import annotations

from functools import partial

from .callers import Callers
from .contexts import Contexts, _Query
from .direct_calls import Unresolved, _CACHE_LIMIT, _require
from .integer_storage import IntegerFlow
from .integer_writes import _embedded
from .ir import Instructions
from .model import children, text
from .partition import PartitionCalls, _instructions
from .predicates import JAVA_STORAGE, declared, truth
from .structure import enclosing
from .symbols import Owner, _modifiers
from .type_facts import _Inference
from .typed_calls import _DispatchLimit


def _ordinary_class(target):
    node = target.node
    if (node.type != "class_declaration" or node.child_by_field_name("type_parameters")
            or node.descendant_count > 8192 or "abstract" in _modifiers(node)):
        return False
    body = node.child_by_field_name("body")
    # Only an implicit zero-argument constructor. Initializers and
    # constructor bodies can involve callbacks before the selected call.
    return body and body.named_child_count <= 128 and all(c.type == "method_declaration" for c in children(body))


def _top_level(index, owner, name, *, on_demand=False):
    """Look up a simple type, without trusting an omitted supertype."""
    node, root = owner.node, owner.node.parent
    _require(not index._incomplete and len(name) <= 256 and name.replace("$", "_").isidentifier(),
             "incomplete type environment")
    _require((root, "*") not in index._static and (root, name) not in index._static and
             (node, name) not in index._nested and name not in index._member_bindings(owner)[0],
             "ambiguous top-level type")
    candidates = index._candidates(owner, name)
    if not candidates and on_demand:
        # Explicit opt-in only. Assume the snapshot includes all possible
        # declarations with this superclass spelling, including implicit imports.
        packages = index._imports.get((root, "*"), set())
        _require(len(packages) <= 32, "too many import candidates")
        candidates = {p+"."+name for p in packages | {"java.lang"} if p+"."+name in index._types}
    _require(len(candidates) == 1, "no unique supplied type")
    path, = candidates
    matches = index._types.get(path, ())
    _require(len(matches) == 1 and matches[0].type == "class_declaration",
             "no unique supplied class")
    cls = Owner(path, matches[0])
    prefix = path.rpartition(".")[0]
    for _ in range(32):
        if not prefix:
            break
        _require(prefix not in index._types, "ambiguous package name")
        prefix = prefix.rpartition(".")[0]
    else:
        raise Unresolved("qualified name nesting limit exceeded")
    _require(not index._access(owner, cls, {"public"}), "inaccessible class")
    return cls


def _parents(index, owner, closed):
    """Prove absence of inherited member types in a short plain class chain."""
    chain = []
    current = Owner(owner.qualified_name, owner.node)
    for _ in range(8):
        node = current.node
        _require(node.type == "class_declaration" and not node.child_by_field_name("interfaces")
                 and not node.child_by_field_name("type_parameters"), "unsupported class ancestry")
        clause = node.child_by_field_name("superclass")
        if clause is None:
            return tuple(chain)
        parts = children(clause)
        _require(len(parts) == 1 and parts[0].type == "type_identifier" and
                 parts[0].end_byte-parts[0].start_byte <= 256, "expected a simple superclass")
        current = _top_level(index, current, text(parts[0]), on_demand=closed)
        parent = current.node
        body = parent.child_by_field_name("body")
        _require(parent != owner.node and parent not in chain and parent.descendant_count <= 8192 and
                 body and body.named_child_count <= 128 and "final" not in _modifiers(parent) and
                 all(c.type in {"field_declaration", "constructor_declaration", "method_declaration",
                                "block", "static_initializer"} for c in children(body)),
                 "cyclic, ambiguous or unsupported superclass")
        chain.append(parent)
    raise Unresolved("class hierarchy depth limit exceeded")


class AllocationCalls(PartitionCalls):
    _java_receivers = PartitionCalls._java_receivers | {"parenthesized_expression", "method_invocation"}

    def __init__(self, evaluator, *, unit_for, closed=False):
        super().__init__(evaluator, unit_for=unit_for)
        self.proofs = {}
        self._eligible = {}
        self._chains = {}
        self.closed = closed

    def _chain(self, index, owner):
        if owner.node not in self._chains:
            try:
                self._chains[owner.node] = _parents(index, owner, self.closed)
            except Unresolved as exc:
                self._chains[owner.node] = str(exc)
        value = self._chains[owner.node]
        if isinstance(value, str):
            raise Unresolved(value)
        return value

    def _factory(self, index, owner, expr):
        """One resolved no-argument static method, returning a fresh object or null."""
        qualifier = expr.child_by_field_name("object")
        args = expr.child_by_field_name("arguments")
        token = expr.child_by_field_name("name")
        _require(args and not children(args) and not expr.child_by_field_name("type_arguments")
                 and token and (not qualifier or qualifier.type == "identifier"), "unsupported factory invocation")
        method = index.direct_method(owner, text(qualifier) if qualifier else None, text(token))
        if isinstance(method, str):
            raise Unresolved(method)
        file = self._locations[method.parent.parent.parent]
        _require(method.descendant_count <= 128 and "static" in _modifiers(method) and
                 not self._signature(file, method) and not method.child_by_field_name("dimensions"),
                 "expected a static zero-argument factory")
        descriptor = method.child_by_field_name("type")
        _require(descriptor and descriptor.type == "type_identifier" and
                 descriptor.end_byte-descriptor.start_byte <= 256, "unsupported factory return type")
        statements = children(method.child_by_field_name("body"))
        _require(len(statements) == 1 and statements[0].type == "return_statement" and
                 len(children(statements[0])) == 1, "expected a single factory return")
        selected = children(statements[0])[0]
        inside = index.owner(file, selected)
        _require(isinstance(inside, Owner), "unsupported factory owner")
        name = text(descriptor)
        target = _top_level(index, inside, name)
        _require(selected.type in {"object_creation_expression", "null_literal"}
                 and selected.end_byte-selected.start_byte <= 512, "unsupported factory result")
        return file, selected, target, name

    def _origin(self, index, owner, receiver):
        locals_ = None
        bindings = []
        expr = receiver
        for _ in range(16):
            _require(expr and expr.end_byte-expr.start_byte <= 512 and expr.named_child_count <= 16,
                     "large allocation receiver")
            if expr.type == "parenthesized_expression":
                items = children(expr)
                _require(len(items) == 1, "expected one receiver")
                expr = items[0]
                continue
            if expr.type == "identifier":
                if locals_ is None:
                    locals_ = self.types._locals(enclosing(receiver), "java")
                initial = locals_.initializer(expr)
                decl = locals_.declaration(expr)
                if not initial or not decl:
                    return None
                _require(initial.end_byte <= expr.start_byte and decl.parent.type == "variable_declarator"
                         and not decl.parent.child_by_field_name("dimensions")
                         and decl.parent.parent.type == "local_variable_declaration",
                         "receiver is not a directly initialized local")
                hint = decl.parent.parent.child_by_field_name("type")
                _require(hint and hint.type == "type_identifier" and hint.end_byte-hint.start_byte <= 256,
                         "unsupported alias declaration")
                bindings.append((decl, text(hint)))
                expr = initial
                continue
            factory, declared_target, name = None, None, None
            if expr.type == "method_invocation":
                source, selected, declared_target, name = self._factory(index, owner, expr)
                factory = expr, source
                expr = selected
            if expr.type == "object_creation_expression":
                hint = expr.child_by_field_name("type")
                args = expr.child_by_field_name("arguments")
                _require(hint and hint.type == "type_identifier" and args and not children(args)
                         and children(expr) == [hint, args], "expected ordinary unqualified creation")
                _require(not name or name == text(hint), "factory changed receiver type")
                name = text(hint)
            elif expr.type == "null_literal":
                # Still need overload selection. Static methods can be
                # invoked using a null reference (JLS 15.12.4.1).
                name = name or next((t for _, t in bindings if t != "var"), None)
                _require(name, "untyped null receiver")
            else:
                return None
            _require(all(t in (name, "var") for _, t in bindings), "changed receiver type")
            # A declared same-package type or a single import shadows
            # on-demand imports (JLS 6.4.1). Never infer a missing type
            # from a wildcard. _resolve also rejects inherited members.
            ancestors = ()
            if owner.node in index._inherited:
                ancestors = self._chain(index, owner)
                target = _top_level(index, owner, name)
                _require(target.node not in index._inherited, "unsupported receiver inheritance")
            else:
                target = index._resolve(owner, name, "")
            if isinstance(target, str):
                raise Unresolved(target)
            _require(not declared_target or target == declared_target, "factory result resolves to another type")
            if target.node not in self._eligible:
                self._eligible[target.node] = _ordinary_class(target)
            _require(self._eligible[target.node], "expected an ordinary class without initializers")
            return target, expr, tuple(decl for decl, _ in bindings), ancestors, factory
        raise Unresolved("allocation chain limit exceeded")

    def _java_method(self, file, node, index, owner, receiver, name):
        if receiver is None or receiver.type not in {"parenthesized_expression", "object_creation_expression",
                                                      "identifier", "method_invocation"}:
            return super()._java_method(file, node, index, owner, receiver, name)
        origin = self._origin(index, owner, receiver)
        if origin is None:
            # Even a final declared type cannot establish non-nullness.
            # The remaining identifier case is a static type qualifier.
            _require(receiver.type == "identifier" and
                     isinstance(index._resolve(owner, text(receiver), ""), Owner),
                     "unproven receiver origin")
            return super()._java_method(file, node, index, owner, receiver, name)
        target, creation, bindings, ancestors, factory = origin
        # Search exactly the freshly constructed class. Access is checked
        # against the real caller after overload selection.
        group = index.method_group(target, None, name, receiver=target)
        if isinstance(group, str):
            raise Unresolved(group)
        _, choices = group
        _require(not node.child_by_field_name("type_arguments"), "explicit invocation type arguments")
        if len(self._levels) >= 12:
            raise _DispatchLimit()
        self._levels.append(1)
        try:
            types = self.types
            types._java_index()
            source = self._locations[target.node.parent]
            method = self._select(file, node, _Inference(types), source, choices)
            _require(method.child_by_field_name("body") and not method.child_by_field_name("type_parameters"),
                     "expected an ordinary method body")
            mods = _modifiers(method)
            _require(not mods.intersection({"abstract", "native"}), "not an ordinary method")
            _require(creation.type != "null_literal" or "static" in mods, "null instance receiver")
            if reason := index._access(owner, target, mods):
                raise Unresolved(reason)
            _require(len(self.proofs) < _CACHE_LIMIT, "receiver proof limit exceeded")
            if len(self._results) < _CACHE_LIMIT:
                self._heights[file, node] = self._levels[-1]
            self.proofs[file, node] = creation, bindings, source, target.node, ancestors, factory
            return method
        except _DispatchLimit:
            if len(self._levels) == 1:
                raise Unresolved("type dispatch nesting limit exceeded") from None
            raise
        finally:
            height = self._levels.pop()
            if self._levels:
                self._levels[-1] = max(self._levels[-1], height+1)


class _Flow(IntegerFlow):
    @staticmethod
    def instructions(unit):
        base = _instructions(unit)
        if (not base.reasons or base.graph is not unit.cfg or
                any(e["kind"] == "exception" for e in base.edges)):
            return base
        if "_allocation_ir" not in unit.__dict__:
            unit._allocation_ir = Instructions(unit, embedded=partial(_embedded, calls=True, fresh=True))
        return unit._allocation_ir


class _AllocationQuery(_Query):
    def constants(self, unit, edge):
        # A sibling operand may prevent entry (JLS 15.7.1). Ascend
        # through wrappers and leftmost eager operands only. An exception
        # in a following sibling does not preclude entry into this call.
        cursor = edge.site
        for _ in range(8):
            parent = cursor.parent
            if parent == unit.node:
                return super().constants(unit, edge)
            if not parent or (parent.named_child_count != 1 and
                              (parent.type != "binary_expression" or
                               parent.child_by_field_name("left") != cursor)):
                return None
            cursor = parent
        return None

    def _view(self, file, unit, node, bindings, call):
        # Across selections, only share the analysis of a single predecessor
        # closure for the same inputs and stop point. All budgets and evidence
        # are still evaluated in the enclosing query, including on hits.
        ir = unit.ir
        if (ir.reasons or unit.node.descendant_count > 128 or len(ir.code) > 8
                or len(bindings) > 8 or node == unit.node):
            return super()._view(file, unit, node, bindings, call)
        stop = node if call else tuple(ir.selected(node))
        cache = self.limits._views
        key = file, ir, stop, tuple(bindings.items())
        if key in cache:
            return cache[key]
        view = super()._view(file, unit, node, bindings, call)
        if (len(cache) < 32 and view.ir is ir and not view.opaque and
                not any(calls for _, calls in view.costs.values())):
            cache[key] = view
        return view

    def at(self, file, unit, node, bindings, *, call=False):
        view = super().at(file, unit, node, bindings, call=call)
        if view is not None:
            _require(not any(n.end_byte <= node.start_byte for n in view.opaque),
                     "unresolved earlier operation")
            for block, row in view.observed.items():
                if not block or not any(arm in {"true", "false"} for _, arm in view.ir.succ[block]):
                    continue
                test = view.ir.nodes[block]
                if test.end_byte <= node.start_byte:
                    _require(test in row and truth(row[test], "java") is not None,
                             "unresolved caller guard")
        return view

    def parameter_type(self, formal, lang, c_bool):
        token = declared(formal, lang, storage=True)
        return "integer" if token in JAVA_STORAGE else token

    def bind(self, edge, view, constants):
        proof = self.flow.resolver.proofs.get((edge.file, edge.site))
        if proof is not None:
            creation, bindings, source, cls, ancestors, factory = proof
            if factory:
                self.note(edge.file, "factory call", factory[0])
            self.note(factory[1] if factory else edge.file,
                      "null static receiver" if creation.type == "null_literal" else "allocation", creation)
            for decl in bindings:
                self.note(edge.file, "receiver alias", decl)
            self.note(source, "exact receiver type", cls.child_by_field_name("name"))
            for parent in ancestors:
                self.note(self.flow.resolver._locations[parent.parent], "caller superclass",
                          parent.child_by_field_name("name"))
        return super().bind(edge, view, constants)

    def value(self, view, node):
        result = super().value(view, node)
        _require(type(result) is bool or abs(result) <= (1 << 53)-1, "value exceeds exact JSON range")
        return result

    def result(self, file, node, unit):
        report = super().result(file, node, unit)
        report["kind"] = "allocation-contexts"
        if self.flow.resolver.closed:
            report["assumptions"] = ["snapshot includes every matching imported superclass declaration"]
        report["limitations"].append("ordinary Java construction and directly resolved instance targets only")
        return report


class AllocationContexts(Contexts):
    def __init__(self, evaluator, unit_for, *, closed=False, **options):
        self._views = {}
        resolver = AllocationCalls(evaluator, unit_for=unit_for, closed=closed)
        flow = _Flow(evaluator, resolver, unit_for)
        super().__init__(flow, Callers(evaluator, resolver, unit_for), **options)

    def _query(self):
        return _AllocationQuery(self)


def describe(flow, file, node, unit, *, contract):
    _require(contract is True and unit.lang == "java", "requires Java and a closed superclass import set")
    if not hasattr(flow, "_closed_contexts"):
        flow._closed_contexts = AllocationContexts(flow.ev, flow.unit_for, closed=True)
    return flow._closed_contexts.describe(file, node, unit)
