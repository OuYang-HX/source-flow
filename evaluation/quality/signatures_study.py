"""Whole-method record review and positional checks for source declaration consensus."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
from zipfile import ZipFile

from evaluation.cwe.replay import engine_digest
from jstring.review import review
from jstring.review_queue import select
from . import atlas, branch_probe, result_shapes_study as baseline, signature_cards
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "signatures"
SUPPORT = "a727fd0356978887a27706a0c4f35732c87cb4677ad9caf565a9427607c5fbe5"
OPTIONS = dict(group="snapshot-results")
QUEUE = "discarded-result"
TAGS = {"discardedValue":"value", "unknownResult":"unknown", "voidCall":"void"}
OLD = baseline.old
MAIN = "Lesson.java"


def register():
    return dict(previous=baseline.register(), support=SUPPORT, adapter=digest(Path(__file__)),
                cards=atlas._hash(list(signature_cards.cards())), options=OPTIONS, queue=QUEUE)


def _support(archive):
    # The enclosing archive was verified before this function is called.
    with ZipFile(archive) as z:
        paths = sorted(p for p in z.namelist() if p.endswith(".java") and "/testcasesupport/" in "/"+p)
        files = {f"Source{i}.java":z.read(p) for i,p in enumerate(paths)}
    _check(len(files)==10 and sha256(b"".join(sha256(b).digest() for b in files.values())).hexdigest()==SUPPORT,
           "different support declarations")
    return files


def run(files, path, spans, times, group):
    data = files[path]
    records = [dict(file=path, ruleId="method", text=data[a:b].decode(), range=dict(byteOffset=dict(start=a,end=b)))
               for a,b in spans]
    begin = perf_counter_ns()
    report = review(None, files, records, facts=OLD.FACT, contract=OPTIONS, whole_match=True)
    kept, summary = select(report, QUEUE)
    times[group] += perf_counter_ns()-begin
    _check(len(spans) == summary["pending"] == len(report["items"]), "missing review item")
    lookup = {}
    for item in report["items"]:
        side = item["after"]
        a,b = (side["byteOffset"][k] for k in ("start","end"))
        _check((a,b) not in lookup, "duplicate review item")
        f = side["facts"][OLD.FACT]
        row = dict(kept=any(item is i for i in kept), events=[])
        _check(f["complete"] and f["group"] == OPTIONS["group"] and f["assumptions"] and not f["reasons"],
               "unverified method structure")
        for e in f["events"]:
            kind = TAGS[e["tag"]]
            i,j = (e["site"]["byteOffset"][k] for k in ("start","end"))
            _check(a <= i < j <= b and e["site"]["line"] == data[:i].count(b"\n")+1, "invalid call point")
            support = []
            for site in e["support"]:
                source = files[site["file"]]
                x,y = (site["byteOffset"][k] for k in ("start","end"))
                _check(0<=x<y<=len(source) and source[:x].count(b"\n")+1 == site["line"]
                       and (source[x:y]==b"void") == (kind=="void"), "conflicting declaration evidence")
                support.append([sorted(files).index(site["file"]),x,y])
            row["events"].append(dict(kind=kind, span=[i,j], support=support))
        lookup[a,b] = row
    return [lookup[a,b] for a,b in spans]


def record(row):
    events = row["events"]
    counts = Counter(calls=len(events), methods=1, kept=int(row["kept"]))
    for e in events:
        n = len(e["support"])
        _check(e["kind"] in TAGS.values() and (n==0 if e["kind"]=="unknown" else 1<=n<=16)
               and all(type(k) is type(i) is type(j) is int and 0<=k and 0<=i<j for k,i,j in e["support"]),
               "bad return evidence")
        counts[e["kind"]] += 1
        counts["multiple"] += int(n > 1)
    _check(type(row["kept"]) is bool and
           (row["kept"] or events and counts["void"]==len(events)), "suppressed an unresolved result")
    counts["unresolved"] = int(not counts["value"] and bool(counts["unknown"]))
    counts["onlyVoid"] = int(bool(events) and counts["void"]==len(events))
    return counts


def _exercise(packet):
    cards = {c["key"]:c for c in signature_cards.cards()}
    _check(cards.keys()==packet.keys(), "different hand exercises")
    scores = defaultdict(Counter)
    for key, c in cards.items():
        row = packet[key]
        actual = [e["kind"] for e in row["events"]]
        counts = record(row)
        for a,b in zip(c["expected"], actual, strict=True):
            counts["exact" if a==b else "abstained" if b=="unknown" else "wrong"] += 1
        scores[c["split"]].update(counts)
    return dict(scores)


def score(packet):
    reference = branch_probe.load(OLD.ROOT/"replies.json.gz", baseline.REFERENCE)
    cohort = OLD.baseline()
    scores = dict(exercise=_exercise(packet["exercise"]))
    for model in ("alone", "withSupport"):
        rows = packet[model]
        _check(rows.keys()==reference.keys(), "different files")
        total, splits = Counter(), defaultdict(Counter)
        for key, original in reference.items():
            c = cohort.get(key)
            for index,(old,row) in enumerate(zip(original,rows[key],strict=True)):
                points = [loc[0] for tag,loc in old["marks"] if tag=="discardedCall"]
                _check([e["span"] for e in row["events"]]==points, "changed call positions")
                counts = record(row)
                total.update(counts)
                if c is None or c["cwe"]!=252:
                    continue
                part = splits[c["split"]]
                label = c["methods"][index]["label"]
                if label is None:
                    part["unlabelled"] += 1
                    part["unlabelledKept"] += int(row["kept"])
                    continue
                part.update(counts)
                for mode, selected in (("known",bool(counts["value"])),("review",row["kept"])):
                    col = ("tp" if label else "fp") if selected else ("fn" if label else "tn")
                    part[mode+"_"+col] += 1
        subset = sum(splits.values(), Counter())
        _check((total["methods"],total["calls"],subset["methods"],subset["unlabelled"],subset["calls"])
               == (1897,5305,47,36,341), "changed cohort")
        scores[model] = dict(total=total, splits=dict(splits), subset=subset)
    return scores


def capture(archive, folder):
    source = OLD.prior.syntax._inputs(archive)
    support = _support(archive)
    packet = dict(exercise={}, alone={}, withSupport={})
    times = Counter()
    for c in signature_cards.cards():
        files = {k:v.encode() for k,v in c["files"].items()}
        result, = run(files, c["file"], [[c["start"],c["end"]]], times, "exercise")
        packet["exercise"][c["key"]] = result
    for c in OLD.prior.packets()[0]["cases"]:
        num = c["number"]
        data = source.pop(OLD.prior.runtime._name(num))[-1]
        _check(sha256(data).hexdigest()==c["sha256"], "changed source")
        for model, deps in (("alone", {}), ("withSupport", support)):
            packet[model][str(num)] = run({MAIN:data,**deps}, MAIN, c["declarations"], times, model)
    _check(not source, "missing case")
    scores = score(packet)
    folder.mkdir(exist_ok=False, parents=True)
    atlas._save(folder/"checks.json", dict(engine=engine_digest(), registration=register(), timesNs=times,
                raw=branch_probe.save(folder/"replies.json.gz", packet), scores=scores))


def observations(folder=ROOT):
    check = read(folder/"checks.json")
    _check(register()==check["registration"], "changed return declaration study")
    scores = score(branch_probe.load(folder/"replies.json.gz", check["raw"]))
    _check(scores==check["scores"], "changed declaration results")
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    if args.capture:
        _check(args.archive, "missing archive")
        capture(args.archive, args.capture)
    print(observations(args.capture or ROOT))
