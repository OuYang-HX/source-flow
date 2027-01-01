"""Independent same-entry and isolated-entry workloads for Java pairs."""
from jstring import Inspector, Request

from .replay import _check, _json
from .scaling import HERE
from .timed_batch import Batch

ROOT = HERE/"results"/"visit_batch"
COUNT = 16


def workload(shared):
    path, items = "Page.java", []
    source = ("class Page {\n"
              "    static Object dot() { return new Object(); }\n"
              "    static Object pick(boolean flag, Object a, Object b) { return flag ? a : b; }\n")
    for i in range(1 if shared else COUNT):
        entry = f"paint{i}"
        options = dict(scope="arguments",entry=entry,observer="show")
        source += (f"    static void {entry}(boolean flag) {{\n"
                   "        Object a = dot(), b = dot(), c = pick(flag,a,b);\n")
        for j in (range(COUNT) if shared else [i]):
            source += "        "
            start = len(source)
            source += ["show(a,a)", "show(a,b)", "show(b,c)", "show(c,a)"][j%4]
            items.append(Request(path,start,len(source),"object_paths",options))
            source += ";\n"
        source += "    }\n"
    source += "}\n"

    def run():
        answers = Inspector({path:source}).decide_many(items)
        _check(len(answers)==COUNT and all(r.reason.value=="solved" and
               r.answer["facts"]["object_paths"]["relation"]==("must","distinct","may","may")[i%4]
               for i,r in enumerate(answers)), "unproved visit batch")
        return [r.to_dict() for r in answers]

    return dict(file=path,source=source,requests=[(q.start,q.end,q.contract) for q in items]),run


def workloads():
    return {shape:workload(shape=="same") for shape in ("same","apart")}


trial = Batch(ROOT,workloads,(__file__,))
collect,observations = trial.collect,trial.observations

if __name__=="__main__":
    print(observations())
