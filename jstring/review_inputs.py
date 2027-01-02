"""Select unresolved input or interval questions over internal component DAGs."""
from __future__ import annotations

from .review_queue import _clear

_SCOPES = ("function-components", "function-return-components", "snapshot-return-components")
_UNARY = ("read", "unary", "group", "return-argument", "call-return", "incoming-parameter")
_PAIR = ("plus", "binary")
_LITERALS = ("integer", "boolean", "null", "float", "string")


def _site(site):
    if (not _clear(site) or type(site.get("file")) is not str or not site["file"]
            or type(site.get("line")) is not int or site["line"] < 1):
        return False
    span = site.get("byteOffset")
    return (type(span) is dict and type(span.get("start")) is int and type(span.get("end")) is int
            and 0 <= span["start"] < span["end"])


def _member(site, key):
    return (_site(key) and key["file"] == site["file"]
            and site["byteOffset"]["start"] < key["byteOffset"]["start"]
            and key["byteOffset"]["end"] <= site["byteOffset"]["end"])


def _projection(fact, row, rows):
    origin = row["component"]
    if type(origin) is not int or not 0 <= origin <= row["id"]:
        return False
    source = rows[origin]
    if (not _clear(source) or source.get("kind") != "incoming-parameter" or source.get("component") != origin
            or not _site(source.get("site"))):
        return False
    kind = row["kind"]
    if kind == "incoming-parameter":
        slot = row.get("formal")
        if (not _site(slot) or slot["file"] != row["site"]["file"]
                or slot["byteOffset"]["end"] > row["site"]["byteOffset"]["start"]
                or type(row.get("index")) is not int or row["index"] < 0):
            return False
    if fact.get("storage") == "fields":
        return kind in ("field", "incoming-parameter") and _member(source["site"], source.get("member"))
    if fact.get("storage") != "indexed":
        return False
    if source.get("length") is True:
        return kind in ("incoming-parameter", "array-length") and "elementIndex" not in source
    key = source.get("elementIndex")
    return (type(key) is int and key >= 0 and (kind == "incoming-parameter"
            or kind in ("element", "default-element") and row.get("index") == key))


def _storage(fact, row, edges):
    kind, site = row["kind"], row["site"]
    if (fact.get("storage") != ("fields" if kind == "field" else "indexed") or not all(map(_clear, edges))
            or any(not _site(row.get(k)) or row[k]["file"] != site["file"]
                   or row[k]["byteOffset"]["end"] > site["byteOffset"]["start"]
                   for k in ("receiver", "allocation"))
            or kind in ("element", "default-element") and (
                type(row.get("index")) is not int or row["index"] < 0)
            or kind == "field" and "component" not in row and not _member(site, row.get("member"))):
        return False
    count = row.get("valueCount", 1)
    if "writeOnTrue" in row:
        flags = row["writeOnTrue"]
        if (type(flags) is not list or type(count) is not int or not 1 <= len(flags) <= 7
                or len(flags) != count - 2 or len(edges) != 2 * count - 1
                or any(type(v) is not bool for v in flags)):
            return False
    if "valueCount" in row:
        if (fact.get("conditions") not in ("definitions", "observation", "outcomes") or kind not in ("element", "field")
                or type(count) is not int or not 2 <= count <= 16 or not 1 <= len(edges) - count <= 8
                or any("definition" in e for e in edges[count:])):
            return False
    elif len(edges) != 1:
        return False
    if kind in ("element", "field"):
        for edge in edges[:count]:
            loc = edge.get("definition")
            if (not _site(loc) or loc["file"] != site["file"]
                    or loc["byteOffset"]["end"] > site["byteOffset"]["start"]):
                return False
    return True


