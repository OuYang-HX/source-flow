"""Classify a specified dependency over all primitive Boolean input rows.

Compile each ordinary routine to a small local transfer table. Memoize only
states reached from the selected declaration, keyed by the actual arguments.
Each bit of a returned integer records one concrete call site that was reached.
"""
from .architecture import _children, _require, _Unknown
from .direct_calls import arguments, parameters, Unresolved
from .guards import _Paths, _strip
from .guard_values import UnmodeledCondition
from .predicates import declared, parts
from .structure import position

_DEPTH, _FRAMES, _WORK = 16, 1024, 32768
_SIMPLE = {"true", "false", "boolean_literal", "identifier"}
_LOGIC = {"not_operator", "unary_expression", "boolean_operator", "binary_expression"}
_SHAPE = "expected ordinary Boolean choices, direct calls and empty returns"
_LIMIT = "required-call analysis budget exceeded"


class _Booleans(_Paths):
    def evaluate(self, node, env, active, depth=0):
        if not active:
            return {}
        expr = _strip(node)
        if expr.type not in _SIMPLE:
            _require(expr.type in _LOGIC and expr.child_count <= 16, _SHAPE)
            tokens = parts(expr)
            _require(len(tokens) == 2 and tokens[0].type in {"!", "not"} or
                     len(tokens) == 3 and tokens[1].type in {"and", "or", "&&", "||"}, _SHAPE)
        return super().evaluate(expr, env, active, depth)

    def mask(self, expr, env, universe):
        result = self.evaluate(expr, env, universe)
        yes = result.get((bool, True), 0)
        no = result.get((bool, False), 0)
        _require((yes | no) == universe and yes & no == 0 and all(k is bool for k, _ in result), _SHAPE)
        return yes


def _call(node, ir, target):
    # An attribute or object expression could be observable. A qualified
    # static Java call must spell the resolved class without a local shadow.
    fn = node.child_by_field_name("name") or node.child_by_field_name("function")
    args = node.child_by_field_name("arguments")
    receiver = node.child_by_field_name("object")
    if receiver:
        _require(ir.lang == "java" and target and receiver.type == "identifier"
                 and ir.bindings.declaration(receiver) is None
                 and target.parent.parent.child_by_field_name("name").text == receiver.text,
                 "expected a verified static class qualifier")
    children = [receiver, fn, args] if receiver else [fn, args]
    _require(fn and fn.type == "identifier" and args and _children(node) == children
             and ir.bindings.declaration(fn) is None, "expected a direct static or module call")
    return arguments(node, ir.lang)


