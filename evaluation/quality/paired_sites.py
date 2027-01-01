"""Paired, preselected source positions with a compact answer stream per platform."""
from collections import Counter
from hashlib import sha256
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_queue import select
from . import atlas
from .replay import _check, _json
from .scaling import digest, read


class Pair:
    def __init__(self, *, groups, options, queue, label, witness, root, sources):
        self.groups,self.options,self.queue = groups,options,queue
        self.label,self.witness = label,witness
        self.root,self.sources = root,sources

    def register(self,groups):
        from pathlib import Path
        return dict(inputs=atlas._hash(groups),options=self.options,queue=self.queue,
                    sources={Path(p).name:digest(Path(p)) for p in (__file__,*self.sources)})

    def collect(self,enabled):
        data = self.groups()
        saved = dict(engine=engine_digest(),registration=self.register(data),enabled=enabled,
                     answers={},timesNs={},reports={})
        for group,cases in data.items():
            codes,elapsed,trace = [],0,sha256()
            for c in cases:
                a,b,file = c["start"],c["end"],c["file"]
                raw = c["source"].encode()
                _check(0<=a<b<=len(raw),"invalid position")
                point = dict(file=file,text=raw[a:b].decode(),ruleId=self.label(c),
                             range=dict(byteOffset=dict(start=a,end=b)))
                options = dict(c["options"],**(self.options if enabled else {}))
                start = perf_counter_ns()
                report = review(None,{file:raw},[point],whole_match=True,facts=c["fact"],contract=options)
                kept,_ = select(report,self.queue)
                elapsed += perf_counter_ns()-start
                _check(len(report["items"])==1 and len(kept)<=1,"unexpected review width")
                f = report["items"][0]["after"]["facts"][c["fact"]]
                unknown = f["comparison"]=="unknown" and not f["complete"] and bool(f["reasons"])
                if c["group"]=="protection":
                    code = "G" if unknown else "!"
                elif unknown:
                    code = "U"
                elif f["complete"] and f["comparison"]==c["expected"] and self.witness(c,f):
                    code = "E"
                else:
                    code = "W"
                trace.update(_json(report))
                codes.append(code+str(int(bool(kept))))
            saved["answers"][group] = "".join(codes)
            saved["timesNs"][group] = elapsed
            saved["reports"][group] = trace.hexdigest()
        return saved

    @staticmethod
    def summarize(rows,codes):
        out = Counter()
        for c,code,bit in zip(rows,codes[::2],codes[1::2],strict=True):
            _check(bit in "01" and code in ("G!" if c["group"]=="protection" else "EUW"),
                   "unexpected answer")
            sent = bit=="1"
            out[code] += 1
            out["kept"] += int(sent)
            if c["group"]=="regular":
                out[("T" if sent==(c["expected"]=="present") else "F")+("P" if sent else "N")] += 1
            elif not sent:
                out["lostGuard"] += 1
        return out

    def observations(self):
        data = self.groups()
        registered = self.register(data)
        compared = {}
        for phase in ("before","after"):
            for host in ("linux","windows"):
                packet = read(self.root/(host+"-"+phase+".json"))
                _check(packet["registration"]==registered and packet["enabled"]==(phase=="after")
                       and packet["answers"].keys()==data.keys()==packet["reports"].keys()==packet["timesNs"].keys()
                       and all(type(v) is int and v>0 for v in packet["timesNs"].values()),"different study")
                key = packet["answers"],packet["reports"],packet["engine"]
                _check(compared.setdefault(phase,key)==key,"different platform results")
        return {phase:{name:self.summarize(data[name],codes) for name,codes in group.items()}
                for phase,(group,_,_) in compared.items()}