def _graph(fact, path, span, bounds=False, roots=(0,), dependency=False, agreement=False):
    from .local_components import _LINKS, _NODES
    rows = fact.get("nodes")
    if (type(rows) is not list or not 1 <= len(rows) <= _NODES
            or type(fact.get("root")) is not int or fact["root"] != 0
            or type(fact.get("indexUsed")) is not bool):
        return "unverified"
    seen, active, calls, groups = set(), set(), {}, {}
    pending = [(root, False) for root in roots]
    links = parameters = 0
    operands = bounds or dependency
    labels = ("literal-only", "mixed", "parameter-component") if operands else ("literal-only",)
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
                or not _site(row.get("site")) or row.get("comparison") not in labels
                or "open" in row and (not operands or row.get("kind") != "parameter")):
            return "unverified"
        kind = row.get("kind")
        if "component" in row and (not dependency or not kind or not _projection(fact, row, rows)):
            return "unverified"
        site = row["site"]
        if idx == 0 and (site["file"] != path or site["byteOffset"] != span):
            return "unverified"
        edges = row.get("edges", [])
        if type(edges) is not list or len(edges) > _LINKS - links:
            return "unverified"
        if dependency and fact["scope"] == "sql-projection-components":
            if (site["file"] != path or kind not in ("read", "parameter", "binary", "group", "literal")
                    or fact["indexUsed"] or kind == "read" and (
                        len(edges) != 1 or not _clear(edges[0]) or not _site(edges[0].get("definition"))
                        or edges[0]["definition"]["file"] != path)):
                return "unverified"
        if operands and kind == "parameter":
            if (edges or row["comparison"] != "parameter-component"
                    or fact["scope"] in ("snapshot-return-components", "sql-projection-components") and row.get("open") is not True):
                return "unverified"
            parameters += 1
        elif operands and kind == "incoming-parameter":
            if not edges:
                return "unverified"
        elif dependency and kind in ("element", "default-element", "array-length", "field"):
            if not _storage(fact, row, edges):
                return "unverified"
        elif dependency and kind == "default-value":
            if (fact.get("writes") != "local" or fact.get("storage") != "fields" or edges
                    or row.get("initial") not in ("zero", "false", "null")
                    or not _site(row.get("allocation")) or site["file"] != row["allocation"]["file"]
                    or row["comparison"] != "literal-only"):
                return "unverified"
        elif dependency and kind in ("guarded-values", "predicate"):
            if fact.get("conditions") not in ("definitions", "observation", "outcomes"):
                return "unverified"
            if kind == "predicate":
                from . import definition_conditions as predicates
                op = row.get("operator")
                if (type(op) is not str or op not in predicates._BINARY | predicates._UNARY
                        or len(edges) != (1 if op in predicates._UNARY else 2)):
                    return "unverified"
            elif type(row.get("valueCount")) is not int or not 2 <= row["valueCount"] < len(edges):
                return "unverified"
        elif bounds and kind == "binary":
            if len(edges) != 2 or row.get("operator") not in ("+", "-", "*"):
                return "unverified"
        elif bounds and kind == "unary":
            if len(edges) != 1 or row.get("operator") not in ("+", "-"):
                return "unverified"
        elif kind == "predicate-value":
            if (not agreement or fact.get("flags")!="booleans" or not 1<=len(edges)<=8
                    or fact.get("kind")!="argument-language"):
                return "unverified"
        elif kind == "text-compose":
            if fact.get("kind")!="argument-language" or not fact.get("compositions") or len(edges)>32:
                return "unverified"
        elif kind == "text-join":
            from .accumulator_origins import NOTE, assumption, verify
            go = assumption("go") in fact["assumptions"]
            linked = fact.get("writes")=="snapshot"
            writers = (fact.get("writes")=="local" or linked) and fact.get("storage")=="accumulators"
            if linked and fact.get("linkage")!="snapshot":
                return "unverified"
            if writers:
                from .accumulator_writes import NOTE as WRITERS
                if linked:
                    from .accumulator_writes import SNAPSHOT as WRITERS
                if WRITERS not in fact["assumptions"]:
                    return "unverified"
            if (fact.get("storage")!="accumulators" or fact.get("returns")!="text"
                    or go == (NOTE in fact["assumptions"])
                    or not verify(row,edges,site["file"],go=go,writers=writers,linked_nodes=rows if linked else None)):
                return "unverified"
        elif kind == "literal":
            if bounds and row.get("literalKind") != "integer":
                return "unverified"
            if edges or row.get("literalKind") not in _LITERALS:
                return "unverified"
        elif kind == "alternatives" or (kind in ("read", "incoming-parameter") and len(edges) > 1):
            if not agreement:
                return "choice"
            if kind == "alternatives" and len(edges) != 2:
                return "unverified"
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
                if "component" in row:
                    target = rows[edge["to"]]
                    if not _clear(target) or target.get("component") != row["component"]:
                        return "unverified"
                k = edge.get("invocation")
                if (type(k) is not int or not 0 <= k < _LINKS or not _site(edge.get("call"))
                        or calls.setdefault(k, edge["call"]) != edge["call"]):
                    return "unverified"
            pending.append((edge["to"], False))
        if kind == "incoming-parameter":
            group = tuple(edge["invocation"] for edge in edges)
            if any(a >= b for a, b in zip(group, group[1:])) or any(
                    groups.setdefault(k, group) != group for k in group):
                return "unverified"
    if len(seen) != len(rows):
        return "unverified"
    if fact["scope"] in ("snapshot-return-components", "sql-projection-components"):
        if (type(fact.get("openParameters")) is not int or fact["openParameters"] != parameters
                or type(fact.get("invocations")) is not int or fact["invocations"] != len(calls)
                or set(calls) != set(range(len(calls))) or calls and not fact["indexUsed"]):
            return "unverified"
    elif calls or fact["indexUsed"]:
        return "unverified"
    if ("linkage" in fact or "linkTag" in fact or "observer" in fact or fact.get("receiver")=="qualified"
            or fact.get("kind")=="argument-sources" and ("receiver" in fact or "receiverSite" in fact)):
        from .text_links import verified
        if not verified(fact):
            return "unverified"
    return None


