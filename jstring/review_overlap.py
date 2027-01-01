"""Join compatible plan questions at one exact point on one immutable side."""
from collections import Counter

from .decisions import Request
from .inspection import Inspector


def _family(group):
    c = group.options
    if c is None:
        return None
    if group.fact=="value_schema":
        from .value_schema import source_key
        return "values",source_key(c)
    if group.fact in ("text_shape","text_structure"):
        from .json_text import MODELS
        return ("text",c.get("helpers"),c.get("transforms"),c.get("model") in MODELS,
                c.get("dialect"),c.get("nulls"))
    return None


def _side(ev,shared,attrs):
    # Never send an unrelated position through a different solver path.
    # One representative per group mirrors review_contract.evaluate.
    points = {}
    for i,(family,group) in enumerate(shared):
        for attr in attrs:
            for site in getattr(group,attr):
                key = family,site.file,site.span
                points.setdefault(key,{}).setdefault(i,[]).append(site)
    view = None
    for (_,file,(a,b)),requests in points.items():
        if len(requests)<2:
            continue
        if view is None:
            view = Inspector(ev)
        items = [Request(file,a,b,shared[i][1].fact,shared[i][1].options) for i in requests]
        # A batch lives for only this interval. Every requirement is still
        # validated independently before the private source result is used.
        decisions = view.decide_many(items)
        for sites,decision in zip(requests.values(),decisions,strict=True):
            if decision.answer is not None:
                for site in sites:
                    site.facts = decision.answer["facts"]


def prepare(groups,base,head):
    active = [(key,g) for g in groups if (g.old or g.new) and (key:=_family(g)) is not None]
    if len(active)<2:
        return
    counts = Counter(k for k,_ in active)
    shared = [(key,g) for key,g in active if counts[key]>1]
    if not shared:
        return
    if base is head:
        _side(base,shared,("old","new"))
    else:
        _side(base,shared,("old",))
        _side(head,shared,("new",))
