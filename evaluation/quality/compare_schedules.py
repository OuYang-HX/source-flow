"""Compare old lockset candidates and reachable accesses on the same frozen rows."""
from collections import Counter
import json
from time import perf_counter_ns

from jstring.review import review
from . import callback_schedule_study as study
from .replay import _check


def compare():
    counts = {name: Counter() for name in ("locks","access")}
    times = Counter()
    for index,row in enumerate(r for r in study.tasks().values() if r["model"]=="access"):
        path,src,a,b = row["file"],row["source"].encode(),row["start"],row["end"]
        point = dict(file=path,ruleId="site-"+path.split(".")[-1],
                     text=src[a:b].decode(),range=dict(byteOffset=dict(start=a,end=b)))
        for name in (("locks","access") if index%2 else ("access","locks")):
            options = dict(row["options"])
            if name=="locks":
                options.pop("query")
                options.update(model="callback-overlap",protection="locks")
            start = perf_counter_ns()
            report = review(None,{path:src},[point],whole_match=True,facts=row["fact"],contract=options)
            times[name] += perf_counter_ns()-start
            actual = report["items"][0]["after"]["facts"][row["fact"]]["comparison"]
            counts[name][row["expected"]+"-"+actual] += 1
    _check(all(sum(part.values())==200 for part in counts.values()),"changed schedule cohort")
    return dict(decisions=counts,nanoseconds=times)


if __name__=="__main__":
    print(json.dumps(compare(),sort_keys=True))
