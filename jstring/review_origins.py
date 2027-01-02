"""Bounded, position-only paths for pending review items. Never changes selection."""
from functools import lru_cache

from .git_snapshot import validate_path
from .review_inputs import _graph, _site


_PATHS, _HOPS, _TOTAL = 4, 14, 2 ** 31 - 1
_GRAPHS = {"argument_sources", "argument_dependency", "argument_policy", "argument_language", "argument_transfer"}
_ERRORS = (ValueError, TypeError, KeyError, IndexError, RecursionError, AttributeError, OverflowError)


def _require(ok):
    if not ok:
        raise ValueError("incomplete origin path evidence")


def _position(site):
    _require(_site(site) and len(site["file"].encode()) <= 1024)
    span = site["byteOffset"]
    return (validate_path(site["file"]), site["line"], span["start"], span["end"])


def _hop(role, site, **values):
    file, line, start, end = _position(site)
    out = dict(role=role, file=file, line=line, byteOffset=dict(start=start, end=end))
    for key, value in values.items():
        if value is not None:
            _require(type(value) is int and 0 <= value <= _TOTAL)
            out[key] = value
    return out


def _route(hops, **meta):
    missing = max(0, len(hops) - _HOPS)
    if missing:
        # Keep both the selection and the leaf. Label the omitted middle.
        hops = hops[:_HOPS//2] + hops[-(_HOPS//2):]
        meta["gapAfter"] = _HOPS//2
        meta["omittedHops"] = missing
    return dict(hops=hops, **meta)


def _roots(f, side, file):
    from .argument_dependency import indices
    from .review_dependency import _guards
    rows = f["nodes"]
    span = side["byteOffset"]
    if "roots" not in f:
        roots, result = [0], [(0, {})]
    elif f["kind"] in ("argument-language", "argument-transfer"):
        from .review_dependency import _inside
        from .word_conditions import proof_roots
        site, outputs = f["site"], f["roots"]
        _require(_site(site) and site["file"] == file and site["byteOffset"] == span
                 and type(outputs) is list and 1 <= len(outputs) <= 8 and outputs[0] == 0
                 and all(type(i) is int and 0 <= i < len(rows) for i in outputs))
        if f.get("selection") == "argument":
            _require(outputs == [0] and rows[0]["site"] == site)
        else:
            _require(_inside(site, [rows[i]["site"] for i in outputs]))
        roots = proof_roots(f, outputs)
        _require(roots is not None)
        span = rows[0]["site"]["byteOffset"]
        result = [(idx, dict(output=i)) for i, idx in enumerate(outputs)]
        result.extend((idx, dict(observationGuard=i)) for i, idx in enumerate(roots[len(outputs):]))
    else:
        site, args, roots = f["site"], f["arguments"], f["roots"]
        _require(_site(site) and site["file"] == file and site["byteOffset"] == span
                 and type(args) is list and 1 <= len(args) <= 8 and type(roots) is list and roots)
        selected = indices(f["outputMask"], len(args)) if "outputMask" in f else list(range(len(args)))
        _require(len(roots) == len(selected) and roots[0] == 0)
        result = []
        for idx, output in zip(roots, selected, strict=True):
            _require(type(idx) is int and 0 <= idx < len(rows) and rows[idx]["site"] == args[output]
                     and _site(args[output]) and args[output]["file"] == file)
            result.append((idx, dict(output=output)))
        guards = _guards(f, rows, f["entry"], site)
        result.extend((idx, dict(observationGuard=i)) for i, idx in enumerate(guards))
        roots = [*roots, *guards]
        span = args[selected[0]]["byteOffset"]
    _require(_graph(f, file, span, roots=roots, dependency=True, agreement=True) is None)
    return result


def _hops(nodes, path):
    for idx, edge in path:
        row = nodes[idx]
        kind = row["kind"]
        # _graph has already checked each kind against a closed vocabulary.
        index = row.get("index") if kind in ("incoming-parameter", "return-argument", "parameter") else None
        yield _hop(kind, row["site"], index=index, frame=row.get("frame"))
        if kind == "call-return":
            if "target" in row:
                yield _hop("helper", row["target"], frame=idx)
            if "returned" in row:
                yield _hop("return", row["returned"], frame=idx)
        if kind == "return-argument":
            if "formal" in row:
                yield _hop("formal", row["formal"], index=index)
            if "argument" in row:
                yield _hop("argument", row["argument"], index=index)
        if kind in ("element", "default-element", "field", "array-length", "default-value"):
            yield _hop("allocation", row["allocation"])
        if edge < 0:
            continue
        link = row["edges"][edge]
        if "definition" in link:
            yield _hop("definition", link["definition"])
        if kind == "incoming-parameter":
            yield _hop("call", link["call"], index=index, invocation=link["invocation"])
            yield _hop("argument", nodes[link["to"]]["site"], index=index, invocation=link["invocation"])


def _components(f, side, file, preferred):
    roots, nodes = _roots(f, side, file), f["nodes"]

    @lru_cache(None)
    def best(idx):
        node = nodes[idx]
        edges = node.get("edges")
        if not edges:
            return 1, [(0, 0, int(node["kind"] != "parameter"), ((idx, -1),))]
        count, candidates = 0, []
        for n, edge in enumerate(edges):
            incoming = node["kind"] == "incoming-parameter"
            matched = incoming and _position(edge["call"]) in preferred
            total, choices = best(edge["to"])
            count = min(_TOTAL, count + total)
            for changes, calls, leaf, trail in choices:
                candidates.append((changes - int(matched), calls - int(incoming), leaf, ((idx, n), *trail)))
        return count, sorted(candidates)[:_PATHS]

    ranked, count = [], 0
    for i, (root, meta) in enumerate(roots):
        size, paths = best(root)
        count = min(_TOTAL, count + size)
        for priority, calls, leaf, trail in paths:
            ranked.append((priority, calls, leaf, i, trail))
    kept = []
    for priority, _, _, i, trail in sorted(ranked)[:_PATHS]:
        meta = roots[i][1]
        kept.append(_route(list(_hops(nodes, trail)), **meta, **({"changedCaller":True} if priority else {})))
    return dict(status="structural", paths=kept, omitted=count-len(kept),
                **({"atLeast":True} if count == _TOTAL else {}))


def _preferred(item, name):
    delta = item.get("textDelta", {})
    if delta.get("complete") is not True or delta.get("comparison") != "changed":
        return set()
    calls = delta.get("first", {}).get(name, [])
    if type(calls) is not list or len(calls) > 128:
        return set()
    return {_position(site) for site in calls}


def _written(f, side, file):
    """Older positional tracing already stores separate, bounded paths."""
    pieces = f["paths"]
    _require(f["scope"] == "snapshot-resolved-positional" and type(pieces) is list and 0 < len(pieces) <= 64)
    kinds = {"copy":("read", "definition", "expression"),
             "parameter-argument":("formal", "call", "argument"),
             "return-argument":("call", "target", "returned", "formal", "argument"),
             "alternative":("expression",), "operand":("expression",), "concat":("expression",)}
    supported = {"literal", "open-parameter", "opaque-call", "unknown", "cycle"}
    first = dict(file=file, line=side["line"], byteOffset=side["byteOffset"])
    result = []
    for record in pieces[:_PATHS]:
        steps = record["steps"]
        _require(type(steps) is list and len(steps) <= 48)
        hops = [_hop("selected", first)]
        for step in steps:
            kind = step["kind"]
            for role in kinds[kind]:
                hops.append(_hop(role if role != "expression" else kind, step[role], index=step.get("index")))
        end = record["terminal"]
        _require(end["kind"] in supported)
        hops.append(_hop(end["kind"], end["site"]))
        result.append(_route(hops, complete=record.get("complete") is True))
    return dict(status="structural" if f.get("complete") is True else "partial",
                paths=result, omitted=len(pieces)-len(result), **({"atLeast":True} if f.get("truncated") else {}))


def _assignment(f, side, file):
    from .definite_assignment import verified
    proof = verified(f, side, file)
    groups = {}
    for row, writer, state in zip(proof["reachedRows"], proof["reachingWrites"], proof["states"], strict=True):
        groups.setdefault((row in proof["missingRows"], writer, state), []).append(row)
    paths = []
    index = f["policy"]["argument"]
    slot = proof["selectedSlot"]
    def location(at):
        return dict(file=file, line=at["line"], byteOffset=at["byteOffset"])
    for (missing, writer, state), rows in sorted(groups.items(), key=lambda e:(not e[0][0], e[1][0]))[:_PATHS]:
        hops = [_hop("observe", location(f["site"])), _hop("read", location(f["arguments"][index]["at"]), slot=slot)]
        if writer is not None:
            event = f["events"][writer]
            hops.append(_hop("definition", location(event["target"]), slot=slot))
            value = event["value"]
            hops.append(_hop(value["op"], location(value["at"]), index=value.get("index"), slot=value.get("slot")))
        else:
            hops.append(_hop("binding", location(f["locals"][slot]["at"]), slot=slot))
        paths.append(_route(hops, row=rows[0], missing=missing, state=state, rowsInGroup=len(rows)))
    return dict(status="witness", paths=paths, omitted=len(groups)-len(paths))


def _window(f, side, file):
    from .text_window import verified
    verified(f, side, file)
    rows = f["nodes"]
    @lru_cache(None)
    def paths(idx):
        node = rows[idx]
        op = node["op"]
        if op == "text":
            return 1, [(_hop("literal", node["site"]),)]
        links = {"cut":("source",), "read":("source",), "define":("value",), "add":("left","right")}
        count, result = 0, []
        for key in links[op]:
            n, tails = paths(node[key])
            count = min(_TOTAL, count+n)
            result.extend((_hop(op, node["site"]), *tail) for tail in tails[:_PATHS-len(result)])
        return count, result
    count, trails = paths(f["root"])
    return dict(status="structural", paths=[_route(list(h)) for h in trails],
                omitted=count-len(trails), **({"atLeast":True} if count == _TOTAL else {}))


def _explanation(name, f, item, side_name):
    side, file = item[side_name], item["file"]
    if name == "argument_sources" and f.get("paths"):
        return _written(f, side, file)
    if f.get("complete") is not True:
        return dict(status="unknown", paths=[], omitted=0)
    if name == "text_window":
        return _window(f, side, file)
    if name == "definite_assignment":
        return _assignment(f, side, file)
    if name == "optional_value":
        from .optional_witness import explain
        return explain(f, side, file)
    return _components(f, side, file, _preferred(item, side_name))


def attach(data, item):
    """Enrich only the sanitized projection. Unusable proof never drops a pending item."""
    added = []
    for side_name in ("before", "after"):
        if side_name not in data:
            continue
        side = item[side_name]
        for name, f in side.get("facts", {}).items():
            if not (name in _GRAPHS and "nodes" in f or name in ("optional_value", "definite_assignment", "text_window")
                    or name == "argument_sources" and "paths" in f):
                continue
            info = data[side_name]["facts"][name]
            try:
                info["originPaths"] = _explanation(name, f, item, side_name)
            except _ERRORS:
                info["originPaths"] = dict(status="unverified", paths=[], omitted=0)
            added.append(info)
    return added


def encode(data, item, capacity, dump):
    extra = attach(data, item)
    row = dump(data)
    while len(row) > capacity and extra:
        # Remove the lowest-ranked path from the side with most remaining paths.
        info = max(extra, key=lambda entry: len(entry["originPaths"]["paths"]))
        paths = info["originPaths"]
        if paths["paths"]:
            paths["paths"].pop()
            paths["omitted"] += 1
            paths["byteLimited"] = True
        else:
            extra.remove(info)
            del info["originPaths"]
        row = dump(data)
    return row
