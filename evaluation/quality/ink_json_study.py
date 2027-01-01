"""JSON text questions on the complete argument under two correlated rows."""
from pathlib import Path
import json

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, question_panel as panel, separator_cases, site_trial
from . import ink_json_forms as forms, ink_json_pairs as pairs
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE/"results"/"ink_json"
MODELS = {"json-syntax":1286,"json-duplicates":235,"json-first-last":436,"json-object":1287,"json-reserved":1289}
LANGS = dict(js="javascript",ts="typescript",tsx="tsx",ets="arkts",py="python",
             java="java",go="go",c="c",cpp="cpp",rs="rust")
QUEUE = "text-structure"


def options(model):
    opt = dict(model=model)
    if model=="json-reserved":
        opt.update(field="ink",reserved="staff")
    return opt


def render(ext,left,right):
    def quote(value):
        return "unknownTone" if value is None else json.dumps(value,ensure_ascii=False)
    cold,warm = quote(left),quote(right)
    if ext=="rs":
        return "fn paint(day: bool){ let x = if day { "+warm+" } else { "+cold+" }; draw(x); }\n"
    if ext in ("c","cpp"):
        flag = "_Bool" if ext=="c" else "bool"
        return "void paint("+flag+" day){ const char *x = day ? "+warm+" : "+cold+"; draw(x); }\n"
    # Use the existing two-arm renderer. Escape only after splitting the data.
    def halves(v):
        if v is None:
            return ("UNKNOWN_TONE","")
        split = len(v)//2
        return quote(v[:split])[1:-1],quote(v[split:])[1:-1]
    src = separator_cases._render(LANGS[ext],halves(left),halves(right))
    return src.replace('"UNKNOWN_TONE"',"unknownTone")


def sql(left,right):
    def quote(v):
        return "unknownTone" if v is None else "'"+v.replace("'","''")+"'"
    return "SELECT CASE WHEN lit THEN "+quote(right)+" ELSE "+quote(left)+" END FROM canvas;\n"


def cases(is_sql):
    rows = {}
    for deck in (forms,pairs):
        for split,group in deck.cards().items():
            for title,model,left,right,label in group:
                _check(model in MODELS and label in ("00","01","10","11","?"),"invalid question")
                for ext,lang in ({"sql":"sql"} if is_sql else LANGS).items():
                    opt = options(model)
                    if is_sql:
                        src = sql(left,right)
                        a,b = src.index("CASE"),src.index(" END FROM")+4
                        lo,hi = a,b
                        opt.update(dialect="postgresql",nulls="excluded")
                    else:
                        src = render(ext,left,right)
                        a = src.encode().rindex(b"draw(x)")
                        b,lo,hi = a+7,a+5,a+6
                    k = "-".join((lang,split,model,title))
                    rows[k] = dict(id=k,model=model,split=split,language=lang,file="Page."+ext,source=src,
                                   start=a,end=b,argStart=lo,argEnd=hi,options=opt,fact="text_structure",
                                   matching=[i for i,v in enumerate(label) if v=="1"],
                                   group="protection" if label=="?" else "regular",
                                   expected="unknown" if label=="?" else "present" if "1" in label else "absent")
    _check(len(rows)==len({(c["language"],c["source"],c["model"]) for c in rows.values()})
           ==(50 if is_sql else 500),"duplicate input or changed denominator")
    return rows


def tasks():
    return cases(False)


def witness(c,f):
    return (f["syntax"]==c["options"] and f["inputs"]==2 and not f["excluded"]
            and f["matching"]==c["matching"] and f["other"]==sorted({0,1}-set(c["matching"]))
            and len(f["parameters"])==1 and f["parameters"][0]["changesMatch"]==(len(c["matching"])==1)
            and not f["parameters"][0]["changesReach"]
            and [p["byteOffset"] for p in f["evidence"] if p["role"]=="selected read"]
                ==[dict(start=c["argStart"],end=c["argEnd"])])


def register():
    info = panel.register(__file__,forms,tasks(),MODELS)
    info["scripts"].update({Path(m.__file__).name:digest(Path(m.__file__)) for m in (pairs,separator_cases)})
    return info


def score(packet):
    return panel.score(packet,tasks(),MODELS,QUEUE,witness)


def layer(scores):
    previous = {235:{"javascript","typescript","tsx"},
                1287:{"javascript","typescript","tsx","arkts","python"}}
    return _json([r for r in panel.calls.layer(scores,tasks(),MODELS)
                  if r["language"] not in previous.get(r["cwe"],())])


def capture(folder):
    folder.mkdir(parents=True,exist_ok=False)
    (folder/"calls.yml").write_bytes(panel.selector(tasks()))
    packet,times = panel.collect(tasks(),QUEUE)
    scores = score(packet)
    atlas._save(folder/"checks.json",dict(engine=engine_digest(),registration=register(),timesNs=times,
                  raw=branch_probe.save(folder/"replies.json.gz",packet),scores=atlas._hash(scores)))
    (folder/"layer.json").write_bytes(layer(scores))
    print(dict(scores["scan"]["totals"]))


def observations(folder=ROOT):
    checks = read(folder/"checks.json")
    _check(register()==checks["registration"] and (folder/"calls.yml").read_bytes()==panel.selector(tasks()),
           "changed JSON questions")
    scores = score(branch_probe.load(folder/"replies.json.gz",checks["raw"]))
    _check(checks["scores"]==atlas._hash(scores) and (folder/"layer.json").read_bytes()==layer(scores),
           "changed JSON transport")
    return scores


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    else:
        print(json.dumps(observations(),sort_keys=True))
