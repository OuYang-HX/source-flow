"""Read just the fixed WPT literal table. Never load or run the JavaScript tests."""
import ast
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from . import atlas, normal_form_study as adapter
from .replay import _check
from .scaling import digest

VERSION = "b0099c748bac89b857e77ba9e132123b7db61693"
SHA = "9d3514f33a6bce8ab4d0163a77d79f0231ef30239ca237cf75f9e206a8b0c3e8"
URL = f"https://raw.githubusercontent.com/web-platform-tests/wpt/{VERSION}/url/urlencoded-parser.any.js"


def rows(path):
    _check(digest(path)==SHA,"changed WPT form cases")
    table, sep, _ = path.read_text(encoding="utf-8").partition("].forEach(")
    _check(sep,"expected the original array literal")
    data = ast.literal_eval(table + "]")
    _check(len(data)==len({v["input"] for v in data})==35 and sum(len(v["output"]) for v in data)==44,
           "changed WPT denominator")
    for row in data:
        raw, pairs = row["input"],row["output"]
        _check(not set(raw).intersection("|\r\n\"'\\\0"),"unrepresentable literal")
        for lang,ext in adapter.LANGS.items():
            name = "Panel."+ext
            src, a, b = adapter._entry(lang,raw)
            opts = dict(actual=dict(kind="form",mode="pairs",pairs=pairs),
                        expected=dict(kind="form",mode="pairs",pairs=[*pairs,["extra","paint"]]),
                        relation="different")
            if lang=="sql":
                opts["nulls"] = "absent"
            yield lang,name,src,a,b,opts


def reference(data):
    return dict(source=SHA, inputs=len(data), original=35, pairs=44, languages=list(adapter.LANGS),
                queries=atlas._hash(data), scripts={p.name:digest(p) for p in
                   (Path(__file__),Path(adapter.__file__),Path(adapter.ordinary.__file__),Path(adapter.native.__file__))})


def capture(path):
    from jstring import Inspector, Request
    from evaluation.cwe.replay import engine_digest
    data = list(rows(path))
    elapsed,flags = 0,[]
    counts = {lang:Counter() for lang in adapter.LANGS}
    for lang,name,src,a,b,opts in data:
        req = Request(name,a,b,"text_acceptance",opts)
        start = perf_counter_ns()
        result = Inspector({name:src}).decide(req)
        elapsed += perf_counter_ns()-start
        flag = adapter._result(result)
        flags.append(flag)
        counts[lang][flag] += 1
    return dict(registration=reference(data),engine=engine_digest(),outcomes="".join(flags),
                timeNs=elapsed,counts=counts)


if __name__=="__main__":
    import argparse,json
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    print(json.dumps(capture(p.parse_args().source),sort_keys=True))
