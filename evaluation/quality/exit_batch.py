"""Compare per-site and shared exception decisions on the same complete file."""
import json
from . import escape_sources
from .replay import _check
from .timed_batch import Batch
from jstring import Inspector, Request

OPTIONS = dict(model="exception-escape",branches="zero-tests")
COUNT = 12


def task(ext,lang,shared):
    path = "Paint."+ext
    calls = [("catch",["leaf pq"],["return"] if i==COUNT-2 else []) for i in range(COUNT-1)]
    # Each site has a distinct range. Keep all sites reachable for at least one row.
    source,_,_ = escape_sources.render(lang,calls+["focus"],["leaf pq"],[("q0",["throw"],[])])
    raw = source.encode()
    cursor = raw.rindex(b"draw(")
    requests = []
    for i in range(COUNT):
        call = b"blend(p, q)" if i==COUNT-1 else b"nib(p, q)"
        start = raw.index(call,cursor)
        cursor = start+len(call)
        requests.append(Request(path,start,cursor,"call_contexts",OPTIONS))

    def solve():
        view = Inspector({path:raw})
        rows = view.decide_many(requests) if shared else [view.decide(r) for r in requests]
        _check(all(row.reason.value=="solved" for row in rows),"incomplete exception batch")
        return [r.to_dict() for r in rows]

    return dict(file=path,source=source,sites=[[r.start,r.end] for r in requests],options=OPTIONS),solve


def workloads():
    return {lang+"-"+("batch" if shared else "single"):task(ext,lang,shared)
            for lang,ext in (("python","py"),("javascript","js"),("java","java"),("cpp","cpp"))
            for shared in (False,True)}


def collect():
    result = Batch(None,workloads,(__file__,escape_sources.__file__)).collect()
    answers = result["answers"]
    for k,value in answers.items():
        _check(answers[k.replace("-batch","-single")]==value,"batch changed decision")
    return result


if __name__=="__main__":
    print(json.dumps(collect(),sort_keys=True))
