"""A query-local DAG of reverse structural copies, in caller traversal order."""
from collections import Counter

from .argument_sources import ArgumentSources, _Limit, _STEPS
from .callers import CallerIndexExhausted, CallerIndexUnavailable
from .decision_errors import Exhausted, ExpectedIssue, Unsupported, strict_decisions
from .direct_calls import IndexLimit, Unresolved
from .input_transfer import _Transfer
from .structure import SyntaxIndexExhausted

_STATES = 64


def describe(callers, file, node, unit, *, entry_file, entry):
    result = dict(kind="transfer-graph", complete=False, comparison="unknown",
                  status="unsupported", reasons=[], nodes=[],
                  assumptions=["resolved direct positional calls in the supplied snapshot only",
                               "structural copy origins only, no value equality or path feasibility",
                               "the designated entry bounds each caller route"])
    query = _Graph(ArgumentSources(callers))
    query.work = min(query.work, callers.max_work)
    try:
        with strict_decisions():
            query.trace(file, node, unit, entry_file, entry)
            counts = query.counts[0]
    except (CallerIndexExhausted, SyntaxIndexExhausted, IndexLimit, Exhausted, _Limit) as exc:
        result.update(status="exhausted", reasons=[str(exc) or "transfer graph limit exceeded"])
    except RecursionError:
        result.update(status="exhausted", reasons=["transfer graph nesting limit exceeded"])
    except (CallerIndexUnavailable, Unresolved, ExpectedIssue) as exc:
        result["reasons"].append(str(exc) or "unsupported transfer")
    else:
        total = sum(counts.values())
        comparison = ("all-copies" if counts["entry"] == total else
                      "mixed" if counts["entry"] else "no-copy")
        result.update(complete=True, status="solved", comparison=comparison,
                      root=0, nodes=query.nodes, pathCount=str(total),
                      relationCounts={k: str(counts[k]) for k in ("entry", "other", "literal")})
    return result


class _Graph(_Transfer):
    def __init__(self, limits):
        super().__init__(limits)
        self.nodes = []
        self.ids = {}
        self.stack = []
        self.counts = {}
        self.owners = {}
        self.hops = {}
        self.length = {}

    def has_result(self):
        return bool(self.counts.get(0))

    def charge(self, sites, work):
        self.spend(work)
        self.sites += sites
        if self.sites > self.limits.sites:
            raise Exhausted("transfer graph output limit exceeded")

    def finish(self, trail, origin, relation):
        self.charge(1, 1)
        idx = self.stack[-1]
        self.nodes[idx].update(origin=origin, relation=relation)
        self.counts[idx][relation] = 1

    def follow(self, file, unit, param, trail, active, depth, literal):
        owner = unit.node
        if owner in active:
            raise Unsupported("recursive caller dependency")
        # An earlier caller does not replace a literal's original source.
        source = None
        if literal is not None:
            span = literal["byteOffset"]
            source = (literal["file"], span["start"], span["end"])
        key = (file, owner, param, source)
        if key not in self.ids:
            idx = len(self.nodes)
            if idx >= _STATES:
                raise Exhausted("transfer graph state limit exceeded")
            self.ids[key] = idx
            self.nodes.append(dict(id=idx))
            self.counts[idx] = Counter()
            self.owners[idx] = {owner}
            self.hops[idx] = self.length[idx] = 0
            if owner != self.boundary:
                self.nodes[idx]["choices"] = []
            self.stack.append(idx)
            # Reset evidence at the call boundary. The base traversal invokes
            # follow again for each local alternative, or finish at the entry.
            super().follow(file, unit, param, (), active, depth, literal)
            self.stack.pop()
            if not self.counts[idx]:
                raise Unsupported("no route to entry")
        else:
            idx = self.ids[key]
            self.spend()
            if not self.owners[idx].isdisjoint(active):
                raise Unsupported("recursive caller dependency")

        if self.stack:
            parent = self.stack[-1]
            self.charge(sum(1 if step["kind"] == "caller" else 3 for step in trail),
                        1 + len(trail))
            self.nodes[parent]["choices"].append(dict(to=idx, steps=list(trail)))
            # Count parallel choices separately. Maxima are independent of
            # the prefix that first discovered this suffix.
            self.counts[parent].update(self.counts[idx])
            self.owners[parent].update(self.owners[idx])
            self.hops[parent] = max(self.hops[parent], 1 + self.hops[idx])
            self.length[parent] = max(self.length[parent], len(trail) + self.length[idx])
            if self.hops[parent] > min(self.limits.depth, self.callers.max_depth):
                raise Exhausted("input transfer depth limit exceeded")
            if self.length[parent] > _STEPS:
                raise Exhausted("input transfer step limit exceeded")
