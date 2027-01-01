"""Compare the same ordered external assertions and direct classroom results."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from jstring.review import review
from jstring.review_queue import select
from . import ink_shape_study as studio, shape_public as suite
from .replay import _check, _json
from .scaling import digest, read

BASE = studio.ROOT/"public.json"


def compare(old,new,ext):
    for field in ("content","license","commit","adapter"):
        _check(old[field]==new[field],"different test definition")
    _check(old["families"].keys()==new["families"].keys(),"changed family")
    for src in (old,new):
        _check(suite.score(src,ext)==src["scores"][ext],"changed score")
    counts = Counter()
    for key,a in old["families"].items():
        b = new["families"][key]
        _check(a["valid"]==b["valid"],"different labels")
        for truth,prev,vote,kept,sent in zip(a["valid"],a[ext]["votes"],b[ext]["votes"],
                                            a[ext]["sent"],b[ext]["sent"],strict=True):
            correct = "A" if truth=="1" else "P"
            counts["changed"] += prev!=vote
            counts["gained"] += prev!=correct and vote==correct
            counts["lost"] += prev==correct and vote!=correct
            counts["newWrong"] += prev!=vote and vote in "AP" and vote!=correct
            counts["newMiss"] += truth=="0" and kept=="1" and sent=="0"
            counts["newFalsePositive"] += truth=="1" and kept=="0" and sent=="1"
            counts["lostUnknown"] += vote in "UE" and sent=="0"
    return dict(counts)


def classroom():
    # Reuse registered, exact whole-call positions. Locator timing is excluded.
    rows = studio.tasks()
    votes = []
    start = perf_counter_ns()
    for c in rows.values():
        name,source = c["file"],c["source"].encode()
        a,b = c["start"],c["end"]
        hit = dict(file=name,ruleId="call-"+name.split(".")[-1],text=source[a:b].decode(),
                   range=dict(byteOffset=dict(start=a,end=b)))
        report = review(None,{name:source},[hit],whole_match=True,facts=c["fact"],contract=c["options"])
        fact = report["items"][0]["after"]["facts"][c["fact"]]
        sent = bool(select(report,studio.QUEUE)[0])
        same = (fact["comparison"]==c["expected"] and sent==(c["expected"]!="absent")
                and (not fact["complete"] if c["expected"]=="unknown" else studio.witness(c,fact)))
        votes.append("1" if same else "0")
    return "".join(votes),perf_counter_ns()-start


def capture(archive,folder,prior=BASE):
    folder.mkdir(parents=True,exist_ok=False)
    data = suite.collect(archive)
    votes,time = classroom()
    previous = read(prior)
    result = {ext:compare(previous,data,ext) for ext in ("js","py")}
    (folder/"public.json").write_bytes(_json(data))
    report = dict(old=digest(prior),new=digest(folder/"public.json"),script=digest(Path(__file__)),
                  votes=votes,timeNs=time,changes=result)
    (folder/"delta.json").write_bytes(_json(report))
    print(json.dumps(dict(changed=result["js"],classroomLost=votes.count("0"),
                          exact=[s.get("exact",0) for s in data["scores"].values()])))


def observations(folder,prior=BASE):
    r = read(folder/"delta.json")
    a,b = read(prior),read(folder/"public.json")
    _check(digest(Path(__file__))==r["script"] and digest(prior)==r["old"]
           and digest(folder/"public.json")==r["new"],"changed replay")
    _check(r["votes"]=="1"*len(studio.tasks()),"classroom regression")
    for ext in ("js","py"):
        _check(compare(a,b,ext)==r["changes"][ext],"inconsistent public deltas")
    return r,b


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--prior",type=Path,default=BASE)
    args = parser.parse_args()
    capture(args.archive,args.output,args.prior)
