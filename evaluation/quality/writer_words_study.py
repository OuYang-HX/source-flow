"""Keep the frozen ribbon language, substituting a forwarding writer for each append."""
from . import caption_write_sources as writers, stored_words_study as stored
from .paired_sites import Pair
from .replay import _check, _json
from .scaling import HERE

ROOT = HERE/"results"/"writer_words"


def transform(c):
    lang = c["language"]
    src = c["source"]
    helper,_,_ = writers.render(lang,[])
    prefix = {"java":"static void ","python":"def "}.get(lang,"function ")
    i = helper.index(prefix+"put(")
    j = helper.index(prefix+"both(")
    # Use a nested writer with exactly one append, maintaining order/multiplicity.
    code = helper[i:j]
    lines = [s for s in code.splitlines() if '"前"' not in s and '"后"' not in s]
    where = src.index(prefix+"draw(")
    src = src[:where]+"\n".join(lines)+"\n"+src[where:]
    for name in ("pad","saved"):
        for method in ("push","append"):
            src = src.replace(f"{name}.{method}(",f"wrap({name}, ")
    _check("wrap(" in src,"missing writer")
    target = c["source"].encode()[c["start"]:c["end"]]
    start = src.encode().rindex(target)
    return dict(c,source=src,start=start,end=start+len(target),
                options=dict(c["options"],storage="accumulators"))


def groups():
    data = {k:[transform(c) for c in rows if c["language"]!="go"] for k,rows in stored.groups().items()}
    for rows in data.values():
        _check(len(rows)==len({(c["language"],c["source"]) for c in rows})==144,"changed inputs")
    return data


def witness(c,f):
    join, = [r for r in f["nodes"] if r["kind"]=="text-join"]
    steps = [e for e in join["storageEvents"] if e["action"]=="writer"]
    return (stored.witness(c,f) and f.get("writes")=="local" and len(steps)>=len(c["pieces"])
            and all(len(e["path"])==2 for e in steps))


pair = Pair(groups=groups,options=dict(writes="local"),queue=stored.base.QUEUE,label=stored.base.calls.label,
            witness=witness,root=ROOT,sources=(__file__,writers.__file__,stored.__file__,stored.base.__file__))
collect,observations = pair.collect,pair.observations

if __name__=="__main__":
    print(observations())
