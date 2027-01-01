"""Recognize literal-only, choice-free paths in internally produced component DAGs."""
from __future__ import annotations

from collections import Counter

from .languages import LANGUAGES
from .local_components import _LINKS, _NODES
from .review_queue import _clear, _consistent

_SCOPES = ("function-components", "function-return-components", "snapshot-return-components")
_UNARY = ("read", "unary", "group", "return-argument", "call-return", "incoming-parameter")
_PAIR = ("plus", "binary")
_LITERALS = ("integer", "boolean", "null", "float", "string")
_CONDITIONAL = "-argument_sources-conditional-domain"


def _site(site):
    if (not _clear(site) or type(site.get("file")) is not str or not site["file"]
            or type(site.get("line")) is not int or site["line"] < 1):
        return False
    span = site.get("byteOffset")
    return (type(span) is dict and type(span.get("start")) is int and type(span.get("end")) is int
            and 0 <= span["start"] < span["end"])


def _graph(fact, path, span):
    rows = fact.get("nodes")
    if (type(rows) is not list or not 1 <= len(rows) <= _NODES
            or type(fact.get("root")) is not int or fact["root"] != 0
            or type(fact.get("indexUsed")) is not bool):
        return "unverified"
    seen, active, calls = set(), set(), {}
    pending = [(0, False)]
    links = 0
    while pending:
        idx, close = pending.pop()
        if close:
            active.remove(idx)
            seen.add(idx)
            continue
        if idx in seen:
            continue
        row = rows[idx]
        if (idx in active or not _clear(row) or type(row.get("id")) is not int or row["id"] != idx
                or not _site(row.get("site")) or row.get("comparison") != "literal-only"
                or "open" in row):
            return "unverified"
        kind = row.get("kind")
        site = row["site"]
        if idx == 0 and (site["file"] != path or site["byteOffset"] != span):
            return "unverified"
        edges = row.get("edges", [])
        if type(edges) is not list or len(edges) > _LINKS - links:
            return "unverified"
        if kind == "literal":
            if edges or row.get("literalKind") not in _LITERALS:
                return "unverified"
        elif kind == "alternatives" or (kind in ("read", "incoming-parameter") and len(edges) > 1):
            return "choice"
        elif kind in _UNARY:
            if len(edges) != 1:
                return "unverified"
        elif kind in _PAIR:
            if len(edges) != 2:
                return "unverified"
        elif kind != "scalar-sources" or not edges or fact.get("effects") not in ("scalar-aliases", "scalar-calls"):
            return "unverified"
        links += len(edges)
        active.add(idx)
        pending.append((idx, True))
        for edge in edges:
            if (not _clear(edge) or type(edge.get("to")) is not int or not 0 <= edge["to"] < len(rows)
                    or ("definition" in edge and not _site(edge["definition"]))):
                return "unverified"
            if kind == "incoming-parameter":
                k = edge.get("invocation")
                if (type(k) is not int or not 0 <= k < _LINKS or not _site(edge.get("call"))
                        or calls.setdefault(k, edge["call"]) != edge["call"]):
                    return "unverified"
            pending.append((edge["to"], False))
    if len(seen) != len(rows):
        return "unverified"
    if fact["scope"] == "snapshot-return-components":
        if (type(fact.get("openParameters")) is not int or fact["openParameters"] != 0
                or type(fact.get("invocations")) is not int or fact["invocations"] != len(calls)
                or set(calls) != set(range(len(calls))) or calls and not fact["indexUsed"]):
            return "unverified"
    elif calls or fact["indexUsed"]:
        return "unverified"
    return None


def _retain(item):
    path, status = item.get("file"), item.get("status")
    if (not _clear(item) or type(path) is not str or not path
            or status not in ("added", "changed", "unresolved")):
        return "unverified"
    sides = ("after",) if status == "added" else ("after", "before")
    if status == "added" and "before" in item:
        return "unverified"
    expected = {s + _CONDITIONAL for s in sides}
    allowed = expected | ({"added"} if status == "added" else {
        "edited-selection", "scope-changed", "position-not-mapped", "argument_sources-changed"})
    reasons = item.get("reasons")
    if type(reasons) is not list or not all(type(r) is str for r in reasons):
        return "unverified"
    model = None
    for key in sides:
        side = item.get(key)
        if (not _clear(side) or side.get("file", path) != path or type(side.get("language")) is not str
                or side["language"] not in LANGUAGES or type(side.get("facts")) is not dict
                or side["facts"].keys() != {"argument_sources"}):
            return "unverified"
        f = side["facts"]["argument_sources"]
        if (not _clear(f) or f.get("kind") != "argument-sources" or f.get("complete") is not True
                or f.get("status") != "solved" or f.get("reasons") != []):
            return "unknown"
        if (f.get("selection") != "argument" or f.get("scope") not in _SCOPES
                or type(f.get("assumptions")) is not list or not f["assumptions"]
                or not all(type(a) is str and a for a in f["assumptions"])):
            return "unverified"
        if f.get("comparison") in ("parameter-component", "mixed"):
            return "input"
        if f.get("comparison") != "literal-only":
            return "unknown"
        here = (side["language"], f["scope"], f["assumptions"])
        if model is not None and model != here:
            return "unverified"
        model = here
        reason = _graph(f, path, side.get("byteOffset"))
        if reason is not None:
            return reason
    if (len(reasons) != len(set(reasons)) or not expected <= set(reasons) <= allowed
            or status == "added" and "added" not in reasons):
        return "unverified"
    return None


def select_inputs(report):
    if (type(report) is not dict or report.get("mode") not in ("mapped", "paired", "snapshot")
            or report.get("analyses") != ["argument_sources"] or report.get("contractApplied") is not True
            or "textAlignment" in report or "booleanAlignment" in report or type(report.get("items")) is not list
            or any(type(i) is not dict for i in report["items"])):
        raise ValueError("argument-inputs requires a component review of selected arguments")
    pending = [i for i in report["items"] if i.get("needsReview") is not False]
    valid = (type(report.get("schemaVersion")) is int and report["schemaVersion"] == 2
             and _consistent(report, pending)
             and (report["mode"] != "snapshot" or all(i["status"] == "added" for i in pending)))
    selected, reasons = [], Counter()
    for item in pending:
        reason = _retain(item) if valid else "unverified"
        if reason:
            selected.append(item)
            reasons[reason] += 1
    return selected, dict(question="argument-inputs", pending=len(pending), selected=len(selected),
                          deferred=len(pending)-len(selected), retainedByReason=dict(reasons))
