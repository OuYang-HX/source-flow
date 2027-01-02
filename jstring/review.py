"""Compare explicitly selected source facts across two local snapshots."""
from __future__ import annotations

import os
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from tree_sitter import Node

from .engine import Evaluator
from .inspection import Inspector, STRUCTURAL, _detach_facts, select_facts
from .structure import FUNCTIONS, units
from .git_snapshot import validate_path
from .languages import analysis_group, canonical
from .line_map import LineMap
from .model import Value
from .records import _check_bindings, _query, _span
from .review_baseline import PreparedBase
from .review_scope import ScopeIndex
from .review_reuse import _LOCAL

Span = tuple[int, int]
Captures = str | dict[str, str]
Sources = Mapping[str, bytes]


@dataclass(eq=False, slots=True)
class _Site:
    file: str
    rule: str | None
    label: str
    match: Span
    span: Span
    line: int | None = None
    names: tuple[str, ...] = ()
    digest: str | None = None
    language: str | None = None
    value: Value | None = None
    node: Node | None = None
    facts: dict | None = None

    def key(self):
        return self.file, self.rule, self.label

    def location(self):
        return self.key(), self.match, self.span

    def render(self, include_values: bool, seen=None) -> dict:
        start, end = self.span
        if self.facts is None:
            result = self.value.to_dict()
            if not include_values:
                del result["values"]
        else:
            data = _published(self.facts, seen)
            if not include_values:
                if "integerBounds" in data.get("argument_sources", {}):
                    fact = data["argument_sources"]
                    bounds = fact["integerBounds"]
                    summary = {k: bounds[k] for k in ("relation", "callerCases") if k in bounds}
                    data["argument_sources"] = dict(fact, integerBounds=summary)
                if "argument_relation" in data:
                    data["argument_relation"] = {k: v for k, v in data["argument_relation"].items()
                                                 if k != "numeric"}
                handles = data.get("handle_state")
                if handles and handles.get("model") == "peak-cost" and handles.get("complete"):
                    from .handle_disposition import public_cost
                    data["handle_state"] = public_cost(handles)
                if "input_contexts" in data:
                    answer = data["input_contexts"]
                    rows = [{k:v for k,v in row.items() if k not in {"arguments","value"}}
                            for row in answer.get("contexts",())]
                    data["input_contexts"] = dict(answer,contexts=rows)
                if "assignment_pairs" in data:
                    answer = data["assignment_pairs"]
                    pairs = []
                    for pair in answer.get("pairs",()):
                        item = pair.copy()
                        for key in ("left","right"):
                            item[key] = {k:v for k,v in pair[key].items() if k!="element"}
                        pairs.append(item)
                    data["assignment_pairs"] = dict(answer,pairs=pairs)
                if "scoped_symbols" in data and "symbols" in data["scoped_symbols"]:
                    data["scoped_symbols"] = dict(data["scoped_symbols"], symbols=[
                        {k: v for k, v in symbol.items() if k != "name"}
                        for symbol in data["scoped_symbols"]["symbols"]])
                if "input_influence" in data:
                    data["input_influence"] = {k: v for k, v in data["input_influence"].items()
                                               if k not in {"changeWitness", "reachWitness", "changeExample", "reachExample"}}
                if "finite_influence" in data:
                    data["finite_influence"] = {k: v for k, v in data["finite_influence"].items()
                                                if k not in {"inputs", "parameters"}}
                if "number_bits" in data:
                    data["number_bits"] = {k: v for k, v in data["number_bits"].items()
                                           if k not in {"value", "storedValue", "mathValue", "domain", "operations"}}
                for name in ("native_updates", "go_updates"):
                    if name in data:
                        data[name] = {k: v for k, v in data[name].items()
                                      if k not in {"before", "mathematical", "operation", "stored",
                                                   "storedIntervals", "expressionValue"}}
                if "int_summaries" in data:
                    data["int_summaries"] = {k: v for k, v in data["int_summaries"].items()
                                             if k not in {"inputs", "values", "sites"}}
                if "inputOrder" in data.get("boolean_outcomes", {}):
                    data["boolean_outcomes"] = {k: v for k, v in data["boolean_outcomes"].items()
                                                if k != "witnesses"}
                if "completion_order" in data:
                    data["completion_order"] = {k: v for k, v in data["completion_order"].items()
                                                if k not in {"executions", "witnesses"}}
                for name in ("guarded_events", "event_balance"):
                    if name in data:
                        data[name] = {k: v for k, v in data[name].items()
                                      if k not in {"events", "before", "after", "states", "balances",
                                                   "witnesses", "parameters", "target"}}
                for name in ("assertion_paths", "local_assertions", "finite_assertions"):
                    if name not in data:
                        continue
                    fact = data[name] = dict(data[name])
                    for mode in ("enabled", "disabled"):
                        if mode in fact:
                            fact[mode] = {k: v for k, v in fact[mode].items()
                                          if k not in {"rows", "witnesses", "visitCounts", "failureRows",
                                                       "laterFailureWitness"}}
                if "sequence_state" in data:
                    data["sequence_state"] = {
                        k: v for k, v in data["sequence_state"].items()
                        if k not in {"initial", "final", "index", "value", "length",
                                     "initialCount", "finalCount"}
                    }
                if "object_paths" in data:
                    data["object_paths"] = {k: v for k, v in data["object_paths"].items()
                                            if k not in ("paths", "outcomes", "transfers")}
                for name in ("contexts", "allocation_contexts"):
                    if name in data and "contexts" in data[name]:
                        data[name] = dict(data[name], contexts=[
                            {k: v for k, v in row.items() if k != "value"}
                            for row in data[name]["contexts"]])
                for key in ("value", "interproc", "state", "constraints", "integer_state", "integer_constraints",
                            "partition_state", "partition_constraints", "inferred_constraints",
                            "receiver_constraints", "correlated_constraints", "stable_constraints",
                            "relations", "conversions",
                            "shifts", "shift_operands", "quotients", "guards", "truth", "text_units",
                            "sql_logic", "representation", "iterations", "loop_work", "declared_truth", "boxing",
                            "path_counts", "invocations", "call_totals", "api_contracts", "sql_indexes", "number_formats",
                            "array_ownership", "data_models", "record_comparison", "size_measure"):
                    if key in data:
                        data[key] = {k: v for k, v in data[key].items()
                                     if k not in {"value", "interval", "input", "output", "count",
                                                  "effectiveCount", "numbers", "counts", "verdict",
                                                  "minCount", "maxCount", "returns", "fallthrough",
                                                  "boxing", "unboxing", "expectedValue", "values",
                                                  "extents", "declaredExtents", "coefficients",
                                                  "totalCoefficients", "totalCount"}}
            result = {"facts": data}
        return dict(result, language=self.language, line=self.line,
                    byteOffset={"start": start, "end": end}, scope=list(self.names),
                    matchByteOffset={"start": self.match[0], "end": self.match[1]})


