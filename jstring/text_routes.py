"""Align closed text results by named caller chains across two snapshots."""
from .decision_errors import Exhausted
from .invocation_vectors import MAX_CASES, incoming, vectors
from .range_program import need
from .shape_schema import digest


def _key(path):
    chain = list(path.values())
    need(all(a["caller"]==b["callee"] for a,b in zip(chain,chain[1:])),
         "expected one connected text caller path")
    return tuple((edge["caller"],edge["callee"]) for edge in chain)


def _values(text):
    found = {}
    for (value,) in vectors(text,(0,),"text routes"):
        key = _key(text.path)
        need(key not in found,"more than one call along the same named route")
        found[key] = value,[e["call"] for e in text.path.values()]
    return found


def _tag(delta,left,right):
    return digest([left["linkTag"],right["linkTag"],{k:v for k,v in delta.items() if k!="routeTag"}])


def compare(before,after,left,right):
    old,new = _values(before),_values(after)
    added = removed = different = same = 0
    first = None
    for key in sorted(old.keys()|new.keys()):
        if key not in old:
            added += 1
            kind = "added"
        elif key not in new:
            removed += 1
            kind = "removed"
        elif old[key][0]!=new[key][0]:
            different += 1
            kind = "value"
        else:
            same += 1
            continue
        if first is None:
            first = dict(change=kind,before=old[key][1] if key in old else None,
                         after=new[key][1] if key in new else None)
    delta = dict(complete=True,status="solved",alignment="named-routes",beforeCases=len(old),
                 afterCases=len(new),added=added,removed=removed,different=different,same=same,
                 comparison="changed" if first else "equal",first=first)
    delta["routeTag"] = _tag(delta,left,right)
    return delta


def _sites(items):
    from .review_inputs import _site
    from .range_links import path
    if items is None:
        return None
    need(type(items) is list and len(items)<=64 and all(_site(row) for row in items))
    return [dict(file=path(s["file"]),line=s["line"]) for s in items]


def brief(delta):
    import re
    try:
        keys = ("beforeCases","afterCases","same","different","added","removed")
        need(delta.keys()=={"alignment","status","complete","first","comparison","routeTag",*keys}
             and delta["alignment"]=="named-routes" and delta["status"]=="solved" and delta["complete"] is True
             and type(delta["routeTag"]) is str and re.fullmatch("[a-f0-9]{64}",delta["routeTag"])
             and all(type(delta[k]) is int and 0<=delta[k]<=MAX_CASES for k in keys))
        shared = delta["same"]+delta["different"]
        need(0<delta["beforeCases"]==shared+delta["removed"]
             and 0<delta["afterCases"]==shared+delta["added"])
        different = delta["different"]+delta["added"]+delta["removed"]
        result = {k:delta[k] for k in keys}
        first = delta["first"]
        if different:
            kind = first["change"]
            need(delta["comparison"]=="changed" and kind in ("value","added","removed")
                 and delta["different" if kind=="value" else kind]>0
                 and (first["before"] is None)==(kind=="added") and (first["after"] is None)==(kind=="removed"))
            first = dict(change=kind,before=_sites(first["before"]),after=_sites(first["after"]))
        else:
            need(delta["comparison"]=="equal" and first is None)
        return dict(result,alignment="named-routes",comparison=delta["comparison"],first=first)
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
        return dict(comparison="unknown")


class _Routes:
    """Replay identity and uniqueness from the redacted graph, without source contents."""
    def __init__(self,f):
        self.rows = f["nodes"]
        self.work = 8192

    def spend(self,n=1):
        self.work -= n
        if self.work<0:
            raise Exhausted("text route limit exceeded")

    def forms(self,binding,roots):
        path,seen = {},set()
        stack = list(roots)
        while stack:
            self.spend()
            i = stack.pop()
            if i in seen:
                continue
            seen.add(i)
            row = self.rows[i]
            edges = row.get("edges",())
            if row["kind"]=="incoming-parameter":
                edge = incoming(edges,binding)
                path[edge["invocation"]] = edge
                stack.append(edge["to"])
            else:
                stack.extend(edge["to"] for edge in reversed(edges))
        return _key(path)


def matches(delta,left,right):
    try:
        need(delta["routeTag"]==_tag(delta,left,right))
        a,b = (list(vectors(_Routes(side),(0,),"text routes")) for side in (left,right))
        return len(a)==len(set(a))==len(b)==delta["same"] and set(a)==set(b)
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,RecursionError):
        return False
