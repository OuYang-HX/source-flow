"""Validate nested effect evidence and translate it to source-order ranks."""
from .event_helpers import DEFINITIONS, DEPTH, FRAMES, NOTE
from .review_inputs import _member, _site
from .review_queue import _clear, _rows


def _span(point):
    span = point["byteOffset"]
    return span["start"],span["end"]


def _disjoint(bounds):
    spans = sorted(bounds)
    return all(a[1]<=b[0] for a,b in zip(spans,spans[1:]))


def schedule(f,path,seen):
    """Each invocation has its own coordinate space, even for the same declaration."""
    frames,entry = f.get("frames"),f.get("entry")
    if (f.get("helpers")!="direct" or NOTE not in f["assumptions"] or not _site(entry)
            or entry["file"]!=path or not _member(entry,f["site"])
            or type(frames) is not list or len(frames)>FRAMES
            or type(f.get("callCount")) is not int or f["callCount"]!=len(frames)):
        return None
    first = _span(entry)
    body,params = {-1:entry},{-1:f["parameters"]}
    maps = {-1:{row:row for row in seen}}
    ancestors = {-1:(first,)}
    addresses = {-1:()}
    used = {-1:[]}
    signatures = {first:f["parameters"]}

    def locate(parent,site):
        if type(parent) is not int or parent not in body or not _member(body[parent],site):
            return False
        a,b = _span(site)
        if parent==-1 and b>_span(f["site"])[0]:
            return False
        if params[parent] and a<_span(params[parent][-1])[1]:
            return False
        used[parent].append((a,b))
        return True

    if any(not _member(entry,p) for p in params[-1]):
        return None
    for i,frame in enumerate(frames):
        if not _clear(frame):
            return None
        parent,decl,site = frame.get("parent"),frame.get("declaration"),frame.get("site")
        slots,table = frame.get("parameters"),frame.get("rows")
        if (not locate(parent,site) or not _site(decl) or decl["file"]!=path
                or _span(decl) in ancestors[parent] or len(ancestors[parent])>DEPTH
                or type(slots) is not list or len(slots)>6
                or type(table) is not list or len(table)!=1<<len(params[parent])
                or any(type(v) is not int or not -1<=v<1<<len(slots) for v in table)):
            return None
        last = 0
        for p in slots:
            if not _member(decl,p) or _span(p)[0]<last:
                return None
            last = _span(p)[1]
        if signatures.setdefault(_span(decl),slots)!=slots:
            return None
        image = {row:table[k] for row,k in maps[parent].items() if table[k]!=-1}
        if not image or not {k for k,x in enumerate(table) if x!=-1}<=set(maps[parent].values()):
            return None
        maps[i],body[i],params[i],used[i] = image,decl,slots,[]
        ancestors[i] = (*ancestors[parent],_span(decl))
        addresses[i] = (*addresses[parent],_span(site)[0])
    if len(signatures)>DEFINITIONS+1 or not _disjoint(signatures):
        return None

    paths = []
    for step in f["events"]:
        if not _clear(step):
            return None
        parent,site = step.get("frame",-1),step.get("site")
        if not locate(parent,site):
            return None
        if parent==-1:
            if any(k in step for k in ("frame","localOn","localOff")):
                return None
        else:
            n = 1<<len(params[parent])
            on,off = step.get("localOn"),step.get("localOff")
            if not _rows(on,n) or not _rows(off,n) or set(on)&set(off):
                return None
            for rows,field in ((set(on),"on"),(set(off),"off")):
                if step.get(field)!=[k for k,v in maps[parent].items() if v in rows]:
                    return None
        paths.append((*addresses[parent],_span(site)[0]))
    if not all(_disjoint(spans) for spans in used.values()):
        return None
    # A tuple orders siblings by source position. Every event in a callee
    # falls between its caller's preceding and following statements.
    ranks = {address:i for i,address in enumerate(sorted(paths))}
    return [ranks[p] for p in paths]