def _read_record(row, captures, sources, ev):
    if not isinstance(row, dict):
        raise ValueError("expected a JSON object")
    rule, path = row.get("ruleId"), row.get("file")
    if rule is not None and (not isinstance(rule, str) or not rule.strip()):
        raise ValueError("invalid ruleId")
    if not isinstance(path, str):
        raise ValueError("missing file")
    # ast-grep may include a leading ./ and native Windows separators.
    path = path.replace(os.sep, "/").removeprefix("./")
    if validate_path(path) not in sources:
        raise ValueError("file not provided in this snapshot")
    lang = ev.language_of(path)
    if "language" in row and lang and canonical(row["language"]) != lang:
        raise ValueError("record language differs from source language")
    if captures is None:
        match = _span(row, sources[path])
        if match is None:
            raise ValueError("match range or text does not match source")
        label, (start, end) = "@match", match
    else:
        label, match, (start, end, _) = _query(row, captures, sources[path], unique=True)
    return _Site(path, rule, label, match, (start, end))


def _read(rows: Iterable[dict], captures: Captures | None, sources: Sources, ev: Evaluator,
          side: str, remaining: int) -> list[_Site]:
    sites = []
    for number, row in enumerate(rows, 1):
        try:
            if number > remaining:
                raise ValueError("record limit exceeded")
            sites.append(_read_record(row,captures,sources,ev))
        except ValueError as exc:
            raise ValueError(f"{side} record {number}: {exc}") from exc
    return sites


def _units(ev: Evaluator, sources: Sources, remaining: int, *, indexed=None) -> list[_Site]:
    sites = []
    for file in sorted(sources):
        root = ev.root_of(file)
        if root is None:
            # Keep an explicit unresolved file item even for an invalid parse.
            span = (0, len(sources[file]))
            sites.append(_Site(file, "file", "UNIT", span, span))
        elif sources[file]:
            # Identical tree nodes are shared by Evaluator.updated. Reuse
            # only the bounded function inventory, never a mutable _Site.
            # Both snapshots keep their roots alive. Compare identity, not
            # Tree-sitter subtree equality across incremental edits.
            known = indexed.get(id(root)) if indexed is not None else None
            start = len(sites)
            for n in known if known is not None else units(root):
                if len(sites) >= remaining:
                    raise ValueError("unit record limit exceeded")
                rule = "function" if n.type in FUNCTIONS else "file"
                sites.append(_Site(file, rule, "UNIT", n.byte_range, n.byte_range, node=n))
            if indexed is not None and known is None:
                indexed[id(root)] = tuple(s.node for s in sites[start:])
        if len(sites) > remaining:
            raise ValueError("unit record limit exceeded")
    return sites


def _outside_units(base, head, before, after, old, new, changed, max_records, maps):
    """Keep module-level edits even when all individual function bodies match."""
    def parts(sites):
        by_file = defaultdict(list)
        for site in sites:
            if site.rule == "function":
                by_file[site.file].append(site.span)
        return by_file

    def outside(data, ranges):
        # Ranges arrive in preorder. Only skip outermost functions.
        result = []
        pos = 0
        for start, end in ranges:
            if start >= pos:
                result.append(data[pos:start])
                pos = end
        result.append(data[pos:])
        return result

    left, right = parts(old), parts(new)
    for file in changed:
        if file not in left and file not in right:
            continue
        a, b = outside(before.get(file, b""), left[file]), outside(after.get(file, b""), right[file])
        # Reordering byte-identical definitions can change shadowing or the
        # order of default-argument evaluation, even when every gap is identical.
        origins = [p[0] for span in right[file] if (p := maps.previous(file, span))]
        reordered = any(x > y for x, y in zip(origins, origins[1:]))
        if not reordered and (a == b or not any(gap.strip() for gap in a + b)):
            continue
        for ev, ranges, sites in ((base, left[file], old), (head, right[file], new)):
            if ranges:
                if len(old) + len(new) >= max_records:
                    raise ValueError("unit record limit exceeded")
                root = ev.root_of(file)
                sites.append(_Site(file, "file", "UNIT", root.byte_range, root.byte_range, node=root))


