"""Replay blinded Java alias observations, with a disjoint family holdout."""
import argparse
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector,Request
from evaluation.cwe.replay import engine_digest
from . import atlas,local_identity,pair_canvas,pointer_bench,qilin_source as source
from .replay import _check,_json
from .scaling import HERE,digest,read

ROOT = HERE/"results"/"qilin_source"
INVENTORY = "c92b72b181694747069fa6a5bdcf57c9900956cf03e56e4835c8e0d01cb3ee0c"
HITS = "b1dd701d39b41b0e286b4fe4dc8fe4533654a027476afe2929515da66a3a2f62"
BASE = ("aliases","identities","combined")
OPTIONS = dict(scope="arguments",entry="main",observer="Assert.observeQ")
POS = {"must":"alias","may":"alias","distinct":"distinct","unknown":"unknown"}


def frozen():
    inv,hits = read(ROOT/"inventory.json"),read(ROOT/"hits.json")
    _check(atlas._hash(inv)==INVENTORY and atlas._hash(hits)==HITS
           and (ROOT/"positions.yml").read_bytes()==source.finite_positions.render(source.RULES),
           "changed public inventory")
    return inv,hits


def load(directory,fresh=False):
    files,cases,population = source.inputs(directory)
    inv,hits = frozen()
    if fresh:
        _check(hits==source.finite_positions.collect(population,source.RULES),"different ast-grep positions")
    _check(inv==source.inventory(files,cases,population,hits),"changed exercise or answers")
    return files,cases


def register():
    paths = [Path(__file__),*(Path(m.__file__) for m in
             (source,pair_canvas,pointer_bench,local_identity,source.finite_positions))]
    return dict(scripts={p.name:digest(p) for p in paths},inventory=INVENTORY,hits=HITS,
                teaching=atlas._hash(pair_canvas.cards()),options=OPTIONS)


def _one(answer):
    _check(answer not in ("error",),"inconsistent prior relation")
    return answer if answer in ("alias","distinct") else "unknown"


def _old(view,file,span,names):
    if not names or names[0]==names[1]:
        return dict.fromkeys(BASE,"unknown")
    a,b = (view.at(file,*span,facts=key)["facts"][key] for key in BASE[:2])
    left = _one(pointer_bench.compare(a,*names)[0])
    right = _one(local_identity.prediction(b,*names))
    return dict(aliases=left,identities=right,combined=local_identity.combine(left,right))


def _new(view,file,span,options):
    d = view.decide(Request(file,*span,"object_paths",options))
    _check(d.answer and d.reason.value in ("solved","unsupported","exhausted"),"invalid pair query")
    fact = d.answer["facts"]["object_paths"]
    relation = fact["relation"]
    _check(relation in POS and (relation!="unknown")==fact["complete"],"partial alias answer")
    result = dict(relation=relation,reason=d.reason.value,receipt=atlas._hash(fact))
    if fact["complete"]:
        _check(fact["observations"] and fact["point"]=="arguments" and fact["assumptions"]
               and fact["byteOffset"]==dict(start=span[0],end=span[1]),"invalid pair observation")
        pairs = [(x["left"],x["right"]) for x in fact["observations"]]
        _check(all(type(k) is int and 0<=k<len(fact["allocations"]) for p in pairs for k in p),
               "unknown objects at solved visit")
        same = {a==b for a,b in pairs}
        _check(relation==("may" if len(same)==2 else "must" if True in same else "distinct"),"wrong pair reduction")
        result["visits"] = len(pairs)
    else:
        _check(fact["reasons"],"unexplained unknown")
    return result,fact.get("reasons",[])


def lessons():
    from tree_sitter import Parser,Language
    import tree_sitter_java
    parser = Parser(Language(tree_sitter_java.language()))
    observed = {}
    for split,items in pair_canvas.cards().items():
        _check(Counter(k for _,k,_ in items)==dict(must=3,distinct=3,may=2,unknown=2),"changed canvas split")
        for name,expected,text in items:
            root = parser.parse(text.encode()).root_node
            _check(not root.has_error,"invalid Java exercise")
            node, = [n for n in pointer_bench.walk(root) if n.type=="method_invocation"
                     and n.child_by_field_name("name").text==b"show"]
            result,why = _new(Inspector({"Sketch.java":text}),"Sketch.java",node.byte_range,
                              dict(scope="arguments",entry="paint",observer="show"))
            observed[split+"/"+name] = dict(expected=expected,result=result)
    _check(len(observed)==20,"duplicate exercise")
    return observed


