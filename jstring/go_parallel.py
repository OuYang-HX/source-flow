"""Parallel scalar assignment for the opt-in finite Go text interpreter."""
from .bindings import Bindings
from .decision_errors import Exhausted
from .guard_values import expect
from .guards import _constant, _merge
from .ir import Instructions
from .model import children
from .object_syntax import Action
from .scalar import _parts

_SHAPE = "expected a parallel write to distinct local Go variables"


class _Bindings(Bindings):
    def __init__(self, node):
        self.groups = {}
        super().__init__(node, "go")

    def _statement(self, node, scope):
        if node.type not in {"short_var_declaration", "assignment_statement"}:
            return super()._statement(node,scope)
        left, right = (node.child_by_field_name(k) for k in ("left","right"))
        if not left or len(children(left)) < 2:
            return super()._statement(node,scope)
        targets = children(left)
        if len(targets) > 8:
            raise Exhausted("Go parallel assignment width exceeded")
        parts = _parts(node)
        declare = node.type == "short_var_declaration"
        expect(len(parts)==3 and parts[1].type==(":=" if declare else "=")
               and right and all(t.type=="identifier" and t.text!=b"_" for t in targets)
               and len({t.text for t in targets})==len(targets), _SHAPE)
        values = children(right)
        expect(len(values) in (1,len(targets)),_SHAPE)
        self.groups[node] = targets, values
        for slot in targets:
            if declare:
                # Visibility starts after all initializers. A mixture of new and
                # previously declared targets is intentionally not supported.
                self._declare(slot,scope,node,right)
            else:
                self._writes[slot] = False


def _lower(node, kind, bindings):
    if node in bindings.groups and kind == "statement":
        return (Action("parallel", value=node),), bindings.groups[node][0]


class _Unit:
    def __init__(self, unit):
        self.node, self.lang = unit.node, unit.lang
        self.bindings = _Bindings(self.node)
        self.cfg = unit.cfg
        self.original = unit
        self.ir = Instructions(self,embedded=_lower)

    @property
    def deep_cfg(self):
        return self.original.deep_cfg


def prepare(unit):
    if not unit.bindings.issues.intersection({"unsupported binding pattern","unsupported write target"}):
        return unit
    if unit.node.descendant_count > 4096:
        raise Exhausted("Go parallel assignment unit limit exceeded")
    return _Unit(unit)


def check(node, bindings, slots, expression):
    targets, values = bindings.groups[node]
    types = [expression(value) for value in values]
    if len(values)==1:
        expect(type(types[0]) is tuple, _SHAPE)
        types = types[0]
    expect(len(types)==len(targets) and all(t in (str,bool) for t in types),_SHAPE)
    for target, t in zip(targets,types,strict=True):
        slot = bindings.declaration(target)
        if node.type=="short_var_declaration":
            expect(slot==target and slot not in slots, _SHAPE)
            slots[slot]=t
        else:
            expect(slot is not None and slots.get(slot) is t, _SHAPE)


def store(paths, node, env, active):
    """Compute each right side before publishing any of the new bindings."""
    bindings = paths.ir.bindings
    targets, values = bindings.groups[node]
    paths.spend(len(targets))
    results = [paths.evaluate(v,env,active) for v in values]
    if len(results)==1:
        columns = [{} for _ in targets]
        for (sort,items),bits in results[0].items():
            expect(sort is tuple and len(items)==len(targets),_SHAPE)
            paths.spend(len(targets))
            for column,item in zip(columns,items,strict=True):
                _merge(column,_constant(item,bits))
        results = columns
    for target, column in zip(targets,results,strict=True):
        slot = bindings.declaration(target)
        expect(slot is not None and column and all(t in (str,bool) for t,_ in column),_SHAPE)
        env[slot] = column
        paths.note("parallel write", target)
