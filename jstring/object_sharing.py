"""Which mutable array identities survive at one selected argument or return?"""
from __future__ import annotations

from . import object_syntax as syntax
from .alias_state import Limit, OTHER, bits, definite
from .alias_transfer import Transfer
from .aliases import _Budget
from .decision_errors import Exhausted, Unsupported
from .direct_calls import Unresolved, arguments
from .model import children
from .structure import FUNCTIONS, enclosing, position

_LANGS = ("java", "go", "python", "javascript", "typescript", "tsx", "arkts")
_INDEX = {"array_access", "subscript", "subscript_expression", "index_expression"}
_ARRAYS = {"list", "array", "array_creation_expression", "array_initializer", "composite_literal"}
_NUMBERS = {"integer", "int_literal", "number", "decimal_integer_literal"}
_ASSUMPTIONS = ("ordinary local arrays or lists, Go slices, built-in indexing and assignment",
                "execution reaches the observation without hidden writes or external aliases",
                "compare the named local's current binding before hand-off, with no callee effects")


def unknown(reason):
    return dict(kind="object-sharing", status="unsupported", comparison="unknown",
                complete=False, reasons=[reason], assumptions=[])


def _need(ok, reason="expected plain local arrays with closed initializers"):
    if not ok:
        raise Unsupported(reason)


def _bounded(ok):
    if not ok:
        raise Exhausted("sharing analysis budget exceeded")


def _index(node, lang):
    _need(node.type in _INDEX)
    pair = syntax.access(node, lang)
    _need(pair and pair[1] and pair[1].isascii() and pair[1].isdecimal(), "unresolved array index")
    return pair


class _Arrays(Transfer):
    """Use the normal object store, accepting only definite local identities and closed shapes."""

    def __init__(self, index, file, unit):
        super().__init__(index, file, unit, _Budget(index), ((file, unit.node),), ())
        self.sizes = {}
        self.depth = 0

    def _cell(self, state, node):
        base, key = _index(node, self.lang)
        owner = self.expr(state, base)
        _need(owner in self.sizes and int(key) < self.sizes[owner], "unconfirmed element position")
        return owner, key

    def _store(self, state, node, action):
        # All subexpressions admitted here are free of assignment and calls.
        _need(not action.compound and action.value)
        owner, key = self._cell(state, action.target)
        value = self.expr(state, action.value)
        state.put(owner, key, value, self.objects.parameters, self.objects.repeated)

    def expr(self, state, node, expected=None):
        _need(node is not None)
        node = syntax.unwrap(node)
        self.depth += 1
        _bounded(self.depth <= 24)
        try:
            if node.type in _INDEX:
                self.budget.charge(nodes=1)
                owner, key = self._cell(state, node)
                value = state.get(owner, key)
            elif node.type in _ARRAYS:
                if self.lang == "go":
                    hint = node.child_by_field_name("type")
                    _need(hint and hint.type == "slice_type", "only Go slices have this reference model")
                if node.type == "array_creation_expression":
                    _need(node.child_by_field_name("value"), "expected explicit array contents")
                members = syntax.members(node, self.lang)
                _need(members is not None and all(k == str(i) for i, (k, _) in enumerate(members)))
                _need(self.lang != "go" or members, "empty slice has no observable mutable elements")
                value = super().expr(state, node, expected)
                _need(definite(value, self.objects.repeated) and value not in self.sizes)
                self.sizes[value] = len(members)
            elif node.type == "identifier" or node.type in _NUMBERS:
                if node.type == "identifier":
                    _need(self.slot(node) is not None, "unresolved array binding")
                value = super().expr(state, node, expected)
            else:
                raise Unsupported("unresolved call or unsupported array expression")
            _need(value == OTHER or value in self.sizes, "open object binding")
            return value
        finally:
            self.depth -= 1

    def before(self, selected, prefix=None):
        body = self.unit.bindings.body
        seq = children(body)
        if self.lang == "go" and len(seq) == 1 and seq[0].type == "statement_list":
            seq = children(seq[0])
        if prefix is not None:
            seq = (*prefix,selected)
        state = self.initial()
        for i, statement in enumerate(seq):
            if statement == selected:
                _need(not self.reasons and not state.obscured and not state.escaped)
                return state
            _bounded(i < 128)
            actions = syntax.statement(statement, self.lang)
            _need(all(a.kind in ("bind", "store") and a.value and not a.compound for a in actions),
                  "expected straight-line assignments before observation")
            self.actions[statement] = actions
            self.step(statement, "statement", state, False)
        raise Unsupported("expected the observation directly in the procedure body")

    def snapshot(self, state, source, target):
        _need(not self.reasons)
        return snapshot(state, source, target, self.sizes, self.objects.records)


