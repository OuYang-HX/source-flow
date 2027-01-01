"""A separate transport for the same WPT array. Keep all original comparisons."""
from collections import Counter
import json
from pathlib import Path
import re
from time import perf_counter_ns

from . import atlas, public_form
from .replay import _check
from .scaling import HERE, digest, read

LANGS = ("javascript","typescript","tsx","arkts","python","go")
ROOT = HERE/"results"/"form_spelling"


def escaped(match):
    s = match.group(1)
    _check(all(ord(ch)<=65535 for ch in s),"expected BMP scalars")
    return '"'+"".join(f"\\u{ord(c):04x}" for c in s)+'"'


def jobs(path):
    for lang,name,src,a,b,options in public_form.rows(path):
        if lang not in LANGS:
            continue
        prefix = src.encode()[:a].decode()
        wrapped,n = re.subn(r'"([^"\\\r\n]*)"',escaped,prefix)
        _check(n==4 and wrapped.isascii(),"unexpected drawing source")
        start = len(wrapped.encode())
        yield lang,name,wrapped+src.encode()[a:].decode(),start,start+b-a,options


def register(path):
    data = list(jobs(path))
    _check(len(data)==210 and len({(k[0],k[2]) for k in data})==210,"changed escaped denominator")
    return dict(inputs=len(data),languages=list(LANGS),outputs=public_form.SHA,queries=atlas._hash(data),
                settings=["default","common"],script=digest(Path(__file__)),
                adapter=public_form.reference(list(public_form.rows(path))))


def capture(path, *, before=False):
    from evaluation.cwe.replay import engine_digest
    from jstring import Inspector,Request
    data = list(jobs(path))
    result = dict(registration=register(path),engine=engine_digest(),runs={})
    for mode in (["default"] if before else ["default","common"]):
        flags,answers,elapsed = [],[],0
        for lang,name,src,a,b,opts in data:
            query = opts if mode=="default" else dict(opts,literals=mode)
            req = Request(name,a,b,"text_acceptance",query)
            start = perf_counter_ns()
            answer = Inspector({name:src}).decide(req)
            elapsed += perf_counter_ns()-start
            answers.append(answer.to_dict())
            flags.append(public_form.adapter._result(answer))
        result["runs"][mode] = dict(flags="".join(flags),answers=atlas._hash(answers),timeNs=elapsed)
    return result


def observations():
    out = {}
    expected = {}
    for host in ("linux","windows"):
        old,new = (read(ROOT/f"{host}-{suffix}.json") for suffix in ("before","after"))
        for phase,run in (("before",old),("after",new)):
            ref = run["registration"]
            _check(run["engine"]==expected.setdefault(phase,run["engine"]) and
                   ref==expected.setdefault("ref",ref) and ref["script"]==digest(Path(__file__)) and
                   ref["outputs"]==public_form.SHA and ref["inputs"]==210 and ref["languages"]==list(LANGS)
                   and ref["adapter"]["scripts"]["public_form.py"]==digest(Path(public_form.__file__)),
                   "changed escaped study")
            for mode,v in run["runs"].items():
                _check(mode in ref["settings"] and v["timeNs"]>0 and len(v["flags"])==210
                       and set(v["flags"])<=set("YNPBUE") and
                       expected.setdefault(mode,(v["answers"],v["flags"]))==(v["answers"],v["flags"]),
                       "changed answer or incomplete result")
        baseline = old["runs"]["default"]["flags"]
        default = new["runs"]["default"]["flags"]
        active = new["runs"]["common"]["flags"]
        _check(default==baseline,"default selection changed")
        out[host] = dict(default=Counter(default),common=Counter(active),
                         lost=sum(a=="Y" and b!="Y" for a,b in zip(default,active,strict=True)),
                         perLanguage={lang:Counter(active[i::6]) for i,lang in enumerate(LANGS)})
    return out


if __name__=="__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path)
    p.add_argument("--before",action="store_true")
    args = p.parse_args()
    print(json.dumps(capture(args.input,before=args.before) if args.input else observations(),sort_keys=True))
