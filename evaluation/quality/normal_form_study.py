"""Public UCD source-column cases through full selection, with one synthetic control."""
import argparse
from collections import Counter
from pathlib import Path
from time import perf_counter_ns
from unicodedata import unidata_version

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import atlas, branch_probe, framing_cases as ordinary, native_ribbons_study as native
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "normal_forms"
SOURCE = "fb9ac8cc154a80cad6caac9897af55a4e75176af6f4e2bb6edc2bf8b1d57f326"
COUNT = 19074
LANGS = {**ordinary._SUFFIX, **native._SUFFIX, "sql":"sql"}
FORMS = ("NFC","NFD","NFKC","NFKD")


def source(path):
    _check(digest(path)==SOURCE, "expected Unicode NormalizationTest 15.0.0")
    for line in path.read_text(encoding="utf-8").splitlines():
        value = line.split("#",1)[0].strip()
        if not value or value.startswith("@"):
            continue
        fields = value.split(";")
        _check(len(fields)==6 and fields[-1]=="", "unexpected columns")
        raw, *forms = ("".join(chr(int(n,16)) for n in value.split()) for value in fields[:-1])
        _check(not set(raw).intersection("|\r\n\"'\\\0"), "unrepresentable source")
        yield raw, forms


def _entry(lang, raw):
    if lang == "sql":
        arg = f"CASE WHEN lit THEN '{raw}' ELSE '{raw}' END"
        return "SELECT " + arg + " AS title FROM pad;", 7, 7+len(arg.encode())
    mid = len(raw)//2
    text = raw[:mid] + "|" + raw[mid:]
    wrapper = native if lang in native._SUFFIX else ordinary
    code, arg = wrapper._render(lang,False,text,text,"local")
    start = code.encode().rindex(b"draw(")+5
    return code,start,start+len(arg.encode())


def _options(form, answer, sql):
    def condition(word):
        return dict(kind="rewrite", steps=[dict(op="normalize",form=form)],
                    test=dict(kind="allow",case="exact",words=[word]))
    opts = dict(actual=condition(answer),expected=condition(answer+"|"),relation="different")
    if sql:
        opts["nulls"] = "absent"
    return opts


def _result(decision):
    if not decision.answer:
        return "U"
    f = decision.answer["facts"]["text_acceptance"]
    if not f.get("complete"):
        return "U"
    a,b = f["actualRows"], f["expectedRows"]
    if (f["inputs"]!=2 or f["excluded"] or a not in ([],[0,1]) or b not in ([],[0,1])
            or f["disputed"] != ([0,1] if a!=b else [])
            or f["comparison"] != ("present" if a!=b else "absent")):
        return "E"
    return ("P" if b else "Y") if a else ("B" if b else "N")


def register():
    return dict(ucd=SOURCE,count=COUNT,languages=LANGS,order=list(LANGS),forms=list(FORMS),
                scripts={p.name:digest(p) for p in (Path(__file__),Path(ordinary.__file__),Path(native.__file__))})


def score(rows):
    _check(len(rows)==COUNT,"truncated UCD input")
    total, forms, languages = Counter(), {f:Counter() for f in FORMS}, {l:Counter() for l in LANGS}
    for i,flags in enumerate(rows):
        _check(len(flags)==8 and set(flags[:4])<=set("01") and set(flags[4:])<=set("YNPBUE"),
               "invalid observation")
        for form,raw,outcome in zip(FORMS,flags[:4],flags[4:],strict=True):
            for dst in (total,forms[form],languages[list(LANGS)[i%len(LANGS)]]):
                dst["positions"] += 1
                dst["rawEqual"] += int(raw)
                dst["exact"] += int(outcome=="Y")
                dst["unknown"] += int(outcome=="U")
                dst["miss"] += int(outcome in "NB")
                dst["falseAccept"] += int(outcome in "PB")
                dst["inconsistent"] += int(outcome=="E")
    return dict(total=total,forms=forms,languages=languages)


def capture(path, folder):
    elapsed, rows = 0,[]
    for i,(raw,forms) in enumerate(source(path)):
        lang = list(LANGS)[i%len(LANGS)]
        name = "Panel." + LANGS[lang]
        src, start, end = _entry(lang,raw)
        jobs = [Request(name,start,end,"text_acceptance",_options(f,word,lang=="sql"))
                for f,word in zip(FORMS,forms,strict=True)]
        begin = perf_counter_ns()
        replies = Inspector({name:src}).decide_many(jobs)
        elapsed += perf_counter_ns()-begin
        rows.append("".join("1" if raw==w else "0" for w in forms)+"".join(map(_result,replies)))
    result = score(rows)
    folder.mkdir(parents=True,exist_ok=False)
    atlas._save(folder/"checks.json",dict(engine=engine_digest(),registration=register(),timesNs=dict(decide=elapsed),
                runtimeUnicode=unidata_version,raw=branch_probe.save(folder/"flags.json.gz",rows),
                scores=atlas._hash(result)))


def observations(folder=ROOT):
    x=read(folder/"checks.json")
    _check(x["registration"]==register() and x["timesNs"]["decide"]>0, "different normalization protocol")
    values = branch_probe.load(folder/"flags.json.gz",x["raw"])
    result = score(values)
    _check(atlas._hash(result)==x["scores"],"different normalization result")
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture",type=Path)
    p.add_argument("--source",type=Path)
    a=p.parse_args()
    if a.capture:
        capture(a.source,a.capture)
    print(observations(a.capture or ROOT)["total"])
