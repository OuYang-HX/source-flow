"""Only defer a checked absence for the same entry and positions on both sides."""
from .argument_dependency import dependencies, indices, with_occurrence
from .decision_errors import Unsupported
from .review_inputs import _graph, _site
from .review_queue import _clear


def _inside(outer, sites, *, allow_tail=False):
    if not _site(outer) or type(sites) is not list or not 1 <= len(sites) <= 8:
        return False
    end = outer["byteOffset"]["start"]
    for site in sites:
        if (not _site(site) or site["file"] != outer["file"] or end >= site["byteOffset"]["start"]
                or site["byteOffset"]["end"] > outer["byteOffset"]["end"] - int(not allow_tail)):
            return False
        end = site["byteOffset"]["end"]
    return True


def _native_field(row):
    from .review_inputs import _member
    if row["kind"] != "field":
        return True
    site, layout, declared = row["site"], row.get("layout"), row.get("declaredMember")
    if not _site(layout) or layout["file"] != site["file"] or not _member(layout, declared):
        return False
    copies, allocation, receiver = row.get("copies"), row["allocation"], row["receiver"]
    if type(copies) is not list or len(copies) > 16:
        return False
    last = allocation["byteOffset"]["end"]
    for copy in copies:
        if not _site(copy) or copy["file"] != site["file"] or copy["byteOffset"]["start"] < last:
            return False
        last = copy["byteOffset"]["end"]
    return (copies[-1] == receiver if copies else
            receiver["byteOffset"]["end"] <= allocation["byteOffset"]["start"])


def _links(steps, row, before, lang):
    allocation = row.get("allocation")
    if (lang != "java" or row["kind"] != "field" or not _site(allocation)
            or type(steps) is not list or not 1 <= len(steps) <= 8):
        return False
    previous = None
    for step in steps:
        if not _clear(step) or not all(_site(step.get(k)) and step[k]["file"] == allocation["file"]
                                       for k in ("owner", "allocation", "declaration", "store", "input")):
            return False
        if previous and step["owner"] != previous:
            return False
        previous = step["allocation"]
        owner = step["owner"]["byteOffset"]
        at = step["input"]["byteOffset"]
        if at["end"] > before["byteOffset"]["start"]:
            return False
        if "created" in step:
            if step["created"] is not True or step["input"] != previous or "constructor" in step:
                return False
        elif previous["byteOffset"]["end"] > at["start"]:
            return False
        if "constructor" in step:
            if (not _inside(step["owner"], [step["input"]])
                    or not _inside(step["constructor"], [step["store"]])):
                return False
        elif (owner["end"] > step["store"]["byteOffset"]["start"]
              or step["store"]["byteOffset"]["end"] > at["start"]):
            return False
    return previous == allocation


def _writer(w, edge, row, nodes, lang):
    if not _clear(w) or not _site(w.get("input")):
        return False
    if "delegated" in w:
        body = w["delegated"]
        if (lang != "java" or row["kind"] != "field" or "kind" in w or not _clear(body)
                or not _inside(body.get("method"), [body.get("parameter"), body.get("field"), body.get("source")])
                or body["method"]["file"] != row["site"]["file"]):
            return False
    if w.get("kind") == "setter":
        method, call = w.get("method"), edge.get("definition")
        return (lang == "java" and row["kind"] == "field" and _inside(call, [w["input"]])
                and call["file"] == row["site"]["file"] and w["input"] == nodes[edge["to"]]["site"]
                and _inside(method, [w.get("parameter"), w.get("field"), w.get("source")])
                and method["file"] == call["file"] and row["allocation"]["byteOffset"]["end"] <= call["byteOffset"]["start"]
                and ("links" not in w or _links(w["links"], row, call, lang)))
    if w.get("kind") == "record-path":
        return (_site(w.get("store")) and w["store"] == edge.get("definition")
                and w["input"] == nodes[edge["to"]]["site"]
                and w["store"]["byteOffset"]["end"] <= w["input"]["byteOffset"]["start"]
                and _links(w.get("links"), row, w["store"], lang))
    if "links" in w:
        return False
    if "kind" in w:
        return (lang == "java" and row["kind"] == "field" and w["kind"] == "construction"
                and row["allocation"] == edge["definition"] and _inside(row["allocation"], [w["input"]])
                and w["input"] == nodes[edge["to"]]["site"] and _site(w.get("constructor"))
                and w["constructor"]["file"] == row["site"]["file"]
                and _inside(w["constructor"], [w.get("parameter"), w.get("store"), w.get("source")]))
    if not _site(w.get("receiver")):
        return False
    steps = w.get("path")
    if type(steps) is not list or not 1 <= len(steps) <= 6:
        return False
    parent, file = None, row["site"]["file"]
    for step in steps:
        if not _clear(step):
            return False
        call, helper = step.get("call"), step.get("helper")
        if not _site(call) or not _site(helper) or call["file"] != file or helper["file"] != file:
            return False
        if parent is None:
            if (call != edge["definition"] or not _inside(call, [w["input"]])
                    or not _inside(call, [w["receiver"]]) or w["receiver"] == w["input"]
                    or w["input"] != nodes[edge["to"]]["site"]
                    or row["allocation"]["byteOffset"]["end"] > call["byteOffset"]["start"]):
                return False
        elif not _inside(parent, [call], allow_tail=True):
            return False
        parent = helper
    return _inside(parent, [w.get("store"), w.get("source")], allow_tail=True)


