"""A bounded backward slice of explicit lexical reads at selected expressions.

Edges alternate between a read and its reaching writes, and a write and the
local reads of its instruction. The latter includes operands of calls without
assuming that any particular argument determines the callee's return value.
This graph is deliberately separate from branch and heap dependencies.
"""
from __future__ import annotations

from collections import OrderedDict

from .ir import contains
from .structure import FUNCTIONS, position

_MAX_POINTS = 512
_MAX_LINKS = 2048


def _empty(reasons):
    return dict(kind="local-data-slice", complete=False, reasons=list(reasons), roots=[],
                uses=[], definitions=[], parameterDefinitions=[], unassignedUses=[], links=0)


class Slice:
    """Index explicit instruction inputs once. Walk only the queried closure."""

    def __init__(self, unit):
        reaching = self.reaching = unit.reaching
        ir = self.ir = unit.ir
        # Construction status only. Individual queries must not taint later selections.
        self.exhausted = reaching.exhausted
        self.reasons = list(reaching.reasons)
        if self.reasons:
            return
        if unit.node.type not in FUNCTIONS:
            self.reasons = ["local data slice requires a function"]
            return
        self.returns, self.inputs, self.rhs = [], {}, {}
        self.cache = OrderedDict()
        self.weight = 0
        # The same syntax node can occur on distinct finally continuations.
        # Use actual block identities on both sides of every edge.
        reads = {(row["block"], name): row["id"]
                 for row, name in zip(reaching.uses, reaching.use_nodes, strict=True)}
        writes = {(row["block"], name): row["id"]
                  for row, name in zip(reaching.defs, reaching.def_nodes, strict=True)}
        if len(reads) != len(reaching.uses) or len(writes) != len(reaching.defs):
            self.reasons = ["ambiguous local instruction positions"]
            return
        body = unit.node.child_by_field_name("body")
        for block, code in enumerate(ir.code):
            for ins in code:
                ids = [reads[block, n] for n in ins.reads if (block, n) in reads]
                if ins.slot is not None:
                    d = writes[block, ins.action.target]
                    if reaching.defs[d]["reachable"] and len(ids) != len(ins.reads):
                        self.reasons = ["incomplete instruction reads"]
                        return
                    self.inputs[d] = ids
                    if ins.action.value is not None:
                        self.rhs[d] = ins.action.value
                elif ins.action.kind == "return" or (
                        body is not None and ins.action.value == body
                        and ir.node.type in {"lambda", "arrow_function", "closure_expression"}):
                    self.returns.extend(ids)
        self.index = {}
        for i, n in enumerate(reaching.use_nodes):
            self.index.setdefault(n, []).append(i)

    def _walk(self, roots):
        r = self.reaching
        seen, defs, links = set(), set(), 0
        todo = list(roots)
        while todo:
            use = todo.pop()
            if use in seen:
                continue
            seen.add(use)
            reads = r.uses[use]["definitions"]
            links += len(reads)
            for d in reads:
                if d not in defs:
                    defs.add(d)
                    more = self.inputs.get(d, ())
                    links += len(more)
                    todo.extend(more)
            if links > _MAX_LINKS or len(seen) + len(defs) > _MAX_POINTS:
                return _empty(["local slice limit exceeded"])
        uses = [r.uses[i] for i in sorted(seen)]
        definitions = []
        for i in sorted(defs):
            row = r.defs[i]
            item = dict(row, inputUses=self.inputs.get(i, []),
                        uses=[k for k in row["uses"] if k in seen])
            if i in self.rhs:
                item["expression"] = position(self.rhs[i])
            definitions.append(item)
        return dict(complete=True, reasons=[], kind="local-data-slice", roots=list(roots),
                    uses=uses, definitions=definitions, links=links,
                    parameterDefinitions=[d["id"] for d in definitions if d["kind"] == "parameter"],
                    unassignedUses=[u["id"] for u in uses if u["mayBeUnassigned"]])

    def describe(self, node):
        if self.reasons:
            return _empty(self.reasons)
        if node == self.ir.node:
            selected = self.returns
        elif node in self.index:
            selected = self.index[node]
        else:
            selected = [i for i, n in enumerate(self.reaching.use_nodes) if contains(node, n)]
        if not selected:
            return _empty(["no selected reachable local read"])
        roots = tuple(sorted(set(selected)))
        if roots not in self.cache:
            value = self._walk(roots)
            cost = 1 + len(value["uses"]) + len(value["definitions"]) + value["links"]
            self.cache[roots] = value, cost
            self.weight += cost
            while len(self.cache) > 64 or self.weight > 4096:
                self.weight -= self.cache.popitem(last=False)[1][1]
        self.cache.move_to_end(roots)
        return self.cache[roots][0]
