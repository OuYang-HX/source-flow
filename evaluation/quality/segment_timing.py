"""Separate import and grammar startup from two order-balanced repetitions."""
import argparse
from collections import defaultdict
from pathlib import Path
from time import perf_counter_ns

from . import projection_segments as study
from .replay import _check, _json
from .scaling import digest, read


def run(fixtures):
    source = study.prior.seed()
    roster, files = study.base.roster(fixtures)
    _check(roster == source["roster"], "different fixtures")
    modes = (study.base.FACT, study.FACT)
    reference = {modes[0]:read(study.previous.ROOT/"answers.json"),
                 modes[1]:read(study.ROOT/"answers.json")["public"]}
    for mode in modes:
        sample = b"SELECT dye FROM ink"
        _check(study._query("pad.sql",sample,(0,len(sample)),mode)[0]=="solved", "setup failed")
    samples = defaultdict(list)
    for order in (modes,modes[::-1]):
        for mode in order:
            answers = {}
            start = perf_counter_ns()
            for name,(key,text,_) in files.items():
                data = text.encode()
                status, f = study._query(name,data,study.base._pick(source["hits"][name]),mode)
                answer = dict(status=status, actual=study.base.endpoints(data,f) if f else [])
                answers[key] = dict(columns=answer, wildcards=study.previous._wildcards(data,f) if f else [])
            samples[mode].append(perf_counter_ns()-start)
            _check(answers==reference[mode], "different results during timing")
    return dict(engine=study.base.engine_digest(), script=digest(Path(__file__)),
                receipt=digest(study.ROOT/"checks.json"), samplesNs=samples)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    args = parser.parse_args()
    print(_json(run(args.fixtures)).decode(),end="")
