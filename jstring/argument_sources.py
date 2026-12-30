"""Bounded reverse routes from a formal or local read to written source sites.

The relation is structural. An alternative is a possible definition or
result arm, a component is part of a written expression. No path denotes
an execution, and paths must not be combined to infer a value.
"""
from __future__ import annotations

from collections import OrderedDict

from tree_sitter import Node

from .callers import CallerIndexUnavailable, Callers
from .direct_calls import Unresolved, parameters
from .scalar import _NUMBER, _parts, scalar
from .structure import FUNCTIONS, enclosing, position


_NATIVE = {"c", "cpp", "rust", "go"}
_LANGUAGES = _NATIVE | {"java", "python", "javascript", "typescript", "tsx", "arkts"}
_LITERAL = _NUMBER | {"string", "string_literal", "true", "false", "null", "none", "null_literal"}
_CALL = {"call", "method_invocation", "call_expression"}
_LIMITATIONS = ("explicit snapshot and resolved plain positional calls only",
                "structural alternatives, no path feasibility or value inference",
                "no heap, control dependence or call return expansion")
_OPERAND = "expression operands only"
_STEPS = 48
_STEP_SITES = {"parameter-argument": 3, "copy": 3, "return-argument": 5}


class _Limit(Exception):
    pass


def _at(file, node):
    return dict(file=file, **position(node))


def _result(paths, reasons, *, indexed=False, unresolved=None, truncated=False):
    return dict(kind="argument-sources", scope="snapshot-resolved-positional",
                complete=bool(paths) and not reasons, reasons=sorted(reasons),
                paths=paths, indexUsed=indexed, unresolvedSites=unresolved,
                truncated=truncated, limitations=list(_LIMITATIONS))


class ArgumentSources:
    """One lazy view of the Inspector's existing reverse index.

    Budgets may be lowered. Charge units on first entry in *each query*
    regardless of whether their local graph has already been materialized.
    With literal_endpoints=True a validated direct literal does not enter
    the caller's local flow. Source, work, depth and output caps still apply.
    """

    def __init__(self, callers: Callers, *, max_depth=6, max_functions=32, max_paths=64,
                 max_sites=256, max_work=8192, literal_endpoints=False):
        limits = max_depth, max_functions, max_paths, max_sites, max_work
        if type(literal_endpoints) is not bool or not isinstance(callers, Callers) or any(
                type(n) is not int or not 0 <= n <= top
                for n, top in zip(limits, (6, 32, 64, 256, 8192), strict=True)):
            raise ValueError("invalid argument source index or limits")
        self.callers = callers
        self.depth, self.functions, self.paths, self.sites, self.work = limits
        self.literal_endpoints = literal_endpoints
        self._cache = OrderedDict()
        self._weight = 0

    def describe(self, file: str, node: Node, unit) -> dict:
        """Return detached JSON. A subsequent query cannot see caller edits."""
        from .inspection import _detach
        return _detach(self._snapshot(file, node, unit))

    def _snapshot(self, file, node, unit):
        """Borrow a report only until Inspector's public detachment boundary."""
        try:
            ev = self.callers.ev
            if (type(file) is not str or len(file) > 1024 or not isinstance(node, Node)
                    or node.type != "identifier" or node.has_error
                    or ev.exact_node(file, *node.byte_range) != node
                    or (lang := ev.language_of(file)) not in _LANGUAGES
                    or (owner := enclosing(node)).type not in FUNCTIONS
                    or self.callers.unit_for(owner, lang) is not unit):
                return _result([], ["expected a formal or local read in this snapshot"])
        except (ValueError, RecursionError):
            return _result([], ["unsupported argument source selection"])
        key = file, node
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key][0]
        query = _Query(self)
        report = query.run(file, node, unit)
        weight = 1 + query.sites + len(query.paths)
        self._weight += weight
        self._cache[key] = report, weight
        while len(self._cache) > 64 or self._weight > 4096:
            self._weight -= self._cache.popitem(last=False)[1][1]
        return report


