"""Compare finite observations on two revisions, reusing verified selector positions."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_json
from . import (atlas, branch_probe, case_ribbons_study as sql, native_ribbons_fixed_study as native,
               question_panel, ribbons_study as seven)
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "ribbon_pairs"
BASES = (seven, native, sql)
RAW = ("9aff51812688c17935f96d2667afc1b7976c6c522627ccbfc034175887ad0d32",
       "e79a006b51ad54e6d8a7e106cf1af31e819bde971ebe05921bd9ba29df33e07b",
       "4f1ef639985d3286cf4acd94f567640cb5196faa464a3345e2918e8f863cb500")
PAIRS = tuple((i, i) for i in range(6)) + ((0,1),(1,0),(2,3),(3,2))
LABELS = ((False,True),(True,False),(True,True),(False,False),None,None)


def _positions(module, expected):
    module.observations()
    root = module.ROOT
    rows = module.tasks()
    _check(expected == read(root/"checks.json")["raw"], "different prior")
    hits = branch_probe.load(root/"replies.json.gz", expected)["hits"]
    if module is sql:
        files = module.population(rows)
        _, found = sql.finite_positions.account(files, sql.RULES, hits)
        hits = {key:hits[file] for file,(key,_,_) in files.items()}
    else:
        _, found = question_panel.account(rows, hits)
    _check(found == rows.keys(), "missing prior position")
    for key,row in rows.items():
        yield int(key.rsplit("-",1)[1]), dict(row, extra=len(hits[key])-1)


def _expected(lang, a, b):
    if LABELS[a] is None or LABELS[b] is None:
        return None
    old, new = LABELS[a], LABELS[b]
    if lang == "sql":
        old = (old[0], old[1], old[0])
        new = (new[0], new[0], new[1])
    return sum(x != y for x,y in zip(old,new,strict=True))


def tasks():
    groups = defaultdict(dict)
    for module,expected in zip(BASES,RAW,strict=True):
        for i,row in _positions(module,expected):
            groups[row["language"],row["model"]][row["split"],i] = row
    pairs = {}
    for (lang,model),rows in groups.items():
        _check(len(rows)==12, "different inputs")
        for a,b in PAIRS:
            left, right = rows["calibration",a], rows["heldout",b]
            _check(left["source"] != right["source"] and left["options"]==right["options"]
                   and left["file"]==right["file"], "different roles")
            pairs[f"{lang}-{model}-{a}-{b}"] = dict(left=left, right=right, language=lang,
                    expected=_expected(lang,a,b), outside=left["extra"] + right["extra"])
    _check(len(pairs)==1100,"different pairs")
    return pairs


def register(rows):
    return dict(cases=atlas._hash(rows), script=digest(Path(__file__)), prior=list(RAW),
                manifests=[digest(m.ROOT/"checks.json") for m in BASES])


def _record(c):
    raw = c["source"].encode()
    def span(a,b):
        return dict(text=raw[a:b].decode(), range=dict(byteOffset=dict(start=a,end=b)))
    data = span(c["start"],c["end"])
    if c["language"]=="sql":
        return dict(data,file=c["file"],ruleId="ribbon-sql")
    return dict(data,file=c["file"],ruleId=question_panel.calls.label(c),
                metaVariables=dict(single=dict(X=span(c["argStart"],c["argEnd"]))))


def compare(pair, contract, times, kind):
    left,right = pair["left"],pair["right"]
    before,after = ({c["file"]:c["source"].encode()} for c in (left,right))
    capture = dict(whole_match=True) if pair["language"]=="sql" else dict(captures="X")
    original, revised = [_record(left)],[_record(right)]
    start = perf_counter_ns()
    report = review(before,after,revised,before_records=original,**capture,pair_by_context=True,
                    facts="input_influence",contract=contract,align_observations=True)
    mid = perf_counter_ns()
    page = context_json(report,queue="observation-change")
    end = perf_counter_ns()
    times[kind] += mid-start
    times[kind+"Page"] += end-mid
    brief = json.loads(page)
    _check(not brief["omitted"] and not report["sourceErrors"] and not report["mappingLimited"]
           and brief["queue"]["pending"] == report["summary"]["needsReview"] == len(report["items"])
           and brief["queue"]["selected"] == len(brief["items"]), "different review accounting")
    return dict(items=[dict(status=i["status"],delta=i["observationDelta"]) for i in report["items"]],
                queue=brief["queue"], pageBytes=len(page))


def score(pairs, data):
    _check(pairs.keys()==data.keys(), "missing or extra observations")
    totals = defaultdict(Counter)
    for key,pair in pairs.items():
        expected = pair["expected"]
        regular = expected is not None
        for mode in ("text","shape"):
            saved = data[key][mode]
            items, queue = saved["items"],saved["queue"]
            _check(1 <= len(items) <= 2 and queue["pending"]==len(items)
                   and 0 <= queue["selected"] <= queue["pending"]
                   and queue["deferred"]+queue["selected"]==queue["pending"],"unexpected pair size")
            keep = bool(queue["selected"])
            solved = len(items)==1 and items[0]["delta"].get("complete") is True
            count = Counter(pairs=1,outside=pair["outside"],pending=queue["pending"],selected=queue["selected"],
                            bytes=saved["pageBytes"],nonemptyBytes=saved["pageBytes"] if keep else 0,
                            unpaired=int(len(items)!=1))
            if regular:
                count[seven.panel.measure_study._matrix(expected>0,keep)] += 1
                count["unknown"] += int(not solved)
                if mode=="shape" and solved:
                    delta=items[0]["delta"]
                    n=3 if pair["language"]=="sql" else 2
                    exact = dict(complete=True, status="solved", comparison="changed" if expected else "equal",
                                 rows=n, same=n-expected, changed=expected, added=0, removed=0, excluded=0)
                    count["exact" if delta==exact else "wrong"] += 1
            else:
                count["guards"] += 1
                count["guardFailures"] += int(solved or queue["deferred"]!=0)
            totals[mode].update(count)
            totals[mode+"-"+pair["language"]].update(count)
    return dict(totals)


def capture(folder):
    pairs = tasks()
    times = Counter()
    packet = {}
    for key,pair in pairs.items():
        contract=pair["left"]["options"]
        base = (dict(model="sql-text",mask=1,nulls="possible") if pair["language"]=="sql"
                else dict(model="text",mask=1))
        packet[key] = dict(text=compare(pair,base,times,"text"), shape=compare(pair,contract,times,"shape"))
    scores = score(pairs,packet)
    folder.mkdir(parents=True,exist_ok=False)
    atlas._save(folder/"checks.json",dict(registration=register(pairs), engine=engine_digest(),timesNs=times,
                raw=branch_probe.save(folder/"replies.json.gz",packet),scores=atlas._hash(scores)))


def observations(root=ROOT):
    pairs = tasks()
    meta = read(root/"checks.json")
    _check(meta["registration"]==register(pairs),"different pairs")
    result = score(pairs,branch_probe.load(root/"replies.json.gz",meta["raw"]))
    _check(meta["scores"]==atlas._hash(result),"different pair grades")
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path)
    args=parser.parse_args()
    if args.capture:
        capture(args.capture)
    result=observations(args.capture or ROOT)
    print({k:dict(result[k]) for k in ("text","shape")})
