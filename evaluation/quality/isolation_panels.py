"""Small deterministic PR controls for independent local evidence and repeated locations."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from .branch_cost import _check, _compact, _digest

SNIPPETS = {
    "java": ("Page.java", "class Page { int width(){ return 40 + 2; } }"),
    "javascript": ("page.js", "function width(){ return 40 + 2; }"),
    "typescript": ("page.ts", "function width(): number { return 40 + 2; }"),
    "tsx": ("page.tsx", "function width(): number { return 40 + 2; }"),
    "arkts": ("page.ets", "function width(): number { return 40 + 2; }"),
    "python": ("page.py", "def width():\n    return 40 + 2\n"),
    "rust": ("page.rs", "fn width() -> i32 { return 40 + 2; }"),
    "go": ("page.go", "package p\nfunc width() int { return 40 + 2 }\n"),
    "c": ("page.c", "int width(void){ return 40 + 2; }"),
    "cpp": ("page.cpp", "int width(){ return 40 + 2; }"),
    "sql": ("page.sql", "SELECT 40 + 2;"),
}
SCENARIOS = ("clean", "prior", "head", "both")
FACTS = ("syntax", "syntax,calls", "state")
_CHILD = r"""
import json, sys
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root))
from jstring.review import review
from evaluation.cwe.replay import engine_digest
from evaluation.quality.branch_cost import _check, _digest

def rows(name, code):
    i = code.index("40")
    point = dict(text="40", range=dict(byteOffset=dict(start=i, end=i+2)))
    return [dict(point, file=name, ruleId=n, metaVariables=dict(single=dict(X=point)))
            for n in ("paint", "size")]

def files(name, code, invalid):
    extra = b"def other():\n    return 7\n" if not invalid else b"def other(\n"
    return {name: code.encode(), "extra.py": extra}

def trial(name, code, other, facts, scenario):
    before = files(name, code, scenario in ("prior", "both"))
    after = files(name, other, scenario in ("head", "both"))
    report = review(before, after, rows(name, other), before_records=rows(name, code),
                    captures="X", facts=facts, include_values=True)
    _check(all(e["file"] == "extra.py" for e in report["sourceErrors"]), "broken primary")
    items = report["items"]
    side_keys = [(r["ruleId"], side) for r in items for side in ("before", "after") if side in r]
    _check(sorted(side_keys) == [(rule, side) for rule in ("paint", "size") for side in ("after", "before")],
           "dropped match")
    return report

raw = json.load(sys.stdin)
engine = engine_digest()
records, isolation = [], {}
for lang, (name, code) in raw["sources"].items():
    for changed in (False, True):
        other = code.replace("+ 2","- 2") if changed else code
        for facts in raw["facts"]:
            for scenario in raw["errors"]:
                report = trial(name, code, other, facts, scenario)
                items = report["items"]
                records.append(dict(language=lang, changed=changed, facts=facts, scenario=scenario,
                    errors=sorted(e["side"] for e in report["sourceErrors"]),
                    rows=[dict({k:r[k] for k in ("ruleId","status","needsReview","reasons")},
                               sides=[s for s in ("before","after") if s in r]) for r in items],
                    factsSha256=_digest([[r[side]["facts"] for side in ("before","after") if side in r] for r in items])))
    report = trial(name,code,code,"syntax","clean")
    entries = [r[side]["facts"]["syntax"] for r in report["items"] for side in ("before","after")]
    _check(all("reasons" in r for r in entries), "missing facts")
    baseline = [r["reasons"].copy() for r in entries]
    for i, fact in enumerate(entries):
        fact["reasons"].append(str(i))
    isolation[lang] = [fact["reasons"] == baseline[i]+[str(i)] for i,fact in enumerate(entries)]
_check(engine == engine_digest(), "changed checkout")
print(json.dumps(dict(engine=engine, records=records, isolation=isolation)))
"""


def run(root):
    source = _compact(dict(sources=SNIPPETS, facts=FACTS, errors=SCENARIOS))
    return json.loads(subprocess.check_output([sys.executable, "-I", "-B", "-X", "utf8",
                                               "-c", _CHILD], input=source, cwd=Path(root), timeout=120))


def summarize(packet, engine):
    _check(set(packet) == {"engine", "records", "isolation"} and packet["engine"] == engine,
           "wrong engine")
    records = packet["records"]
    flags = packet["isolation"]
    _check(flags.keys() == SNIPPETS.keys() and all(type(v) is list and len(v) == 4
           and all(type(b) is bool for b in v) for v in flags.values()), "wrong isolation inventory")
    ids = [(l, c, f, e) for l in sorted(SNIPPETS) for c in (False, True) for f in FACTS for e in SCENARIOS]
    _check(type(records) is list and len(records) == len(ids), "wrong PR inventory")
    result = dict(isolated=sum(all(v) for v in flags.values()), groups={}, changes=[], dropped=[])
    sides = {"clean": [], "prior": ["before"], "head": ["after"], "both": ["after", "before"]}
    clean = {}
    for expected, r in zip(ids, records, strict=True):
        lang, changed, facts, scenario = expected
        _check(type(r["changed"]) is bool and
               (r["language"], r["changed"], r["facts"], r["scenario"]) == expected
               and r["errors"] == sides[scenario], "wrong case or lost error")
        items = r["rows"]
        keys = sorted((x["ruleId"], side) for x in items for side in x["sides"])
        _check(keys == [(rule, side) for rule in ("paint", "size") for side in ("after", "before")]
               and all(x["sides"] and x["needsReview"] is (x["status"] != "unchanged") for x in items),
               "dropped or inconsistent rule")
        key = lang, changed, facts
        if scenario == "clean":
            clean[key] = r
            continue
        baseline = clean[key]
        group = result["groups"].setdefault(facts, dict(cases=0, changed=0, held=0,
                                                        same=0, queued=0, extra=0))
        group["cases"] += 1
        keep = any(x["needsReview"] for x in items)
        if changed:
            group["changed"] += 1
            group["held"] += all(x["needsReview"] for x in items)
        else:
            group["same"] += 1
            group["queued"] += keep
            group["extra"] += keep and not any(x["needsReview"] for x in baseline["rows"])
        if r["factsSha256"] != baseline["factsSha256"]:
            result["changes"].append(list(expected))
        for x in items:
            if not x["needsReview"] and (changed or facts != "syntax" or
                    any(s["needsReview"] for s in baseline["rows"])):
                result["dropped"].append([*expected, x["ruleId"]])
    return result


def compare(old, new, engines):
    results = {name: summarize(packet, engines[name]) for name, packet in (("old", old), ("new", new))}
    for a, b in zip(old["records"], new["records"], strict=True):
        _check(a["factsSha256"] == b["factsSha256"], "changed source facts")
        if a["scenario"] == "clean" or a["facts"] != "syntax":
            _check(_compact(a) == _compact(b), "unexpected review change")
    return dict(results, answers=dict(old=_digest(old), new=_digest(new)))