class _Summary:
    def __init__(self, scope, targets):
        self.scope, self.targets = scope, targets
        edges = scope._edges
        _require(edges is not None, "direct call index unavailable")
        self.by_site = {(caller, site): (i, target) for i, (caller, site, target) in enumerate(edges)}
        self.boundary = sum(1 << i for i, (_, _, target) in enumerate(edges) if target in targets)
        self.plans, self.memo = {}, {}
        self.active = set()
        self.remaining = _WORK

    def spend(self, amount=1):
        self.remaining -= amount
        _require(self.remaining >= 0, _LIMIT)

    def plan(self, ref):
        if ref in self.plans:
            return self.plans[ref]
        scope, file = self.scope, ref[0]
        view = scope._view
        method = scope._definitions[ref]
        unit = view._unit(method, scope._lang)
        ir = unit.ir
        if scope._lang == "java":
            result = method.child_by_field_name("type")
            _require(result and result.type == "void_type", "expected static void routines")
        _require(not ir.reasons and not ir.exhausted, "incomplete routine instructions")
        choice = _Booleans(file, unit, view._ensure_flow())
        universe, env = choice.signature()
        code = []
        for i, instructions in enumerate(ir.code):
            kind = ir.blocks[i]["kind"]
            successors = ir.succ[i]
            self.spend(1 + len(instructions))
            if kind in {"exit", "return"}:
                _require(all(ins.action.kind == "return" and ins.action.value is None for ins in instructions),
                         _SHAPE)
                code.append(None)
            elif kind == "branch":
                _require(len(instructions) == 1 and instructions[0].action.kind == "test", _SHAPE)
                by_tag = {tag: dest for dest, tag in successors}
                _require(len(successors) == 2 and by_tag.keys() == {"true", "false"}, _SHAPE)
                mask = choice.mask(instructions[0].action.value, env, universe)
                code.append((mask, by_tag["true"], by_tag["false"], ()))
            else:
                _require(kind in {"entry", "statement"} and len(successors) == 1 and
                         successors[0][1] == "next", _SHAPE)
                calls = []
                for ins in instructions:
                    site = ins.action.value
                    _require(ins.action.kind == "expr" and (ref, site) in self.by_site, _SHAPE)
                    index, target = self.by_site[ref, site]
                    args = _call(site, ir, scope._definitions.get(target))
                    cols = tuple(choice.mask(arg, env, universe) for arg in args)
                    calls.append((index, target, cols))
                code.append((universe, successors[0][0], None, calls))
        self.plans[ref] = choice.worlds, code
        return choice.worlds, code

    def visit(self, ref, row, depth):
        self.spend()
        key = ref, row
        if key in self.memo:
            mask, height = self.memo[key]
            _require(depth + height <= _DEPTH, _LIMIT)
            return mask, height
        _require(depth <= _DEPTH and len(self.memo) + len(self.active) < _FRAMES, _LIMIT)
        _require(key not in self.active, "recursive Boolean call state")
        self.active.add(key)
        worlds, program = self.plan(ref)
        _require(0 <= row < worlds, "argument vector outside the routine domain")
        i = seen = mask = height = 0
        while program[i] is not None:
            self.spend()
            _require(not (seen & (1 << i)), "unsupported cyclic control flow")
            seen |= 1 << i
            test, yes, no, calls = program[i]
            for site, callee, columns in calls:
                self.spend(1 + len(columns))
                _require(callee is not None, "unresolved reachable call")
                _require(len(columns) == len(self.formals[callee]), "inconsistent direct-call arity")
                mask |= 1 << site
                if callee not in self.targets:
                    actual = sum(1 << j for j, column in enumerate(columns) if column & (1 << row))
                    other, level = self.visit(callee, actual, depth+1)
                    height = max(height, 1+level)
                    mask |= other
            i = yes if test & (1 << row) else no
        self.active.remove(key)
        self.memo[key] = mask, height
        return mask, height

    def declarations(self):
        scope, view = self.scope, self.scope._view
        for file in scope._files:
            root = view.evaluator.root_of(file)
            _require(root and not root.has_error, "expected valid module syntax")
            if scope._lang == "java":
                _require(b"\\u" not in view.evaluator._data[file], "unverified Java Unicode escape")
            else:
                from .units_of_text import _header
                _require(_header(root), "expected UTF-8 module syntax")
        self.formals = {ref: parameters(node, scope._lang) for ref, node in scope._definitions.items()}
        for target in sorted(self.targets):
            self.check_terminal(self.formals[target])

    def check_terminal(self, terminal):
        scope = self.scope
        _require(len(terminal) <= 8, "excessive component parameters")
        if scope._lang == "java":
            _require(all(declared(p, "java") == "boolean" for p in terminal),
                     "expected Boolean component parameters")
        else:
            for p in terminal:
                annotation = p.parent.child_by_field_name("type")
                _require(not annotation or annotation.text == b"bool", "non-Boolean component parameter")

    def result(self, caller, check, terminal_assumption):
        self.declarations()
        scope = self.scope
        worlds, _ = self.plan(caller)
        seen = [self.visit(caller, row, 0)[0] for row in range(worlds)]
        required = [i for i, mask in enumerate(seen) if mask & self.boundary]
        comparison = "none" if not required else "all" if len(required) == worlds else "some"
        definitions = []
        refs = set(self.plans) | self.targets
        for ref in sorted(refs):
            role = "caller" if ref == caller else "component" if ref in self.targets else "helper"
            definitions.append(dict(scope._at(ref), role=role))
        reached = []
        for j, (owner, node, target) in enumerate(scope._edges):
            rows = [i for i, path in enumerate(seen) if path & (1 << j)]
            if rows:
                site = dict(position(node), file=owner[0], caller=scope._at(owner),
                            target=scope._at(target), rows=rows)
                reached.append((target, site))
        common = dict(
            kind="architecture", check=check, complete=True, reasons=[],
            observed=len(required), inputs=worlds, comparison=comparison,
            states=len(self.memo), steps=_WORK-self.remaining, definitions=definitions,
            modules=[dict(file=f, line=1, byteOffset=dict(start=0, end=size))
                     for f, size in scope._files.items()],
            assumptions=["valid source and ordinary direct calls with stable definitions, Boolean positional inputs",
                         "first parameter is the low bit, all input vectors included",
                         terminal_assumption,
                         "counts invocation on each input, no deployment or linkage inference"])
        return common, required, reached


def _analyze(scope, caller, targets, check, terminal_assumption, *, analysis=_Summary):
    _require(targets and caller not in targets, "expected a separate component declaration")
    try:
        query = analysis(scope, targets)
        return query.result(caller, check, terminal_assumption)
    except (UnmodeledCondition, Unresolved) as exc:
        raise _Unknown(str(exc)) from None
    except RecursionError:
        raise _Unknown(_LIMIT) from None


def describe(scope, caller, component):
    assumption = "normal evaluation and return, designated component is a terminal call"
    result, required, reached = _analyze(scope, caller, {component}, "required-calls", assumption)
    sites = [dict(site, role="component" if target == component else "helper") for target, site in reached]
    status = "deviation" if result["comparison"] == "all" else "conforms"
    return dict(result, status=status, requiredRows=required, sites=sites)
