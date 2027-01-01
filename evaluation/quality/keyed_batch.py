"""Fresh inspectors for 20 independent positions on one drawing page."""
from jstring import Inspector,Request
from .replay import _check,_json
from .scaling import HERE
from .timed_batch import Batch

ROOT = HERE/"results"/"keyed_batch"
COUNT = 20


def workload(lang,entry,shared):
    java = lang=="java"
    path = "Sketch.java" if java else "board.py"
    source = "class Sketch {\n" if java else ""
    queries = []
    def function(name,statements,options):
        nonlocal source
        source += f"    static void {name}(int x,int y) {{\n" if java else f"def {name}(x,y):\n"
        for text in statements:
            source += "        " if java else "    "
            start = len(source)
            source += text
            if text.startswith("mark("):
                queries.append(Request(path,start,len(source),"handle_state",options))
            source += ";\n" if java else "\n"
        source += "    }\n" if java else "\n"

    for i in range(1 if shared else COUNT):
        owner = "brush"+str(i)
        options = dict(model="keyed",branches="zero-tests",use="mark",allowed=2,
                       transitions={"verify":[1,1],"revoke":[0,0]})
        if entry:
            options.update(entry="paint"+str(i))
        statements = []
        for j in (range(COUNT) if shared else (i,)):
            statements.extend(["revoke(y)" if j%2 else "verify(x)","mark(x)"])
        function(owner,statements,options)
        if entry:
            function(options["entry"],[owner+"(x,y)",owner+"(y,x)"],options)
    if java:
        source += "}\n"
    def run():
        answers = Inspector({path:source}).decide_many(queries)
        _check(len(answers)==COUNT and all(r.reason.value=="solved" for r in answers),"unsolved batch")
        return [r.to_dict() for r in answers]
    return dict(source=source,file=path,requests=[(q.start,q.end,q.contract) for q in queries]),run


def workloads():
    return {f"{lang}-{mode}-{shape}":workload(lang,mode=="entry",shape=="same")
            for lang in ("java","python") for mode in ("local","entry") for shape in ("same","apart")}


trial = Batch(ROOT,workloads,(__file__,))
collect,observations = trial.collect,trial.observations

if __name__=="__main__":
    print(observations())
