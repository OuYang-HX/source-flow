"""Reconstruct one first-visit path using an independent syntax interpreter."""
from __future__ import annotations

import ast

from . import ports_audit as audit


def _bits(values):
    return sum(1 << i for i, v in enumerate(values) if v)


class _Trace(audit._Run):
    def __init__(self, functions, targets, offsets):
        super().__init__(functions, targets)
        self.offsets = offsets
        self.sites, self.inputs, self.paths = [], [], {}

    def call(self, name, values):
        self.inputs.append(_bits(values))
        if name in self.targets and name not in self.paths:
            self.paths[name] = dict(sites=list(self.sites), inputRows=list(self.inputs))
        super().call(name, values)
        self.inputs.pop()

    def block(self, statements, env):
        # The parent interpreter dispatches control statements back into
        # this method. Keep the current edge on the stack during each call.
        for stmt in statements:
            site = None
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                n = stmt.value
                site = [self.offsets[n.lineno-1] + n.col_offset,
                        self.offsets[n.end_lineno-1] + n.end_col_offset]
            elif not isinstance(stmt, ast.AST) and stmt.type == "expression_statement":
                n, = audit._children(stmt)
                site = [n.start_byte, n.end_byte]
            if site:
                self.sites.append(site)
            stop = super().block([stmt], env)
            if site:
                self.sites.pop()
            if stop:
                return True
        return False


def declarations(c):
    """Re-evaluate from inert bytes and positions only, never the answer or the solver."""
    measures = audit.rows(c)
    if measures is None:
        return None
    parse = {"python": audit._python, "java": audit._java}[c["language"]]
    funcs, names = {}, {}
    for span, name, params, body in parse(c["source"]):
        funcs[name] = params, body
        names[span] = name
    offsets = [0]
    for line in c["source"].encode().split(b"\n"):
        offsets.append(offsets[-1] + len(line) + 1)
    selected = [names[tuple(pos)] for pos in c["components"]]
    run = {}
    for i in sorted({q[0] for q in measures if q}):
        path = _Trace(funcs, set(selected), offsets)
        path.call(names[tuple(c["entry"])], tuple(bool(i & (1 << j)) for j in range(c["inputs"])))
        run[i] = path.paths
    return dict(rows=measures, witnesses=[run[rows[0]][name] if rows else None
                                          for name, rows in zip(selected, measures, strict=True)])
