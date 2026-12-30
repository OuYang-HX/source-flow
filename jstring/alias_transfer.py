"""Statement transfer for explicit object identities. Expressions are never executed."""
from __future__ import annotations

from tree_sitter import Node

from . import object_syntax as syntax
from .alias_effects import Objects
from .alias_slots import UnboundWrite
from .alias_state import ABSENT, Limit, OTHER, UNKNOWN, OBJECTS, State, definite, ids, overlaps
from .direct_calls import Unresolved, arguments, parameters
from .structure import CALLS, FUNCTIONS, position


_NAMES = {"identifier", "shorthand_property_identifier"}
_SCALARS = {
    "integer", "float", "true", "false", "none", "null", "nil", "undefined", "number",
    "int_literal", "float_literal", "decimal_integer_literal", "hex_integer_literal",
    "octal_integer_literal", "binary_integer_literal", "decimal_floating_point_literal",
    "hex_floating_point_literal", "null_literal", "string_literal", "character_literal",
    "interpreted_string_literal", "raw_string_literal", "rune_literal",
}
_OPERATORS = {"unary_operator", "binary_operator", "not_operator", "binary_expression",
              "unary_expression", "comparison_operator", "boolean_operator"}
_GO_VALUES = {b"bool", b"string", b"byte", b"rune", b"int", b"uint", b"uintptr",
              b"complex64", b"complex128", b"float32", b"float64"} | {
    f"{prefix}{size}".encode() for prefix in ("int", "uint") for size in (8, 16, 32, 64)}


def _shape(hint, lang):
    """Use only explicit built-in types. None means no reliable value/reference distinction."""
    if not hint:
        return None
    if lang == "java":
        if hint.type in {"integral_type", "floating_point_type", "boolean_type", "void_type"}:
            return "scalar"
        return "reference" if hint.type == "array_type" else None
    if lang == "go":
        if hint.type in {"pointer_type", "slice_type", "map_type"}:
            return "reference"
        if hint.end_byte - hint.start_byte < 24 and hint.text in _GO_VALUES:
            return "scalar"
    if lang in {"typescript", "tsx", "arkts"} and hint.named_child_count == 1:
        t = hint.named_child(0)
        if t.type == "predefined_type" and t.text in {b"boolean", b"number", b"string", b"bigint"}:
            return "scalar"
    if lang == "python" and hint.end_byte - hint.start_byte < 12 and hint.text in {
            b"bool", b"int", b"str", b"float", b"complex", b"bytes"}:
        return "scalar"
    return None


def _declaration_type(decl, lang):
    owner = decl.parent
    if lang == "java" and owner.type == "variable_declarator":
        owner = owner.parent
    return owner.child_by_field_name("type")


def _declared_shape(decl, lang):
    if lang == "java" and decl.parent.child_by_field_name("dimensions"):
        return "reference"
    return _shape(_declaration_type(decl, lang), lang)


def _return_shape(unit, lang):
    if lang == "java" and unit.child_by_field_name("dimensions"):
        return "reference"
    field = {"java": "type", "go": "result"}.get(lang, "return_type")
    return _shape(unit.child_by_field_name(field), lang)


