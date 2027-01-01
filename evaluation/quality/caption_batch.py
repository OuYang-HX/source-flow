"""Repeated writers in one module and unrelated definitions with the same names."""
from jstring import Inspector, Request
from . import caption_write_sources as source, caption_write_study as captions
from .replay import _check, _json
from .scaling import HERE
from .timed_batch import Batch

N = 18
OPTIONS = dict(captions.OPTIONS,writes="local")
ROOT = HERE/"results"/"caption_batch"


def case(lang,ext,shared):
    files,jobs = {},[]
    for i in range(N):
        args = ["both a c k p" if i%2 else "both a b k p"]
        src,a,b = source.render(lang,args)
        raw = src.encode()
        target = raw[a:b]
        start = raw.rindex(b"\n",0,raw.rindex(b"sketch("))+1
        body = raw[start:]
        if lang=="java":
            body = body.rsplit(b"}",1)[0]
        name = "Caption"+("" if shared else str(i))+"."+ext
        prefix = raw[:start] if name not in files else files[name]
        if lang=="java" and not shared:
            prefix = prefix.replace(b"class Caption ",b"class Caption"+str(i).encode()+b" ")
        piece = body.replace(b"sketch(",b"sketch"+str(i).encode()+b"(")
        pos = len(prefix)+piece.rindex(target)
        files[name] = prefix+piece
        jobs.append(Request(name,pos,pos+len(target),"argument_sources",OPTIONS))
    if lang=="java":
        files = {name:data+b"}\n" for name,data in files.items()}

    def run():
        decisions = Inspector(files).decide_many(jobs)
        _check(len(decisions)==N and all(d.reason.value=="solved" and
               d.answer["facts"]["argument_sources"]["agreement"]["comparison"]==("input" if i%2 else "uniform")
               for i,d in enumerate(decisions)),"unexpected source decisions")
        return [d.to_dict() for d in decisions]
    return [OPTIONS,{k:v.decode() for k,v in files.items()},[(r.file,r.start,r.end) for r in jobs]],run


def workloads():
    return {lang+("-shared" if together else "-separate"):case(lang,ext,together)
            for lang,ext in (("java","java"),("python","py"),("typescript","ts")) for together in (True,False)}


trial = Batch(ROOT,workloads,(__file__,captions.__file__,source.__file__))
collect,observations = trial.collect,trial.observations

if __name__=="__main__":
    print(observations())
