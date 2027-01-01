"""Immutable text tags across multiple files, incoming orders and real PR requests."""
from collections import defaultdict
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from .atlas import _hash
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"origin_batch"
FACT = "argument_sources"
OPTIONS = dict(boundary="snapshot",selection="argument",returns="text",resolution="direct-names",
               callerIndex="by-name",agreement="expressions")
COUNT = 96
NAMES = ("grouped","cyclic","single","native","paired")


def _inputs(ext, modules, edited=False):
    files, jobs, matches = {}, [], []
    for i in range(modules):
        file = f"Sheet{i}.{ext}"
        if ext == "c":
            source = 'void show(const char *s) {}\nconst char *ink(const char *s) {return s;}\n'
        else:
            source = 'def ink(s): return s\n'
        for j in range(COUNT//modules):
            color = "aqua" if edited and j == 0 else "gold"
            expr = f'ink("{color}-{j}")'
            mark = f'show({expr})'
            if ext == "c":
                source += f'void paint{j}(void) {{ {mark}; }}\n'
            else:
                source += f'def paint{j}():\n    {mark}\n'
            a = source.rindex(expr)
            b = a + len(expr)
            jobs.append(Request(file,a,b,FACT,OPTIONS))
            def field(start, stop):
                return dict(text=source[start:stop],range=dict(byteOffset=dict(start=start,end=stop)))
            matches.append(dict(file=file, ruleId="caption", **field(a-5,b+1),
                                metaVariables=dict(single={"X":field(a,b)})))
        files[file] = source.encode()
    return files, jobs, matches


def workloads():
    files, jobs, hits = _inputs("py",8)
    changed, _, edits = _inputs("py",8,True)

    def batch(files, requests):
        def answer():
            return [r.to_dict() for r in Inspector(files).decide_many(requests)]
        return answer

    def paired():
        p = review(files, changed, edits, before_records=hits, facts=FACT, captures="X",
                   contract=OPTIONS, align_text_origins=True)
        return p, context_json(p, queue="text-change").decode()

    return dict(grouped=batch(files,jobs), cyclic=batch(files,sorted(jobs,key=lambda j:j.start)),
                single=batch(*_inputs("py",1)[:2]), native=batch(*_inputs("c",1)[:2]), paired=paired)


def _answers(key, result):
    if key == "paired":
        rows = result[0]["items"]
        _check(len(rows)==COUNT and sum(x["textDelta"]["comparison"]=="equal" for x in rows)==88
               and sum(x["textDelta"]["comparison"]=="changed" for x in rows)==8,
               "incomplete revision comparisons")
    else:
        _check(len(result)==COUNT and all(r["reason"]=="solved" and
               r["answer"]["facts"][FACT]["agreement"]["comparison"]=="uniform" for r in result),
               "incomplete decisions: " + key)
    return _hash(result)


def run():
    jobs = workloads()
    refs = {key:_answers(key, f()) for key,f in jobs.items()}
    samples = defaultdict(list)
    for turn in range(5):
        for name in (NAMES if turn%2==0 else reversed(NAMES)):
            start = perf_counter_ns()
            result = jobs[name]()
            samples[name].append(perf_counter_ns()-start)
            _check(_answers(name,result) == refs[name], "non-deterministic result")
    return dict(script=digest(Path(__file__)), engine=engine_digest(), answers=refs,
                locations=COUNT, samplesNs=samples)


def observations(root=ROOT):
    engines, answers, output = {}, {}, {}
    for platform in ("linux","windows"):
        values = output[platform] = {}
        for rev in ("before","after"):
            info = read(root/f"{platform}-{rev}.json")
            _check(info["script"] == digest(Path(__file__)) and info["locations"] == COUNT and
                   set(info["answers"]) == set(info["samplesNs"]) == set(NAMES), "different workload")
            _check(engines.setdefault(rev,info["engine"])==info["engine"],"engine drift")
            for name, runs in info["samplesNs"].items():
                key = info["answers"][name]
                _check(answers.setdefault(name,key)==key and len(runs)==5
                       and all(type(t) is int and t>0 for t in runs), "different results")
                values.setdefault(name,[]).append(median(runs))
    _check(engines["before"]!=engines["after"],"identical engine")
    return output


if __name__=="__main__":
    print(observations())
