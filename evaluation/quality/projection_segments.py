"""A separate segment question, with public column and row-marker readings fixed."""
import argparse
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from . import projection_segment_cases as cards, row_lineage as previous
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "projection_segments"
FACT = "sql_output_segments"
base, prior = previous.base, previous.prior


def register():
    return dict(script=digest(Path(__file__)), labels=digest(Path(cards.__file__)),
                registration=previous.registration(), baseline=digest(previous.ROOT/"answers.json"))


def _query(name, data, span, fact):
    reply = base.Inspector({name:data}).decide(base.Request(name, *span, fact))
    status = reply.reason.value
    _check(status in base._DECISIONS, "unexpected decision")
    return status, reply.answer["facts"][fact] if status == "solved" else None


def _text(data, point):
    a,b = (point["byteOffset"][k] for k in ("start","end"))
    _check(0 <= a < b <= len(data) and data[:a].count(b"\n")+1 == point["line"], "wrong position")
    return data[a:b].decode()


def classroom(rows):
    cases = cards.cases()
    _check(len({c["source"] for c in cases})==len(rows)==len(cases)==38 and
           set(rows) == {c["id"] for c in cases}, "changed segment inventory")
    groups = dict(calibration=Counter(), heldout=Counter())
    for c in cases:
        stats = groups[c["split"]]
        answer = rows[c["id"]]
        stats["inputs"] += 1
        expected = c["outputs"]
        if expected is None:
            stats["guards"] += 1
            stats["guardFailures"] += int(answer["status"]=="solved")
            continue
        if answer["status"] != "solved":
            stats["unknown"] += 1
            continue
        fact, data = answer["fact"], c["source"].encode()
        target = _text(data, fact["target"]) if fact.get("target") else None
        observed = []
        for output in fact["outputs"]:
            observed.append(dict(kind=output["kind"], label=_text(data, output["label"]),
                                 sources=sorted([_text(data, r["table"]), _text(data, r["column"])]
                                                for r in output["sources"])))
        match = (target==c["target"] and observed==[dict(o,sources=sorted(o["sources"])) for o in expected]
                 and fact["widthKnown"] is all(o["kind"] != "wildcard" for o in expected))
        stats["exact" if match else "wrong"] += 1
    return groups


def compare(packet):
    baseline = read(previous.ROOT/"answers.json")
    prior_packet = prior.seed()
    _check(baseline.keys()==packet["public"].keys(), "changed public sites")
    def reading(rows, counts):
        return {k:dict(r["columns"], actual=sorted(set(r["columns"]["actual"]) |
                     (set(r["wildcards"]) if counts else set()))) for k,r in rows.items()}
    results = dict(classroom=classroom(packet["classroom"]))
    for label, counts in (("columns",False),("withMarkers",True)):
        old = reading(baseline, counts)
        now = reading(packet["public"], counts)
        results[label] = prior.compare(dict(prior_packet,answers=old), now)
        results[label]["previouslySolvedChanged"] = sum(old[k]["status"]=="solved" and old[k]!=now[k] for k in old)
    return results


def capture(fixtures, dest):
    previous.observations()
    source = prior.seed()
    rows, files = base.roster(fixtures)
    _check(rows == source["roster"], "different public inputs")
    reference = read(previous.ROOT/"answers.json")
    packet = dict(public={},classroom={})
    times = Counter()
    for i,(name,(key, sql, _)) in enumerate(files.items()):
        span = base._pick(source["hits"][name])
        _check(span, "unlocated assertion")
        data = sql.encode()
        for mode in ((FACT,base.FACT) if i%2 else (base.FACT,FACT)):
            start = perf_counter_ns()
            status, fact = _query(name, data, span, mode)
            cols = dict(status=status,actual=base.endpoints(data,fact) if fact else [])
            answer = dict(columns=cols,wildcards=previous._wildcards(data,fact) if fact else [])
            times[mode] += perf_counter_ns()-start
            if mode==base.FACT:
                _check(answer == reference[key], "strict query changed")
            else:
                packet["public"][key] = answer
    start = perf_counter_ns()
    for case in cards.cases():
        data = case["source"].encode()
        status, fact = _query("page.sql",data,(0,len(data)),FACT)
        packet["classroom"][case["id"]] = dict(status=status,fact=fact)
    times["classroom"] = perf_counter_ns()-start
    checks = dict(registration=register(),engine=base.engine_digest(),receipt=base._hash(packet),
                  scores=compare(packet),timesNs=times)
    dest.mkdir(parents=True,exist_ok=False)
    (dest/"answers.json").write_bytes(_json(packet))
    (dest/"checks.json").write_bytes(_json(checks))


def observations(folder=ROOT):
    x, packet = read(folder/"checks.json"), read(folder/"answers.json")
    _check(register()==x["registration"] and base._hash(packet)==x["receipt"], "changed segment inputs")
    scores = compare(packet)
    _check(scores==x["scores"], "different results")
    return scores


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixtures", type=Path)
    p.add_argument("--capture", type=Path)
    args = p.parse_args()
    if args.capture:
        capture(args.fixtures, args.capture)
    print(observations(args.capture or ROOT))
