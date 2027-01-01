"""Measure the first paired argument question and subsequent fresh reports."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import subprocess
import sys

HERE = Path(__file__).parent
ROOT = HERE/"results"/"origin_startup"
LANES = {
    "integer": ("Paint.py", "def paint():\n    mark = 2 + 3\n    draw(mark)\n", "mark", "locals"),
    "text": ("Paint.py", 'def mark(x): return "dot-" + x\ndef paint(): draw(mark("map"))\n',
             'mark("map")', "text"),
    "builder": ("Paint.java", 'class Paint {static void paint(){StringBuilder b=new StringBuilder("dot");'
                'StringBuilder a=b; a.append("map"); draw(b.toString());}}', "b.toString()", "text"),
}

_SAMPLE = r'''
from hashlib import sha256
import json,sys
from time import perf_counter_ns
from jstring.review import review
from jstring.review_context import context_json

lane, file, src, arg, mode = json.loads(sys.argv[1])
start=src.index("draw(")
def field(i,s):
    return dict(text=s,range=dict(byteOffset=dict(start=i,end=i+len(s))))
record = dict(file=file,ruleId="caption",**field(start,"draw("+arg+")"),
              metaVariables=dict(single={"X":field(start+5,arg)}))
sources={file:src.encode()}
opts=dict(boundary="snapshot",selection="argument",returns=mode,
          resolution="direct-names",callerIndex="by-name",agreement="expressions")
if lane=="builder":
    opts["storage"]="accumulators"

def work():
    p=review(sources,sources,[record],before_records=[record],captures="X",
             facts="argument_sources",contract=opts)
    return p,context_json(p,queue="argument-agreement")

loaded=set(sys.modules)
start=perf_counter_ns()
report,page=work()
first=perf_counter_ns()-start
added=sorted(m for m in set(sys.modules)-loaded if m.startswith("jstring."))
if json.loads(page)["queue"]["deferred"]!=1:
    raise ValueError("incorrect outcome")
elapsed=0
for _ in range(64):
    start=perf_counter_ns()
    result=work()
    elapsed+=perf_counter_ns()-start
    if result!=(report,page):
        raise ValueError("changed answered graph")
from evaluation.cwe.replay import engine_digest
h=sha256(json.dumps(report,sort_keys=True,separators=(",",":")).encode()+page).hexdigest()
print(json.dumps(dict(first=first,warm=elapsed//64,modules=added,engine=engine_digest(),answer=h)))
'''


def run(old, new):
    results = {lane:{"old":[],"new":[]} for lane in LANES}
    for order in (("old","new"),("new","old"),("old","new")):
        for lane, case in LANES.items():
            for name in order:
                raw = subprocess.check_output([sys.executable,"-B","-c",_SAMPLE,json.dumps([lane,*case])],
                                              cwd=old if name=="old" else new,timeout=60)
                results[lane][name].append(json.loads(raw))
    return dict(script=sha256(Path(__file__).read_bytes()).hexdigest(), rows=results)


def observations(root=ROOT):
    result, answers, engines, imports = {}, {}, {}, {}
    for platform in ("linux","windows"):
        info = json.loads((root/(platform+".json")).read_bytes())
        if info["script"]!=sha256(Path(__file__).read_bytes()).hexdigest() or info["rows"].keys()!=LANES.keys():
            raise ValueError("changed workload")
        out = result[platform] = {}
        for lane,groups in info["rows"].items():
            out[lane]={}
            if set(groups)!={"old","new"}:
                raise ValueError("missing comparison")
            for side, rows in groups.items():
                if len(rows)!=3:
                    raise ValueError("incomplete repetitions")
                for r in rows:
                    if (answers.setdefault(lane,r["answer"])!=r["answer"]
                            or engines.setdefault(side,r["engine"])!=r["engine"]
                            or imports.setdefault((side,lane),r["modules"])!=r["modules"]
                            or not all(type(r[k]) is int and r[k]>0 for k in ("first","warm"))):
                        raise ValueError("inconsistent comparison")
                out[lane][side]=dict(first=median(r["first"] for r in rows),
                                     warm=median(r["warm"] for r in rows), modules=len(rows[0]["modules"]))
    if engines["old"]==engines["new"]:
        raise ValueError("same engines")
    return result


if __name__=="__main__":
    if len(sys.argv)==3:
        print(json.dumps(run(Path(sys.argv[1]),Path(sys.argv[2])),sort_keys=True))
    else:
        print(observations())
