"""Compare first-use imports and warm queue time on an unchanged field question."""
import argparse
import json
from pathlib import Path
from statistics import median
import subprocess
import sys

# Each fresh interpreter imports the same exercise and constructs the report first.
# This measures the cost added by asking for the queue without timing startup or parsing.
_SAMPLE = """
from hashlib import sha256
import json
import sys
from time import perf_counter_ns
from evaluation.quality import member_policy_study as study
from jstring.review import review
from jstring.review_context import context_json

c = next(iter(study.tasks().values()))
path, source, a, b = c["file"], c["source"].encode(), c["start"], c["end"]
rec = dict(file=path, ruleId="member-java", text=source[a:b].decode(),
           range=dict(byteOffset=dict(start=a, end=b)))
report = review(None, {path: source}, [rec], whole_match=True, facts=c["fact"], contract=c["options"])
context_json(report)
prior = set(sys.modules)
start = perf_counter_ns()
result = context_json(report, queue=study.QUEUE)
first = perf_counter_ns()-start
modules = sorted(k for k in set(sys.modules)-prior if k.startswith("jstring."))
start = perf_counter_ns()
for _ in range(160):
    if context_json(report, queue=study.QUEUE) != result:
        raise ValueError("non-repeatable queue")
warm = (perf_counter_ns()-start)//160
if json.loads(result)["queue"]["selected"] != 1:
    raise ValueError("missing positive")
from evaluation.cwe.replay import engine_digest
print(json.dumps(dict(firstNs=first, warmNs=warm, modules=modules, engine=engine_digest(),
                      page=sha256(result).hexdigest())))
"""


def compare(base, head):
    rows = {"base": [], "head": []}
    for order in ("base head", "head base", "base head"):
        for key in order.split():
            folder = base if key == "base" else head
            out = subprocess.check_output([sys.executable, "-B", "-c", _SAMPLE],
                                          cwd=folder, timeout=45)
            rows[key].append(json.loads(out))
    digests = {r["page"] for group in rows.values() for r in group}
    if len(digests) != 1:
        raise ValueError("different context bytes")
    report = dict(page=digests.pop())
    for key, group in rows.items():
        if len({(r["engine"], tuple(r["modules"])) for r in group}) != 1:
            raise ValueError("different source or first-use imports")
        timings = {k: [r[k] for r in group] for k in ("firstNs", "warmNs")}
        report[key] = dict(timings, modules=group[0]["modules"], engine=group[0]["engine"],
                           median={k: median(values) for k, values in timings.items()})
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("head", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.base, args.head), sort_keys=True))
