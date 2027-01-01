"""Cold parse and incremental declaration work, without timing test assertions."""
from statistics import median
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from .replay import _check, _json


def workload(extra):
    base = "package art; public class Canvas { public void paint(boolean x) {} }"
    sources = {"art/Canvas.java":base}
    items = []
    for i in range(24):
        path = f"ui/Panel{i}.java"
        header = "package ui; import art.Canvas; "
        call = "super.paint(x);" if i%2 else "if(x) super.paint(!x);"
        text = f"class Panel{i} extends Canvas {{ public void paint(boolean x) {{ {call} }} }}"
        sources[path] = header+text
        items.append(Request(path,len(header),len(header+text),"class_hierarchy",
                     dict(base="art.Canvas",method="paint",arity=1,model="parentCall")))
    for i in range(extra):
        code = "".join(f"int level{k}() {{return {k};}}" for k in range(20))
        sources[f"unused/Color{i}.java"] = "package unused; class Color"+str(i)+" {"+code+"}"
    return sources,items


def collect():
    sizes = []
    for extra in (0,100,1000):
        sources,items = workload(extra)
        samples = []
        for _ in range(3):
            t = perf_counter_ns()
            view = Inspector(sources)
            a = perf_counter_ns()
            first = view.decide_many(items)
            b = perf_counter_ns()
            second = view.decide_many(items)
            c = perf_counter_ns()
            samples.append([a-t,b-a,c-b])
            _check([r.to_dict() for r in first]==[r.to_dict() for r in second],"unstable evidence")
            _check([r.answer["facts"]["class_hierarchy"]["hook"]["missing"] for r in first]
                   ==[[0],[]]*12,"unrelated changes affect the answer")
            del view,first,second
        sizes.append(dict(files=len(sources),bytes=sum(len(s) for s in sources.values()),
                          medianNs=list(map(median,zip(*samples))),samplesNs=samples))
    return dict(engine=engine_digest(),sizes=sizes)


if __name__=="__main__":
    print(_json(collect()).decode())
