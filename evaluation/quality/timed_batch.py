"""One warm-up and five bounded runs, paired by complete answer and input hashes."""
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from . import atlas
from .replay import _check
from .scaling import digest, read


class Batch:
    def __init__(self, root, workloads, sources):
        self.root,self.workloads,self.sources = root,workloads,sources

    def register(self, jobs):
        return dict(scripts={Path(f).name:digest(Path(f)) for f in (__file__,*self.sources)},
                    inputs={k:atlas._hash(spec) for k,(spec,_) in jobs.items()})

    def collect(self):
        jobs = self.workloads()
        refs = {k:atlas._hash(run()) for k,(_,run) in jobs.items()}
        samples = {k:[] for k in jobs}
        for turn in range(5):
            for k in (jobs if not turn%2 else reversed(jobs)):
                start = perf_counter_ns()
                result = jobs[k][1]()
                samples[k].append(perf_counter_ns()-start)
                _check(atlas._hash(result)==refs[k],"changed output during measurement")
        return dict(engine=engine_digest(), registration=self.register(jobs), answers=refs,
                    samplesNs=samples,timesNs={k:median(v) for k,v in samples.items()})

    def observations(self):
        expected = self.register(self.workloads())
        engines,answers,out = {},{},{}
        for host in ("linux","windows"):
            values = out[host] = {}
            for phase in ("before","after"):
                data = read(self.root/f"{host}-{phase}.json")
                _check(data["registration"]==expected and data["samplesNs"].keys()==expected["inputs"].keys()
                       ==data["answers"].keys()==data["timesNs"].keys(),"different workload")
                _check(engines.setdefault(phase,data["engine"])==data["engine"],"engine drift")
                for k,seq in data["samplesNs"].items():
                    code = data["answers"][k]
                    _check(len(seq)==5 and all(type(x) is int and x>0 for x in seq) and
                           data["timesNs"][k]==median(seq) and answers.setdefault(k,code)==code,
                           "changed results or incomplete timings")
                    values.setdefault(k,[]).append(median(seq))
        _check(engines["before"]!=engines["after"],"identical engine")
        return out
