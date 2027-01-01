"""Pair Java declaration results with all previously observed direct call statements."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import atlas, branch_probe, method_lessons as old
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "result_shapes"
OPTIONS = dict(group="results")
REFERENCE = "6a28540c349e57027ded65d456ab87e0e3925b641a811d0b30eec0c4032d8756"
TAGS = {"discardedValue","voidCall","unknownResult"}


def register():
    return dict(previous=REFERENCE, options=OPTIONS, declaration=old.register(), adapter=digest(Path(__file__)))


def _locations(reply, data, bounds):
    if reply["reason"] != "solved":
        return None
    proof = reply["answer"]["facts"][old.FACT]
    _check(proof["group"] == "results" and proof["complete"] and proof["assumptions"] and not proof["reasons"]
           and proof["site"]["byteOffset"] == dict(start=bounds[0],end=bounds[1]), "bad declaration result")
    items = []
    for event in proof["events"]:
        points = []
        for site in [event["site"], *event["support"]]:
            i,j = (site["byteOffset"][k] for k in ("start","end"))
            _check(0 <= i < j <= len(data) and data[:i].count(b"\n")+1 == site["line"]
                   and data[i:j].decode().strip(), "declaration position outside source")
            points.append([i,j])
        if len(points) == 2:
            a,b = points[1]
            _check((data[a:b] == b"void") == (event["tag"] == "voidCall"), "conflicting declaration spelling")
        items.append([event["tag"], points])
    return items


def score(packet):
    reference = branch_probe.load(old.ROOT/"replies.json.gz", REFERENCE)
    cohort = old.baseline()
    _check(reference.keys() == packet.keys(), "changed Java file list")
    total, cells = Counter(), defaultdict(Counter)
    for k, responses in reference.items():
        original = cohort.get(k)
        for index, (earlier, marks) in enumerate(zip(responses, packet[k], strict=True)):
            expected = [loc[0] for tag,loc in earlier["marks"] if tag == "discardedCall"]
            total.update(methods=1, calls=len(expected))
            if marks is None:
                total["missing"] += 1
                tags = Counter(unknownResult=len(expected))
            else:
                _check([points[0] for _,points in marks] == expected, "changed call population")
                for tag, points in marks:
                    _check(tag in TAGS and len(points) == (1 if tag=="unknownResult" else 2)
                           and all(type(i) is type(j) is int and 0 <= i < j for i,j in points),
                           "unverified Java return evidence")
                tags = Counter(tag for tag,_ in marks)
            total.update(tags)
            if not original or original["cwe"] != 252:
                continue
            method = original["methods"][index]
            cell = cells[original["split"]]
            if method["label"] is None:
                cell["unlabelled"] += 1
                continue
            cell.update(tags)
            cell["labelled"] += 1
            fixed = bool(tags["discardedValue"])
            unknown = not fixed and (marks is None or bool(tags["unknownResult"]))
            cell["undecided"] += int(unknown)
            for mode, selected in (("shape", bool(expected)), ("value", fixed), ("review", fixed or unknown)):
                col = ("tp" if method["label"] else "fp") if selected else ("fn" if method["label"] else "tn")
                cell[mode+"_"+col] += 1
    overall = sum(cells.values(), Counter())
    _check(total["methods"] == 1897 and overall["labelled"] == 47 and overall["shape_tp"] == 17
           and overall["shape_fp"] == 30, "changed problem denominator")
    return dict(total=total, overall=overall, splits=dict(cells))


def capture(archive, folder):
    source = old.prior.syntax._inputs(archive)
    packet, times = {}, Counter()
    for c in old.prior.packets()[0]["cases"]:
        num = c["number"]
        ordinal, _, _, data = source.pop(old.prior.runtime._name(num))
        _check(ordinal == num and sha256(data).hexdigest() == c["sha256"], "changed input bytes")
        path = "Lesson.java"
        begin = perf_counter_ns()
        inspector = Inspector({path:data})
        reqs = [Request(path,a,b,old.FACT,OPTIONS) for a,b in c["declarations"]]
        results = [r.to_dict() for r in inspector.decide_many(reqs)]
        times["analysis"] += perf_counter_ns() - begin
        packet[str(num)] = [_locations(r,data,span) for r,span in zip(results,c["declarations"],strict=True)]
    _check(not source, "missing declarations")
    scores = score(packet)
    folder.mkdir(exist_ok=False, parents=True)
    atlas._save(folder/"checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder/"replies.json.gz", packet), scores=scores))


def observations(folder=ROOT):
    stamp = read(folder/"checks.json")
    _check(register() == stamp["registration"], "changed Java results plan")
    scores = score(branch_probe.load(folder/"replies.json.gz", stamp["raw"]))
    _check(scores == stamp["scores"], "changed Java results")
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if args.capture:
        _check(args.archive, "missing original archive")
        capture(args.archive, args.capture)
    print(dict(observations(args.capture or ROOT)["overall"]))