def _evaluate(ev: Evaluator, sites: list[_Site], scopes: ScopeIndex, facts: tuple[str, ...],
              inspector: Inspector | None = None, contract=None, alignment=None) -> int:
    if facts and inspector is None:
        inspector = Inspector(ev)
    groups = defaultdict(list)
    for site in sites:
        groups[site.file].append(site)
    evaluated = 0
    for index, (file, group) in enumerate(groups.items(), 1):
        # Resolve each explicit interval once per file. Preselected unit
        # nodes take precedence, even when a wrapper has an identical span.
        nodes = []
        found = {}
        for site in group:
            node = site.node
            if node is None:
                if site.span not in found:
                    found[site.span] = ev.exact_node(file, *site.span)
                node = found[site.span]
            nodes.append(node)
        del found
        if inspector:
            pending = [(s, n) for s, n in zip(group, nodes) if s.facts is None]
            evaluated += len(pending)
            if pending:
                if contract is None:
                    results = inspector.facts_for(file, [n for _, n in pending], facts)
                else:
                    from .review_contract import evaluate
                    results = evaluate(inspector, file, pending, facts[0], contract, alignment=alignment)
                for (site, _), result in zip(pending, results, strict=True):
                    site.facts = result
                del results
            del pending
            # No more queries on this side. Release the private index before
            # building the last file's scope table. Borrowers keep their own
            # reference if the next revision can reuse its graphs.
            if index == len(groups):
                inspector = None
        else:
            evaluated += len(group)
            results = ev.at_many(file, [(*s.span, None) for s in group])
            for site, result in zip(group, results, strict=True):
                site.value = result
        # Describe a selected node once per file and snapshot. The same
        # syntax node can be selected under different rule labels.
        language = ev.language_of(file)
        located = {}
        for site, node in zip(group, nodes, strict=True):
            site.language = language
            if node is not None:
                first = located.get(node)
                if first is None:
                    located[node] = site
                    site.line = node.start_point.row + 1
                    scope = scopes.describe(node, language)
                    site.names, site.digest = scope.names, scope.digest
                else:
                    site.line, site.names, site.digest = first.line, first.names, first.digest
    return evaluated


# These reports expose a common list for every selection of the same
# underlying result. IR can borrow control edges from either CFG. A report
# without the listed field has no reusable payload, e.g. a failure.
_SHARED = {"control": "edges", "ir": "edges", "dominance": "edges",
           "reaching": "reasons", "relations": "reasons", "aliases": "objects"}
_OWNED = frozenset((*STRUCTURAL, "state", *_SHARED))


class _RecordOwners(set):
    """Explicit selections always come from the solver, never the disk cache."""


def _copy_control(report):
    """Copy ControlFlow.describe's closed schema, including selection-local data."""
    result = report.copy()
    result["reasons"] = report["reasons"].copy()
    result["branches"] = [branch.copy() for branch in report["branches"]]
    result["edges"] = [edge.copy() for edge in report["edges"]]
    blocks = result["blocks"] = report["blocks"].copy()
    for i, block in enumerate(blocks):
        blocks[i] = block.copy()
        blocks[i]["byteOffset"] = block["byteOffset"].copy()
    return result


def _published(data, seen):
    """Separate escaping reports and keep the first owner of known schemas."""
    result = data.copy()
    if seen is None:
        return result
    copies = None
    for name, report in data.items():
        if name in _OWNED or (name == "value" and "basis" not in report):
            token = _SHARED.get(name)
            owner = id(report.get(token, report) if token else report)
            if owner not in seen:
                seen.add(owner)
                continue
            if name == "control" and "blocks" in report and isinstance(seen, _RecordOwners):
                result[name] = _copy_control(report)
                continue
        # Unknown schemas may borrow arbitrarily nested records. A value
        # inferred from another fact also borrows that fact's evidence.
        if copies is None:
            copies = {}
        copies[name] = report
    if copies:
        result.update(_detach_facts(copies))
    return result


