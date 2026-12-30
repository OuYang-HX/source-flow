"""Replay strict answers without changing either of the earlier graders."""
from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from jstring import Inspector, Request
from evaluation.cwe.replay import engine_digest
from . import (batches, joins, boolean_transfer as booleans, contextual_evidence, decision_depth as depth,
               decision_panel as panel, logic, totals_confirmation as forms, totals_study as totals)
from .replay import _check, _json, _write
from .scaling import digest, read
from .structural import _sha

ROOT = totals.ROOT.parent / "decisions"
ENGINE = "5c5ae47536b88ead49add43fd09261b32ecf99f0a5d9bbfe75a68f4a77874902"
DEPTH = "a8e65ee528410c2b7c5d56c7bbac5cb78aa3c064465d971be9c0683f0a1acc91"
FIELDS = ("positive", "negative", "positiveMissed", "negativeRetained", "unknown")


def compare_archive(cases, binary):
    from evaluation.quality import storage_values_exercises as source
    from evaluation.quality.scaling import digest, read
    from evaluation.quality.replay import _check, _json
    from hashlib import sha256
    from pathlib import Path
    old = read(source.ROOT / "replay.json")
    measured = source.measure()
    before, after = old.pop("engine"), measured.pop("engine")
    old.pop("elapsedNs")
    measured.pop("elapsedNs")
    rows = [source.solve(row) for row in cases]
    measured["matrix"] = rows
    measured["matrixStable"] = rows == [source.solve(row) for row in reversed(cases)][::-1]
    _check(old == measured and measured["stable"] and measured["matrixStable"],
           "different frozen source answers")
    _check(read(source.ROOT / "matrix.json")["frozen"] == before and
           digest(Path(source.storage_values.__file__)) == after, "unexpected engine identity")
    if binary is not None:
        _check(source.locations(binary) == read(source.ROOT / "locator.json"), "different SQL anchors")
    return dict(original=before, current=after, rows=len(old["rows"]), matrix=len(rows),
                stable=measured["stable"], matrixStable=measured["matrixStable"],
                inputHash=sha256(_json(cases)).hexdigest(),
                responseHash=sha256(_json(measured)).hexdigest())


def _probe():
    for row in booleans.panel():
        file = row["file"]
        span = row["byteOffset"]
        view = Inspector({file: row["source"]})
        decision = view.decide(Request(file, span["start"], span["end"], booleans.FACT, row["contract"]))
        yield dict(id=row["id"], **decision.to_dict())


def capture(path, binary):
    """Write a new archive from public entry points. Never overwrite the prior run."""
    path.mkdir(parents=True)
    panel.collect(Inspector, Request, path)
    panel.score(path)
    forms.collect(Inspector, path / "candidate.json")
    depth.collect(Inspector, Request, path / "depth")
    totals.capture(path / "counts", binary)
    (path / "typed.jsonl").write_bytes(b"".join(booleans.encode(row) + b"\n" for row in _probe()))


def _mixed(folder):
    # The frozen scorer writes an exclusive new record alongside the supplied raw data.
    with TemporaryDirectory() as tmp:
        copy = Path(tmp)
        (copy / "raw.json").write_bytes((folder / "raw.json").read_bytes())
        summary = panel.score(copy)
    _check(summary == read(folder / "score.json"), "mixed score changed")
    result = {k: v for k, v in summary.items() if k != "failures"}
    result["differences"] = [dict(case=row["case"], mode=row["mode"], actual=row["observed"]["reason"],
                                  expected=row["expected"]) for row in summary["failures"]]
    return result


def _typed(path):
    first = logic._load("forward")["entries"]
    categories, original = Counter(), Counter()
    replies = map(json.loads, path.read_bytes().splitlines())
    for q, old, r in zip(booleans.panel(), first, replies, strict=True):
        _check(q["id"] == old["id"] == r["id"], "Boolean position")
        before = old["replies"][0]
        if r["reason"] == "solved":
            _check(r["answer"] == before and booleans.matches(q, before), "different solved fact")
        else:
            _check(r["diagnostics"] and not before.get("facts", {}).get(booleans.FACT, {}).get("complete"),
                   "previous conclusion lost")
        original[logic.classification(before) + "/" + r["reason"]] += 1
        categories[r["reason"]] += 1
    return dict(reasons=categories, original=original)


def _confirmation(folder):
    first, current = folder / "prior.json", folder / "candidate.json"
    a, b = forms.score(first), forms.score(current)
    groups = defaultdict(Counter)
    for row, x, y in zip(forms.frozen()[1], read(first)["answers"], read(current)["answers"], strict=True):
        before, after = (forms.check(row, v)[0] for v in (x, y))
        lang = Path(row["file"]).suffix[1:]
        key = "guard" if row["guard"] else "scored"
        count = groups[lang + "/" + key]
        count.update(total=1, prior=int(before), current=int(after), wrong=int(forms.check(row, y)[1]),
                     lost=int(before and not after), new=int(after and not before))
        if not after:
            count.update(y.get("reasons", ["unclassified"]))
    return dict(prior=a, current=b, groups=groups)


