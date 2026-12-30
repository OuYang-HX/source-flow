"""Reproduce three ways of counting visits in the same inert functions."""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from jstring import Inspector
from evaluation.cwe.grammars import arguments
from evaluation.cwe.replay import engine_digest
from . import batches, contextual_evidence, joins, updates
from .call_panel.evaluation.quality import call_budget_panel as panel
from .call_panel.evaluation.quality import call_budget_panel_rules as locators
from .replay import _check, _json, _write
from .scaling import digest, read
from .structural import _sha

ROOT = updates.ROOT.parent / "totals"
ENGINE = "31b429f30f60a6089a8b16418eeb9943dc88beb3005fca9a3686438e342ca356"
LOCK = "e081748ff6ed4d10bd2ecf5c50a9a814b987f3160d35b50ec047a657c6e89144"
RAW = "5c60812a547c86f12ac1c605961137aba3bccfbf875f0f091f4404e5313b6155"
SCENARIOS = {"client": (1073, "explicit-unbatched-manager-reads-may-exceed-limit"),
             "server": (1060, "explicit-unbatched-server-queries-may-exceed-limit")}


@contextmanager
def registration():
    """Adapt native Windows separators only. Keep the published seven checksums."""
    manifest = panel.OUT / "SHA256SUMS"
    _check(digest(manifest) == LOCK, "registration digest")
    native = panel.manifest

    def portable():
        return native().replace("\\", "/")

    _check(portable().encode() == manifest.read_bytes(), "registered files changed")
    with patch.object(panel, "manifest", portable):
        yield


def _batch(binary, lang, rows, folder):
    # Decorations, positions and name tests are those of the original locator.
    # Amortize CLI startup by sending one group per language.
    kind = {"python": "function_definition", "java": "method_declaration", "rust": "function_item",
            "c": "function_definition", "cpp": "function_definition"}.get(lang, "function_declaration")
    base = folder / "art"
    base.mkdir()
    entries = {}
    for item in rows:
        file = item["file"]
        _check(Path(file).name == file and file not in entries, "expected distinct lesson names")
        (base / file).write_bytes(item["source"].encode())
        entries[file] = []
    command = [binary, "run", "-l", lang, "-k", kind, "--json=compact",
               *arguments(lang, folder), "art"]
    result = subprocess.run(command, cwd=folder, capture_output=True, check=True)
    for match in json.loads(result.stdout):
        file = Path(match["file"]).name
        entries[file].append(match["range"]["byteOffset"])
    for item in rows:
        def registered(language, source, anchor):
            _check((language, source, anchor) == (lang, item["source"], kind), "changed selection")
            return entries[item["file"]]

        with patch.object(locators, "entries", registered):
            yield panel.locate(item)


def select(binary):
    binary = str(Path(shutil.which(binary) or binary).resolve())
    groups = defaultdict(list)
    with registration():
        records = list(panel.frozen())
    for case, _ in records:
        groups[case["language"]].append(case)
    result = []
    for lang, group in groups.items():
        with TemporaryDirectory() as folder:
            result.extend(_batch(binary, lang, group, Path(folder)))
    _check(result == [x for _, x in records], "selection changed")
    return result


def single_answers(inspector=Inspector):
    """Do not assume adjacent decisions are independently feasible."""
    with registration():
        rows = list(panel.frozen())
    for row, selection in rows:
        if row["language"] not in ("java", "python"):
            continue
        file = row["file"]
        view = inspector({file: row["source"]})
        hit, = selection["hits"]
        spans = [(s["start"], s["end"]) for s in hit["sites"]]
        yield dict(file=file, answers=view.at_many(file, spans, facts="invocations"))


def capture(out, binary):
    """Require a new directory, retaining failures and examples for separate grading."""
    out.mkdir(parents=True)
    with registration():
        panel.collect(Inspector, out / "joint.jsonl")
        _write(out, "score", panel.score(out / "joint.jsonl"))
    (out / "singles.jsonl").write_bytes(panel.lines(single_answers()).encode())
    (out / "batched.jsonl").write_bytes(panel.lines(select(binary)).encode())
    _write(out, "capture", dict(engine=engine_digest(), joint=_sha(
        (out / "joint.jsonl").read_bytes().replace(b"\r\n", b"\n")),
        singles=digest(out / "singles.jsonl"), batched=digest(out / "batched.jsonl")))


def _sum(row, answers):
    facts = []
    for answer, site in zip(answers, row["sites"], strict=True):
        _check(answer["file"] == row["file"] and answer["byteOffset"] == site, "single-call position")
        fact = answer["facts"]["invocations"]
        if not fact["complete"]:
            return None
        facts.append(fact)
    return tuple(sum(int(f[key]) for f in facts) for key in ("minCount", "maxCount"))


def _grade(truth, bounds, maximum):
    if not truth["complete"]:
        return "declined" if bounds is None else "control-claim"
    if bounds is None:
        return "unknown"
    lo, hi = bounds
    if lo > int(truth["minCount"]) or hi < int(truth["maxCount"]):
        return "excludes"
    if lo != int(truth["minCount"]) or hi != int(truth["maxCount"]):
        return "wider"
    return "exact"


