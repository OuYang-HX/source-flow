"""Pair unique one-leaf edits in two inert drawings. Every pair stays pending."""
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from . import (atlas, call_observations, finite_positions as positions, helper_local_cases,
               sketch_anchor_cards)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"sketch_anchor"
EXT = dict(helper_local_cases._EXTENSIONS,sql="sql")
RULES = dict(call_observations.RULES,**{"call-sql":"invocation"})


def render(lang,rows,edited):
    ext = EXT[lang]
    fmt = {"java":"String {}","go":"{} string","python":"{}: str","javascript":"{}",
           "c":"const char *{}","cpp":"const char *{}","rust":"{}: &str"}.get(lang,"{}: string")
    params = ", ".join(fmt.format(k) for k in "abcd")
    lines = []
    if edited:
        lines.append({"python":"# 纸","sql":"-- 纸"}.get(lang,"// 纸"))
    if lang=="sql":
        lines.append("SELECT")
    else:
        prefix = {"python":"def ","java":"class Sketch {\nstatic void ","go":"package sketch\nfunc ",
                  "c":"void ","cpp":"void ","rust":"fn "}.get(lang,"function ")
        end = ":" if lang=="python" else " {"
        lines.append(prefix+"paint("+params+")"+end)
    quote = "'" if lang=="sql" else '"'
    names = []
    for i,(callee,sym,label) in enumerate(rows):
        text = callee+"("+sym+", "+quote+label+quote+")"
        end = "" if lang in ("python","go") else ";" if lang!="sql" else "," if i+1<len(rows) else ""
        names.append(text)
        lines.append("    "+text+end)
    if lang=="sql":
        lines.append("FROM paper;")
    elif lang!="python":
        lines.append("}")
        if lang=="java":
            lines.append("}")
    source = "\n".join(lines)+"\n"
    raw,at,spans = source.encode(),0,[]
    for name in names:
        start = raw.index(name.encode(),at)
        at = start+len(name.encode())
        spans.append(["call-"+ext,start,at])
    return source,spans


def tasks():
    cases,pop = {},{}
    for split,deck in sketch_anchor_cards.cards().items():
        for name,old,new,links in deck:
            _check(not set(old)&set(new),"unchanged hit")
            ids = [[(f,label) for f,_,label in rows] for rows in (old,new)]
            check = {(i,ids[1].index(k)) for i,k in enumerate(ids[0]) if ids[0].count(k)==ids[1].count(k)==1}
            _check(len(check)==len(links) and set(links)==check,"different hand links")
            for lang,ext in EXT.items():
                key = f"{split}-{name}-{lang}"
                pair = []
                for side,rows in enumerate((old,new)):
                    file = f"Page{len(pop)}.{ext}"
                    pop[file] = (key+str(side),*render(lang,rows,side))
                    pair.append(file)
                cases[key] = dict(pair=pair,links=links,language=lang,split=split)
    _check(len(cases)==176 and len(pop)==352,"missing paired drawings")
    return cases,pop


def _measure(cases,pop,hits,enabled):
    rows,elapsed = {},0
    for key,c in cases.items():
        records,sources = [],[]
        path = "Sketch."+EXT[c["language"]]
        for name in c["pair"]:
            raw = pop[name][1].encode()
            sources.append({path:raw})
            records.append([dict(file=path,ruleId=rule,text=raw[a:b].decode(),
                                  range=dict(byteOffset=dict(start=a,end=b))) for rule,a,b in hits[name]])
        start = perf_counter_ns()
        r = review(*sources,records[1],before_records=records[0],whole_match=True,
                   facts="syntax",pair_by_context=True,**({"pair_by_anchor":True} if enabled else {}))
        elapsed += perf_counter_ns()-start
        _check(not r["sourceErrors"] and not r["mappingLimited"],"incomplete source view")
        def pos(side,it):
            if side not in it:
                return -1
            start = it[side]["byteOffset"]["start"]
            return next(i for i,p in enumerate(records[int(side=="after")])
                        if p["range"]["byteOffset"]["start"]==start)
        rows[key] = [[pos("before",i),pos("after",i),i["status"],i["needsReview"],
                      "structural-anchor" in i["reasons"]] for i in r["items"]]
    return dict(rows=rows,timeNs=elapsed)


def score(data):
    cases,pop = tasks()
    _check(data["inventory"]==positions.inventory(pop,RULES)
           and data["inputs"]==atlas._hash(cases) and data["script"]==digest(Path(__file__)),
           "input or grading drift")
    hits = data["hits"]
    index,_ = positions.account(pop,RULES,hits)
    _check(all(hits[n]==r[2] for n,r in pop.items()),"unaccounted call")
    result = {"scan":index["totals"]}
    for mode in ("prior","anchor"):
        answers = data[mode]["rows"]
        _check(answers.keys()==cases.keys(),"missing paired result")
        groups = {k:Counter() for k in ("calibration","heldout")}
        for key,c in cases.items():
            items = answers[key]
            for i,name in enumerate(c["pair"]):
                _check(sorted(row[i] for row in items if row[i]>=0)==list(range(len(hits[name]))),
                       "missing or multiply counted side")
            expected = set(c["links"])
            found = {(a,b) for a,b,*_ in items if a>=0 and b>=0}
            groups[c["split"]].update(cases=1,items=len(items),expected=len(expected),correct=len(found&expected),
                wrong=len(found-expected),missing=len(expected-found),protections=int(not expected),
                guardFailures=int(not expected and bool(found)),
                deferred=sum(flag is not True for _,_,_,flag,_ in items),
                badStatus=sum(anchored and (a<0 or b<0 or status!="changed") for a,b,status,_,anchored in items))
        result[mode] = groups
    return result


def collect():
    cases,pop = tasks()
    hits = positions.collect(pop,RULES)
    data = dict(hits=hits,engine=engine_digest(),inventory=positions.inventory(pop,RULES),
                inputs=atlas._hash(cases),script=digest(Path(__file__)))
    for mode in ("prior","anchor"):
        data[mode] = _measure(cases,pop,hits,mode=="anchor")
    return data


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path)
    args = parser.parse_args()
    if args.capture:
        data = collect()
        args.capture.mkdir(exist_ok=False)
        (args.capture/"checks.json").write_bytes(_json(data))
        (args.capture/"positions.yml").write_bytes(positions.render(RULES))
    else:
        data = read(ROOT/"checks.json")
    print(_json(score(data)).decode())
