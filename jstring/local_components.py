"""Structural expression components up to a local function's written parameters.

A literal-only answer constrains data leaves, not values or control flow.
A parameter use need not survive evaluation or come from an external caller.
"""
from .argument_sources import ArgumentSources, _LANGUAGES, _Limit, _NATIVE, _STEPS, _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved, parameters
from .input_transfer import _Transfer, _may_alias
from .scalar import _parts, scalar
from .structure import FUNCTIONS, SyntaxIndexExhausted, _walk

_NODES, _LINKS = 96, 128
_LITERAL, _PARAM = 1, 2
_CLASS = {_LITERAL: "literal-only", _PARAM: "parameter-component", 3: "mixed"}


def _isolated(owner, lang):
    # Keep isolation checks ahead of budget and parameter-alias diagnostics.
    # Check both properties in one walk even when an early alias is found.
    script = lang in {"javascript", "typescript", "tsx", "arkts"}
    aliased = False
    for item, scope in _walk(owner, 4096):
        if (scope != owner or item.type in {"with_statement", "global_statement", "nonlocal_statement"}
                or script and item.type == "identifier" and item.text == b"eval"):
            raise Unsupported("expected an isolated local scope")
        if script and not aliased:
            aliased = _may_alias(item)
    return aliased


def describe(callers, file, node, unit, *, argument=False, eager=False):
    return _describe(callers, file, node, unit, _Local, argument=argument, eager=eager)


def _describe(callers, file, node, unit, model, *, argument=False, eager=False):
    result = dict(kind="argument-sources", scope="function-components", indexUsed=False,
                  complete=False, status="unsupported", comparison="unknown", nodes=[], reasons=[],
                  assumptions=["local structural data only, no control or path feasibility",
                               "ordinary scalar '+' operands, no dynamic or indirect writes",
                               "no value, external control or caller inference"])
    query = model(ArgumentSources(callers), file, unit)
    if eager:
        query.eager = True
        result["operators"] = "eager"
        result["assumptions"][1] = "primitive eager operators without overloads, dynamic or indirect writes"
    try:
        if argument:
            from .argument_selection import require_argument
            result["selection"] = "argument"
            require_argument(node, unit.lang)
        mask = query.solve(node, argument=argument)
    except (Exhausted, IndexLimit, SyntaxIndexExhausted, _Limit, RecursionError) as exc:
        result.update(status="exhausted", reasons=[str(exc) or "local component nesting limit exceeded"])
    except (Unsupported, Unresolved) as exc:
        result.update(reasons=[str(exc) or "unsupported local expression"])
    else:
        result.update(complete=True, status="solved", comparison=_CLASS[mask], nodes=query.nodes, root=0)
    return result


