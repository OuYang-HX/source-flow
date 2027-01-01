"""Replay one shared selector and two output conditions after ordered text operations."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (argument_selector, atlas, branch_probe, call_observations as calls, finite_positions,
               framing_cases as portable, measure_study, native_ribbons_fixed_study as fixed,
               native_ribbons_study as native, question_panel, record_panel, site_panel,
               rewrite_cards as cards)
from .replay import _check, _json
from .scaling import HERE,digest,read

ROOT = HERE / "results" / "rewrites"
MODELS = dict(equivalent=76, delimiter=140, roundtrip=172, alternate=173, mixed=175,
              unicode=176, incomplete=791, repeated=792, position=795)
FACT, QUEUE = "text_acceptance", "text-acceptance"
SQL = {"caption-sql":"case"}


def _labels(c, indices):
    if c["actual"] is None:
        return dict(group="protection",expected="unknown")
    relation = cards.POLICIES[c["model"]]["relation"]
    actual = [i for i,j in enumerate(indices) if c["actual"][j]]
    expected = [i for i,j in enumerate(indices) if c["expected"][j]]
    a,b = set(actual),set(expected)
    diff = {"excess":a-b, "missing":b-a, "different":a^b}[relation]
    return dict(group="regular", expected="present" if diff else "absent", actualRows=actual,
                expectedRows=expected, disputed=sorted(diff))


def tasks():
    proc, sql = {}, {}
    counts = Counter()
    for c in cards.cards():
        model, split = c["model"], c["split"]
        held = split=="heldout"
        i = counts[model,split]
        counts[model,split] += 1
        opts = cards.POLICIES[model]
        a,b = c["night"],c["day"]
        base = dict(fact=FACT, model=model, split=split)
        for lang,ext in {**portable._SUFFIX,**native._SUFFIX}.items():
            mod = native if lang in native._SUFFIX else portable
            family = "external-result" if c["actual"] is None else "local" if i%2 else (
                     "inline" if mod is native else "concat")
            src, arg = mod._render(lang,held,a,b,family)
            lo = src.encode().rindex(b"draw(")
            x = lo+len(b"draw(")
            y = x+len(arg.encode())
            key = f"{split}-{model}-{lang}-{i}"
            proc[key] = dict(base, id=key, language=lang, file="Panel."+ext, source=src, start=lo, end=y+1,
                             argStart=x, argEnd=y, options=opts, **_labels(c,(0,1)))
        night,day = ("'"+word.replace("|","").replace("'","''")+"'" for word in (a,b))
        if c["actual"] is None:
            day = f"blend({day})"
        case = (f"CASE WHEN p.lit IS NULL THEN {day} ELSE {night} END" if held else
                f"CASE WHEN lit THEN {day} ELSE {night} END")
        key = f"{split}-{model}-sql-{i}"
        src = f"SELECT {case} AS title FROM canvas p;"
        sql[key] = dict(base, id=key, language="sql", file="Panel.sql",source=src, start=7,
                        end=7+len(case.encode()),options=dict(opts,nulls="possible"),
                        **_labels(c,(0,0,1) if held else (0,1,0)))
    rows = {**proc, **sql}
    _check(len(proc)==1080 and len(sql)==108 and len({c["source"] for c in rows.values()})==1188,
           "changed or repeated input")
    _check(Counter((c["model"],c["split"],c["expected"]) for c in sql.values()) ==
           {(m,s,e):n for m in MODELS for s in ("calibration","heldout")
            for e,n in (("present",3),("absent",2),("unknown",1))}, "changed reference groups")
    return proc, sql


def register():
    proc, sql = tasks()
    scripts = (cards, portable, native, fixed, argument_selector, question_panel, record_panel,
               site_panel, measure_study, calls, finite_positions)
    paths = [Path(__file__), *(Path(m.__file__) for m in scripts)]
    return dict(cases=atlas._hash((proc,sql)), scripts={p.name:digest(p) for p in paths}, models=MODELS,
                calls=sha256(fixed.selector(proc)).hexdigest(),
                casesRule=sha256(finite_positions.render(SQL)).hexdigest())


def witness(c, f):
    options = c["options"]
    return (f["actualKind"]==options["actual"]["kind"]
            and f["expectedKind"]==options["expected"]["kind"]
            and f["inputs"] == (3 if c["language"]=="sql" else 2) and not f["excluded"] and
            f["relation"] == c["options"]["relation"]
            and all(c[k]==f[k] for k in ("actualRows","expectedRows","disputed")))


def score(packet):
    proc,sql = tasks()
    p = question_panel.score(packet["proc"],proc,MODELS,QUEUE,witness)
    q = site_panel.score(packet["sql"],sql,MODELS,QUEUE,witness,site_panel.population(sql,"caption"),SQL)
    result = dict(scan={"totals":Counter({k:p["scan"]["totals"][k]+q["scan"]["totals"][k]
                                  for k in ("inputs","reached","candidates","unlabelled")})})
    for m in MODELS:
        result[m] = dict(total=p[m]["total"]+q[m]["total"],cells={**p[m]["cells"],**q[m]["cells"]},
                         splits={s:p[m]["splits"][s]+q[m]["splits"][s] for s in p[m]["splits"]})
    return result


def layer(result):
    proc,sql = tasks()
    def selected(rows):
        langs = {c["language"] for c in rows.values()}
        return {m:dict(cells={k:v for k,v in result[m]["cells"].items() if k in langs}) for m in MODELS}
    rows = list(calls.layer(selected(proc),proc,MODELS))
    rows.extend(site_panel.layer(selected(sql),sql,MODELS,SQL,"positions.yml"))
    return _json(rows)


def capture(root):
    proc,sql = tasks()
    p,t = argument_selector.collect(proc,QUEUE,fixed.selector(proc))
    q,u = record_panel.collect(sql,site_panel.population(sql,"caption"),SQL,QUEUE)
    packet = dict(proc=p,sql=q)
    scores = score(packet)
    root.mkdir(parents=True, exist_ok=False)
    (root/"calls.yml").write_bytes(fixed.selector(proc))
    (root/"positions.yml").write_bytes(finite_positions.render(SQL))
    (root/"layer.json").write_bytes(layer(scores))
    atlas._save(root/"checks.json",dict(engine=engine_digest(),registration=register(),timesNs=dict(proc=t,sql=u),
                raw=branch_probe.save(root/"replies.json.gz",packet),scores=atlas._hash(scores)))


def observations(root=ROOT):
    x=read(root/"checks.json")
    _check(x["registration"]==register() and fixed.selector(tasks()[0])==(root/"calls.yml").read_bytes()
           and finite_positions.render(SQL)==(root/"positions.yml").read_bytes(), "different policy inputs")
    scores = score(branch_probe.load(root/"replies.json.gz",x["raw"]))
    _check(x["scores"]==atlas._hash(scores) and layer(scores)==(root/"layer.json").read_bytes(),
           "different acceptance comparison")
    return scores


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture",type=Path)
    args = p.parse_args()
    if args.capture:
        capture(args.capture)
    result = observations(args.capture or ROOT)
    print(sum((result[m]["total"] for m in MODELS), Counter()))