def _evaluate_pair(base: Evaluator, head: Evaluator, files: list[str], changed: list[str],
                   old: list[_Site], new: list[_Site], facts: tuple[str, ...], *,
                   before: Sources, after: Sources, units: bool, stats: dict | None, cache, contract=None, alignment=None):
    # The same bytes can switch between C and C++ as includers change.
    # Invalidate both groups whenever file membership or language changes.
    dirty = set()
    edited = set(changed)
    for file in files:
        left, right = base.language_of(file), head.language_of(file)
        if file in edited or left != right or base.source_error(file) != head.source_error(file):
            dirty.update(analysis_group(lang) for lang in (left, right) if lang)
    shared, refresh = [], []
    for site in new:
        lang = head.language_of(site.file)
        if lang and analysis_group(lang) not in dirty:
            shared.append(site)
        else:
            refresh.append(site)
    scopes = ScopeIndex()
    # The input snapshots are immutable. Borrow only local graphs of roots
    # reused by the parser. The head always has a new resolver and solver.
    previous = Inspector(base) if facts and refresh and old and len(changed) < len(files) else None
    if units and cache:
        cache.load(base, before, old)
    evaluate = _evaluate if contract is None else partial(_evaluate, contract=contract, alignment=alignment)
    left = evaluate(base, old if units else old + shared, scopes, facts, previous)
    inspector = Inspector(head) if units or previous is not None else None
    if previous is not None:
        inspector._unit.reuse(previous._unit, head)
        del previous
    if not units:
        evaluate(head, refresh, scopes, facts, inspector)
        if stats is not None:
            # A shared snapshot can still contain a newly requested range.
            seen = {(s.file, s.span) for s in old}
            reused = sum((s.file, s.span) in seen for s in shared)
            left, right = len(old), len(new) - reused
    else:
        if shared:
            answers = {s.location(): s.facts for s in old}
            for site in shared:
                site.facts = answers.get(site.location())
        if dirty and old and refresh:
            from .review_reuse import reuse
            reuse(base, head, before, after, old, refresh, dirty, facts, inspector)
        if stats is not None:
            reused = sum(s.facts is not None for s in new)
        if cache:
            cache.load(head, after, new)
        right = _evaluate(head, new, scopes, facts, inspector)
        if cache:
            cache.save()
    if stats is not None:
        stats.update(beforeEvaluated=left, afterEvaluated=right, reused=reused,
                     cacheHits=cache.hits if cache else 0, cacheMisses=cache.misses if cache else 0,
                     cacheWrites=cache.writes if cache else 0)


def _same_literal(a, b) -> bool:
    """Compare literal data without interpreting any object keys as evidence."""
    if type(a) is not type(b):
        return False
    if type(b) is list:
        if len(a) != len(b):
            return False
        for old, new in zip(a, b):
            if not _same_literal(old, new):
                return False
        return True
    if type(b) is dict:
        if a.keys() != b.keys():
            return False
        for key, value in b.items():
            if not _same_literal(a[key], value):
                return False
        return True
    return a == b


class _Maps:
    """Create a line index only for a queried file or a cited piece of evidence."""
    def __init__(self, before: Sources, after: Sources):
        self.before, self.after = before, after
        self.cache: dict[str, LineMap] = {}

    def previous(self, file: str, span: Span) -> Span | None:
        if file not in self.before or file not in self.after:
            return None
        if file not in self.cache:
            self.cache[file] = LineMap(self.before[file], self.after[file])
        return self.cache[file].map_new(*span)

    def project(self, site: _Site) -> _Site | None:
        match = self.previous(site.file, site.match)
        if match is None:
            return None
        offset = match[0] - site.match[0]
        start, end = site.span
        return _Site(*site.key(), match, (start + offset, end + offset))

    def equivalent_fact(self, a, b) -> bool:
        """Local positions may shift with the unit. Verify external evidence separately."""
        if type(a) is not type(b):
            return False
        if isinstance(b, list):
            if len(a) != len(b):
                return False
            if type(b) is list and not b:
                return True
            for x, y in zip(a, b):
                if not self.equivalent_fact(x, y):
                    return False
            return True
        if not isinstance(b, dict):
            return a == b
        if a.keys() != b.keys():
            return False
        if b.get("kind") == "parameter-argument" and "callerFile" in b and "calleeFile" in b:
            # A positional edge cites two separate units. Map each endpoint
            # using its own file, including when only the caller moved.
            fields = {"calleeByteOffset": "calleeFile", "parameterByteOffset": "calleeFile",
                      "callByteOffset": "callerFile", "argumentByteOffset": "callerFile"}
            for key, owner in fields.items():
                if a[owner] != b[owner]:
                    return False
                old, new = a[key], b[key]
                if self.previous(b[owner], (new["start"], new["end"])) != (old["start"], old["end"]):
                    return False
            return all(self.equivalent_fact(a[k], v) for k, v in b.items() if k not in fields)
        if "byteOffset" in b and "file" in b:
            old, new = a["byteOffset"], b["byteOffset"]
            if self.previous(b["file"], (new["start"], new["end"])) != (old["start"], old["end"]):
                return False
        # A literal dictionary may itself have keys named file or byteOffset.
        for key, value in b.items():
            if key in {"line", "byteOffset"}:
                continue
            old = a[key]
            if key == "value":
                # Scalar facts carry their own kind. Container members do not.
                if type(value) is list or type(value) is dict:
                    if not _same_literal(old, value):
                        return False
                elif old != value:
                    return False
            elif old is value and (value is None or type(value) is bool or type(value) is str):
                continue
            elif not self.equivalent_fact(old, value):
                return False
        return True

    def equivalent_steps(self, old: Sequence, new: Sequence) -> bool:
        if len(old) != len(new):
            return False
        for a, b in zip(old, new):
            if (a.op, a.kind, a.file, a.input_kinds) != (b.op, b.kind, b.file, b.input_kinds):
                return False
            if b.file and self.previous(b.file, (b.start, b.end)) != (a.start, a.end):
                return False
        return True


