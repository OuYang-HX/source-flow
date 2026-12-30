"""Source-free replay for paired Number requests. No fixture is executed."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from jstring import Inspector, Request
from . import fact_cost as cost
from .scaling import HERE
from .number_grading import RULE, _path, _require, _span, grade, locate

ROOT = HERE / "results" / "number"

LOADER = "4a07011cfd11fe49995507e5508a3c3b73b1d7738f527e852174e59df65d9781"
MANIFEST = "53ce8ae84c1883702f64c4d4b401d65fe29510500a8d8b8d6b80e94fac8135ea"
LABELS = "439da35b9e29a30f1ac10008d5486b8abe81a1192b9941c64fda2cccf1123c3f"
FILE_COUNT = 233
OLD = {"required": "mathematical-integer"}
NEW = dict(OLD, scope="expression")
TIMER = cost.Comparison("number_bits", OLD, NEW)
_FILE = ("file", "sha256", "split", "accepted", "candidates", "excluded")
_CASE = ("file", "start", "end", "expected", "split")
_SPLITS = ("calibration", "held")


def _json(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _sha(data):
    return sha256(data).hexdigest()


def _read(root, item):
    root = Path(root).resolve(strict=True)
    path = (root / item["file"]).resolve(strict=True)
    _require(path.is_relative_to(root), "source outside root")
    data = path.read_bytes()
    _require(_sha(data) == item["sha256"], "source digest changed")
    return data


def _registration(data):
    _require(data.get("manifest_sha256") == MANIFEST and data.get("labels_sha256") == LABELS,
             "unregistered inventory")
    files, cases = data.get("files"), data.get("cases")
    _require(type(files) is list and len(files) == FILE_COUNT and type(cases) is list and cases,
             "invalid inventory")
    index = {}
    for item in files:
        _require(type(item) is dict and set(_FILE) <= item.keys(), "missing file fields")
        name = item["file"]
        _path(name)
        _require(name not in index and item["split"] in _SPLITS
                 and type(item["sha256"]) is str and re.fullmatch("[0-9a-f]{64}", item["sha256"]),
                 "invalid file")
        index[name] = item
    seen = set()
    for case in cases:
        _require(type(case) is dict and set(_CASE) <= case.keys(), "missing case fields")
        name, start, end = case["file"], case["start"], case["end"]
        _path(name)
        _span(start, end)
        key = name, start, end
        _require(key not in seen and name in index and case["split"] == index[name]["split"]
                 and type(case["expected"]) is int, "invalid case")
        seen.add(key)
    counts = Counter(case["file"] for case in cases)
    for name, item in index.items():
        excluded = item["excluded"]
        _require(type(excluded) is dict and all(type(k) is str and type(v) is int and v > 0
                                                 for k, v in excluded.items())
                 and type(item["accepted"]) is type(item["candidates"]) is int
                 and item["accepted"] == counts[name]
                 and item["candidates"] == counts[name] + sum(excluded.values()), "different accounting")
    manifest = "".join(f"{index[name]['sha256']}  {name}\n" for name in sorted(index))
    _require(_sha(manifest.encode()) == MANIFEST and _sha(_json(cases)) == LABELS,
             "file list or labels changed")
    return index


def _selected(cases, points):
    lookup = {name: set(map(tuple, spans)) for name, spans in points.items()}
    groups = defaultdict(list)
    for i, case in enumerate(cases):
        name = case["file"]
        span = case["start"], case["end"]
        if span in lookup[name]:
            groups[name].append((*span, str(i)))
    return {name: sorted(groups[name]) for name in sorted(groups)}


def _run(name, source, sites, options, reverse):
    view = Inspector({name: source})
    queries = [(key, i, Request(name, start, end, TIMER.fact, dict(opt)))
               for start, end, key in sites for i, opt in enumerate(options)]
    rows = {key: [None] * len(options) for _, _, key in sites}
    for key, i, request in reversed(queries) if reverse else queries:
        rows[key][i] = view.decide(request).to_dict()
    return rows


def _metadata(files, cases, points):
    return dict(counts=dict(files=len(files), cases=len(cases), positions=sum(map(len, points.values())),
                            targets=sum(map(len, _selected(cases, points).values()))),
                inventory_sha256=_sha(_json([files, cases, points])))


def capture(binary, root, *, baseline=False):
    loader = Path(__file__).with_name("test262_values.py")
    _require(_sha(loader.read_bytes()) == LOADER, "changed loader")
    from .test262_values import load
    data = load(root)
    for row in data["files"]:
        expected = "held" if int(_sha(row["file"].encode()), 16) % 5 == 0 else "calibration"
        _require(row["split"] == expected, "different file partition")
    return _capture(binary, root, data, baseline=baseline)


def _capture(binary, root, data, *, baseline=False):
    index = _registration(data)
    sources = {name: _read(root, item) for name, item in index.items()}
    files = [{k: f[k] for k in _FILE} for f in data["files"]]
    cases = [{k: c[k] for k in _CASE} for c in data["cases"]]
    points = {name: list(map(list, spans)) for name, spans in locate(sources, binary).items()}
    options = [OLD] if baseline else [OLD, NEW]
    answers = {}
    for name, sites in _selected(cases, points).items():
        source = sources[name].decode("utf-8")
        rows = _run(name, source, sites, options, False)
        _require(_json(rows) == _json(_run(name, source, sites, options, True)), "order-dependent answer")
        answers.update(rows)
    return dict(files=files, cases=cases, points=points, answers=answers,
                manifest_sha256=MANIFEST, labels_sha256=LABELS, **_metadata(files, cases, points))


def legacy(packet):
    return dict(packet, answers={key: rows[:1] for key, rows in packet["answers"].items()})


def _validate(packet):
    index = _registration(packet)
    files, cases, points = packet["files"], packet["cases"], packet.get("points")
    _require(type(points) is dict and index.keys() == points.keys(), "missing locations")
    for spans in points.values():
        _require(type(spans) is list, "missing file positions")
        previous = None
        for span in spans:
            _require(type(span) is list and len(span) == 2, "invalid location")
            _span(*span)
            _require(previous is None or previous < span, "duplicate or unordered positions")
            previous = span
    for field, expected in _metadata(files, cases, points).items():
        _require(_json(packet.get(field)) == _json(expected), "inventory changed")
    selected = _selected(cases, points)
    answers = packet.get("answers")
    _require(type(answers) is dict and answers.keys() == {key for sites in selected.values()
                                                         for _, _, key in sites}, "answer coverage")
    for rows in answers.values():
        _require(type(rows) is list and len(rows) == 2, "expected paired answers")
    return index, selected


def _fact(row, key, errors):
    _require(type(row) is dict and set(row) == {"reason", "answer", "diagnostics"}
             and type(row["diagnostics"]) is list, "invalid decision")
    reason, answer = row["reason"], row["answer"]
    if answer is None:
        _require(reason in ("unsupported", "exhausted", "invalid_input", "invalid_source", "indeterminate")
                 and row["diagnostics"], "unexplained decision failure")
        errors[reason] += 1
        return dict(complete=False, reasons=[reason], value=None, operations=[], evidence=[])
    name, start, end = key
    span = _json(dict(start=start, end=end))
    _require(type(answer) is dict and answer.get("file") == name and answer.get("language") == "javascript"
             and _json(answer.get("byteOffset")) == span and type(answer.get("facts")) is dict
             and set(answer["facts"]) == {TIMER.fact}, "wrong decision selection")
    fact = answer["facts"][TIMER.fact]
    _require(type(fact) is dict and fact.get("kind") == "number-bits"
             and _json(fact.get("byteOffset")) == span, "wrong number selection")
    if reason == "solved":
        comparison = fact.get("comparison")
        _require(fact.get("complete") is True and not row["diagnostics"]
                 and type(comparison) is dict and comparison.get("required") == OLD["required"]
                 and comparison.get("effect") in ("preserved", "changed", "unknown"),
                 "inconsistent solved answer")
    else:
        _require(reason == "indeterminate" and fact.get("complete") is False
                 and row["diagnostics"] == fact.get("reasons"), "inconsistent incomplete answer")
    return fact


def score(packet):
    """Main contrast replaces the contract. Fallback retains every complete old answer."""
    _, selected = _validate(packet)
    before, after, fallback = {}, {}, {}
    errors = dict(before=Counter(), after=Counter())
    for name, sites in selected.items():
        for start, end, i in sites:
            key = name, start, end
            left, right = packet["answers"][i]
            before[key] = _fact(left, key, errors["before"])
            after[key] = _fact(right, key, errors["after"])
            fallback[key] = before[key] if before[key]["complete"] else after[key]
    args = packet["cases"], packet["points"], before
    pool = {}
    for split in _SPLITS:
        group = [f for f in packet["files"] if f["split"] == split]
        omitted = Counter()
        for f in group:
            omitted.update(f["excluded"])
        pool[split] = dict(files=len(group), withLabels=sum(f["accepted"] > 0 for f in group),
                           candidates=sum(f["candidates"] for f in group), excluded=dict(omitted))
    return dict(grade(*args, after), fallback=grade(*args, fallback), inventory=pool,
                errors={k: dict(v) for k, v in errors.items()}, counts=packet["counts"])


def workload(packet, root=None):
    """The earliest labelled hit per file, independently of either result."""
    index, selected = _validate(packet)
    jobs, expected, groups = [], dict(before={}, after={}), {s: [] for s in _SPLITS}
    for name, sites in selected.items():
        start, end, i = sites[0]
        item = index[name]
        job = dict(id=name, file=name, start=start, end=end)
        if root is None:
            job["sha256"] = item["sha256"]
        else:
            job["source"] = _read(root, item).decode("utf-8")
        jobs.append(job)
        expected["before"][name], expected["after"][name] = packet["answers"][i]
        groups[item["split"]].append(name)
    return jobs, expected, groups