def snapshot(state, source, target, sizes, records):
    _need(source in sizes and target in sizes, "expected two locally allocated arrays")
    # State.reachable drops unknown bits. First validate every edge, even when roots are distinct.
    _need(all(value == OTHER or value in sizes for value in state.fields.values()))
    live = state.reachable(source | target)
    ids = {bit: i for i, bit in enumerate(bits(live))}
    rows = []
    for bit in ids:
        point = records[bit.bit_length()-4]
        _need(point["kind"] in ("allocation", "view"))
        slots = []
        for k in range(sizes[bit]):
            value = state.get(bit, str(k))
            _need(value == OTHER or value in ids)
            slots.append(None if value == OTHER else ids[value])
        rows.append(dict(line=point["line"], byteOffset=point["byteOffset"], slots=slots,
                         **({"frame": point["frame"]} if "frame" in point else {}),
                         **({"fields": point["fields"]} if "fields" in point else {}),
                         children=sorted({v for v in slots if v is not None})))
    shared = sorted(ids[v] for v in bits(state.reachable(source) & state.reachable(target)))
    return dict(roots=[ids[source], ids[target]], shared=shared, objects=rows,
                relation="same" if source == target else "nested" if shared else "separate")


def _observation(node, lang, selection, argument):
    if selection == "argument":
        receiver = node.child_by_field_name("object")
        name = node.child_by_field_name("name" if lang == "java" else "function")
        _need(not receiver and name and name.type == "identifier", "expected an ordinary direct call")
        values = arguments(node, lang)
        _need(argument < len(values) <= 8, "missing argument or unsupported arity")
        parent = node.parent
        _need(parent.type == "expression_statement" and children(parent) == [node])
        return parent, values, argument
    _need(node.type == "return_statement", "expected a complete return statement")
    actions = syntax.statement(node, lang)
    _need(len(actions) == 1 and actions[0].kind == "return" and actions[0].value)
    return node, (actions[0].value,), 0


def assumptions(notes, by_position):
    if by_position:
        return [*notes[:-1], "compare the backing storage of two argument values before the call"]
    return list(notes)


def describe(view, file, node, lang, *, selection, origin=None, argument=None, originArgument=None,
             branches=None, helpers=None, _prefix=None, _inputs=None):
    try:
        _need(lang in (*_LANGS,"c","cpp","rust"), "unsupported sharing language")
        anchor = enclosing(node)
        _need(anchor is not None and anchor.type in FUNCTIONS and not anchor.has_error)
        _bounded(anchor.descendant_count <= 4096 and anchor.end_byte-anchor.start_byte <= 65536)
        if branches is not None:
            from . import storage_branches

            def one(prefix, inputs=None):
                return describe(view,file,node,lang,selection=selection,origin=origin,argument=argument,
                                originArgument=originArgument,helpers=helpers,_prefix=prefix,_inputs=inputs)
            return storage_branches.describe(anchor,lang,node.parent,node,"object-sharing",one,unknown,branches,view.evaluator,file,forward=bool(helpers))
        _need(helpers is None or lang in _LANGS, "helpers require lists, arrays or Go slices")
        if lang in ("c","cpp"):
            from . import native_sharing
            return native_sharing.describe(anchor,node,lang,origin,selection,argument,originArgument,_prefix)
        if lang in ("rust","go"):
            from . import fixed_sharing
            if lang=="rust" or fixed_sharing.go_fixed(anchor):
                _need(helpers is None, "fixed arrays use value semantics")
                return fixed_sharing.describe(anchor,node,lang,origin,selection,argument,originArgument,_prefix)
        stmt, exprs, pick = _observation(node, lang, selection, argument)
        unit = view._unit(anchor, lang)
        flow = _Arrays(view._ensure_aliases(), file, unit)
        extra = {}
        if originArgument is not None:
            _need(originArgument < len(exprs), "missing source argument")
            decl = exprs[originArgument]
            extra = dict(originArgument=originArgument,argumentCount=len(exprs))
        else:
            found = [(i, decl) for i, (decl, name, scope, start) in enumerate(flow.locals)
                     if name == origin and start < stmt.start_byte and scope.start_byte <= stmt.start_byte
                     and stmt.end_byte <= scope.end_byte]
            _need(len(found) == 1, "expected one visible local at observation")
            index, decl = found[0]
        if helpers:
            from .sharing_lower import solve
            return solve(view, file, flow, node, stmt, _prefix, exprs, pick, decl,
                         selection, originArgument, helpers, _inputs)
        state = flow.before(stmt,_prefix)
        exposed = [flow.expr(state, expr) for expr in exprs]
        source = exposed[originArgument] if originArgument is not None else state.bindings[index]
        proof = flow.snapshot(state, source, exposed[pick])
        return dict(kind="object-sharing", status="solved", complete=True, reasons=[],
                    assumptions=assumptions(_ASSUMPTIONS, originArgument is not None), site=position(node), selection=selection,
                    value=position(exprs[pick]), origin=position(decl), scope=position(anchor),
                    comparison="present" if proof["shared"] else "absent",
                    **({"argument": argument} if argument is not None else {}), **proof, **extra)
    except (Limit, Exhausted) as exc:
        return dict(unknown(str(exc)), status="exhausted")
    except (Unresolved, Unsupported) as exc:
        return unknown(str(exc))