def _pair(old: list[_Site], new: list[_Site], projected: list[_Site | None], *, projections=None):
    """Pair mapped ranges first. Edited code is comparable only in a unique scope."""
    if not new and not projected:
        for site in old:
            yield site, None, "removed"
        return
    by_position = {}
    for site in old:
        key = site.location()
        by_position[key] = None if key in by_position else site
    locations = Counter(p.location() for p in projected if p)
    pairs, used = {}, set()
    for site, p in zip(new, projected, strict=True):
        if p is None:
            continue
        key = p.location()
        prior = by_position.get(key)
        if prior is not None and locations[key] == 1:
            pairs[site] = prior, "mapped"
            used.add(prior)
    if projections is not None and len(pairs)<len(new):
        from .review_sql_projection import pair
        pair(new,by_position,pairs,used,*projections)
    # Avoid keeping the two position tables alive while yielding the
    # (potentially much larger) independent reports.
    del by_position, locations, projected
    if len(pairs) == len(new):
        # With no unpaired new record there can be no scope match or
        # ambiguous leftover. Keep both public output orders unchanged.
        complete = len(new) == len(old)
        if complete:
            del used
        for site in new:
            prior,method = pairs[site]
            yield prior,site,method
        if not complete:
            for site in old:
                if site not in used:
                    yield site, None, "removed"
        return
    # If there are edits, account for all old and new names, including
    # already paired ones. Otherwise a duplicate can look unambiguous.
    if 4 * (len(new) - len(pairs)) < len(new):
        # Sparse edits: restrict both indexes to possible fallback keys.
        # Two old occurrences already prove ambiguity, even if mapped.
        old_scopes = {(s.key(), s.names): [] for s in new if s not in pairs
                      and (s.names or (s.rule == "file" and s.label == "UNIT"))}
        for site in old:
            bucket = old_scopes.get((site.key(), site.names))
            if bucket is not None and len(bucket) < 2:
                bucket.append(site)
        scopes = dict.fromkeys(old_scopes, 0)
        for site in new:
            key = site.key(), site.names
            count = scopes.get(key)
            if count is not None and count < 2:
                scopes[key] = count + 1
    else:
        old_scopes = defaultdict(list)
        for site in old:
            old_scopes[site.key(), site.names].append(site)
        scopes = Counter((s.key(), s.names) for s in new)
    for site in new:
        if site in pairs or (not site.names and not (site.rule == "file" and site.label == "UNIT")):
            continue
        key = site.key(), site.names
        candidates = old_scopes[key]
        if (scopes[key] == 1 and len(candidates) == 1 and candidates[0] not in used
                and candidates[0].language == site.language):
            pairs[site] = candidates[0], "scope"
            used.add(candidates[0])
    del old_scopes, scopes
    old_keys = {s.key() for s in old if s not in used}
    new_keys = {s.key() for s in new if s not in pairs}
    for site in new:
        if site in pairs:
            prior, method = pairs[site]
            yield prior, site, method
        else:
            yield None, site, "unpaired" if site.key() in old_keys else "added"
    for site in old:
        if site not in used:
            yield site, None, "unpaired" if site.key() in new_keys else "removed"


def _independent_of_errors(a: _Site, b: _Site, errors: set[str]) -> bool:
    """Other files cannot affect these syntax-local facts or their grammar."""
    return (a.file == b.file and a.file not in errors and not a.file.lower().endswith(".h")
            and a.language == b.language and bool(a.facts) and a.facts.keys() <= _LOCAL
            and b.facts is not None and a.facts.keys() == b.facts.keys())


