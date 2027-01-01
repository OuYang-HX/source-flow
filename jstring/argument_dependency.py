"""Explicit value operands from selected call slots back to named entry slots.

This is a structural relation, independent of runtime reachability or semantic
influence. Each node contributes one small bit set, shared across all roots.
"""
from .argument_selection import require_argument
from .argument_sources import ArgumentSources, _CALL, _LANGUAGES, _Limit, _at
from .call_contexts import _Paths
from .callers import CallerIndexExhausted, CallerIndexUnavailable
from .component_locals import pending
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved, arguments, parameters
from .event_order import _Unknown
from .named_callers import Search
from .snapshot_components import _Snapshot
from .structure import SyntaxIndexExhausted, enclosing, function_name


def unknown(reason):
    return dict(kind="argument-dependency", status="unsupported", comparison="unknown",
                complete=False, reasons=[reason], nodes=[], dependencies=[], assumptions=[])


def indices(mask, size):
    if type(mask) is not int or not 1 <= size <= 8 or not 0 < mask < 1 << size:
        raise Unsupported("mask outside the written argument or parameter list")
    return [i for i in range(size) if mask & (1 << i)]


def dependencies(nodes, roots, slots, *, conditions=False, merged=()):
    """Project a checked acyclic graph, retaining every incoming call alternative."""
    known = {}

    def project(i):
        if i not in known:
            row = nodes[i]
            kind = row["kind"]
            if kind == "parameter":
                k = row.get("index")
                if type(k) is not int or not 0 <= k < len(slots) or row["site"] != slots[k]:
                    raise Unsupported("open parameter outside the declared entry")
                value, guard = 1 << k, 0
            else:
                edges = row.get("edges", ())
                if kind == "alternatives" or kind == "read" and len(edges) != 1:
                    raise Unsupported("ambiguous local choice in an entry dependency")
                count = len(edges)
                if kind == "guarded-values" or kind in ("field", "element") and "valueCount" in row:
                    count = row.get("valueCount")
                    if not conditions or type(count) is not int or not 2 <= count < len(edges):
                        raise Unsupported("incomplete alternatives or controlling predicates")
                value = guard = 0
                for pos, edge in enumerate(edges):
                    if pos >= count and i in merged:
                        continue
                    data, tests = project(edge["to"])
                    if pos < count:
                        value |= data
                    else:
                        guard |= data
                    guard |= tests
            known[i] = value, guard
        return known[i]

    pairs = [project(i) for i in roots]
    return [a | b for a, b in pairs], [a for a, _ in pairs], [b for _, b in pairs]


class _Entry(_Snapshot):
    storage = None

    def prepare_roots(self, roots, argument):
        if self.storage and self.unit.lang in {"go", "rust", "c", "cpp"}:
            from .native_cells import view
            self.unit = view(self)
            self.indexed_native = True
            # The only argument is read before the callee can take a reference.
            # _at_entry still excludes nested statements, jumps and multiple arguments.
            self.selected_operand = (getattr(roots[0], "node", roots[0]) if len(roots) == 1 else None)
        super().prepare_roots(roots, argument)
        if getattr(self, "class_inputs", None) and (self.file, self.unit.node) == self.boundary:
            self.formals += tuple(self.class_inputs.values())

    def expand_children(self, node, row, frame):
        if (frame is None and self.storage == "fields" and hasattr(self, "writers")
                and node.type == "method_invocation" and node.child_by_field_name("object")):
            # This call has an explicit receiver. Only the local record model
            # can justify its body and the state used to read the result.
            op, refs = self.children(node, row)
            return op, refs, None
        return super().expand_children(node, row, frame)

    def children(self, node, row):
        if getattr(self, "class_inputs", None) and (self.file, self.unit.node) == self.boundary:
            from .entry_fields import read
            source = read(self, node)
            if source:
                return source
        if self.storage:
            if node.type == "projected-actual":
                from .operand_projection import lookup
                return lookup(self, node, row)
            if self.storage == "fields":
                from .operand_fields import resolve
            else:
                from .operand_cells import resolve
            access = resolve(self, node, row)
            if access is not None:
                return access
        return super().children(node, row)

    def incoming(self, file, unit):
        # Stop exactly here, even when a test harness calls the entry with
        # literals. No other open formal can stand in for this boundary.
        if (file, unit.node) == self.boundary:
            return ()
        found = super().incoming(file, unit)
        if not found:
            raise Unsupported("unbound operand outside the declared entry")
        return found


def _returned(node, lang):
    from .model import children
    expected = "return_expression" if lang == "rust" else "return_statement"
    if node.type != expected or node.has_error:
        raise Unsupported("expected a complete return with one value")
    items = children(node)
    if lang == "go" and len(items) == 1 and items[0].type == "expression_list":
        items = children(items[0])
    if len(items) != 1 or any(c.type == "," for c in node.children):
        raise Unsupported("expected one returned expression")
    return tuple(items)


