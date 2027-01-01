"""Affine integer projection over a solved, invocation-sensitive component graph.

The box is an explicit assumption on independent open parameters. Keep caller
tuples together. The endpoints describe data expressions on that box, without
claiming path feasibility, reachability or runtime type correctness.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

from .decision_errors import Exhausted, Unsupported

_MAX = 32_767
_CASES = 64
_DECIMAL = re.compile(rb"-?(?:0|[1-9][0-9]{0,4})")
_PASSTHROUGH = {"group", "read", "return-argument", "call-return"}


@dataclass(slots=True, frozen=True)
class _Form:
    origin: int
    coefficients: dict[int, int]

    def scaled(self, n):
        return _Form(self.origin * n, {k: v * n for k, v in self.coefficients.items()} if n else {})

    def combine(self, op, other):
        if op == "*":
            if not self.coefficients:
                return other.scaled(self.origin)
            if not other.coefficients:
                return self.scaled(other.origin)
            raise Unsupported("nonlinear integer operands")
        if op not in ("+", "-"):
            raise Unsupported("expected addition, subtraction or a constant multiplier")
        sign = 1 if op == "+" else -1
        terms = self.coefficients.copy()
        for k, v in other.coefficients.items():
            terms[k] = terms.get(k, 0) + sign * v
            if not terms[k]:
                del terms[k]
        return _Form(self.origin + sign * other.origin, terms)

    def endpoints(self, parameter):
        low = high = self.origin
        x, y = parameter
        for n in self.coefficients.values():
            low += n * (x if n >= 0 else y)
            high += n * (y if n >= 0 else x)
        if low < -_MAX or high > _MAX:
            raise Unsupported("intermediate outside the small integer model")
        return low, high


class _Choose(Exception):
    """A variable-length caller path, encountered only on an active branch."""


class _Projection:
    def __init__(self, contents, nodes, parameter):
        self.contents = contents
        self.nodes = nodes
        self.parameter = parameter
        self.budget = 8192

    def spend(self, n=1):
        self.budget -= n
        if self.budget < 0:
            raise Exhausted("integer projection work limit exceeded")

    def expression(self, binding):
        return self.forms(binding, (0,))[0]

    def forms(self, binding, roots):
        memo = {}

        def visit(i):
            self.spend()
            if i in memo:
                return memo[i]
            row = self.nodes[i]
            kind = row["kind"]
            edges = row.get("edges", ())
            if kind == "parameter":
                x, y = self.parameter
                form = _Form(x, {}) if x == y else _Form(0, {i: 1})
            elif kind == "literal":
                site = row["site"]
                span = site["byteOffset"]
                token = self.contents[site["file"]][span["start"]:span["end"]]
                if row["literalKind"] != "integer" or not _DECIMAL.fullmatch(token):
                    raise Unsupported("expected a small decimal integer operand")
                form = _Form(int(token), {})
            elif kind == "incoming-parameter":
                # All the formals in a segment have the same ordered invocation
                # ids. A single choice therefore fixes all of their arguments.
                if len(edges) == 1:
                    edge = edges[0]
                else:
                    group = edges[0]["invocation"]
                    if group not in binding:
                        raise _Choose(group, len(edges))
                    edge = edges[binding[group]]
                form = visit(edge["to"])
            elif kind in _PASSTHROUGH and len(edges) == 1:
                form = visit(edges[0]["to"])
            elif kind == "unary" and row["operator"] in ("+", "-"):
                arg = visit(edges[0]["to"])
                form = arg if row["operator"] == "+" else arg.scaled(-1)
            elif kind == "binary":
                left, right = (visit(e["to"]) for e in edges)
                self.spend(len(left.coefficients) + len(right.coefficients))
                form = left.combine(row["operator"], right)
            else:
                raise Unsupported("expected a single reaching definition and affine operands")
            self.spend(len(form.coefficients))
            form.endpoints(self.parameter)
            memo[i] = form
            return form

        return tuple(visit(root) for root in roots)

    def vectors(self, roots):
        pending = [{}]
        count = 0
        while pending:
            binding = pending.pop()
            try:
                forms = self.forms(binding, roots)
            except _Choose as choice:
                group, size = choice.args
                if count + len(pending) + size > _CASES:
                    raise Exhausted("integer projection caller limit exceeded")
                self.spend(size)
                pending.extend({**binding, group: i} for i in reversed(range(size)))
                continue
            count += 1
            yield forms

    def extrema(self):
        low, high = _MAX, -_MAX
        count = 0
        for (form,) in self.vectors((0,)):
            count += 1
            x, y = form.endpoints(self.parameter)
            low, high = min(low, x), max(high, y)
        return low, high, count


def project(ev, answer, bounds):
    parameter = [bounds["minParameter"], bounds["maxParameter"]]
    allowed = [bounds["minAllowed"], bounds["maxAllowed"]]
    info = answer["integerBounds"] = dict(parameter=parameter, allowed=allowed, relation="unknown")
    answer["assumptions"].extend((
        "independent integer box per open formal, ordinary signed arithmetic in [-32767,32767]",
        "caller tuples preserved, no filtering by control-flow feasibility",
    ))
    if not answer["complete"]:
        return
    try:
        low, high, count = _Projection(ev._data, answer["nodes"], parameter).extrema()
    except (Exhausted, Unsupported) as exc:
        answer.update(status="exhausted" if isinstance(exc, Exhausted) else "unsupported",
                      reasons=[str(exc)], complete=False, comparison="unknown", nodes=[])
        answer.pop("root", None)
        return
    # Compare endpoint containment only. The set need not be contiguous.
    a, b = allowed
    relation = "within" if a <= low and high <= b else "below" if high < a else "above" if low > b else "extends"
    info.update(minimum=low, maximum=high, callerCases=count, relation=relation)