def _binary(truth, bounds, maximum):
    if not truth["complete"]:
        return "control"
    label = int(truth["maxCount"]) > maximum
    if bounds is None:
        return "unknown-positive" if label else "unknown-negative"
    return ("tp" if label else "fp") if bounds[1] > maximum else ("fn" if label else "tn")


def evidence(folder=ROOT, *, live=False, binary=None):
    with registration():
        cases = list(panel.frozen())
        score = panel.score(folder / "joint.jsonl")
    capture_id = read(folder / "capture.json")
    _check(capture_id["engine"] == ENGINE and capture_id["joint"] == RAW == digest(folder / "joint.jsonl")
           and capture_id["singles"] == digest(folder / "singles.jsonl")
           and capture_id["batched"] == digest(folder / "batched.jsonl"), "measurement identity")
    _check(score == read(folder / "score.json") and [r for r, _ in cases] == list(panel.cases()),
           "registered cases or grader changed")
    _check(panel.read(folder / "batched.jsonl") == [s for _, s in cases], "different anchors")
    if live:
        _check(binary, "provide ast-grep")
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            capture(path / "fresh", binary)
            for name in ("joint.jsonl", "score.json", "singles.jsonl", "batched.jsonl"):
                actual = (path / "fresh" / name).read_bytes().replace(b"\r\n", b"\n")
                _check(actual == (folder / name).read_bytes(), "public replay changed " + name)

    actual = panel.read(folder / "joint.jsonl")
    singles = iter(panel.read(folder / "singles.jsonl"))
    groups, classifiers, counts = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    errors, details, controls = Counter(), Counter(), Counter()
    total_sites = 0
    for (row, selected), reply, grade in zip(cases, actual, score["details"], strict=True):
        file, language = row["file"], row["language"]
        _check(file == reply["file"] == grade["file"] and selected["exact"], "position mismatch")
        record, = reply["records"]
        if "error" in record:
            errors[record["error"]] += 1
        answer = record.get("result", {})
        fact = answer.get("facts", {}).get("call_totals", {})
        _check(not fact or (answer["file"] == file and answer["byteOffset"] == row["span"]), "scope")
        truth, limit = row["truth"], row["maximum"]
        code, _ = SCENARIOS[row["role"]]
        total_sites += len(row["sites"])
        bounds = None
        if fact.get("complete"):
            bounds = int(fact["minCount"]), int(fact["maxCount"])
            _check(fact["assumptions"] and fact["comparison"] == panel.compare(*bounds, limit)
                   and grade["verdict"] == "pass", "unexpected complete claim")
        else:
            _check(fact.get("comparison", "unknown") == "unknown" and
                   not any(k in fact for k in ("minCount", "maxCount")), "residual bound")
            errors.update(fact.get("reasons", []))
        if not truth["complete"]:
            controls[language] += 1
        else:
            observed = None if bounds is None else bounds[1] > limit
            contextual_evidence._record(counts, code, file, int(truth["maxCount"]) > limit, observed,
                                        conditional=True)
        details[truth["comparison"] + "/" + fact.get("comparison", "error")] += 1
        size = len(row["sites"])
        estimates = {"occurrences": (size, size), "joint": bounds}
        if language in ("java", "python"):
            older = next(singles)
            _check(older["file"] == file, "single-call ordering")
            estimates["sum"] = _sum(row, older["answers"])
        for name, pair in estimates.items():
            for group in ("all", language):
                key = group + "/" + name
                groups[key][_grade(truth, pair, limit)] += 1
                classifiers[key][_binary(truth, pair, limit)] += 1
    _check(next(singles, None) is None, "extra call ranges")
    cells = []
    by_code = defaultdict(dict)
    contracts = dict(SCENARIOS.values())
    for (code, language), count in sorted(counts.items()):
        by_code[str(code)][language] = count
        if count["correctPositive"] and count["correctNegative"] and not count["wrong"]:
            cells.append(dict(cwe=code, language=language, contract=contracts[code],
                              **{k: count[k] for k in ("positive", "negative", "positiveMissed",
                                                      "negativeRetained", "unknown")}))
    return cells, dict(scores=score["counts"], files=score["unconditionalQueue"], sites=total_sites,
                       outcomes=details, guards=controls, diagnostics=errors, ranges=groups,
                       thresholds=classifiers, perLanguage=by_code)


def build(previous, out, *, binary):
    inputs = engine_digest()
    cells, metrics = evidence(live=True, binary=binary)
    _check(inputs == engine_digest(), "changed engine during replay")
    out.mkdir(parents=True)
    _write(out, "observations", metrics)
    _write(out, "summary", dict(schema=1, engineSha256=inputs, panels=metrics,
                                evidence={"observations.json": _sha(_json(metrics))}))
    return batches.assemble(previous, out, joins.ROOT, cells, metrics)