def with_occurrence(masks, conditions, outputs):
    occurrence = 0
    for m in masks[outputs:]:
        occurrence |= m
    return ([d | occurrence for d in masks[:outputs]], [d | occurrence for d in conditions[:outputs]],
            occurrence)


def _compare(inputs, masks):
    return "present" if any(m & inputs for m in masks) else "absent"


def describe(callers, file, node, lang, *, contract, _plans=None, _arrival=None):
    inputs, outputs = contract["inputMask"], contract["outputMask"]
    try:
        if _plans is not None:
            # Every output carries its entire input vector. A different
            # input mask needs validation and projection, not another graph.
            key = file, node, frozenset((k, v) for k, v in contract.items() if k != "inputMask")
            if _arrival is not None:
                key += (_arrival,)
            if (old := _plans.get(key)) is not None:
                indices(inputs, len(old["parameters"]) + len(old.get("staticFields", ())))
                _plans[key] = _plans.pop(key)
                # The first result owns the graph. Each reuse gets its own
                # response, independent of all earlier and later responses.
                from .inspection import _detach
                result = _detach(old)
                result.update(inputMask=inputs, comparison=_compare(inputs, old["dependencies"]))
                return result
        returning = contract.get("selection") == "return"
        if lang not in _LANGUAGES or not returning and node.type not in _CALL:
            raise Unsupported("expected a procedural value selection")
        if node.descendant_count > 4096 or node.end_byte - node.start_byte > 262144:
            raise Exhausted("argument dependency call limit exceeded")
        actuals = _returned(node, lang) if returning else arguments(node, lang)
        selected = indices(outputs, len(actuals))
        args = tuple(actuals[i] for i in selected)
        receiver = None
        if not returning:
            receiver = require_argument(args[0], lang, observe=_arrival is None)
        owner = enclosing(node)
        if owner is None:
            raise Unsupported("expected a selection inside a procedure")
        if ((returning or "inputs" in contract) and contract.get("entryFile", file) == file
                and function_name(owner, lang) == contract["entry"]):
            # The enclosing declaration is an exact anchor. No dynamic
            # dispatch is inferred from a method name at this boundary.
            source, decl = file, owner
        else:
            source, decl = _Paths(callers, file, lang).entry(contract, "entry")
        if decl.descendant_count > 4096 or decl.end_byte - decl.start_byte > 262144:
            raise Exhausted("argument dependency entry limit exceeded")
        slots = [_at(source, p) for p in parameters(decl, callers.ev.language_of(source))]
        class_inputs = None
        formals = len(slots)
        if "inputs" in contract:
            if lang != "java" or (file, owner) != (source, decl):
                raise Unsupported("expected the enclosing Java entry")
            from .entry_fields import declared
            class_inputs = declared(decl)
            slots.extend(_at(file, f) for f in class_inputs.values())
        indices(inputs, len(slots))
        conditions = "conditions" in contract
        cls = _Entry
        if conditions:
            from .definition_conditions import Conditional
            cls = Conditional
        query = cls(ArgumentSources(callers), file, callers.unit_for(owner, lang))
        if conditions:
            query.controls = {}
        query.class_inputs = class_inputs
        query.storage = contract.get("storage")
        if "writes" in contract:
            from .operand_effects import LANGUAGES
            if lang not in LANGUAGES:
                raise Unsupported("expected reference-like local storage")
            query.writers, query.writer_sites = {}, 0
        if query.storage:
            from .operand_projection import actuals as project, parameter
            query.projections = {}
            query.project_actuals = project
            query.project_parameter = parameter
        query.boundary = (source, decl)
        query.locals_pending = set()
        query.direct_names = query.eager = True
        query.search = Search(callers)
        query.excluded_calls = None
        outcomes = contract.get("conditions") == "outcomes"
        occurrence = outcomes or contract.get("conditions") == "observation"
        guards = query.observation(node, returning=returning) if occurrence else ()
        if outcomes:
            from . import equivalent_outcomes as eq
            twin = eq.paired(query, node, guards, actuals, returning)
            exemptions = (eq.native_reads(query, node)
                          if lang == "cpp" and not returning and not query.storage else [])
        roots, _ = query.trace_roots(args + guards, True)
        pending(query)
        if _arrival is not None:
            if query.invocations or query.unit.node != owner:
                raise Unsupported("expected a local argument observation")
            # Native arrays and records use their own lowering. Check arrival
            # on this same IR before releasing the temporary storage view.
            _arrival(query.unit.ir, node)
        masks, values, tests = dependencies(query.nodes, roots, slots, conditions=conditions)
        if occurrence:
            masks, tests, presence = with_occurrence(masks, tests, len(args))
            values = values[:len(args)]
            if outcomes:
                structural = masks
                equivalent = eq.values(query, callers.ev._data)
                if equivalent or twin:
                    masks, values, tests, presence = eq.project(query.nodes, roots, slots, len(args), equivalent, twin)
            roots, controls = roots[:len(args)], roots[len(args):]
    except (Exhausted, CallerIndexExhausted, IndexLimit, SyntaxIndexExhausted, _Limit, RecursionError) as exc:
        return dict(unknown(str(exc) or "dependency expansion limit exceeded"), status="exhausted")
    except (Unsupported, CallerIndexUnavailable, Unresolved, _Unknown) as exc:
        return unknown(str(exc) or "unsupported dependency")
    result = dict(kind="argument-dependency", scope="snapshot-return-components", complete=True, status="solved",
                comparison=_compare(inputs, masks), reasons=[],
                site=_at(file, node), entry=_at(source, decl), parameters=slots[:formals],
                arguments=[_at(file, a) for a in actuals], inputMask=inputs, outputMask=outputs,
                dependencies=masks, indexUsed=query.indexed, invocations=query.invocations,
                openParameters=query.open_parameters, root=0, roots=list(roots), nodes=query.nodes,
                assumptions=["explicit positional value operands at a named entry boundary",
                             "direct name-preserving calls in the supplied snapshot, primitive operations",
                             "no implicit control, dynamic dispatch, hidden aliases or concurrent effects",
                             "structural occurrence only, independent of reachability and cancellation"])
    if receiver is not None:
        result.update(observationReceiver=_at(file, receiver))
        result["assumptions"].append("passive dotted receiver at the observation only, no callee identity inferred")
    if class_inputs:
        result.update(inputs="parameters-and-fields", staticFields=slots[formals:], inputOwner=_at(file, owner.parent.parent))
        result["assumptions"].append("static class scalars follow formals in source order, stable through this observation")
    if query.storage == "fields":
        result.update(storage="fields")
        if lang in {"c", "cpp", "rust"}:
            result["assumptions"].append("file-local scalar structs, value copies, built-in Rust derives only")
        result["assumptions"].append("ordinary fresh records, scalar fields, no hidden effects, on a normal read")
    elif query.storage:
        result.update(storage="indexed")
        result["assumptions"].append("ordinary fresh scalar arrays and lists, no hidden mutations, on a normal read")
    if "writes" in contract:
        result.update(writes="local", writeCount=sum(bool(w) for r in query.nodes for w in r.get("valueWrites", ())))
        result["assumptions"].append("ordinary shared local storage, direct same-file writers with scalar inputs")
        if lang == "java" and query.storage == "fields":
            count = sum(len(r.get("receiverLinks", ())) +
                        sum(len(w.get("links", ())) for w in r.get("valueWrites", ()) if w)
                        for r in query.nodes)
            accessors = sum(int("getter" in r) + sum(w.get("kind") == "setter" or "delegated" in w
                            for w in r.get("valueWrites", ()) if w) for r in query.nodes)
            if accessors:
                result.update(accessorCount=accessors)
                result["assumptions"].append("verified one-statement accessors on local instances")
            if count:
                result.update(referenceCount=count)
                result["assumptions"].append("unambiguous local class references and definite receiver identities")
        if any(r["kind"] == "default-value" for r in query.nodes):
            result["assumptions"].append("Java default values only on fresh field-only classes without explicit initialization")
    if returning:
        result.update(selection="return")
        result["assumptions"].append("the selected return expression only, conditional on reaching it")
    if conditions:
        result.update(conditions=contract["conditions"], valueDependencies=values, conditionDependencies=tests)
        result["assumptions"][2] = "control of alternative definitions only, no hidden aliases or concurrent effects"
        if occurrence:
            result.update(occurrenceDependencies=presence,
                          observationGuards=[dict(site=_at(file, g), root=i)
                                             for g, i in zip(guards, controls, strict=True)])
            result["assumptions"][2] = "ordinary acyclic control of definitions and this statement, no hidden events"
            if returning:
                result["assumptions"][-1] = "selected return value and whether this return runs, not other return values"
    if outcomes:
        result.update(structuralDependencies=structural, equivalentValues=equivalent,
                      nativeReadSites=exemptions, evidenceSizes=[len(equivalent), int(bool(twin)), len(exemptions)])
        if twin:
            result.update(pairedObservation=twin)
        result["assumptions"][3] = "same primitive values and identical direct observations across two exclusive arms"
        if returning:
            result["assumptions"][-1] = "selected return outcome, including an explicitly paired sibling if present"
        if exemptions:
            result["assumptions"].append("C++ reads at call entry, no hidden writes before the selected operand")
    if _plans is not None:
        if len(_plans) >= 4:
            _plans.pop(next(iter(_plans)))
        _plans[key] = result
    return result
