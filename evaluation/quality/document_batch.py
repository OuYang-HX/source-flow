"""Entire reports and queues for many different sites, with shared and unique policies."""
from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select

from .replay import _check, _json
from .scaling import HERE
from .timed_batch import Batch

N = 36
ROOT = HERE/"results"/"document_batch"
FACT = "value_schema"
DOCUMENT = {"$schema":"https://json-schema.org/draft/2020-12/schema",
            "$id":"https://example.org/draw/root","$dynamicAnchor":"item","type":"object",
            "$defs":{"name":{"$anchor":"tone","pattern":"^(warm|cool)-[a-z]{2,6}$","maxLength":12}},
            "properties":{"ink":{"$ref":"#tone"},"edge":{"$dynamicRef":"#item"},
                          "width":{"type":"integer","minimum":1,"maximum":48}},
            "required":["ink","width"],"unevaluatedProperties":False}
PLAIN = {"type":"object","required":["ink","width"],"properties":{"width":{"minimum":1}}}


def case(ext,kind):
    path = "Palette."+ext
    lines,hits,requests = [],[],[]
    start = 0
    for n in range(N):
        width = n if n%3 else 0
        line = 'draw({"ink":"cool-ink","width":'+str(width)+',"edge":{"ink":"warm-red","width":2}})'
        end = start+len(line)
        hits.append(dict(file=path,text=line,ruleId="draw",range=dict(byteOffset=dict(start=start,end=end))))
        schema = PLAIN if kind=="plain" else DOCUMENT
        if kind=="unique":
            schema = dict(schema,maxProperties=n+3)
        requests.append(Request(path,start,end,FACT,dict(index=0,schema=schema)))
        lines.append(line)
        start = end+1
    source = "\n".join(lines)+"\n"
    files = {path:source.encode()}

    def run():
        if kind=="unique":
            results = Inspector(files).decide_many(requests)
            _check(len(results)==N and all(r.answer["facts"][FACT]["valid"] is bool(i%3)
                   for i,r in enumerate(results)),"unexpected independent value")
            return [r.to_dict() for r in results]
        report = review(None,files,hits,whole_match=True,facts=FACT,contract=requests[0].contract)
        queue = select(report,"value-schema")
        _check(len(report["items"])==N and len(queue[0])==N//3 and all(
            row["after"]["facts"][FACT]["valid"] is bool(i%3)
            for i,row in enumerate(report["items"])),"unexpected queue or value")
        return report,queue
    return [source,hits,[r.contract for r in requests]],run


def workloads():
    return {ext+"-"+kind:case(ext,kind) for ext in ("js","py") for kind in ("document","plain","unique")}


trial = Batch(ROOT,workloads,(__file__,))
collect,observations = trial.collect,trial.observations

if __name__=="__main__":
    print(observations())
