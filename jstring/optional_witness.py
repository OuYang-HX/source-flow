"""Trace the selected value on representative, independently replayed presence rows."""
from .optional_value import steps, verified
from .review_origins import _PATHS, _hop, _require, _route


def _value(term, values, row):
    op, site = term["op"], term["site"]
    if op == "invoke":
        args = {}
        for i, (actual, formal) in enumerate(zip(term["arguments"], term["parameters"], strict=True)):
            origin, path = _value(actual, values, row)
            args[i] = origin, [_hop("formal", formal, index=i),
                               _hop("argument", actual["site"], index=i), *path]
        origin, path = _trace(term["body"], row, None, args)
        return origin, [_hop("call", site), _hop("helper", term["scope"]), *path]
    if op == "read":
        origin, path = values[term["slot"]]
        return origin, [_hop("read", site, slot=term["slot"]), *path]
    if op == "pick":
        return term["source"], [_hop("provider", site, source=term["source"])]
    _require(op == "empty")
    return -1, [_hop("empty", site)]


def _trace(program, row, index, values):
    slots = {i: source for i, (source, _) in values.items()}
    for step in steps(program, row, slots):
        op, site = step["op"], step["site"]
        if op == "prior":
            continue
        if op == "observe":
            if index is None:
                out = []
                for i, item in enumerate(step["values"]):
                    origin, path = _value(item, values, row)
                    out.append((origin, [_hop("call",site), _hop("argument",item["site"],index=i), *path]))
                return out
            value = step["values"][index]
            origin, path = _value(value, values, row)
            return origin, [_hop("observe", site), _hop("argument", value["site"], index=index), *path]
        if op == "return":
            origin, path = _value(step["value"], values, row)
            return origin, [_hop("return", site), *path]
        _require(op in ("init", "set"))
        slot = step["slot"]
        origin, path = _value(step["value"], values, row)
        values[slot] = origin, [_hop("definition", site, slot=slot), *path]
        slots[slot] = origin
    raise ValueError("observation did not reach a value")


def _caller_path(f, result, key):
    route = next(i for i, entry in enumerate(result["callerPaths"])
                 if entry["offset"] <= key < entry["offset"]+entry["inputs"])
    meta, frames = result["callerPaths"][route], f["routes"][route]
    row, start = key - meta["offset"], meta["sourceOffset"]
    values = {i:(i, [_hop("parameter",p,index=i)]) for i,p in enumerate(frames[0]["parameters"])}
    for source, target in zip(frames, frames[1:]):
        actuals = _trace(source["program"], row, None, values)
        values = {}
        for i, ((origin, hops), formal) in enumerate(zip(actuals, target["parameters"], strict=True)):
            values[i] = origin, [_hop("formal", formal, index=i), *hops]
    source, hops = _trace(frames[-1]["program"], row, f["argument"], values)
    for hop in hops:
        if hop["role"] == "provider":
            hop["source"] += start
    return source + start if source >= 0 else -1, hops, dict(route=route, inputRow=row)


def explain(f, side, file):
    result = verified(f, side, file)
    missing = set(result["missingRows"])
    examples = {}
    routes = result.get("callerPaths", ())
    for row, origin in zip(result["reachedRows"], result["selectedOrigins"], strict=True):
        route = sum(entry["offset"] <= row for entry in routes)
        examples.setdefault((row in missing, origin, route), []).append(row)
    paths = []
    for (empty, source, _), rows in sorted(examples.items(), key=lambda e:(not e[0][0], e[1][0]))[:_PATHS]:
        if routes:
            value, hops, meta = _caller_path(f, result, rows[0])
        else:
            value, hops = _trace(f["program"], rows[0], f["argument"], {})
            meta = {}
        _require(value == source)
        paths.append(_route(hops, row=rows[0], missing=empty, origin=source, rowsInGroup=len(rows), **meta))
    return dict(status="witness", paths=paths, omitted=len(examples)-len(paths))
