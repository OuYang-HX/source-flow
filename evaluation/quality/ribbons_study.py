"""Boolean influence on acceptance by small fictional drawing grammars."""
import argparse
from collections import Counter
from itertools import chain
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import atlas, branch_probe, framing_cases, question_panel as panel, ribbon_cards, trim_cards
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "ribbons"
MODELS = dict(stop=147, note=151, stamp=152, swap=153, slot=154, wild=155, space=156, missing=166, extra=167, pair=168)
QUEUE, FACT = "input-influence", "input_influence"


def _table(alphabet, accepting, *rows):
    return dict(model="dfa", alphabet=alphabet, accepting=accepting, initial=0, transitions=list(rows))


TABLES = {
    "stop": _table("!","001",[1,0],[2,2],[2,2]),
    "note": _table("~:","001",[1,0,0],[1,2,0],[2,2,2]),
    "stamp": _table(":R","0001",[1,0,0],[1,2,0],[3,0,0],[3,3,3]),
    "swap": _table("%12","001",[1,0,0,0],[0,2,2,0],[2,2,2,2]),
    "slot": _table("@ab","00001",[1,0,0,0],[1,2,2,0],[4,3,3,0],[4,0,0,0],[4,4,4,4]),
    "wild": _table("*","011",[1,0],[0,2],[2,2]),
    "space": _table(" ","0001",[0,1],[2,1],[2,3],[3,3]),
    "missing": _table(":","110",[1,0],[2,0],[2,2]),
    "extra": _table(":","00001",[1,0],[2,0],[3,2],[4,2],[4,4]),
    "pair": _table("▲●","001010",[1,3,5],[1,2,1],[1,2,1],[4,3,3],[4,3,3],[5,5,5]),
}


def tasks():
    rows, counts = {}, Counter()
    for card in chain(ribbon_cards.cards(), trim_cards.cards()):
        split, model = card["split"], card["model"]
        index = counts[split,model]
        counts[split,model] += 1
        labels = card["left"], card["right"]
        regular = None not in labels
        _check(labels==((False,True),(True,False),(True,True),(False,False),(None,None),(None,None))[index],
               "different hand labels")
        family = (("local","concat") if regular else ("external-result","external-left"))[index%2]
        a,b = card["night"], card["day"]
        for lang, ext in framing_cases._SUFFIX.items():
            source,arg = framing_cases._render(lang, split=="heldout", a,b,family)
            start = source.encode().rindex(b"draw(")
            x = start + len(b"draw(")
            y = x + len(arg.encode())
            key = f"{split}-{model}-{lang}-{index}"
            rows[key] = dict(id=key, model=model, split=split, family=family, language=lang, source=source,
                             file="Panel."+ext, start=start, end=y+1, argStart=x, argEnd=y,
                             group="regular" if regular else "protection", fact=FACT,
                             options=dict(TABLES[model],model="structure",check="dfa",mask=1),
                             matching=[i for i,v in enumerate(labels) if v] if regular else None,
                             changed=a.replace("|","")!=b.replace("|","") if regular else None)
    _check(len(rows)==len({r["source"] for r in rows.values()})==840 and len(counts)==20
           and set(counts.values())=={6}, "different inputs")
    return rows


def register():
    result = panel.register(__file__, ribbon_cards, tasks(), MODELS)
    for m in (trim_cards, framing_cases):
        p = Path(m.__file__)
        result["scripts"][p.name] = digest(p)
    return result


def controls(c):
    view = Inspector({c["file"]:c["source"]})
    def req(fact,opts):
        return Request(c["file"],c["argStart"],c["argEnd"],fact,opts)
    # Default review intentionally withholds witness coordinates. Read those
    # from an explicit request at the very same position, keeping review intact.
    plain, shaped, detailed = view.decide_many([req(FACT,dict(model="text",mask=1)),
                                               req("text_structure",TABLES[c["model"]]),
                                               req(FACT,c["options"])])
    proof = detailed.answer["facts"][FACT] if detailed.reason.value=="solved" else None
    return dict(witness=proof["changeWitness"] if proof else None,
                classification=proof["comparison"] if proof else None,
                plain=plain.answer["facts"][FACT]["comparison"] if plain.reason.value=="solved" else None,
                matching=shaped.answer["facts"]["text_structure"]["matching"] if shaped.reason.value=="solved" else None)


