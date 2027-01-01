"""Replay a single contract switch on the very same marked byte ranges."""
from collections import Counter
from time import perf_counter_ns

from jstring.review import review
from .replay import _check


def compare(rows,option):
    counts = {"default":Counter(),"enabled":Counter()}
    transitions,times = Counter(),Counter()
    for index,row in enumerate(rows.values()):
        path,src,a,b = row["file"],row["source"].encode(),row["start"],row["end"]
        point = dict(file=path,ruleId="site-"+path.split(".")[-1],
                     text=src[a:b].decode(),range=dict(byteOffset=dict(start=a,end=b)))
        answers = {}
        for name in (("default","enabled") if index%2 else ("enabled","default")):
            contract = dict(row["options"])
            if name=="default":
                contract.pop(option)
            start = perf_counter_ns()
            report = review(None,{path:src},[point],whole_match=True,facts=row["fact"],contract=contract)
            times[name] += perf_counter_ns()-start
            actual = report["items"][0]["after"]["facts"][row["fact"]]["comparison"]
            answers[name] = actual
            counts[name][row["expected"]+"-"+actual] += 1
        transitions[answers["default"]+"-"+answers["enabled"]] += 1
    _check(all(sum(item.values())==len(rows) for item in counts.values()),"changed option cohort")
    return dict(decisions=counts,transitions=transitions,nanoseconds=times)