def _classify(a: _Site | None, b: _Site | None, method: str, maps: _Maps,
              source_errors: set[str], native: bool) -> tuple[str, list[str]]:
    site = b or a
    reasons = []
    for name, current in (("before", a), ("after", b)):
        if current is None:
            continue
        if current.facts is not None:
            reasons.extend(name + "-" + key + "-incomplete"
                           for key, data in current.facts.items() if not data["complete"])
            reasons.extend(name + "-" + key + "-conditional-domain"
                           for key, data in current.facts.items() if data.get("assumptions"))
        else:
            if current.value.kind == "unknown":
                reasons.append(name + "-unknown")
            if current.value._proof.truncated:
                reasons.append(name + "-truncated")
        if current.digest is None:
            reasons.append(name + "-scope-unavailable")
    status = method
    if a and b:
        if source_errors and not _independent_of_errors(a, b, source_errors):
            reasons.append("source-errors")
        incomplete = bool(reasons)
        if method == "scope":
            reasons.append("position-not-mapped")
        elif method == "context":
            reasons.append("edited-selection")
        elif method == "anchor":
            reasons.append("structural-anchor")
        # A single explicit scalar query can compare its complete mapped
        # expression, headers and derivation. Whole-unit or mixed queries
        # retain the default requirement that the enclosing body also match.
        focused = (not native and not incomplete and method == "mapped"
                   and a.facts is not None and tuple(a.facts) == ("state",)
                   and a.facts["state"].get("expressionOnly")
                   and b.facts["state"].get("expressionOnly"))
        if a.language != b.language or a.names != b.names or (a.digest != b.digest and not focused):
            reasons.append("scope-changed")
        if a.facts is not None:
            for key, data in a.facts.items():
                # Reused structural facts do not reference external files.
                # Value and call evidence still needs its own position mapping.
                if data is b.facts[key]:
                    if key in _LOCAL:
                        continue
                    if (key == "value" and "definitions" in data and data.keys() <=
                            {"complete", "kind", "value", "definitions", "reasons"}):
                        # _Unit.value only emits positions in this file.
                        # The equality of the enclosing scope is checked
                        # above. External and state evidence still map below.
                        continue
                if not maps.equivalent_fact(data, b.facts[key]):
                    reasons.append(key + "-changed")
        else:
            if a.value.kind != b.value.kind or set(a.value.values) != set(b.value.values):
                reasons.append("value-changed")
            if not incomplete:
                old, new = a.value._proof.steps, b.value._proof.steps
                if not old or not new:
                    incomplete = True
                    reasons.append("missing-evidence")
                elif not maps.equivalent_steps(old, new):
                    reasons.append("evidence-changed")
        if method in {"scope", "context", "anchor"}:
            status = "changed"
        elif incomplete:
            status = "unresolved"
        else:
            status = "impacted" if reasons else "unchanged"
    else:
        if native and site.file in source_errors:
            reasons.append("source-errors")
            status = "unpaired"
        reasons.insert(0, status)
    return status, reasons


