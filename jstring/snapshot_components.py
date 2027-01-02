"""Compose local expression DAGs with ordered vectors of incoming arguments.

Each call chooses one vector for *all* uses of the callee's parameters.
This preserves caller identity without enumerating unrelated combinations.
"""
from __future__ import annotations

from .argument_selection import require_argument
from .argument_sources import ArgumentSources, _Limit, _STEPS, _at
from .callers import CallerIndexExhausted, CallerIndexUnavailable
from .component_returns import _Expressions
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .local_components import _CLASS, _LINKS, _LITERAL, _PARAM
from .structure import FUNCTIONS, SyntaxIndexExhausted, function_name


def describe(callers, file, node, unit, *, argument=False, direct_names=False, scalar_writes=False,
             scalar_aliases=False, eager=False, by_name=False, scalar_calls=False, local_returns=False,
             text_returns=False, accumulators=False, local_writers=False, linked=False, qualified=False,
             snapshot_writers=False):
    """Build a fresh answer. Neither unresolved nor truncated routes certify closure."""
    model = _Snapshot
    if scalar_aliases:
        from .scalar_components import ScalarSnapshot
        model = ScalarSnapshot
    query = model(ArgumentSources(callers), file, unit)
    result = dict(kind="argument-sources", scope="snapshot-return-components",
                  complete=False, status="unsupported", comparison="unknown", nodes=[], reasons=[],
                  assumptions=["resolved direct positional callers in the supplied snapshot only",
                               "a parameter without such callers remains open",
                               "same-file helpers, ordinary scalar operations, no indirect writes",
                               "structural data only, no path, value or external control inference"])
    if local_returns or text_returns:
        from .component_locals import _NOTE, pending
        if text_returns:
            from .text_components import note
            _NOTE = note(unit.lang)
            query.text_returns = True
        query.locals_pending = set()
        result["returns"] = "text" if text_returns else "locals"
        return_note = len(result["assumptions"])
        result["assumptions"].append(_NOTE)
    if accumulators:
        from .accumulator_origins import assumption
        query.accumulators = True
        result["storage"] = "accumulators"
        result["assumptions"].append(assumption(unit.lang))
        if local_writers:
            from .accumulator_writes import NOTE
            query.local_writers = True
            query.helper_heights = {}
            if snapshot_writers:
                from .accumulator_writes import SNAPSHOT as NOTE
                query.writer_literals = {}
            result["writes"] = "snapshot" if snapshot_writers else "local"
            result["assumptions"].append(NOTE)
    if eager:
        query.eager = True
        result["operators"] = "eager"
        result["assumptions"].append("primitive eager arithmetic and bitwise operands, no operator overloads")
    query.search = None
    if by_name:
        if not direct_names:
            raise ValueError("named caller search requires direct names")
        from .named_callers import Search
        query.search = Search(callers)
        result["callerIndex"] = "by-name"
    query.direct_names = direct_names
    query.excluded_calls = [] if scalar_writes else None
    if direct_names:
        result["resolution"] = "direct-names"
        result["assumptions"].append(
            "direct calls preserve declaration names, no indirect calls, aliases or dynamic dispatch")
        if argument:
            query.selected_operand = node
    try:
        if linked:
            if not text_returns:
                raise Unsupported("linked components require text returns")
            from .text_links import Links, NOTE
            result["linkage"] = "snapshot"
            result["assumptions"][2] = "direct calls and explicit imports within the supplied module scope"
            if unit.lang in ("c","cpp","rust"):
                from .native_text_links import NOTE
            result["assumptions"][return_note] = NOTE
            query.text_links = Links(callers,file,unit,accumulators=accumulators)
        if scalar_aliases:
            if unit.lang != "cpp" or not argument or not direct_names:
                raise Unsupported("scalar aliases require a name-preserving C++ argument selection")
            result["effects"] = "scalar-calls" if scalar_calls else "scalar-aliases"
            if scalar_calls:
                query.call_effects = []
                query.helper_heights = {}
            result["assumptions"][2] = ("straight-line int and bool locals, direct lvalue references, "
                                        "calls may write any scalar exposed so far, no concurrent writes")
            if scalar_calls:
                result["assumptions"][2] = (
                    "straight-line int and bool operations, no external preprocessing or concurrent writes, "
                    "same-file scalar helper bodies, opaque calls may write escaped lvalues")
        if scalar_writes:
            if unit.lang != "cpp" or not argument or not direct_names:
                raise Unsupported("scalar writes require a name-preserving C++ argument selection")
            result["effects"] = "scalar-writes"
            result["assumptions"].append(
                "one C++ file for write exclusion, int or bool locals, no retained or hidden references")
        if argument:
            result["selection"] = "argument"
            require_argument(node, unit.lang, bound=qualified)
            if qualified:
                from .text_targets import attach
                result.update(attach(node,unit))
                from .range_targets import NOTE
                result["assumptions"].append(NOTE)
        mask = query.trace(node, argument)
        if local_returns or text_returns:
            pending(query)
    except (Exhausted, CallerIndexExhausted, IndexLimit, SyntaxIndexExhausted, _Limit, RecursionError) as exc:
        result.update(status="exhausted", reasons=[str(exc) or "snapshot component nesting limit exceeded"])
    except (Unsupported, CallerIndexUnavailable, Unresolved, _Unknown) as exc:
        result.update(reasons=[str(exc) or "unsupported snapshot expression"])
    else:
        result.update(complete=True, status="solved", comparison=_CLASS[mask], nodes=query.nodes,
                      root=0, invocations=query.invocations, openParameters=query.open_parameters)
        if scalar_writes:
            result["independentCalls"] = query.excluded_calls
        if scalar_calls:
            result["callEffects"] = query.call_effects
    if query.search is not None:
        result["callerSearch"] = query.search.report()
    result["indexUsed"] = query.indexed
    result["unresolvedSites"] = query.index.unresolved.total() if query.index is not None else None
    if linked and result["complete"]:
        from .text_links import tag
        result["linkTag"] = tag(result)
    return result