def _writes(f, nodes, lang):
    if "writes" not in f:
        return ("writeCount" not in f and "referenceCount" not in f and "accessorCount" not in f
                and not any("valueWrites" in n or "receiverLinks" in n or "getter" in n for n in nodes))
    from .operand_effects import LANGUAGES
    if f["writes"] != "local" or "storage" not in f or lang not in LANGUAGES:
        return False
    total = references = accessors = 0
    defaults = {n["id"] for n in nodes if n["kind"] == "default-value"}
    witnessed = set()
    for row in nodes:
        if "getter" in row:
            g = row["getter"]
            if (not _clear(g) or lang != "java" or row["kind"] != "field"
                    or not _inside(g.get("method"), [g.get("field")]) or g["method"]["file"] != row["site"]["file"]):
                return False
            accessors += 1
        if "receiverLinks" in row:
            if not _links(row["receiverLinks"], row, row["site"], lang):
                return False
            references += len(row["receiverLinks"])
        for i, edge in enumerate(row.get("edges", ())):
            dest = edge["to"]
            if dest in defaults:
                if (lang != "java" or row["kind"] != "field" or i >= row.get("valueCount", 1)
                        or row["allocation"] != nodes[dest]["allocation"]
                        or edge.get("definition") != row["allocation"]):
                    return False
                witnessed.add(dest)
        if row["kind"] not in ("element", "field"):
            if "valueWrites" in row:
                return False
            continue
        values = row.get("valueWrites")
        if type(values) is not list or len(values) != row.get("valueCount", 1):
            return False
        for i, w in enumerate(values):
            if w is not None:
                if not _writer(w, row["edges"][i], row, nodes, lang):
                    return False
                total += 1
                references += len(w.get("links", ()))
                accessors += int(w.get("kind") == "setter" or "delegated" in w)
    if type(f.get("accessorCount", 0)) is not int or accessors != f.get("accessorCount", 0):
        return False
    if type(f.get("referenceCount", 0)) is not int or not 0 <= references <= 256 or (
            f.get("referenceCount", 0) != references):
        return False
    return witnessed == defaults and type(f.get("writeCount")) is int and f["writeCount"] == total


def _guards(f, nodes, entry, site):
    if f.get("conditions") not in ("observation", "outcomes"):
        if "observationGuards" in f or "occurrenceDependencies" in f:
            raise Unsupported("unexpected guard evidence")
        return []
    tests = f.get("observationGuards")
    if (not _inside(entry, [site], allow_tail=True) or type(tests) is not list or len(tests) > 8
            or type(f.get("occurrenceDependencies")) is not int or f["occurrenceDependencies"] < 0):
        raise Unsupported("incomplete observation evidence")
    result, last = [], entry["byteOffset"]["start"]
    for t in tests:
        if (not _clear(t) or not _site(t.get("site")) or t["site"]["file"] != site["file"]
                or t["site"]["byteOffset"]["start"] < last
                or t["site"]["byteOffset"]["end"] > site["byteOffset"]["start"]
                or type(t.get("root")) is not int or not 0 <= t["root"] < len(nodes)
                or not _clear(nodes[t["root"]]) or nodes[t["root"]].get("site") != t["site"]):
            raise Unsupported("invalid observation guard")
        result.append(t["root"])
        last = t["site"]["byteOffset"]["end"]
    return result


def check_policy(f, side, path):
    if f.get("model") == "integer-event":
        from .integer_event import verify
        return verify(f, side, path)
    if f.get("model")=="binary-error":
        from .binary_error import verify
        return verify(f,side,path)
    if f.get("model") == "finite-choices":
        from .finite_choices import verify
        return verify(f,side,path)
    return check(f, side, path, policy=True)


def _permissions(f, inputs, outputs):
    if "inputMask" in f or "outputMask" in f:
        raise Unsupported("mixed policy fields")
    for key in ("allow", "baseline", "blocked", "baselineBlocked", "disputed"):
        row = f.get(key)
        if (type(row) is not list or len(row) != outputs
                or not all(type(x) is int and 0 <= x < 1 << inputs for x in row)):
            raise Unsupported("invalid permission row")
    if any(any(f[k]) for k in ("blocked", "baselineBlocked", "disputed")):
        raise Unsupported("nonempty exceptions")
    return tuple(f["allow"]), tuple(f["baseline"])