def _in_bounds(f):
    info = f.get("integerBounds")
    if (not _clear(info) or f.get("returns") != "locals" or f.get("operators") != "eager"
            or type(info.get("callerCases")) is not int or not 1 <= info["callerCases"] <= 64):
        return "unverified"
    if info.get("relation") != "within":
        return "range" if info.get("relation") in ("below", "above", "extends") else "unknown"
    # Redacted internal reports carry the relation without numeric payloads.
    keys = {"callerCases", "relation"}
    if info.keys() == keys:
        return None
    if info.keys() != keys | {"minimum", "maximum", "parameter", "allowed"}:
        return "unverified"
    for key in ("parameter", "allowed"):
        pair = info[key]
        if (type(pair) is not list or len(pair) != 2 or not all(type(x) is int for x in pair)
                or not -32767 <= pair[0] <= pair[1] <= 32767):
            return "unverified"
    if (type(info["minimum"]) is not int or type(info["maximum"]) is not int
            or not info["allowed"][0] <= info["minimum"] <= info["maximum"] <= info["allowed"][1]):
        return "unverified"
    return None


def select_inputs(report, *, bounds=False, agreement=False):
    from .review_questions import select_question

    def check(f, side, path):
        if f.get("selection") != "argument" or f.get("scope") not in _SCOPES:
            return "unverified", None
        model = (f["scope"], f.get("storage"), f.get("linkage"))
        if bounds:
            reason = _in_bounds(f)
            if reason is not None:
                return reason, None
            info = f["integerBounds"]
            model += (info.get("parameter"), info.get("allowed"))
        elif f.get("comparison") in ("parameter-component", "mixed"):
            return "input", None
        elif f.get("comparison") != "literal-only":
            return "unknown", None
        reason = _graph(f, path, side.get("byteOffset"), bounds, agreement=agreement)
        if reason is None and "observer" in f:
            from .text_targets import target_key
            if f["observer"]["language"]!=side.get("language"):
                return "unverified",None
            model += (target_key(f),)
        if agreement and reason is None:
            from .origin_agreement import verify
            if "effects" in f or "integerBounds" in f:
                return "unverified", None
            reason = verify(f)
            model += tuple(f.get(k) for k in ("returns", "operators", "resolution", "callerIndex"))
        return reason, model

    question = "argument-agreement" if agreement else "argument-bounds" if bounds else "argument-inputs"
    return select_question(report, "argument_sources", question, check)
