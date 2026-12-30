"""Inert JS syntax locations and paired integer-answer accounting."""
import json
from pathlib import Path, PureWindowsPath
import shutil
import subprocess
from tempfile import TemporaryDirectory

RULE = """id: number-expression
language: JavaScript
severity: info
message: Observe an expression
rule:
  any:
    - kind: binary_expression
    - kind: unary_expression
"""


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _path(name):
    _require(type(name) is str and not PureWindowsPath(name).drive
             and "\\" not in name and "\0" not in name
             and all(p not in ("", ".", "..") for p in name.split("/")),
             "expected relative POSIX path")


def _span(start, end):
    _require(type(start) is type(end) is int and 0 <= start < end, "invalid byte range")


def locate(sources: dict[str, bytes], binary: str) -> dict[str, list[tuple[int, int]]]:
    """Scan batches under generated names, keeping logical paths out of the filesystem."""
    _require(type(sources) is dict, "expected source mapping")
    for name, data in sources.items():
        _path(name)
        _require(type(data) is bytes, "expected bytes")
        data.decode("utf-8")
    hits = {name: set() for name in sources}
    names = list(sources)
    executable = shutil.which(binary)
    if not executable:
        raise FileNotFoundError(binary)
    cmd = [str(Path(executable).resolve()), "scan", "--inline-rules", RULE,
           "--json=stream", "--threads", "1"]
    for offset in range(0, len(names), 64):
        batch = {f"{i}.js": name for i, name in enumerate(names[offset:offset + 64])}
        with TemporaryDirectory() as folder:
            for alias, name in batch.items():
                (Path(folder) / alias).write_bytes(sources[name])
            result = subprocess.run([*cmd, *batch], cwd=folder, check=True,
                                    capture_output=True, timeout=90)
        for line in result.stdout.splitlines():
            hit = json.loads(line)
            alias = hit["file"].removeprefix("./")
            _require(alias in batch and hit["ruleId"] == "number-expression"
                     and hit["language"] == "JavaScript", "unexpected match")
            name = batch[alias]
            span = hit["range"]["byteOffset"]
            start, end = span["start"], span["end"]
            _span(start, end)
            data = sources[name]
            _require(end <= len(data) and data[start:end] == hit["text"].encode(),
                     "match disagrees with source")
            hits[name].add((start, end))
    return {name: sorted(spans) for name, spans in hits.items()}


def _classify(fact, expected):
    _require(type(fact) is dict and type(fact.get("complete")) is bool
             and "value" in fact and all(type(fact.get(k)) is list
                                         for k in ("reasons", "operations", "evidence")),
             "invalid answer")
    ops, value = fact["operations"], fact["value"]
    if not fact["complete"]:
        _require(value is None and fact["reasons"] and not ops and not fact["evidence"]
                 and not fact.get("assumptions")
                 and all(fact.get(k) is None for k in ("comparison", "storedValue", "mathValue", "domain")),
                 "inconsistent unresolved answer")
        return "unresolved"
    _require(type(value) is int and not fact["reasons"] and fact["evidence"] and ops,
             "unsupported complete answer")
    for op in ops:
        _require(type(op) is dict and op.get("site") and type(op.get("operator")) is str
                 and op["operator"] and type(op.get("operands")) is list and op["operands"]
                 and "effectiveCount" in op and (op["effectiveCount"] is None
                                                 or type(op["effectiveCount"]) is int)
                 and type(op.get("value")) is int, "invalid bit operation")
    return "exact" if value == expected else "wrong"


def _row():
    keys = ("exact", "wrong", "unresolved", "unlocated")
    return dict(cases=0, before=dict.fromkeys(keys, 0), after=dict.fromkeys(keys, 0),
                regressions=0, newly_exact=0, new_wrong=0, cleared_wrong=0, wrong_delta=0)


def grade(cases, points, before, after):
    """Score labels only. newly_exact includes corrected errors. wrong_delta is after minus before."""
    _require(type(cases) is list and all(type(m) is dict for m in (points, before, after)),
             "invalid grade inputs")
    located = set()
    for name, spans in points.items():
        _path(name)
        _require(type(spans) is list, "expected location list")
        for span in spans:
            _require(type(span) in (tuple, list) and len(span) == 2, "invalid span")
            _span(*span)
            key = (name, *span)
            _require(key not in located, "duplicate location")
            located.add(key)

    groups = {split: _row() for split in ("calibration", "held")}
    labels = {}
    for case in cases:
        _require(type(case) is dict and {"file", "start", "end", "expected", "split"} <= case.keys(),
                 "missing label fields")
        key = case["file"], case["start"], case["end"]
        _path(key[0])
        _span(*key[1:])
        _require(key[0] in points and key not in labels and type(case["expected"]) is int
                 and type(case["split"]) is str and case["split"] in groups, "invalid or duplicate label")
        labels[key] = case
    required = located.intersection(labels)
    for arm in (before, after):
        for key in arm:
            _require(type(key) is tuple and len(key) == 3, "invalid answer key")
            _path(key[0])
            _span(*key[1:])
        _require(arm.keys() == required, "missing or extra answers")

    totals = _row()
    for key, case in labels.items():
        old, new = (_classify(arm[key], case["expected"]) if key in required else "unlocated"
                    for arm in (before, after))
        for row in (totals, groups[case["split"]]):
            row["cases"] += 1
            row["before"][old] += 1
            row["after"][new] += 1
            row["regressions"] += old == "exact" and new != "exact"
            row["newly_exact"] += old != "exact" and new == "exact"
            row["new_wrong"] += old != "wrong" and new == "wrong"
            row["cleared_wrong"] += old == "wrong" and new != "wrong"
            row["wrong_delta"] += (new == "wrong") - (old == "wrong")
    return dict(totals=totals, groups=groups)