def score(packet):
    rows = tasks()
    scan,reached = panel.account(rows,packet["hits"])
    _check(packet["answers"].keys()==packet["controls"].keys()==reached, "different selected observations")

    def grade(k,c):
        regular = c["group"]=="regular"
        cnt = Counter(inputs=1, missing=int(k not in reached))
        cnt["regular" if regular else "guards"] = 1
        positive = regular and len(c["matching"])==1
        actual, sent, plain, exact = None, False, False, False
        if k in reached:
            f,sent,amount = panel.check_page(packet["answers"][k], c, QUEUE)
            cnt.update(amount)
            control = packet["controls"][k]
            plain = control["plain"]!="stable"
            if f["status"]=="solved":
                actual = f["comparison"]
                _check(f["complete"] and not f["reasons"] and f["assumptions"], "partial influence")
                exact = (actual==("changes" if positive else "stable") and f["syntax"]==TABLES[c["model"]]
                         and f["selected"]==[0] and f["rows"]==f["reached"]==2
                         and control["classification"]==actual and control["witness"]==([0,1] if positive else None)
                         and not f["changesReach"] and f["changesValue"] is positive
                         and control["matching"]==c["matching"]
                         and control["plain"]==("changes" if c["changed"] else "stable"))
            else:
                _check(not f["complete"] and f["reasons"] and f["comparison"]=="unknown", "partial influence")
            if not regular:
                cnt["guardFailures"] += int(actual is not None or not sent or control["plain"] is not None
                                           or control["matching"] is not None or control["classification"] is not None)
        cnt["selected"] = int(sent)
        cnt["plainSelected"] = int(plain)
        if regular:
            for mode,keep in (("",sent),("plain_",plain),("locate_",k in reached)):
                cnt[mode + panel.measure_study._matrix(positive,keep)] += 1
            cnt["unknown" if actual is None else "exact" if exact else "wrong"] += 1
        return cnt

    scores = {model:panel.measure_study._summarize({k:r for k,r in rows.items() if r["model"]==model},grade)
              for model in MODELS}
    return dict(scan=scan, **scores)


def layer(scores):
    return _json(list(panel.calls.layer(scores,tasks(),MODELS)))


def capture(folder):
    rows = tasks()
    packet,times = panel.collect(rows,QUEUE)
    start = perf_counter_ns()
    packet["controls"] = {k:controls(rows[k]) for k in packet["answers"]}
    times["controls"] = perf_counter_ns()-start
    scores = score(packet)
    folder.mkdir(parents=True,exist_ok=False)
    (folder/"calls.yml").write_bytes(panel.selector(rows))
    (folder/"layer.json").write_bytes(layer(scores))
    atlas._save(folder/"checks.json",dict(engine=engine_digest(),registration=register(),timesNs=times,
                raw=branch_probe.save(folder/"replies.json.gz",packet),scores=atlas._hash(scores)))


def observations(folder=ROOT):
    checks = read(folder/"checks.json")
    _check(register()==checks["registration"] and panel.selector(tasks())==(folder/"calls.yml").read_bytes(),
           "different observation tasks")
    scores = score(branch_probe.load(folder/"replies.json.gz",checks["raw"]))
    _check(atlas._hash(scores)==checks["scores"] and layer(scores)==(folder/"layer.json").read_bytes(),
           "changed decision ledger")
    return scores


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    values = observations(args.capture or ROOT)
    print(dict(sum((values[m]["total"] for m in MODELS), Counter())))
