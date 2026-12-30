"""Audit the first capture, old routes, reverse replay and syntax-only anchors."""
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from evaluation.cwe.replay import engine_digest
from jstring import Inspector, Request
from . import batches, contextual_evidence, decisions_study as previous, transfer_cases as panel, transfer_cost
from .formal_locator import locate
from .replay import _check, _json, _write
from .scaling import digest, read
from .structural import _sha

ENGINE = "423fb4c676c00763edc7547c21640b48288f0e002015fbc5243277ff7a4d6932"
REGISTRATION = "139473636d1f3d658040f4dc4bba105d4f04b1b17e44f361cd3648497dcb6405"
ROOT = previous.ROOT.parent / "transfers"
CONTRACT = "Designated input must be copied to this formal on every listed call chain. No alternative channels."
HOSTS = ("linux-a", "linux-b", "windows")


def locations(binary, rows):
    positions = {}
    for lang in sorted({c["language"] for c in rows}):
        sources = {c["id"]: c["source"] for c in rows if c["language"] == lang}
        positions.update(locate(binary, lang, sources))
    return positions


def _request(c):
    entry = dict(file=c["file"], **c["entry"]["byteOffset"])
    return Request(c["file"], **c["receiver"]["byteOffset"], fact="input_transfer", contract={"entry": entry})


def _check_live(folder, rows, current, prior, anchors, binary):
    _check(binary and locations(binary, rows) == anchors, "changed parameter anchors")
    with TemporaryDirectory() as tmp:
        path = panel.collect(Inspector, Request, Path(tmp) / "raw.json")
        _check(path.read_bytes() == (folder / "raw.json").read_bytes(), "different first capture")
    for row in reversed(rows):
        key, req = row["id"], _request(row)
        view = Inspector({req.file: row["source"]})
        args = (req.file, req.start, req.end)
        _check(view.at(*args, facts="argument_sources") == prior[key], "old argument positions")
        a, b = view.decide_many([req, req])
        _check(a.to_dict() == b.to_dict() == current[key]["raw"], "different reverse answers")
        _check(view.assess(*args, fact=req.fact, contract=req.contract) == a.answer, "assess changed")
        _check(view.at(*args, facts="argument_sources") == prior[key], "prior query changed")


def _pairs(paths):
    return Counter((tuple(panel.point(p["call"]) for p in item["steps"]
                          if p["kind"] == "parameter-argument"), panel.point(item["terminal"]["site"]))
                   for item in paths)


def _targets(routes):
    return Counter((tuple(map(panel.point, r["calls"])), panel.point(r["origin"])) for r in routes)


def _check_anchors(row, points):
    labels = {(p["start"], p["end"]) for p in points}
    _check(len(labels) == len(points) and all(type(b) is int and type(e) is int
           and 0 <= b < e <= len(row["source"].encode()) for b, e in labels), "invalid anchor")
    selected = [row[k]["byteOffset"] for k in ("entry", "receiver")]
    _check(selected[0] != selected[1] and all(p in points for p in selected), "missing selected role")
    return dict(positions=len(points), selected=len(selected), unassigned=len(points) - len(selected))


def _row(row, item):
    raw = item["raw"]
    fact = raw["answer"]["facts"]["input_transfer"]
    _check(raw["reason"] == fact["status"] and fact["reasons"] == raw["diagnostics"]
           and fact["complete"] is (raw["reason"] == "solved"), "inconsistent decision")
    if not fact["complete"]:
        _check(fact["status"] in {"unsupported", "exhausted"} and fact["reasons"] and
               not fact["routes"] and fact["comparison"] == "unknown", "partial evidence")
    else:
        _check(all(route["calls"] == [s["call"] for s in route["steps"] if "call" in s]
                   for route in fact["routes"]), "call positions differ from steps")
    return fact


def evidence(folder=ROOT, *, live=False, binary=None):
    identity, rows = panel.frozen()
    _check(identity == REGISTRATION and rows == list(panel.fixtures()), "registration mismatch")
    score = panel.score(folder / "raw.json")
    _check(score == read(folder / "score.json") and score["success"], "different first grade")
    current = read(folder / "raw.json")["rows"]
    prior, anchors, repeats = (read(folder / name) for name in ("previous.json", "anchors.json", "replay.json"))
    _check(current.keys() == prior.keys() == anchors.keys() == repeats.keys() and len(rows) == len(current),
           "inconsistent query sets")
    if live:
        _check_live(folder, rows, current, prior, anchors, binary)
    syntax, old, now, guards = Counter(), Counter(), Counter(), Counter()
    by_language, accounted = defaultdict(Counter), defaultdict(Counter)
    changed = []
    for row in rows:
        key, lang = row["id"], row["language"]
        syntax.update(_check_anchors(row, anchors[key]))
        raw = current[key]["raw"]
        _check(repeats[key] == [_sha(_json(v)) for v in (raw, raw, prior[key])], "different reverse digest")
        fact = _row(row, current[key])
        grade = score["outcomes"][key]
        group = by_language[lang]
        group[row["group"] + "/" + grade] += 1
        if row["group"] == "guard":
            guards[fact["status"]] += 1
            _check(grade in {"correct", "unresolved"}, "unexpected guard result")
            continue
        before = prior[key]["facts"]["argument_sources"]
        first, target = _pairs(before["paths"]), _targets(row["routes"])
        _check(grade == "correct" and _targets(fact["routes"]) == target, "incorrect route set")
        if first != target:
            changed.append(key)
        matched = (first & target).total()
        old.update(questions=1, complete=int(before["complete"]), fullSet=int(first == target),
                   reported=first.total(), expected=target.total(), matched=matched)
        old["completeAndFullSet"] += int(before["complete"] and first == target)
        now.update(questions=1, routes=len(fact["routes"]))
        now[fact["comparison"]] += 1
        group.update(oldFullSet=int(first == target), newFullSet=1, matched=matched, expected=target.total())
        contextual_evidence._record(accounted, 1475, row["file"], row["comparison"] != "all-copies",
                                    fact["comparison"] != "all-copies", conditional=True)
    cells = []
    _check(len(accounted) == len(panel.LANGS), "incomplete grammar set")
    for (code, lang), count in sorted(accounted.items()):
        _check(count["correctPositive"] and count["correctNegative"] and not count["wrong"],
               "missing two-sided classroom evidence")
        cells.append(dict(cwe=code, language=lang, contract=CONTRACT, **{k: count[k] for k in previous.FIELDS}))
    return cells, dict(registration=identity, syntax=syntax, before=old, after=now, guards=guards,
                       previousDifferences=changed, byLanguage=by_language, grades=score["counts"],
                       unconditionalQueue=sum(c["positive"] + c["negative"] for c in cells))


def timings(folder=ROOT):
    return {host: transfer_cost.summarize(folder / (host + ".jsonl")) for host in HOSTS}


def build(prior, out, *, binary):
    engine = engine_digest()
    cells, metrics = evidence(live=True, binary=binary)
    _check(engine == engine_digest(), "engine changed")
    out.mkdir(parents=True)
    _write(out, "observations", metrics)
    _write(out, "summary", dict(schema=1, engineSha256=engine, panels=metrics,
                                evidence={"observations.json": _sha(_json(metrics))}))
    return batches.assemble(prior, out, previous.ROOT, cells, metrics)