class _Query:
    def __init__(self, limits, *, returns=False, at=_at):
        self.at = at
        self.returns = returns
        if returns:
            self.return_scopes = {}
            self.return_checks = []
            self.selectors = {}
        self.limits = limits
        self.callers = limits.callers
        self.work = limits.work
        self.sites = 0
        self.paths = []
        self.reasons = set()
        self.signatures = {}
        self.expanded = set() if limits.literal_endpoints else None
        self.exclusions = {}
        self.index = None
        self.indexed = False
        self.literal_kinds = {}
        self.text = {}

    def spend(self, cost=1):
        self.work -= cost
        if self.work < 0:
            raise _Limit("argument source work limit exceeded")

    def end(self, trail, file, node, kind, reason=None, **details):
        if len(self.paths) >= self.limits.paths:
            raise _Limit("argument source path limit exceeded")
        # Repeated prefixes appear repeatedly in the public report. Count
        # rendered locations, not just distinct syntax nodes in the graph.
        count = 1 + ("target" in details)
        count += sum(_STEP_SITES.get(step["kind"], 1) for step in trail)
        if self.sites + count > self.limits.sites:
            raise _Limit("argument source evidence limit exceeded")
        self.spend(1 + len(trail))
        self.sites += count
        reasons = [reason] if reason else []
        if any(step["kind"] == "operand" for step in trail):
            reasons.append(_OPERAND)
        self.reasons.update(reasons)
        terminal = dict(kind=kind, site=self.at(file, node), **details)
        self.paths.append(dict(steps=list(trail), terminal=terminal, complete=not reasons, reasons=reasons))

    def run(self, file, node, unit):
        truncated = False
        try:
            accepted, _ = self.enter(file, unit)
            if not accepted:
                if unit.node in self.exclusions:
                    return _result([], [self.exclusions[unit.node]])
                self.end((), file, node, "unknown", "unsupported function signature")
            elif node in self.signatures[unit.node]:
                self.formal(file, unit, node, (), frozenset(), 0)
            else:
                self.read(file, unit, node, (), frozenset(), 0)
        except _Limit as exc:
            self.reasons.add(str(exc))
            truncated = True
        except RecursionError:
            self.reasons.add("argument source nesting limit exceeded")
            truncated = True
        except ValueError:
            if self.returns:
                raise
            self.reasons.add("unsupported argument source context")
        unresolved = self.index.unresolved.total() if self.index is not None else None
        if self.returns and self.index is not None and self.index.limited:
            self.reasons.add("argument source binding limit exceeded")
            truncated = True
        if unresolved:
            # Candidate names alone miss renamed imports and dynamic calls.
            # Never invent an incoming edge for any of those sites.
            self.reasons.add("unresolved calls in snapshot language group")
        if not self.paths and not self.reasons:
            self.reasons.add("missing argument source")
        return _result(self.paths, self.reasons, indexed=self.indexed,
                       unresolved=unresolved, truncated=truncated)

    def enter(self, file, unit, actual=None):
        owner = unit.node
        if owner not in self.signatures:
            if self.expanded is None and len(self.signatures) >= self.limits.functions:
                raise _Limit("argument source function limit exceeded")
            if owner.descendant_count > 4096 or owner.end_byte - owner.start_byte > 262144:
                raise _Limit("argument source unit limit exceeded")
        # Signature eligibility is independent of whether the edge needs
        # local reaching definitions. A later read in the same caller must
        # still reserve an expansion, even if we already checked a literal.
        if self.expanded is not None and owner not in self.expanded:
            if actual is not None and actual.type == "parenthesized_expression":
                actual = self.ungroup(actual)
            if not (actual is not None and actual.type in _LITERAL and self.literal(actual, unit.lang)):
                if len(self.expanded) >= self.limits.functions:
                    raise _Limit("argument source function limit exceeded")
                self.expanded.add(owner)
        if owner not in self.signatures:
            self.spend(1 + owner.descendant_count)
            try:
                if unit.lang in _NATIVE:
                    from .argument_native import check
                    check(self.callers, file, unit)
                self.signatures[owner] = parameters(owner, unit.lang)
            except Unresolved as exc:
                if unit.lang in _NATIVE:
                    if "limit" in str(exc):
                        raise _Limit("native argument inspection limit exceeded") from None
                    self.exclusions[owner] = str(exc) or "expected a direct native scalar scope"
                self.signatures[owner] = None
        return self.signatures[owner] is not None, actual

    def formal(self, file, unit, param, trail, active, depth):
        self.spend()
        if param in active:
            return self.end(trail, file, param, "cycle", "recursive caller dependency")
        signature = self.signatures[unit.node]
        if param not in signature:
            return self.end(trail, file, param, "unknown", "unmapped parameter")
        index = signature.index(param)
        if self.index is None:
            self.indexed = True
            try:
                self.index = self.callers.index(unit.lang)
            except ValueError as exc:
                if self.returns and not isinstance(exc, CallerIndexUnavailable):
                    raise
                if "limit" in str(exc):
                    raise _Limit("caller index limit exceeded") from None
                return self.end(trail, file, param, "unknown", "unavailable caller index")
        incoming = self.index.calls.get((file, unit.node), ())
        if not incoming:
            return self.end(trail, file, param, "open-parameter", "no resolved caller in snapshot")
        if depth >= self.limits.depth:
            raise _Limit("argument source depth limit exceeded")
        # A diamond has distinct routes through the same formal. Only the
        # current path is active, so a sibling can reuse the local graph.
        for edge in incoming:
            self.spend()
            if (edge.target.params != signature or len(edge.target.arguments) != len(signature)
                    or edge.target.file != file or edge.target.unit != unit.node
                    or len(edge.file) > 1024):
                self.end(trail, file, param, "unknown", "inconsistent incoming binding")
                continue
            actual = edge.target.arguments[index]
            step = dict(kind="parameter-argument", call=self.at(edge.file, edge.site), index=index,
                        formal=self.at(file, param), argument=self.at(edge.file, actual))
            route = (*trail, step)
            if self.returns and len(route) > _STEPS:
                raise _Limit("argument source step limit exceeded")
            lang = self.callers.ev.language_of(edge.file)
            if lang not in _LANGUAGES or edge.owner.type not in FUNCTIONS:
                self.end(route, edge.file, actual, "unknown", "unsupported caller scope")
                continue
            parent = self.callers.unit_for(edge.owner, lang)
            accepted, expression = self.enter(edge.file, parent, actual)
            if not accepted:
                self.end(route, edge.file, actual, "unknown",
                         self.exclusions.get(parent.node, "unsupported caller signature"))
                continue
            self.expr(edge.file, parent, expression, route, active | {param}, depth + 1)

    def read(self, file, unit, node, trail, active, depth):
        self.spend()
        if node in active:
            return self.end(trail, file, node, "cycle", "cyclic local dependency")
        local = unit.data_slice
        if local.reasons:
            if any("limit" in text for text in local.reasons):
                raise _Limit("local source analysis limit exceeded")
            return self.end(trail, file, node, "unknown", "incomplete local definitions")
        uses = local.index.get(node, ())
        # In particular, do not jump between two clones of a finally block.
        if len(uses) != 1:
            return self.end(trail, file, node, "unknown", "expected a unique local read")
        reaching = unit.reaching
        use = reaching.uses[uses[0]]
        ids = use["definitions"]
        self.spend(len(ids))
        if use["mayBeUnassigned"]:
            self.end(trail, file, node, "unknown", "local may be unassigned")
        elif not ids:
            return self.end(trail, file, node, "unknown", "missing reaching definition")
        for i in ids:
            definition, name = reaching.defs[i], reaching.def_nodes[i]
            kind = definition["kind"]
            if kind == "parameter":
                self.formal(file, unit, name, trail, active | {node}, depth)
            elif kind == "uninitialized" and use["mayBeUnassigned"]:
                continue
            elif kind != "assignment" or i not in local.rhs:
                self.end(trail, file, name, "unknown", "unsupported local write")
            else:
                expr = local.rhs[i]
                step = dict(kind="copy", read=self.at(file, node), definition=self.at(file, name),
                            expression=self.at(file, expr))
                self.expr(file, unit, expr, (*trail, step), active | {node}, depth)

    def literal(self, node, lang):
        if node not in self.literal_kinds:
            kind = None
            if node.type in _LITERAL and node.end_byte - node.start_byte <= 1024:
                fact = scalar(node, lang)
                if fact["complete"] and (lang not in _NATIVE or fact["kind"] in {"integer", "boolean"}):
                    kind = fact["kind"]
            self.literal_kinds[node] = kind
        return self.literal_kinds[node]

    def is_text(self, node, lang, level=0):
        """Prove a tree of simple string literals and plus operations only."""
        if level > _STEPS:
            raise _Limit("argument source expression limit exceeded")
        if node not in self.text:
            self.spend()
            known = self.literal(node, lang) == "string"
            if node.type in {"parenthesized_expression", "binary_expression", "binary_operator"}:
                parts = _parts(node)
                if len(parts) == 3:
                    if node.type == "parenthesized_expression":
                        known = self.is_text(parts[1], lang, level + 1)
                    elif parts[1].type == "+":
                        known = all(self.is_text(n, lang, level + 1) for n in parts[::2])
            self.text[node] = known
        return self.text[node]

    def ungroup(self, node):
        # Preserve the written argument on the edge. Charge each pair
        # exactly once, regardless of how the owner budget is counted.
        while node.type == "parenthesized_expression":
            parts = _parts(node)
            if len(parts) != 3:
                break
            self.spend()
            node = parts[1]
        return node

    def expr(self, file, unit, node, trail, active, depth):
        self.spend()
        if len(trail) > _STEPS:
            raise _Limit("argument source step limit exceeded")
        if node.type == "parenthesized_expression":
            node = self.ungroup(node)
            if node.type == "parenthesized_expression":
                return self.end(trail, file, node, "unknown", "unsupported parentheses")
        if node.type == "identifier":
            return self.read(file, unit, node, trail, active, depth)
        if literal := self.literal(node, unit.lang):
            return self.end(trail, file, node, "literal", literalKind=literal)
        if node.type in _CALL:
            # Direct binding and a summary of the returned value are
            # separate questions. A binding alone cannot select an input.
            try:
                target = self.callers.resolver.resolve(file, node)
            except Unresolved as exc:
                if self.returns and "limit" in str(exc):
                    raise _Limit("argument source binding limit exceeded") from None
                return self.end(trail, file, node, "opaque-call", "unresolved call result",
                                resolution="unresolved")
            if len(target.file) > 1024:
                return self.end(trail, file, node, "opaque-call", "unavailable call target")
            if self.returns:
                from .argument_returns import project
                try:
                    actual, step = project(self, file, unit, node, target)
                except Unresolved as exc:
                    if "limit" in str(exc):
                        raise _Limit("argument source binding limit exceeded") from None
                    return self.end(trail, file, node, "opaque-call", str(exc),
                                    resolution="bound", target=self.at(target.file, target.unit))
                if depth >= self.limits.depth:
                    raise _Limit("argument source depth limit exceeded")
                return self.expr(file, unit, actual, (*trail, step), active, depth + 1)
            return self.end(trail, file, node, "opaque-call", "call result not expanded",
                            resolution="bound", target=self.at(target.file, target.unit))
        if node.type in {"conditional_expression", "ternary_expression"}:
            parts = _parts(node)
            if unit.lang == "python" and len(parts) == 5:
                arms = parts[0], parts[4]
            else:
                arms = node.child_by_field_name("consequence"), node.child_by_field_name("alternative")
            if all(arms):
                return self.parts(file, unit, node, arms, "alternative", trail, active, depth)
        if node.type in {"binary_operator", "binary_expression"}:
            parts = _parts(node)
            if len(parts) == 3 and parts[1].type == "+":
                relation = "concat" if self.is_text(node, unit.lang) else "operand"
                return self.parts(file, unit, node, parts[::2], relation, trail, active, depth)
        self.end(trail, file, node, "unknown", "unsupported expression source")

    def parts(self, file, unit, node, expressions, relation, trail, active, depth):
        for i, expr in enumerate(expressions):
            step = dict(kind=relation, expression=self.at(file, node), index=i)
            self.expr(file, unit, expr, (*trail, step), active, depth)