class Transfer:
    def __init__(self, index, file, unit, budget, stack, context):
        self.index, self.file, self.unit, self.lang = index, file, unit, unit.lang
        self.budget, self.stack = budget, stack
        self.ir = unit
        self.locals = unit.bindings.locals_in_order()
        if len(self.locals) > 96:
            raise Limit("alias binding limit exceeded")
        self.slots = {symbol[0]: i for i, symbol in enumerate(self.locals)}
        self.shapes = [_declared_shape(decl, self.lang) for decl in self.slots]
        self.output_shape = _return_shape(unit.node, self.lang)
        flags, shared, distinct = context or ((), (), False)
        self.objects = Objects(distinct_roots=distinct)
        self.flags = dict(flags)
        self.shared = dict(shared)
        self.known = {}
        self.calls = {}
        self.sites = {}
        self.argument_count = 0
        self.events, self.event_ids = [], {}
        self.reasons = {}
        self.actions, self.callees = {}, {}
        self.height = 0
        self.repeated = False

    def finish(self):
        self.index = self.budget = self.stack = None
        self.actions.clear()
        self.callees.clear()
        self.event_ids.clear()

    def initial(self):
        if self.unit.bindings.issues:
            issues = self.unit.bindings.issues
            if self.lang == "go" and "possible alias" in issues:
                # Only &T{...} is modeled. Other address expressions fail
                # in expr() rather than turning a value copy into an alias.
                issues = issues - {"possible alias"}
            if issues:
                raise Unresolved(sorted(issues)[0])
        state = State([OTHER] * len(self.locals))
        if self.unit.node.type in FUNCTIONS:
            params = parameters(self.unit.node, self.lang)
            for i, p in enumerate(params):
                if p not in self.slots:
                    raise Unresolved("unbound alias parameter")
                if i in self.flags:
                    if self.unit.bindings.unchanged_parameter(p):
                        self.known[p] = self.flags[i]
                elif self.shapes[self.slots[p]] != "scalar":
                    if self.lang == "go" and self.shapes[self.slots[p]] != "reference":
                        raise Unresolved("unsupported Go value parameter")
                    if i in self.shared:
                        first = self.slots[params[self.shared[i]]]
                        state.bindings[self.slots[p]] = state.bindings[first]
                    else:
                        state.bindings[self.slots[p]] = self.objects.parameter(p, i)
        return state

    def slot(self, node):
        if node is None or node.type not in _NAMES:
            return None
        return self.slots.get(self.unit.bindings.declaration(node))

    def boolean(self, node, depth=0):
        """Only specialize literal booleans or unmodified aliases of those literals."""
        if node is None or depth > 8:
            return None
        node = syntax.unwrap(node)
        if node.type in {"true", "false"}:
            if self.lang == "go":
                from .scalar import scalar
                return scalar(node, self.lang).get("value")
            return node.type == "true"
        if node.type == "identifier":
            decl = self.unit.bindings.declaration(node)
            if decl in self.known:
                return self.known[decl]
            init = self.unit.bindings.initializer(node)
            if init and init.end_byte <= node.start_byte:
                return self.boolean(init, depth + 1)
        if node.type in {"not_operator", "unary_expression"} and node.child_count == 2:
            if node.child(0).type in {"!", "not"}:
                value = self.boolean(node.child(1), depth + 1)
                return None if value is None else not value
        return None

    def _source_slot(self, node):
        """A direct copy, possibly through an argument-preserving helper."""
        for _ in range(9):
            if node is None:
                break
            node = syntax.unwrap(node)
            if node.type not in CALLS:
                return self.slot(node)
            _, summary = self.callees.get(node, (None, None))
            if summary is None or isinstance(summary, str):
                break
            path = summary.paths.get(summary.returned)
            if path is None or path[1]:
                break
            node = arguments(node, self.lang)[path[0]]
        return None

    def _event(self, state, site, kind, mask, via):
        if not mask & (OBJECTS | UNKNOWN):
            return
        key = site, kind
        if key not in self.event_ids:
            if len(self.events) >= 64:
                raise Limit("alias mutation limit exceeded")
            self.event_ids[key] = len(self.events)
            self.events.append(dict(kind=kind, via=via, affected=[], objects=[], **position(site)))
        number = self.event_ids[key]
        state.events |= 1 << number
        event = self.events[number]
        affected = {i for i, m in enumerate(state.bindings)
                    if overlaps(mask, m, self.objects.parameters) and
                    self.locals[i][2].start_byte <= site.start_byte < self.locals[i][2].end_byte}
        event["affected"] = sorted(affected.union(event["affected"]))
        event["objects"] = sorted(set(ids(mask)).union(event["objects"]))

    def _evidence(self, state, key):
        if key not in self.calls:
            if len(self.calls) >= 64:
                raise Limit("alias dependency limit exceeded")
            self.calls[key] = 1 << len(self.calls)
        state.calls |= self.calls[key]

    def _links(self, state, node, target, actuals, result, writes):
        """Relate each call to its inputs without recording literal values or member keys."""
        key = target.file, target.unit
        if node not in self.sites:
            if len(self.sites) >= 64:
                raise Limit("alias site limit exceeded")
            self.sites[node] = (1 << len(self.sites), key, {}, [0, 0])
        bit, _, inputs, masks = self.sites[node]
        state.sites |= bit
        masks[0] |= result
        masks[1] |= writes
        for i, mask in enumerate(actuals):
            if mask & OBJECTS:
                if i not in inputs:
                    self.argument_count += 1
                    if self.argument_count > 256:
                        raise Limit("alias argument evidence limit exceeded")
                    inputs[i] = [self.slot(syntax.unwrap(target.arguments[i])), 0]
                inputs[i][1] |= mask

    def call_sites(self, state, targets):
        return [dict(position(n), target=targets[key],
                     inputs=[dict(parameter=i, variable=var, objects=ids(mask))
                             for i, (var, mask) in sorted(inputs.items())],
                     resultObjects=ids(masks[0]), writtenObjects=ids(masks[1]))
                for n, (bit, key, inputs, masks) in self.sites.items() if bit & state.sites]

    def _reason(self, state, reason):
        if reason not in self.reasons:
            self.reasons[reason] = 1 << len(self.reasons)
        state.issues |= self.reasons[reason]

    def _unknown(self, state, node, exposed, reason):
        self._reason(state, reason)
        exposed |= state.escaped
        if exposed & UNKNOWN:
            exposed |= self.objects.parameters
        touched = state.reachable(exposed)
        state.read |= touched
        state.written |= touched
        state.escaped |= touched
        state.invalidate(touched | (exposed & UNKNOWN), self.objects.parameters)
        self._event(state, node, "unknown", touched, None)
        return UNKNOWN

    def _context(self, state, args, actuals):
        flags = tuple((i, flag) for i, a in enumerate(args)
                      if (flag := self.boolean(a)) is not None)
        shared = []
        distinct = False
        if len(actuals) > 1:
            # Specialize disjointness only when all reference actuals are
            # known fresh objects, independent of pre-existing references.
            seen = {}
            distinct = True
            for i, mask in enumerate(actuals):
                if mask == OTHER:
                    continue
                if not mask & OBJECTS or mask & ~OBJECTS:
                    distinct = False
                    continue
                if definite(mask, self.objects.repeated):
                    if mask & self.objects.parameters:
                        distinct = False
                    identity = mask
                else:
                    distinct = False
                    slot = self.slot(syntax.unwrap(args[i]))
                    if slot is None:
                        continue
                    # Equal sets alone are insufficient. Only merge formals
                    # with a shared actual on every incoming path.
                    identity = -state.copies.get(slot, 1 << slot)
                if identity in seen:
                    shared.append((i, seen[identity]))
                else:
                    seen[identity] = i
            distinct = distinct and len(seen) > 1
        return (flags, tuple(shared), distinct) if flags or shared or distinct else ()

    def _call(self, state, node):
        try:
            target = self.index.resolver.resolve(self.file, node)
        except Unresolved as exc:
            exposed = 0
            base = syntax.receiver(node, self.lang)
            if base is not None:
                exposed |= self.expr(state, base)
            fn = node.child_by_field_name("function")
            if fn is not None and fn.type not in {"identifier", "attribute", "member_expression",
                                                    "selector_expression"}:
                # The expression selecting a callable may itself have effects.
                exposed |= self.expr(state, fn)
            try:
                actuals = arguments(node, self.lang)
            except Unresolved:
                # Spread, keyword or callback syntax may expose any local.
                actuals = ()
                for mask in state.bindings:
                    exposed |= mask
            for arg in actuals:
                exposed |= self.expr(state, arg)
            return self._unknown(state, node, exposed, str(exc))
        actuals = [self.expr(state, arg) for arg in target.arguments]
        self._evidence(state, (target.file, target.unit))
        # A join can widen actuals on a later visit to the same call site.
        # Replay only if both the flags and the alias partition still match.
        context = self._context(state, target.arguments, actuals)
        previous, summary = self.callees.get(node, (None, None))
        if context != previous:
            try:
                summary = self.index.summary(target, self.budget, self.stack, context)
            except Unresolved as exc:
                summary = str(exc)
            self.callees[node] = context, summary
        if isinstance(summary, str):
            exposed = 0
            for mask in actuals:
                exposed |= mask
            return self._unknown(state, node, exposed, summary)
        self.height = max(self.height, summary.height + 1)
        for key in summary.calls:
            self._evidence(state, key)
        result, writes = self.objects.apply(state, summary, actuals, node, self.repeated)
        self._links(state, node, target, actuals, result, writes)
        if writes & UNKNOWN or result & UNKNOWN:
            self._reason(state, "unresolved object argument or field")
        if writes & (OBJECTS | UNKNOWN):
            via = {self.slot(syntax.unwrap(arg)) for arg, mask in zip(target.arguments, actuals, strict=True)
                   if writes & mask & OBJECTS}
            self._event(state, node, "call", writes, via.pop() if len(via) == 1 else None)
        return result

    def _element_shape(self, base):
        if self.lang not in {"java", "go"}:
            return None
        decl = self.unit.bindings.declaration(base)
        if decl is None:
            return None
        hint = _declaration_type(decl, self.lang)
        if hint and hint.type in {"array_type", "map_type", "slice_type"}:
            if hint.type == "array_type":
                dimensions = hint.child_by_field_name("dimensions")
                if dimensions is not None and dimensions.text != b"[]":
                    return None
            field = "value" if hint.type == "map_type" else "element"
            return _shape(hint.child_by_field_name(field), self.lang)
        return None

    def expr(self, state: State, node: Node | None, expected=None):
        if node is None:
            return OTHER
        self.budget.charge(nodes=1)
        node = syntax.unwrap(node)
        kind = node.type
        if kind in _NAMES:
            i = self.slot(node)
            if i is not None:
                return state.bindings[i]
            self._reason(state, "unresolved object binding")
            return UNKNOWN
        if kind in _SCALARS:
            return OTHER
        if kind == "string" and not any(c.type == "interpolation" for c in node.named_children):
            return OTHER
        if syntax.fresh(node, self.lang):
            bit = self.objects.allocate(node, self.repeated)
            state.created |= bit
            members = syntax.members(node, self.lang)
            if members is None:
                self._unknown(state, node, UNKNOWN, "unsupported object initializer")
            else:
                for key, value in members:
                    mask = self.expr(state, value)
                    state.put(bit, key, mask, self.objects.parameters, self.objects.repeated)
            return bit
        if kind in CALLS:
            return self._call(state, node)
        part = syntax.access(node, self.lang)
        if part is not None:
            base, key = part
            mask = self.expr(state, base)
            if key is None:
                return self._unknown(state, node, mask | UNKNOWN, "dynamic object access")
            shape = expected or self._element_shape(base)
            if shape == "scalar":
                state.read |= mask & OBJECTS
                return OTHER
            if (self.lang == "go" and shape != "reference" and mask & self.objects.parameters
                    and state.get(mask, key) & ABSENT):
                state.read |= mask & OBJECTS
                self._reason(state, "unknown Go member copy semantics")
                return UNKNOWN
            if self.lang == "java" and node.type == "field_access":
                key = self.index.java_slots.key(self, node, key)
            result = self.objects.load(state, mask, key, node)
            if result & UNKNOWN:
                self._reason(state, "unresolved object field")
            return result
        if kind in {"conditional_expression", "ternary_expression"}:
            if self.lang == "python":
                parts = [child for child in node.named_children if not child.is_extra]
                if len(parts) != 3:
                    raise Unresolved("unsupported conditional expression")
                yes, condition, no = parts
            else:
                condition, yes, no = (node.child_by_field_name(key) for key in
                                      ("condition", "consequence", "alternative"))
                if not (condition and yes and no):
                    raise Unresolved("unsupported conditional expression")
            self.expr(state, condition)
            flag = self.boolean(condition)
            if flag is not None:
                return self.expr(state, yes if flag else no, expected)
            other = state.copy()
            left = self.expr(state, yes, expected)
            right = self.expr(other, no, expected)
            state.merge(other)
            return left | right
        if kind in _OPERATORS:
            if self.lang == "go" and kind == "unary_expression":
                op = node.child_by_field_name("operator")
                if op and op.type in {"&", "*", "<-"}:
                    raise Unresolved("unsupported Go reference expression")
            op = node.child_by_field_name("operator")
            if op and op.type in {"&&", "||", "??", "and", "or"}:
                left = self.expr(state, node.child_by_field_name("left"))
                flag = self.boolean(node.child_by_field_name("left"))
                if flag is not None:
                    if op.type == "??" or flag == (op.type in {"||", "or"}):
                        return left
                    return self.expr(state, node.child_by_field_name("right"))
                branch = state.copy()
                right = self.expr(branch, node.child_by_field_name("right"))
                state.merge(branch)
                return OTHER if self.lang in {"java", "go"} else left | right
            for child in node.named_children:
                if not child.is_extra:
                    self.expr(state, child)
            return OTHER
        return self._unknown(state, node, UNKNOWN, "unsupported object expression")

    def _store(self, state, node, action):
        base, key = syntax.access(action.target, self.lang)
        # Python evaluates the RHS before the target in a plain assignment.
        first = self.lang == "python" and not action.compound
        if first:
            value = self.expr(state, action.value)
        owner = self.expr(state, base)
        if not first:
            value = self.expr(state, action.value)
        if action.compound:
            state.read |= owner & OBJECTS
            if self.lang == "python" and (old := state.get(owner, key)) & OBJECTS:
                self._unknown(state, node, old | value, "compound member may modify object in place")
            value = UNKNOWN
        if self.lang == "java" and key is not None:
            target = syntax.unwrap(action.target)
            if target.type == "field_access":
                name = key
                key = self.index.java_slots.key(self, target, name)
                # A scalar-only snippet can describe a mutation without
                # identifying a declaration. Carry a kill marker into callers.
                if key is None and value == OTHER and not owner & (UNKNOWN | OTHER):
                    key = UnboundWrite(name)
        if owner & (UNKNOWN | OTHER) or key is None:
            self._reason(state, "dynamic or unresolved object store")
        if key is None:
            # An index expression can itself invoke a helper or perform a write.
            index = (action.target.child_by_field_name("index") or
                     action.target.child_by_field_name("subscript"))
            if index is not None and index.type not in _NAMES:
                self._unknown(state, action.target, UNKNOWN, "unmodeled object index")
        if owner & (self.objects.parameters | UNKNOWN | OTHER | state.escaped):
            state.escaped |= state.reachable(value)
        state.written |= owner & OBJECTS
        self._event(state, node, "field", owner, self.slot(base))
        state.put(owner, key, value, self.objects.conflicts(owner), self.objects.repeated)

    def step(self, node, kind, state, repeated):
        self.repeated = repeated
        if kind in {"break", "continue"} or kind == "loop" and not node.is_named:
            return
        if kind in {"throw", "bind"}:
            raise Unresolved("unsupported object control transfer")
        if node not in self.actions:
            self.actions[node] = syntax.statement(node, self.lang)
        for action in self.actions[node]:
            if action.kind == "unknown":
                raise Unresolved("unsupported object statement")
            if action.kind == "store":
                self._store(state, node, action)
                continue
            i = self.slot(action.target)
            returning = action.kind == "return" or (
                self.unit.node.type in {"arrow_function", "lambda"}
                and node == self.unit.bindings.body and node.type not in {"block", "statement_block"})
            expected = self.output_shape if returning else self.shapes[i] if i is not None else None
            value = self.expr(state, action.value, expected)
            if expected == "scalar" and value & OBJECTS:
                self._reason(state, "object in scalar declaration")
                value = OTHER
            if action.kind in {"bind", "invalidate"}:
                if i is None:
                    self._unknown(state, node, value, "non-local object assignment")
                elif action.kind == "invalidate":
                    old = state.bindings[i]
                    if old & OBJECTS:
                        self._unknown(state, node, old | value, "compound object assignment")
                        state.bind(i, old | UNKNOWN)
                    else:
                        state.bind(i, OTHER if old == OTHER else UNKNOWN)
                else:
                    state.bind(i, value, self._source_slot(action.value))
            elif returning:
                if action.value is None and self.lang == "go" and self.unit.node.child_by_field_name("result"):
                    raise Unresolved("bare return of named results")
                state.returned = value