def review(before: Sources | None, after: Sources, after_records: Iterable[dict] | None = None, *,
           captures: Captures | None = None, before_records: Iterable[dict] | None = None,
           include_values: bool = False, max_records: int = 2048,
           facts: str | Iterable[str] | None = None, cache_dir: Path | None = None,
           stats: dict | None = None, java_index: str = "syntax",
           incremental_syntax: bool = False, prepared_base: PreparedBase | None = None,
           prepared_head: PreparedBase | None = None,
           pending_only: bool = False, contract: dict | None = None,
           whole_match: bool = False, align_text_parameters: bool = False, align_text_origins: bool = False,
           explain_differences: bool = False, pair_by_context: bool = False, pair_by_anchor: bool | str = False,
           align_boolean_inputs: bool = False, align_observations: bool = False,
           fragment_context: bool = False, after_changes: bool = False) -> dict:
    """Compare explicit records or, when omitted, functions from the supplied files.

    With after_changes, provide complete baseline matches and rescan every
    added or edited head file under the same rules. Reuse only stable hits.
    None as the base selects a full snapshot. With only head records, project
    unchanged head ranges. Only paired records can establish disappeared matches.
    An explicit cache_dir enables a bounded, value-free cache for unit reviews.
    prepared_base requires an exact baseline and matching parser options.
    prepared_head can provide syntax for a subset of after, for example
    PreparedBase(library, records_only=True) for repeated record reviews.
    Omitted files never enter a snapshot. Parser options must match.
    Pass a stats dictionary for evaluation counts outside the returned report.
    pending_only skips unchanged items while retaining counts for every status.
    Set whole_match=True instead of captures to use exact whole matches.
    A record review can apply one scalar contract to every verified span on
    both sides. Explicit assumptions and incomplete facts still need review.
    align_text_parameters compares text on corresponding Boolean input rows
    in a paired composed-text review. It never changes the review decision.
    align_text_origins compares closed text graphs or linked text behavior at paired inputs.
    align_observations compares text projections and reachability for
    every input row by parameter position or ordered SQL column identity.
    align_boolean_inputs compares full Boolean tables by parameter index
    or validated column name. It leaves the review decision unchanged.
    explain_differences optionally points at one observable fact or evidence
    difference in a paired, pending item. The location does not imply cause.
    pair_by_context additionally pairs edits at unique syntax positions whose
    surrounding source bytes are identical. Such pairs still require review.
    pair_by_anchor uses unique one-leaf edits in observed calls. Suggested
    links remain pending and cannot be removed by a question queue.
    """
    if type(fragment_context) is not bool:
        raise TypeError("fragment_context must be a bool")
    if fragment_context and after_records is None:
        raise ValueError("fragment context requires explicit records")
    if type(pair_by_anchor) is not bool and not (
            type(pair_by_anchor) is str and pair_by_anchor in ("any","identifier","literal")):
        raise TypeError("expected a Boolean or a structural anchor edit kind")
    if pair_by_anchor and (before is None or before_records is None or after_records is None):
        raise ValueError("anchor pairing needs records from both snapshots")
    if type(pair_by_context) is not bool:
        raise TypeError("pair_by_context must be a bool")
    if pair_by_context and (before is None or before_records is None or after_records is None):
        raise ValueError("context pairing needs records from both snapshots")
    if type(explain_differences) is not bool:
        raise TypeError("explain_differences must be a bool")
    if explain_differences and before is None:
        raise ValueError("difference explanations require a baseline snapshot")
    if type(align_observations) is not bool:
        raise TypeError("align_observations must be a bool")
    if type(align_boolean_inputs) is not bool:
        raise TypeError("align_boolean_inputs must be a bool")
    if type(align_text_origins) is not bool:
        raise TypeError("align_text_origins must be a bool")
    if type(align_text_parameters) is not bool:
        raise TypeError("align_text_parameters must be a bool")
    if type(whole_match) is not bool:
        raise TypeError("whole_match must be a bool")
    if whole_match and (captures is not None or after_records is None):
        raise ValueError("whole_match requires explicit records without captures")
    if type(pending_only) is not bool:
        raise TypeError("pending_only must be a bool")
    if before is None and before_records is not None:
        raise ValueError("baseline records require a baseline snapshot")
    if type(max_records) is not int or max_records <= 0:
        raise ValueError("max_records must be a positive integer")
    # Facts and records may be caller-owned generators. Keep validation,
    # parsing and position mapping on the same immutable byte strings.
    before = None if before is None else dict(before)
    after = dict(after)
    if type(after_changes) is not bool:
        raise TypeError("after_changes must be a boolean")
    reuse = None
    if after_changes:
        from .review_delta import complete
        before_records, after_records, reuse = complete(before, after, before_records, after_records, max_records)
        if stats is not None:
            stats["reusedRecords"] = reuse["reusedRecords"]
    if type(contract) is dict:
        contract = contract.copy()
    if after_records is None:
        if captures is not None or before_records is not None:
            raise ValueError("record inputs require after_records")
        mode = "units"
        selected = STRUCTURAL if facts is None else select_facts(facts)
    else:
        if isinstance(captures, dict):
            captures = dict(captures)
            _check_bindings(captures)
        elif not whole_match and (not isinstance(captures, str) or not captures.removeprefix("$").strip()):
            raise ValueError("capture must be a nonempty string")
        mode = "snapshot" if before is None else "mapped" if before_records is None else "paired"
        selected = () if facts is None else select_facts(facts)
    if contract is not None:
        if mode == "units" or cache_dir is not None:
            raise ValueError("review contracts require explicit records without a persistent cache")
        from .review_contract import validate
        contract = validate(selected, contract)
    origins = None
    if align_text_origins:
        from .review_origin_delta import make
        origins = make(mode, selected, contract)
    alignment = None
    if align_text_parameters:
        from .review_text import Alignment
        alignment = Alignment(mode, selected, contract)
    boolean = None
    if align_boolean_inputs:
        from .review_boolean import Alignment as BooleanAlignment
        boolean = BooleanAlignment(mode, selected, contract)
    projection = None
    if align_observations:
        from .review_projection import Alignment as ProjectionAlignment
        projection = ProjectionAlignment(mode, selected, contract)
    base = indexed = None
    if prepared_base is not None and not isinstance(prepared_base, PreparedBase):
        raise TypeError("prepared_base must be a PreparedBase")
    if prepared_head is not None and not isinstance(prepared_head, PreparedBase):
        raise TypeError("prepared_head must be a PreparedBase")
    before = {} if before is None else before
    files = sorted(validate_path(f) for f in set(before) | set(after))
    if any(not isinstance(data, bytes) for sources in (before, after) for data in sources.values()):
        raise ValueError("review sources must be bytes")
    maps = _Maps(before, after)
    changed = [f for f in files if before.get(f) != after.get(f)]
    if prepared_base is not None:
        base, indexed = prepared_base._open(before, java_index, incremental_syntax, mode == "units")
    matches = prepared_head._matches(after, java_index, incremental_syntax) if prepared_head is not None else None
    # Common support files can enter through the base once. In particular,
    # identical snapshots still use one fresh evaluator, never the template.
    if base is None and matches and matches.difference(changed):
        base, indexed = prepared_head._fork(before, mode == "units")
    if base is None:
        base = Evaluator(before, explain=True, java_index=java_index,
                         incremental_syntax=incremental_syntax)
    if matches and not matches.isdisjoint(changed):
        head, inventory = prepared_head._fork(after, mode == "units", base=base)
        if inventory:
            indexed = inventory if indexed is None else indexed | inventory
    else:
        head = base.updated(after) if changed else base
    if indexed is None and mode == "units" and len(changed) < len(files):
        indexed = {}
    # Validate copied matches at their origin so that stale bytes are
    # attributed to the baseline, even when the head scan found nothing.
    old = _read(before_records, captures, before, base, "before", max_records) if after_changes else None
    new = (_units(head, after, max_records, indexed=indexed) if mode == "units"
           else _read(after_records, captures, after, head, "after", max_records))
    if mode == "units":
        old = _units(base, before, max_records - len(new), indexed=indexed)
        del indexed
        _outside_units(base, head, before, after, old, new, changed, max_records, maps)
    elif mode == "paired" and old is None:
        old = _read(before_records, captures, before, base, "before", max_records - len(new))
    result = _finish(before,after,base,head,files,changed,mode,maps,old,new,selected,fragments=fragment_context,
                   contract=contract,stats=stats,incremental_syntax=incremental_syntax,
                   pair_by_context=pair_by_context,pair_by_anchor=pair_by_anchor,explain_differences=explain_differences,
                   pending_only=pending_only,include_values=include_values,cache_dir=cache_dir,
                   max_records=max_records,alignment=alignment,boolean=boolean,
                   projection=projection,origins=origins)
    if reuse is not None:
        result["recordReuse"] = reuse
    return result


