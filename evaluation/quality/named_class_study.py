"""Differential replay for ordinary and namespace-bound class declarations."""
from . import class_chart_study as metric, named_class_cards as deck, paired_sites, virtual_class_study as policy
from .replay import _check, _json
from .scaling import HERE

ROOT = HERE/"results"/"named_class"


def groups():
    result = dict(metrics=list(metric.tasks().values()),members=list(policy.tasks().values()))
    for split,cards in deck.cards().items():
        rows = []
        for key,expected,selection,source in cards:
            _check(source.isascii() and source.count(selection)==1 and expected in ("present","absent","unknown"),
                   "ambiguous exercise")
            start = source.index(selection)
            rows.append(dict(id=key,file="Page.cpp",source=source,start=start,end=start+len(selection),
                             language="cpp",model="destructorAccess",options=dict(model="destructorAccess"),
                             fact="class_hierarchy",expected=expected,
                             group="protection" if expected=="unknown" else "regular"))
        _check(len(rows)==9, "incomplete set")
        result[split] = rows
    _check(len({c["source"] for split in deck.cards() for c in result[split]})==18,"duplicate exercise")
    return result


def witness(c,f):
    if c["model"] in metric.MODELS:
        return metric._witness(c,f)
    if c["model"] in policy.MODELS:
        return policy._witness(c,f)
    return (f["model"]=="destructorAccess" and f["site"]["byteOffset"]==dict(start=c["start"],end=c["end"])
            and f["diagnostic"] in ("private","protected-virtual","public-nonvirtual","none")
            and (f["diagnostic"]!="none")==(c["expected"]=="present"))


trial = paired_sites.Pair(groups=groups,options={},queue="class-hierarchy",label=lambda c:"class-decl",
                          witness=witness,root=ROOT,sources=(__file__,deck.__file__,policy.__file__,
                          policy.deck.__file__,metric.__file__,metric.deck.__file__))
collect,observations = trial.collect,trial.observations
