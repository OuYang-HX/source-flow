"""One batch of ordinary PR decisions compared with independent rule invocations."""
from collections import Counter
from statistics import median
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from . import atlas, mixed_review_cases as panel
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"mixed_review"


def independent(case):
    before,after,old,head,plan = case
    groups = []
    for name,rule in plan.items():
        def select(rows):
            return [r for r in rows if r["ruleId"]==name]
        report = review(before,after,select(head),before_records=select(old),facts=rule["fact"],
                        captures=rule.get("capture"),whole_match=rule.get("match",False),
                        contract=rule.get("contract"))
        groups.append(dict(rules=[name],report=report))
    return dict(groups=groups)


def together(case):
    from jstring.review_plan import review_rules
    before,after,old,head,plan = case
    return review_rules(before,after,head,before_records=old,plan=plan)


def signature(result,case):
    """Hash all per-rule records in their original order, including diagnostic evidence."""
    plan = case[-1]
    rules = {}
    counts = Counter()
    for group in result["groups"]:
        report = group["report"]
        _check(not report["mappingLimited"] and not report["sourceErrors"],"partial review")
        counts.update(report["summary"]["byStatus"])
        for name in group["rules"]:
            _check(name not in rules and report["analyses"]==[plan[name]["fact"]],"duplicate or wrong fact")
            rules[name] = [i for i in report["items"] if i["ruleId"]==name]
        _check(all(i["ruleId"] in group["rules"] for i in report["items"]),"wrong group")
    _check(rules.keys()==plan.keys() and all(rules.values()),"missing rules")
    for i,side in ((2,"before"),(3,"after")):
        _check(Counter(r["ruleId"] for r in case[i])==
               Counter(k for k,items in rules.items() for it in items if side in it),"missing record")
    return dict(items=atlas._hash(rules),byStatus=dict(counts))


def collect(repeats=3):
    _check(type(repeats) is int and 1<=repeats<=9,"bad repeat count")
    results = {}
    for name,case in panel.cases().items():
        before,after,old,head,plan = case
        data = dict(files=len(before.keys()|after.keys()),rules=len(plan),records=len(old)+len(head))
        methods = {"serial":independent,"batch":together}
        times = {k:[] for k in methods}
        baseline = None
        for i in range(repeats+1):
            for key in (reversed(methods) if i%2 else methods):
                start = perf_counter_ns()
                report = methods[key](case)
                duration = perf_counter_ns()-start
                if i:
                    times[key].append(duration)
                proof = signature(report,case)
                if baseline is None:
                    baseline = proof
                _check(proof==baseline,"batch changed one or more review answers")
                if key=="batch":
                    data["groups"] = len(report["groups"])
                del report
        results[name] = dict(data,**baseline,timesNs=times)
    return dict(engine=engine_digest(),inputs=digest(HERE/"mixed_review_cases.py"),
                script=digest(HERE/"mixed_review_study.py"),results=results)


def summary(data):
    return {name:{key:round(median(values)/1e6,2) for key,values in r["timesNs"].items()}
            for name,r in data["results"].items()}


if __name__=="__main__":
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path)
    args = parser.parse_args()
    if args.capture:
        data = collect()
        with args.capture.open("xb") as f:
            f.write(_json(data))
        print(summary(data))
    else:
        for os in ("linux","windows"):
            print(os,summary(read(ROOT/(os+".json"))))
