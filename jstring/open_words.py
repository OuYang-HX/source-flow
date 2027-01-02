"""Discover the open formals of the reached graph. Do not assume runtime provenance."""
from .range_program import need
from .word_effects import _limit


NOTE = ("open formals discovered from the observation, per supplied caller tuple, "
        "independent variation fixes every other word, no external controllability inferred")


def discover(nodes):
    from .review_inputs import _site
    from .range_links import path
    sources,positions,keys = [],{},{}
    for i,n in enumerate(nodes):
        if n["kind"]!="parameter":
            continue
        site,index = n["site"],n["index"]
        need(n.get("open") is True and _site(site) and type(index) is int and 0<=index<32,
             "expected an open text parameter")
        span = site["byteOffset"]
        key = path(site["file"]),span["start"],span["end"]
        if key not in keys:
            _limit(len(keys)<32)
            keys[key] = len(sources)
            sources.append(dict(site=site,index=index))
        ordinal = keys[key]
        need(sources[ordinal]==dict(site=site,index=index),"inconsistent text source")
        positions[i] = 1<<ordinal
    return sources,positions


def independent(model,code,roots,number):
    """Report the coordinates for which two arriving inputs can differ alone."""
    if number!=2:
        return 0
    result = 0
    for key in code:
        bit = model.inputs.positions.get(key)
        if bit and (model.data_keys is None or key in model.data_keys):
            # A concatenation containing an unrestricted word can change in
            # length. Guards instead require two admitted values in one context.
            if not model.guards or model.cardinality(code,roots,vary=bit)[0]==2:
                result |= bit
    return result