def _finish(before,after,base,head,files,changed,mode,maps,old,new,selected,*,
            contract,stats,incremental_syntax,pair_by_context,pair_by_anchor,explain_differences,
            pending_only,include_values,cache_dir=None,max_records=None,
            alignment=None,boolean=None,projection=None,origins=None,fragments=False):
    """Pair, evaluate and publish one homogeneous set of validated sites."""
    projected = [maps.project(s) for s in new]
    if mode not in {"paired", "units"}:
        counts = Counter(p.location() for p in projected if p)
        projected = [p if p and counts[p.location()] == 1 else None for p in projected]
        old = [s for s in projected if s]
    cache = None
    if cache_dir is not None and mode == "units":
        from .review_cache import ReviewCache
        cache = ReviewCache(cache_dir, selected, include_values, max_records)
    paths = origins if getattr(origins,"linked_paths",False) else None
    compare = _evaluate_pair if contract is None else partial(_evaluate_pair, contract=contract,
                                                            alignment=alignment or boolean or projection or paths)
    try:
        compare(base, head, files, changed, old, new, selected, before=before, after=after,
                units=mode == "units", stats=stats, cache=cache)
    finally:
        if alignment is not None:
            alignment.finish()
        if projection is not None:
            projection.finish()
        if paths is not None:
            paths.finish()
    published = None
    if selected and (len(selected) > 1 or len(old) + len(new) > 1):
        published = set() if mode == "units" else _RecordOwners()
    if incremental_syntax and stats is not None:
        stats["incrementalFiles"] = head.incremental_files
    errors = [{"side": side, "file": file, "reason": error}
              for side, ev, sources in (("before", base, before), ("after", head, after))
              for file in sorted(sources) if (error := ev.source_error(file))]
    context_pairs = anchor_pairs = None
    if mode in {"paired", "units"}:
        sql = (tuple(selected or ())==("guarded_range",) and contract and "column" in contract
               and contract.get("selection") in ("value","formula","divisor"))
        pairs = (_pair(old,new,projected,projections=(before,after)) if sql
                 else _pair(old,new,projected))
        if pair_by_context:
            from .review_pairing import supplement
            pairs, context_pairs = supplement(pairs, before, after, base, head)
        if pair_by_anchor:
            from .review_anchors import supplement
            pairs, anchor_pairs = supplement(pairs, before, after, base, head, pair_by_anchor)
        del projected
    else:
        pairs = ((p, s, "mapped" if p else "added" if s.file not in before else "unpaired")
                 for p, s in zip(projected, new, strict=True))
    del base, head, cache
    bad_files = {error["file"] for error in errors}
    items = []
    by_status = Counter()
    for a, b, method in pairs:
        status, reasons = _classify(a, b, method, maps, bad_files, mode == "units")
        by_status[status] += 1
        if pending_only and status == "unchanged":
            continue
        site = b or a
        item = dict(file=site.file, ruleId=site.rule, capture=site.label, status=status,
                    needsReview=status != "unchanged", reasons=reasons)
        if explain_differences and item["needsReview"] and a is not None and b is not None:
            from .review_difference import difference
            observation = difference(a, b, maps)
            if observation is not None:
                item["difference"] = observation
        if alignment is not None:
            item["textDelta"] = alignment.compare(a, b, bad_files)
        if origins is not None:
            item["textDelta"] = origins.compare(a, b, bad_files, before, after)
        if projection is not None:
            item["observationDelta"] = projection.compare(a, b, bad_files)
        if boolean is not None:
            item["booleanDelta"] = boolean.compare(a, b, bad_files, include_values=include_values)
        if a is not None:
            item["before"] = a.render(include_values, published)
            # Pairing consumes each site once. Drop the private wrapper, never
            # mutate a fact dictionary still borrowed by another selection.
            a.facts = None
        if b is not None:
            item["after"] = b.render(include_values, published)
            b.facts = None
        items.append(item)
    total = sum(by_status.values())
    report = {
        "schemaVersion": 2 if selected else 1, "mode": mode,
        **({"analyses": list(selected)} if selected else {}),
        **({"contractApplied": True} if contract is not None else {}),
        **({"observationAlignment": projection.order} if projection is not None else {}),
        **({"booleanAlignment": boolean.order} if boolean is not None else {}),
        **({"textAlignment": "position"} if alignment is not None else {}),
        **({"textAlignment": "paths" if paths else "origins"} if origins is not None else {}),
        **({"explainDifferences": True} if explain_differences else {}),
        **({"anchorPairing": anchor_pairs} if anchor_pairs is not None else {}),
        **({"contextPairing": context_pairs} if context_pairs is not None else {}),
        "changedFiles": changed,
        "sourceErrors": errors,
        "mappingLimited": sorted(f for f, index in maps.cache.items() if index.limited),
        "summary": {"total": total, "needsReview": total - by_status["unchanged"],
                    "byStatus": dict(by_status)},
        **({"pendingOnly": True} if pending_only else {}),
        "items": items,
    }
    if fragments and errors:
        if fragments is True:
            from .review_fragments import Fragments
            fragments = Fragments()
        fragments.attach(report,before,after,selected,contract)
    return report