def _calls(folder, confirmation):
    registered = totals.panel
    with totals.registration():
        cases = list(registered.frozen())
        measures = registered.score(folder / "joint.jsonl")
    _check(measures == read(folder / "score.json"), "different joint grade")
    before = registered.read(totals.ROOT / "joint.jsonl")
    after = registered.read(folder / "joint.jsonl")
    _check((folder / "batched.jsonl").read_bytes() == (totals.ROOT / "batched.jsonl").read_bytes(),
           "locator drift")
    counts, control, by_lang = defaultdict(Counter), Counter(), defaultdict(Counter)
    changes = []
    for (row, sel), prior, result, score in zip(cases, before, after, measures["details"], strict=True):
        x, y = (v["records"][0]["result"]["facts"]["call_totals"] for v in (prior, result))
        _check(sel["exact"] and prior["file"] == row["file"] == result["file"] and
               score["verdict"] == "pass", "expected first exact development replay")
        _check(not x["complete"] or prior == result, "prior bounds or evidence changed")
        lang = row["language"]
        if prior != result:
            changes.append(dict(file=row["file"], prior=x["comparison"], current=y["comparison"],
                                previousReasons=x["reasons"], reasons=y["reasons"]))
        if row["truth"]["complete"]:
            counts_by_language = by_lang[lang]
            counts_by_language.update(samples=1, before=int(x["complete"]), after=int(y["complete"]))
            code = totals.SCENARIOS[row["role"]][0]
            contextual_evidence._record(counts, code, row["file"],
                int(row["truth"]["maxCount"]) > row["maximum"],
                int(y["maxCount"]) > row["maximum"], conditional=True)
        else:
            _check(not y["complete"] and y["comparison"] == "unknown", "guarded count")
            control[lang] += 1

    sums = {}
    for mode, source in (("prior", totals.ROOT), ("current", folder)):
        singles = iter(registered.read(source / "singles.jsonl"))
        results = defaultdict(Counter)
        for row, _ in cases:
            if row["language"] not in ("java", "python"):
                continue
            one = next(singles)
            _check(row["file"] == one["file"], "individual site order")
            bounds = totals._sum(row, one["answers"])
            results[row["language"]][totals._grade(row["truth"], bounds, row["maximum"])] += 1
        _check(next(singles, None) is None, "additional answers")
        sums[mode] = results

    previous = batches.catalog._published(totals.ROOT)
    cells, retained = [], []
    contracts = dict(totals.SCENARIOS.values())
    for (code, lang), count in sorted(counts.items()):
        _check(not confirmation["current"]["unsafe"] and not confirmation["current"]["guard_failures"]
               and count["correctPositive"] and count["correctNegative"] and not count["wrong"]
               and control[lang], "insufficient two-sided evidence")
        item = dict(cwe=code, language=lang, contract=contracts[code], **{k: count[k] for k in FIELDS})
        if (code, lang) in previous:
            _check(item == previous[code, lang], "changed prior call cell")
            retained.append(item)
        else:
            cells.append(item)
    return cells, dict(retained=retained, grades=measures["counts"], byLanguage=by_lang, guards=control, sums=sums, changes=changes,
                       unconditionalQueue=measures["unconditionalQueue"])


def evidence(folder=ROOT, *, live=False, binary=None):
    if live:
        _check(binary, "supply ast-grep")
        with TemporaryDirectory() as tmp:
            scratch = Path(tmp) / "fresh"
            capture(scratch, binary)
            for file in scratch.rglob("*"):
                if file.is_file() and file.name != "capture.json":
                    raw = file.read_bytes().replace(b"\r\n", b"\n")
                    _check(raw == (folder / file.relative_to(scratch)).read_bytes(),
                           "public answer changed " + file.name)
    _check(digest(folder / "depth/register.jsonl") == DEPTH, "depth registration changed")
    if live:
        stored = read(folder / "sql-transfer.json")
        fresh = compare_archive(read(folder / "sql-table.json"), binary)
        _check(stored == fresh, "different SQL transfer")
    confirmation = _confirmation(folder)
    cells, counts = _calls(folder / "counts", confirmation)
    return cells, dict(confirmation=confirmation, mixed=_mixed(folder), depth=depth.score(folder / "depth"),
                       reasons=_typed(folder / "typed.jsonl"), counts=counts)


def build(previous, out, *, binary):
    inputs = engine_digest()
    cells, metrics = evidence(live=True, binary=binary)
    _check(inputs == engine_digest(), "engine changed")
    out.mkdir(parents=True)
    _write(out, "observations", metrics)
    _write(out, "summary", dict(schema=1, engineSha256=inputs, panels=metrics,
                                evidence={"observations.json": _sha(_json(metrics))}))
    # Rebuild both stages on the current engine. The old C and Python
    # answers changed, so the older joint-answer ledger is not equivalent.
    retained = metrics["counts"]["retained"]
    with TemporaryDirectory() as tmp:
        stage = Path(tmp)
        _write(stage, "counts", metrics["counts"])
        _write(stage, "summary", dict(schema=1, engineSha256=inputs,
                                       evidence={"counts.json": digest(stage / "counts.json")}))
        batches.assemble(previous, stage, joins.ROOT, retained, metrics["counts"])
        return batches.assemble(stage, out, totals.ROOT, cells, metrics)
