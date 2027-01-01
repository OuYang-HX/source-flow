"""Bounded copy routes from a receiving formal back to a designated entry."""
from tree_sitter import Node

from .argument_sources import ArgumentSources, _LANGUAGES, _Limit, _NATIVE, _Query, _STEPS, _at
from .callers import CallerIndexExhausted, CallerIndexUnavailable
from .decision_errors import Exhausted, ExpectedIssue, Unsupported, strict_decisions
from .direct_calls import IndexLimit, Unresolved, parameters
from .structure import FUNCTIONS, SyntaxIndexExhausted, _walk, enclosing


def describe(callers, file, node, unit, *, entry_file, entry):
    """Return only complete sets of structural routes. Never cache partial answers."""
    query = _Transfer(ArgumentSources(callers))
    query.work = min(query.work, callers.max_work)
    status = "unsupported"
    reasons = []
    try:
        with strict_decisions():
            query.trace(file, node, unit, entry_file, entry)
    except (CallerIndexExhausted, SyntaxIndexExhausted, IndexLimit, Exhausted, _Limit) as exc:
        status = "exhausted"
        reasons.append(str(exc))
    except RecursionError:
        status = "exhausted"
        reasons.append("input transfer nesting limit exceeded")
    except (CallerIndexUnavailable, Unresolved, ExpectedIssue) as exc:
        reasons.append(str(exc) or "unsupported transfer")

    comparison = "unknown"
    if not reasons:
        matches = {route["relation"] == "entry" for route in query.paths}
        comparison = "mixed" if len(matches) == 2 else "all-copies" if True in matches else "no-copy"
        status = "solved"
    return dict(kind="input-transfer", complete=not reasons, comparison=comparison,
                status=status, reasons=reasons, routes=[] if reasons else query.paths,
                assumptions=["resolved direct positional calls in the supplied snapshot only",
                             "structural copy origins only, no value equality or path feasibility",
                             "the designated entry bounds each caller route"])


def _may_alias(item):
    return (item.type in {"identifier", "shorthand_property_identifier"}
            and (item.text == b"arguments" or b"\\" in item.text))


