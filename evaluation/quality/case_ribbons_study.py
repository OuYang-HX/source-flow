"""A separate SQL transport of frozen drawing conditions, including a NULL-only alternative."""
import argparse
from collections import Counter
from itertools import chain
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import (atlas, branch_probe, finite_positions, measure_study, question_panel, record_panel,
               ribbon_cards, ribbons_study, site_panel, trim_cards)
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "case_ribbons"
RULES = {"ribbon-sql": "case"}
MODELS = ribbons_study.MODELS
QUEUE, FACT = "input-influence", "input_influence"


def tasks():
    rows, counts = {}, Counter()
    for c in chain(ribbon_cards.cards(), trim_cards.cards()):
        split, model = c["split"], c["model"]
        i = counts[split, model]
        counts[split, model] += 1
        regular = None not in (c["left"], c["right"])
        _check(regular == (i < 4), "different protection order")
        night, day = (c[key].replace("|","").replace("'", "''") for key in ("night","day"))
        first, second = f"'{night}'", f"'{day}'"
        if i == 4:
            first = f"mix({first})"
        if i == 5:
            second = f"mix({second})"
        if split == "calibration":
            case = f"CASE WHEN lit THEN {second} ELSE {first} END"
        else:
            # Only NULL reaches the second drawing. The second guard is
            # evaluated on the same column under the remaining input mask.
            case = f"CASE WHEN p.lit IS NULL THEN {second} WHEN p.lit THEN {first} ELSE {first} END"
        src = f"SELECT {case} AS shade FROM panel AS p;"
        key = f"{split}-{model}-{i}"
        start = len(b"SELECT ")
        rows[key] = dict(id=key, model=model, split=split, language="sql", file="Panel.sql",
                         source=src, start=start, end=start+len(case.encode()), fact=FACT,
                         group="regular" if regular else "protection", positive=regular and c["left"]!=c["right"],
                         changed=regular and day!=night, options=dict(ribbons_study.TABLES[model],
                             model="sql-structure", check="dfa", nulls="possible", mask=1))
    _check(len(rows)==len({r["source"] for r in rows.values()})==120 and len(counts)==20
           and set(counts.values())=={6}, "different inputs")
    return rows


def population(rows):
    return site_panel.population(rows, "ribbon")


def register():
    files = [Path(__file__)] + [Path(m.__file__) for m in (ribbons_study, ribbon_cards, trim_cards,
             record_panel, site_panel, question_panel, measure_study, finite_positions)]
    return dict(cases=atlas._hash(tasks()), scripts={p.name:digest(p) for p in files}, models=MODELS,
                **finite_positions.inventory(population(tasks()), RULES))


def controls(c):
    requests = [Request(c["file"], c["start"], c["end"], FACT, o)
                for o in (c["options"], dict(model="sql-text", mask=1, nulls="possible"),
                          dict(c["options"], nulls="absent"))]
    out = []
    for r in Inspector({c["file"]:c["source"]}).decide_many(requests):
        if r.reason.value == "solved":
            f = r.answer["facts"][FACT]
            out.append([f["comparison"], f["changeWitness"], f["rows"]])
        else:
            _check(r.reason.value in ("unsupported","exhausted"), "unexpected control failure")
            out.append(None)
    return out


def score(packet):
    rows = tasks()
    scan, reached = finite_positions.account(population(rows), RULES, packet["hits"])
    _check(packet["answers"].keys() == packet["controls"].keys() == reached, "changed coverage")

    def grade(k, c):
        regular, pos = c["group"] == "regular", c["positive"]
        count = Counter(inputs=1, missing=int(k not in reached))
        count["regular" if regular else "guards"] = 1
        actual, sent, plain, absent, exact = None, False, False, False, False
        if k in reached:
            selected = dict(c, argStart=c["start"], argEnd=c["end"])
            f, sent, amount = question_panel.check_page(packet["answers"][k], selected, QUEUE)
            count.update(amount)
            full, text, binary = packet["controls"][k]
            plain = text is None or text[0] != "stable"
            absent = binary is None or binary[0] != "stable"
            held = c["split"] == "heldout"
            if f["status"] == "solved":
                actual = f["comparison"]
                _check(f["complete"] and not f["reasons"] and f["assumptions"], "partial decision")
                def target(change, two=False):
                    return ["changes" if change else "stable", [0,2 if held else 1] if change else None,
                            2 if two else 3]
                exact = (actual == target(pos)[0] and full == target(pos) and text == target(c["changed"])
                         and binary == target(pos and not held, True) and not f["changesReach"]
                         and f["changesValue"] is pos and f["selected"] == [0] and f["inputOrder"]=="columns"
                         and f["rows"] == f["reached"] == 3 and f["syntax"] == ribbons_study.TABLES[c["model"]])
            else:
                _check(f["comparison"]=="unknown" and not f["complete"] and f["reasons"], "wrong status")
            if not regular:
                count["guardFailures"] += int(not sent or actual is not None
                                              or any(x is not None for x in (full,text,binary)))
        count["selected"] = int(sent)
        if regular:
            for name, keep in (("",sent), ("plain_",plain), ("binary_",absent), ("locate_",k in reached)):
                count[name+measure_study._matrix(pos,keep)] += 1
            count["unknown" if actual is None else "exact" if exact else "wrong"] += 1
        return count
    return dict(scan=scan, **{m:measure_study._summarize({k:c for k,c in rows.items() if c["model"]==m},grade)
                              for m in MODELS})


def layer(scores):
    return _json(list(site_panel.layer(scores,tasks(),MODELS,RULES,"positions.yml")))


def capture(root):
    rows = tasks()
    packet,times = record_panel.collect(rows,population(rows),RULES,QUEUE)
    start = perf_counter_ns()
    packet["controls"] = {k:controls(rows[k]) for k in packet["answers"]}
    times["controls"] = perf_counter_ns() - start
    scores = score(packet)
    root.mkdir(parents=True,exist_ok=False)
    (root/"positions.yml").write_bytes(finite_positions.render(RULES))
    (root/"layer.json").write_bytes(layer(scores))
    atlas._save(root/"checks.json",dict(engine=engine_digest(),registration=register(),timesNs=times,
                raw=branch_probe.save(root/"replies.json.gz",packet),scores=atlas._hash(scores)))


def observations(root=ROOT):
    meta = read(root/"checks.json")
    _check(register()==meta["registration"] and finite_positions.render(RULES)==(root/"positions.yml").read_bytes(),
           "different inputs or rules")
    scores = score(branch_probe.load(root/"replies.json.gz",meta["raw"]))
    _check(atlas._hash(scores)==meta["scores"] and layer(scores)==(root/"layer.json").read_bytes(),
           "different result")
    return scores


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    values = observations(args.capture or ROOT)
    print(dict(sum((values[m]["total"] for m in MODELS), Counter())))