class _Local(_Transfer):
    """Share syntax suffixes. Track both alternative and simultaneous dependencies."""

    expand = False
    text_returns = False
    go_builders = ()
    native_plan = native_plans = None
    eager = False

    selected_operand = None
    native_check = None
    indexed_native = False
    project_parameter = None

    def __init__(self, limits, file, unit):
        super().__init__(limits)
        self.work = min(self.work, self.callers.max_work)
        self.file, self.unit = file, unit
        self.nodes, self.ids, self.done = [], {}, {}
        self.links = 0

    def solve(self, node, *, argument=False):
        self.prepare(node, argument=argument)
        _, mask, _ = self.visit(node, 0)
        return mask

    def prepare(self, node, *, argument):
        owner, lang = self.unit.node, self.unit.lang
        if ((not argument and node.type != "identifier") or len(self.file) > 1024 or lang not in _LANGUAGES
                or owner.type not in FUNCTIONS or owner.has_error):
            raise Unsupported("expected a local identifier read in one function")
        if owner.descendant_count > 4096 or owner.end_byte - owner.start_byte > 262144:
            raise Exhausted("local component function limit exceeded")
        # The default read requires an isolated native routine. A C++ write
        # proof, when requested, is scoped to these complete arguments only.
        if self.text_returns:
            from .text_components import prepare
            prepare(self)
            if lang in {"c", "cpp", "rust"}:
                from .native_origins import prepare as prepare_native
                prepare_native(self, node)
                return
        aliased = self.unit.component_alias
        if lang in _NATIVE:
            from .argument_native import check
            self.spend(1 + owner.descendant_count)
            check(self.callers, self.file, self.unit, components=True, direct=self.expand or argument,
                  read_before=self.selected_operand, independent=self.native_check, indexed=self.indexed_native,
                  go_builders=self.go_builders)
            self.formals = parameters(owner, lang)
        else:
            self.formals = self.signature(self.file, self.unit, aliased=aliased)
        if node in self.formals:
            raise Unsupported("expected a read, not a parameter declaration")
        self.local = self.unit.data_slice
        if self.local.exhausted:
            raise Exhausted("local definition budget exceeded")
        if self.local.reasons:
            raise Unsupported("incomplete local definitions")

    def literal(self, node, lang):
        if self.native_plan is not None:
            # The closed native plan already validated the token and its encoding.
            return "string" if node.type == "string_literal" else None
        if lang == "go" and node.type == "interpreted_string_literal" and node.end_byte - node.start_byte <= 1024:
            atom = scalar(node, lang)
            if atom["complete"] and atom["kind"] == "string":
                return "string"
        return super().literal(node, lang)

    def visit(self, node, depth, frame=None):
        self.spend()
        if depth > _STEPS:
            raise Exhausted("local component depth limit exceeded")
        # A returned expression depends on the actuals at this invocation.
        key = node if frame is None else (frame.call, node)
        if key in self.ids:
            if key not in self.done:
                raise Unsupported("cyclic local component")
            known = self.done[key]
            if depth + known[2] > _STEPS:
                raise Exhausted("local component depth limit exceeded")
            return known
        idx = len(self.nodes)
        if idx >= _NODES:
            raise Exhausted("local component node limit exceeded")
        self.ids[key] = idx
        file = self.file if frame is None else frame.target.file
        row = dict(id=idx, site=_at(file, node))
        self.nodes.append(row)
        if frame is not None:
            row["frame"] = frame.call
        if frame is None and node in self.formals:
            row.update(kind="parameter", index=self.formals.index(node))
            mask, height = _PARAM, 0
        elif frame is None and self.project_parameter and self.project_parameter(self, node, row):
            mask, height = _PARAM, 0
        elif frame is None and node.type == "java-field-default":
            row.update(kind="default-value", initial=node.kind, allocation=_at(self.file, node.allocation))
            mask, height = _LITERAL, 0
        elif kind := self.literal(node, self.unit.lang):
            if self.text_returns:
                if kind=="boolean" and getattr(self,"flags",False) and node.type in ("true","false"):
                    row["flagValue"] = node.type=="true"
                elif kind != "string":
                    raise Unsupported("expected a text literal in the component graph")
            elif frame is not None and kind != "integer":
                raise Unsupported("expected an integer literal in the returned expression")
            row.update(kind="literal", literalKind=kind)
            mask, height = _LITERAL, 0
        else:
            child_frame = frame
            if self.expand:
                op, refs, child_frame = self.expand_children(node, row, frame)
            else:
                op, refs = self.children(node, row)
            if not refs and op not in ("text-join","text-compose"):
                raise Unsupported("no complete component")
            self.links += len(refs)
            if self.links > _LINKS:
                raise Exhausted("local component edge limit exceeded")
            row.update(kind=op, edges=[])
            mask, height = (0 if refs else _LITERAL), 0
            # Alternatives take union. A parameter-free eager expression
            # requires a parameter-free expansion of every operand.
            only_literals_possible = True
            for child, write in refs:
                dest, part, level = self.visit(child, depth+1, child_frame)
                edge = dict(to=dest)
                if write is not None:
                    edge["definition"] = _at(file, write)
                row["edges"].append(edge)
                height = max(height, level+1)
                only_literals_possible &= bool(part & _LITERAL)
                mask |= part
            if op in {"plus", "binary", "scalar-sources", "text-join", "text-compose"} and not only_literals_possible:
                mask &= ~_LITERAL
        row["comparison"] = _CLASS[mask]
        self.done[key] = idx, mask, height
        return self.done[key]

    def children(self, node, row):
        if node.type == "identifier":
            return "read", self.writes(node)
        if node.type == "parenthesized_expression":
            parts = _parts(node)
            if len(parts) == 3:
                return "group", [(parts[1], None)]
        if self.eager and node.type in {"binary_operator", "binary_expression", "unary_operator", "unary_expression"}:
            from .eager_operators import operation
            symbol, operands = operation(node, self.unit.lang)
            row["operator"] = symbol
            return ("unary" if len(operands) == 1 else "binary"), [(item, None) for item in operands]
        if node.type in {"binary_operator", "binary_expression"}:
            parts = _parts(node)
            if len(parts) == 3 and parts[1].type == "+":
                return "plus", [(part, None) for part in parts[::2]]
        if node.type in {"conditional_expression", "ternary_expression"}:
            if self.unit.lang == "python":
                parts = _parts(node)
                if len(parts) == 5:
                    return "alternatives", [(parts[0], None), (parts[4], None)]
            else:
                arms = [node.child_by_field_name(k) for k in ("consequence", "alternative")]
                if all(arms):
                    return "alternatives", [(arm, None) for arm in arms]
        if self.eager:
            raise Unsupported("expected a literal, local copy, primitive arithmetic or result arms")
        raise Unsupported("expected a literal, local copy, plus expression or result arms")

    def writes(self, node):
        reads = self.local.index.get(node, ())
        if len(reads) != 1:
            raise Unsupported("expected one reachable local read")
        reaching = self.unit.reaching
        use = reaching.uses[reads[0]]
        ids = use["definitions"]
        if use["mayBeUnassigned"] or not ids:
            raise Unsupported("missing definite local assignment")
        self.spend(len(ids))
        if self.links + len(ids) > _LINKS:
            raise Exhausted("local component edge limit exceeded")
        refs = []
        for i in ids:
            decl = reaching.def_nodes[i]
            kind = reaching.defs[i]["kind"]
            if kind == "parameter" and decl in self.formals:
                refs.append((decl, None))
            elif kind == "assignment" and i in self.local.rhs:
                refs.append((self.local.rhs[i], decl))
            else:
                raise Unsupported("expected a plain local assignment or positional parameter")
        return refs