class _Snapshot(_Expressions):
    alias_sites = 0
    project_actuals = None
    call_effects = None
    helper_heights = None

    def trace(self, node, argument):
        _, vectors = self.trace_roots((node,), argument)
        return self.union(v[0] for v in vectors)

    def trace_roots(self, roots, argument):
        self.return_scopes = {}
        self.calls = self.invocations = self.open_parameters = 0
        self.segments = {}
        self.owners = set()
        self.active = set()
        ids, vectors = self.segment(self.file, self.unit, roots, argument)
        # References can reuse an entire upstream segment. Check composed
        # depth on the final DAG too, including the longest route to a join.
        self.check_bounds(ids)
        return ids, vectors

    @staticmethod
    def union(values):
        result = 0
        for value in values:
            result |= value
        return result

    def segment(self, file, unit, roots, argument, *, control_site=None):
        """Return root ids and the possible *joint* masks of their written leaves."""
        owner = file, unit.node
        marker = owner, roots, control_site
        self.spend(1 + len(roots))
        if owner in self.active:
            raise Unsupported("recursive caller component")
        if len(self.active) > self.limits.depth:
            raise Exhausted("snapshot caller depth limit exceeded")
        if marker in self.segments:
            return self.segments[marker]
        self.owners.add(owner)
        if len(self.owners) > self.limits.functions:
            raise Exhausted("snapshot component function limit exceeded")
        self.active.add(owner)
        # The local solver walks one lexical scope at a time. Append its
        # nodes to a single pool so all frame, edge and root ids stay unique.
        self.file, self.unit = file, unit
        self.ids, self.done = {}, {}
        if self.excluded_calls is not None:
            def check_call(call):
                from .native_borrows import independent
                tree = unit.node.parent
                ev = self.callers.ev
                if tree is None or len(ev._roots) != 1 or ev._errors:
                    return False
                self.spend(tree.descendant_count + 1)
                if not independent(unit, call, roots):
                    return False
                self.excluded_calls.append(_at(file, call))
                return True
            self.native_check = check_call
        prior_calls = len(self.call_effects) if self.call_effects is not None else 0
        if control_site is None:
            self.prepare_roots(roots, argument)
        else:
            # A caller can decide whether to invoke a constant-producing
            # routine without supplying any of its value operands.
            self.prepare(control_site, argument=True)
        self.native_check = None
        start = len(self.nodes)
        ids = tuple(self.visit(node, 0)[0] for node in roots)
        if self.call_effects is not None:
            # A caller segment can be reused at several depths. Its helper
            # bodies have to fit even along the longest incoming path.
            depth = max((c["depth"] for c in self.call_effects[prior_calls:] if c["mode"] == "body"), default=0)
            self.helper_heights.update(dict.fromkeys(ids, depth))
        local = self.nodes[start:]
        formals = [n for n in local if n["kind"] == "parameter"]
        incoming = self.incoming(file, unit) if formals else ()
        if not incoming:
            self.open_parameters += len(formals)
            for row in formals:
                row["open"] = True
            vectors = (tuple(self.done[node][1] for node in roots),)
        else:
            signature = self.formals
            for row in formals:
                row.update(kind="incoming-parameter", edges=[])
            bindings = set()
            for edge in incoming:
                self.links += len(formals)
                if self.links > min(_LINKS, self.callers.max_edges):
                    raise Exhausted("snapshot component edge limit exceeded")
                if (edge.owner.type not in FUNCTIONS or len(edge.file) > 1024
                        or (edge.target.file, edge.target.unit) != owner
                        or edge.target.params != signature or len(edge.target.arguments) != len(signature)):
                    raise Unsupported("unsupported incoming binding")
                lang = self.callers.ev.language_of(edge.file)
                parent = self.callers.unit_for(edge.owner, lang)
                actuals = tuple(edge.target.arguments[n["index"]] for n in formals)
                self.spend(1 + edge.site.descendant_count)
                require_argument(actuals[0], lang, bound=True)
                if self.project_actuals:
                    actuals = self.project_actuals(self, actuals, formals)
                targets, options = self.segment(edge.file, parent, actuals, True)
                invocation = self.invocations
                self.invocations += 1
                link = self.text_links.route(edge) if self.text_links else {}
                for row, target in zip(formals, targets, strict=True):
                    row["edges"].append(dict(to=target, call=_at(edge.file, edge.site), invocation=invocation, **link))
                self.spend(len(options))
                bindings.update(options)
                if len(bindings) > self.limits.paths:
                    raise Exhausted("snapshot component vector limit exceeded")
            vectors = self.combine(ids, local, formals, bindings)
        self.active.remove(owner)
        self.segments[marker] = ids, vectors
        return ids, vectors

    def prepare_roots(self, roots, argument):
        self.prepare(roots[0], argument=argument)

    def incoming(self, file, unit):
        if self.text_links:
            self.indexed = True
            return tuple(self.text_links.incoming(unit))
        if self.search is not None:
            self.indexed = True
            return self.search.incoming(file, unit)
        if self.index is None:
            self.indexed = True
            self.index = self.callers.index(unit.lang)
            if self.index.limited:
                raise Exhausted("snapshot component binding limit exceeded")
            if self.index.unresolved and not self.direct_names:
                raise Unsupported("unresolved calls in snapshot language group")
        if self.direct_names and self.index.possible_unresolved(function_name(unit.node, unit.lang), unit.lang):
            raise Unsupported("unresolved direct caller candidate")
        return self.index.calls.get((file, unit.node), ())

    def combine(self, roots, local, formals, bindings):
        """Evaluate each local suffix once per distinct caller vector."""
        merged = dict.fromkeys((n["id"] for n in local), 0)
        vectors = set()
        for binding in bindings:
            self.spend(len(local))
            masks = {row["id"]: value for row, value in zip(formals, binding, strict=True)}

            def visit(idx):
                if idx not in masks:
                    row = self.nodes[idx]
                    if row["kind"] in ("literal", "default-value") or (
                            row["kind"] in ("text-join","text-compose") and not row["edges"]):
                        masks[idx] = _LITERAL
                    else:
                        parts = [visit(edge["to"]) for edge in row["edges"]]
                        # A parameter-free result needs every operand to
                        # admit a literal expansion in the same invocation.
                        together = row["kind"] in {"plus", "binary", "scalar-sources", "text-join", "text-compose"}
                        masks[idx] = _PARAM if together and _PARAM in parts else self.union(parts)
                return masks[idx]

            vectors.add(tuple(visit(i) for i in roots))
            # Some reads affect only a callee's choice of return value.
            # Include these in the receipt without adding output coordinates.
            for idx in merged:
                merged[idx] |= visit(idx)
        for row in local:
            row["comparison"] = _CLASS[merged[row["id"]]]
        return tuple(sorted(vectors))

    def check_bounds(self, roots=(0,)):
        if len(set(self.signatures).union(owner for _, owner in self.owners)) > self.limits.functions:
            raise Exhausted("snapshot component function limit exceeded")
        heights = {}
        sites = len(self.excluded_calls or ()) + self.alias_sites
        for row in self.nodes:
            sites += 1 + sum(k in row for k in ("formal", "argument", "returned", "target"))
            sites += sum("definition" in e or "call" in e for e in row.get("edges", ()))
            if self.accumulators:
                sites += len(row.get("storageEvents", ()))
                if self.local_writers:
                    from .accumulator_writes import extra_sites
                    sites += extra_sites(row)
            if "valueWrites" in row:
                sites += sum(4 + 2 * len(w["path"]) if "path" in w else 5
                             for w in row["valueWrites"] if w is not None)
            if row["kind"] == "default-value":
                sites += 1
        if sites > self.limits.sites:
            raise Exhausted("snapshot component evidence limit exceeded")

        def height(idx):
            if idx not in heights:
                row = self.nodes[idx]
                children = [height(edge["to"]) for edge in row.get("edges", ())]
                step = row["kind"] in {"call-return", "incoming-parameter"}
                calls = step + max((n for _, n in children), default=0)
                if self.helper_heights:
                    calls = max(calls, self.helper_heights.get(idx, 0))
                heights[idx] = (max((d + 1 for d, _ in children), default=0), calls)
            return heights[idx]

        for root in roots:
            depth, calls = height(root)
            if depth > _STEPS or calls > self.limits.depth:
                raise Exhausted("snapshot component route limit exceeded")