class _Transfer(_Query):
    """Reuse local reads and their copy evidence. Bound caller expansion separately."""

    def has_result(self):
        return bool(self.paths)

    def signature(self, file, unit, *, aliased=None, component_storage=False):
        owner = unit.node
        if owner not in self.signatures:
            if (len(self.signatures) >= self.limits.functions or owner.descendant_count > 4096
                    or owner.end_byte - owner.start_byte > 262144):
                raise Exhausted("input transfer function limit exceeded")
            self.spend(1 + owner.descendant_count)
            if unit.lang in _NATIVE:
                from .argument_native import check
                if component_storage:
                    check(self.callers, file, unit, components=True, direct=True)
                else:
                    check(self.callers, file, unit)
            if unit.lang in {"javascript", "typescript", "tsx", "arkts"}:
                # A non-strict function can mutate a formal through its
                # arguments object or a captured reference to that object.
                if aliased is None:
                    aliased = any(_may_alias(item) for item, _ in _walk(owner, 4096))
                if aliased:
                    raise Unsupported("possible aliased parameter access")
            self.signatures[owner] = parameters(owner, unit.lang)
        return self.signatures[owner]

    def select(self, file, node):
        ev = self.callers.ev
        if (type(file) is not str or len(file) > 1024 or not isinstance(node, Node)
                or node.type != "identifier" or ev.exact_node(file, *node.byte_range) != node
                or (lang := ev.language_of(file)) not in _LANGUAGES
                or (owner := enclosing(node)).type not in FUNCTIONS):
            raise Unsupported("expected a parameter identifier in this snapshot")
        unit = self.callers.unit_for(owner, lang)
        if node not in self.signature(file, unit):
            raise Unsupported("expected a formal declaration")
        return unit

    def trace(self, file, node, unit, entry_file, entry):
        if self.select(file, node) is not unit:
            raise Unsupported("receiver belongs to a different unit")
        self.entry = entry
        self.boundary = self.select(entry_file, entry).node
        if unit.node == self.boundary:
            raise Unsupported("expected two distinct functions")
        self.index = self.callers.index(unit.lang)
        if self.index.limited:
            raise Exhausted("direct call index limit exceeded")
        if self.index.unresolved:
            raise Unsupported("unresolved calls in snapshot language group")
        self.edges = 0
        self.formal(file, unit, node, (), frozenset(), 0)
        if not self.has_result():
            raise Unsupported("no route to entry")
        # Entry arguments are external inputs. Inspect incoming edges only
        # to exclude re-entry through a possibly indirect recursive call.
        pending = [(entry_file, self.boundary)]
        seen = set(pending)
        while pending:
            for edge in self.index.calls.get(pending.pop(), ()):
                self.spend()
                if edge.owner == self.boundary:
                    raise Unsupported("recursive entry")
                key = (edge.file, edge.owner)
                if key not in seen:
                    seen.add(key)
                    pending.append(key)

    def read(self, file, unit, node, trail, active, depth):
        if unit.data_slice.exhausted:
            raise Exhausted("local definition budget exceeded")
        if unit.data_slice.reasons:
            raise Unsupported("incomplete local definitions")
        super().read(file, unit, node, trail, active, depth)

    def end(self, trail, file, node, kind, reason=None, **details):
        # Local read failures invalidate the entire comparison.
        raise Unsupported(reason or "unsupported local dependency")

    def expr(self, file, unit, node, trail, active, depth):
        self.spend()
        if len(trail) > _STEPS:
            raise Exhausted("input transfer step limit exceeded")
        # The shared assignment IR strips some wrappers for object identity.
        # A copy route is stricter. Check the written RHS before accepting a
        # local atom, including a type assertion wrapped around parentheses.
        parent = node.parent
        while parent is not None and parent.type in {"parenthesized_expression", "expression_list"}:
            self.spend()
            parent = parent.parent
        if parent is not None and parent.type in {
            "cast_expression", "as_expression", "satisfies_expression",
            "type_assertion", "non_null_expression",
        }:
            raise Unsupported("explicit conversion or type assertion")
        node = self.ungroup(node)
        if node.type == "identifier":
            self.read(file, unit, node, trail, active, depth)
        elif self.literal(node, unit.lang):
            self.follow(file, unit, None, trail, active, depth, _at(file, node))
        else:
            raise Unsupported("expected an identifier copy or scalar literal")

    def formal(self, file, unit, param, trail, active, depth):
        self.follow(file, unit, param, trail, active, depth, None)

    def follow(self, file, unit, param, trail, active, depth, literal):
        self.spend()
        owner = unit.node
        signature = self.signatures[owner]
        if param is not None and param not in signature:
            raise Unsupported("unmapped parameter")
        if owner == self.boundary:
            relation = "literal" if literal else "entry" if param == self.entry else "other"
            self.finish(trail, literal or _at(file, param), relation)
            return
        if owner in active:
            raise Unsupported("recursive caller dependency")
        if depth >= min(self.limits.depth, self.callers.max_depth):
            raise Exhausted("input transfer depth limit exceeded")
        incoming = self.index.calls.get((file, owner))
        if not incoming:
            raise Unsupported("caller route does not reach entry")
        for edge in incoming:
            self.spend()
            self.edges += 1
            if self.edges > min(256, self.callers.max_edges):
                raise Exhausted("input transfer edge limit exceeded")
            target = edge.target
            lang = self.callers.ev.language_of(edge.file)
            if (target.params != signature or target.unit != owner or target.file != file
                    or len(target.arguments) != len(signature) or len(edge.file) > 1024
                    or lang not in _LANGUAGES or edge.owner.type not in FUNCTIONS):
                raise Unsupported("unsupported incoming binding")
            parent = self.callers.unit_for(edge.owner, lang)
            self.signature(edge.file, parent)
            call = _at(edge.file, edge.site)
            if literal:
                # No argument of this earlier call supplied the literal.
                step = dict(kind="caller", call=call)
                self.follow(edge.file, parent, None, (*trail, step), active | {owner}, depth + 1, literal)
            else:
                slot = signature.index(param)
                actual = target.arguments[slot]
                step = dict(kind="parameter-argument", call=call, index=slot,
                            formal=_at(file, param), argument=_at(edge.file, actual))
                self.expr(edge.file, parent, actual, (*trail, step), active | {owner}, depth + 1)

    def finish(self, trail, origin, relation):
        calls = [step["call"] for step in trail if "call" in step]
        self.sites += 1 + len(calls) + sum(1 if s["kind"] == "caller" else 3 for s in trail)
        self.spend(1 + len(trail))
        if len(self.paths) >= self.limits.paths or self.sites > self.limits.sites:
            raise Exhausted("input transfer output limit exceeded")
        self.paths.append(dict(calls=calls, steps=list(trail), origin=origin, relation=relation))
