"""Fixed multi-selection workload, both concentrated and disjoint method owners."""
from jstring import Inspector, Request
from .replay import _check, _json
from .scaling import HERE
from .timed_batch import Batch

ROOT = HERE/"results"/"entry_batch"
COUNT = 36


def workload(lang,model,together):
    java = lang=="java"
    path = "Page.java" if java else "page.py"
    options = dict(model=model,entry="paint")
    if java:
        options.update(receiver="exact")
    if model=="entry-use":
        options.update(ownerType="java.lang.Math",operation="abs")
    roles = [("mark",["return"],True)]
    top = []
    for i in range(1 if together else COUNT):
        suffix = str(i)
        rows = list(range(COUNT)) if together else [i]
        call = "Math.abs" if model=="entry-use" else "mark"
        roles.append(("finish"+suffix,[f"{call}({k})" for k in rows],False))
        prior = "finish"+suffix
        for name in ("inner","middle","outer"):
            roles.append((name+suffix,[prior+"()"],False))
            prior = name+suffix
        top.append(prior+"()")
    roles.append(("paint",top,False))

    source = "class Page {\n" if java else ""
    items = []
    for name,body,arg in roles:
        if java:
            source += "    void "+name+"("+("int i" if arg else "")+") {\n"
        else:
            source += "def "+name+"("+("i" if arg else "")+"):\n"
        for line in body:
            source += "        " if java else "    "
            start = len(source)
            source += line
            if name.startswith("finish"):
                items.append(Request(path,start,len(source),"call_contexts",options))
            source += ";\n" if java else "\n"
        source += "    }\n" if java else "\n"
    if java:
        source += "}\n"

    def run():
        results = Inspector({path:source}).decide_many(items)
        _check(len(results)==COUNT and all(r.reason.value=="solved" and
               r.answer["facts"]["call_contexts"]["comparison"]=="present" for r in results),
               "incomplete entry batch")
        return [r.to_dict() for r in results]

    return dict(file=path,text=source,options=options,spans=[(q.start,q.end) for q in items]),run


def workloads():
    return {f"{lang}-{model}-"+("same" if together else "apart"):workload(lang,model,together)
            for lang,model in (("java","entry-use"),("java","entry"),("python","entry"))
            for together in (True,False)}


trial = Batch(ROOT,workloads,(__file__,))
collect,observations = trial.collect,trial.observations

if __name__=="__main__":
    print(observations())