def capture(directory,*,phase="calibration",fresh=False,candidate=True,diagnostics=False):
    _check(phase in ("calibration","all") and not (phase=="all" and diagnostics),"invalid cohort")
    files,cases = load(directory,fresh)
    inv,_ = frozen()
    received,issues = {},Counter()
    times = Counter()
    for key in ("baseline","candidate") if candidate else ("baseline",):
        start = perf_counter_ns()
        for file,data in sorted(files.items()):
            if file==source.HELPER or phase!="all" and source.split(file)!=phase:
                continue
            view = Inspector({file:data,source.HELPER:files[source.HELPER]})
            for k,c in cases.items():
                if c["file"]!=file:
                    continue
                row = received.setdefault(k,{})
                if not inv["cases"][k]["located"]:
                    row[key] = None
                elif key=="baseline":
                    row[key] = _old(view,file,c["span"],c["names"])
                else:
                    answer,why = _new(view,file,c["span"],OPTIONS)
                    row[key] = answer
                    if diagnostics and why:
                        issues[why[0][:90]] += 1
        times[key] = perf_counter_ns()-start
    if diagnostics:
        print(issues.most_common(12))
    return dict(registration=register(),engine=engine_digest(),phase=phase,answers=received,timesNs=times,
                lessons=lessons() if candidate else {})


def score(packet,*,candidate=True):
    _check(packet["registration"]==register(),"changed registration")
    inv,_ = frozen()
    cohort = packet["phase"]
    rows = {k:r for k,r in inv["cases"].items() if cohort in ("all",r["split"])}
    _check(rows and rows.keys()==packet["answers"].keys(),"changed denominator")
    out = {}
    for k,r in rows.items():
        item = packet["answers"][k]
        group = out.setdefault(r["split"],{})
        values = dict(item["baseline"] or dict.fromkeys(BASE,"unknown"))
        _check(values.keys()==set(BASE) and values["combined"]==local_identity.combine(
            values["aliases"],values["identities"]),"wrong prior reconciliation")
        if candidate:
            values["observed"] = POS[item["candidate"]["relation"]] if r["located"] else "unknown"
        shape = "identifiers" if r["shape"]==["identifier","identifier"] else "expressions"
        expected = r["expected"]
        for name,value in values.items():
            _check(value in ("alias","distinct","unknown"),"invalid public decision")
            group.setdefault(name,Counter())[expected+"-"+value] += 1
            group.setdefault(shape+"/"+name,Counter())[expected+"-"+value] += 1
        if candidate:
            old,new = values["combined"],values["observed"]
            delta = group.setdefault("changes",Counter())
            delta.update(gained=int(old=="unknown" and new==expected),lost=int(old==expected and new!=expected),
                         corrected=int(old not in ("unknown",expected) and new==expected),
                         introduced=int(new not in ("unknown",expected) and old in ("unknown",expected)))
    if candidate:
        labels = {s+"/"+name:label for s,items in pair_canvas.cards().items() for name,label,_ in items}
        _check(labels.keys()==packet["lessons"].keys(),"missing drawing")
        out["lessons"] = Counter(labels[k]+"-"+r["result"]["relation"] for k,r in packet["lessons"].items())
    return out


def brief(stats):
    return {split:{name:dict(counts) for name,counts in groups.items() if name in ("combined","observed","changes")}
            if split!="lessons" else dict(groups) for split,groups in stats.items()}


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("--include-heldout",action="store_true")
    p.add_argument("--fresh",action="store_true")
    args = p.parse_args()
    data = capture(args.source,phase="all" if args.include_heldout else "calibration",fresh=args.fresh)
    print(_json(score(data)).decode())
