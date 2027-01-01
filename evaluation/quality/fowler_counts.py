"""Replay both whole-word grammars on the complete registered Fowler subset."""
import argparse
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from . import fowler_words as base
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "fowler_counts"


def register():
    return dict(previous=base.register(), answers=digest(base.ROOT/"answers.json"),
                script=digest(Path(__file__)))


def compare(answers):
    previous = read(base.ROOT/"answers.json")
    before, after = base.score(previous), base.score(answers)
    groups = {k:Counter() for k in after}
    for a,b in zip(previous, answers, strict=True):
        _check(a[:-1]==b[:-1], "changed labels or partitions")
        for tier in ("total",b[2]):
            if a[-1]=="unknown" and b[-1]!="unknown":
                groups[tier]["gained" if b[-1]==b[3] else "newWrong"] += 1
            if a[-1] in ("yes","no") and a[-1]!=b[-1]:
                groups[tier]["previouslyAnsweredChanged"] += 1
    return dict(before=before, after=after, changes=groups)


def capture(source, dest):
    from jstring.regular_words import compile_word
    from jstring.counted_words import compile_counted
    base.observations()
    rows, times, observations = [], Counter(), []
    for i, (name,index,split,label,pattern,word) in enumerate(base.cases(source)):
        row = [name,index,split,label]
        results = dict(plain="excluded", counted="excluded")
        if label in ("yes","no"):
            for mode in (("plain","counted") if i%2 else ("counted","plain")):
                start = perf_counter_ns()
                try:
                    fn = compile_word(pattern) if mode=="plain" else compile_counted(pattern)[0]
                except ValueError:
                    answer = "unknown"
                else:
                    answer = "yes" if fn(word) else "no"
                times[mode] += perf_counter_ns()-start
                results[mode] = answer
        rows.append([*row,results["plain"]])
        observations.append([*row,results["counted"]])
    _check(rows==read(base.ROOT/"answers.json"),"the original grammar changed")
    stats = compare(observations)
    dest.mkdir(parents=True, exist_ok=False)
    (dest/"answers.json").write_bytes(_json(observations))
    (dest/"checks.json").write_bytes(_json(dict(engine=engine_digest(),registration=register(),
        receipt=digest(dest/"answers.json"), timesNs=times, scores=stats)))


def observations(folder=ROOT):
    checks = read(folder/"checks.json")
    _check(register()==checks["registration"] and checks["receipt"]==digest(folder/"answers.json"),
           "changed counted comparison")
    result = compare(read(folder/"answers.json"))
    _check(result == checks["scores"], "different results")
    return result


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture",type=Path)
    p.add_argument("--fixtures",type=Path)
    args = p.parse_args()
    if args.capture:
        capture(args.fixtures,args.capture)
    print(observations(args.capture or ROOT))
