"""Reproduce a mixed 120-file paired PR without invoking any project code."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import platform
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_context import context_pages
from . import choice_slots_study as study
from .replay import _check, _json


def inputs():
    before, after, rows, old, labels = {}, {}, [], [], {}
    for n, c in enumerate(study.tasks().values()):
        name = f"room{n:03}/{c['file']}"
        raw = c["source"].encode()
        # Base shows only the initializer. Add the frozen choices between
        # the declaration and the unchanged final call on the head.
        lo = raw.index(b"\n", raw.index(b"shade ")) + 1
        hi = raw.rindex(b"\n", 0, c["start"]) + 1
        before[name], after[name] = raw[:lo] + raw[hi:], raw
        labels[name] = c["expected"]
        for target, delta in ((rows, 0), (old, hi-lo)):
            target.append(dict(file=name, ruleId=study.calls.label(c),
                               text=raw[c["start"]:c["end"]].decode(),
                               range=dict(byteOffset=dict(start=c["start"]-delta, end=c["end"]-delta))))
    return before, after, rows, old, labels


def observe(batch, conditions):
    before, after, rows, old, labels = batch
    options = dict(entry="sketch", inputMask=1, outputMask=2)
    if conditions:
        options["conditions"] = "definitions"
    start = perf_counter_ns()
    report = review(before, after, rows, before_records=old, whole_match=True, pending_only=True,
                    facts="argument_dependency", contract=options)
    mid = perf_counter_ns()
    pages = list(context_pages(report, queue=study.QUEUE))
    end = perf_counter_ns()
    parsed = [json.loads(p) for p in pages]
    selected = [item["file"] for p in parsed for item in p["items"]]
    _check(len(selected) == len(set(selected)) == parsed[0]["queue"]["selected"]
           and not parsed[-1]["omitted"] and set(selected) <= labels.keys(), "incomplete pages")
    return (dict(rows=len(rows), selected=len(selected), byLabel=dict(Counter(labels[p] for p in selected)),
                 pages=len(pages), bytes=sum(map(len, pages)), digest=sha256(b"".join(pages)).hexdigest()),
            [mid-start, end-mid])


def measure():
    batch = inputs()
    result = dict(engine=engine_digest(), os=platform.system(), python=platform.python_version(),
                  cases=study.register()["cases"], benchmark=study.digest(Path(__file__)), samples={})
    for enabled in (False, True):
        observe(batch, enabled)
    for turn in range(3):
        for enabled in ((False, True) if turn % 2 == 0 else (True, False)):
            label = "conditions" if enabled else "explicit"
            counts, elapsed = observe(batch, enabled)
            _check(result.setdefault(label, counts) == counts, "different pages between repeats")
            result["samples"].setdefault(label, []).append(elapsed)
    return result


if __name__ == "__main__":
    print(_json(measure()).decode().strip())