def check(f, side, path, *, policy=False):
    if f.get("comparison") != "absent":
        return ("operand" if f.get("comparison") == "present" else "unknown"), None
    entry, parameters = f.get("entry"), f.get("parameters")
    site, arguments = f.get("site"), f.get("arguments")
    nodes, roots = f.get("nodes"), f.get("roots")
    masks = f.get("dependencies")
    sql = f.get("selection") == "columns"
    returning = f.get("selection") == "return"
    if ("selection" in f and not sql and not returning or sql != (side.get("language") == "sql")
            or sql and ("storage" in f or "conditions" in f or not _site(entry) or entry["file"] != path)):
        return "unverified", None
    if "storage" in f and f["storage"] not in ("indexed", "fields"):
        return "unverified", None
    scope = "sql-projection-components" if sql else "snapshot-return-components"
    field_inputs = "inputs" in f
    if field_inputs:
        cls, fields = f.get("inputOwner"), f.get("staticFields")
        if (f["inputs"] != "parameters-and-fields" or side.get("language") != "java"
                or not _inside(cls, fields) or not _inside(cls, [entry]) or not _inside(entry, [site])
                or type(parameters) is not list or parameters and not _inside(entry, parameters)
                or len(parameters) + len(fields) > 8
                or any(p["byteOffset"]["start"] < entry["byteOffset"]["end"] and
                       p["byteOffset"]["end"] > entry["byteOffset"]["start"] for p in fields)):
            return "unverified", None
        parameters = parameters + fields
    elif "staticFields" in f or "inputOwner" in f or not _inside(entry, parameters):
        return "unverified", None
    if (f.get("scope") != scope
            or not _inside(site, arguments, allow_tail=returning) or site["file"] != path or site["byteOffset"] != side.get("byteOffset")
            or site["line"] != side.get("line") or type(nodes) is not list or type(roots) is not list
            or type(masks) is not list):
        return "unverified", None
    if "observationReceiver" in f:
        receiver = f["observationReceiver"]
        if (sql or returning or not _site(receiver) or receiver["file"] != path
                or receiver["byteOffset"]["start"] != site["byteOffset"]["start"]
                or receiver["byteOffset"]["end"] >= arguments[0]["byteOffset"]["start"]):
            return "unverified", None
    if returning and (f["selection"] != "return" or len(arguments) != 1):
        return "unverified", None
    inputs, outputs = f.get("inputMask"), f.get("outputMask")
    try:
        if policy:
            inputs = _permissions(f, len(parameters), len(arguments))
            selected = range(len(arguments))
        else:
            indices(inputs, len(parameters))
            selected = indices(outputs, len(arguments))
        if (len(roots) != len(selected) or roots[0] != 0 or len(masks) != len(selected)
                or not all(type(m) is int and 0 <= m < 1 << len(parameters) for m in masks)):
            return "unverified", None
        for root, arg in zip(roots, selected, strict=True):
            if (type(root) is not int or not 0 <= root < len(nodes) or not _clear(nodes[root])
                    or nodes[root].get("site") != arguments[arg]):
                return "unverified", None
        conditions = "conditions" in f
        all_roots = roots + _guards(f, nodes, entry, site)
        if (conditions and f.get("conditions") not in ("definitions", "observation", "outcomes") or
                _graph(f, path, arguments[selected[0]]["byteOffset"], roots=all_roots, dependency=True)):
            return "unverified", None
        if not _writes(f, nodes, side["language"]):
            return "unverified", None
        if (f.get("storage") == "fields" and side["language"] in ("c", "cpp", "rust")
                and not all(_native_field(row) for row in nodes)):
            return "unverified", None
        result, values, guards = dependencies(nodes, all_roots, parameters, conditions=conditions)
        outcomes = f.get("conditions") == "outcomes"
        if not outcomes and any(k in f for k in ("structuralDependencies", "equivalentValues",
                                                "pairedObservation", "nativeReadSites", "evidenceSizes")):
            return "unverified", None
        if outcomes or f.get("conditions") == "observation":
            result, guards, presence = with_occurrence(result, guards, len(roots))
            values = values[:len(roots)]
            if outcomes:
                from .equivalent_outcomes import replay
                result, values, guards, presence = replay(f, side, nodes, all_roots, parameters, len(roots), result)
            if f["occurrenceDependencies"] != presence:
                return "unverified", None
        for key, expected in (("valueDependencies", values), ("conditionDependencies", guards)):
            if conditions:
                if f.get(key) != expected or not all(type(m) is int for m in f[key]):
                    return "unverified", None
            elif key in f:
                return "unverified", None
        if result != masks:
            return "unverified", None
        if policy:
            if any(d & ~(a & b) for d, a, b in zip(result, *inputs, strict=True)):
                return "unverified", None
        elif any(mask & inputs for mask in masks):
            return "unverified", None
    except Unsupported:
        return "unverified", None
    return None, (entry["file"], len(parameters), len(arguments), inputs, outputs, f.get("conditions"), returning, f.get("storage"), sql, f.get("writes"), f.get("inputs"), len(f.get("staticFields", ())), "observationReceiver" in f)
