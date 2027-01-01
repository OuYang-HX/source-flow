"""Compare ordered public decisions on inert drawing fragments."""
import argparse
import gc
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
from time import perf_counter_ns

_MODES = ("single", "batch")
_COUNTS = {"shape": 144, "handle": 144, "scattered": 144}
_PANEL = """def draw(n): pass
def panel(day, off):
    if off: return "none"
    x = "o"
    y = "~~~ink"
    if day:
        x = "~"
        y = "~o~ink"
    draw(x + y)
"""
_SHAPES = (("any", 1), ("leading", 2), ("trailing", 1),
           ("interior", 1), ("interior", 2), ("any", 4))


def _inputs(case):
    files, queries = {}, []
    for i in range({"shape": 24, "handle": 8, "scattered": 144}[case]):
        file = f"panel{i}.py"
        if case != "handle":
            files[file] = _PANEL
            start = _PANEL.index("x + y")
            for region, minimum in (_SHAPES if case == "shape" else [_SHAPES[i % 6]]):
                contract = dict(region=region, symbol="~", minimum=minimum)
                queries.append((file, start, start + 5, "text_shape", contract))
            continue
        roles = dict(acquire=f"newpen{i}", use=f"draw{i}", release=f"rub{i}")
        src = (f"def newpen{i}(n): return n\ndef draw{i}(n): pass\ndef rub{i}(n): pass\n"
               f"def sketch{i}(u):\n    p0 = newpen{i}(1)\n")
        for j in range(18):
            if j:
                src += f"    p{j} = p{j-1}\n"
            if j == 8:
                src += f"    rub{i}(p{j})\n"
            call = f"draw{i}(p{j})"
            start = len(src) + 4
            src += f"    {call}\n"
            model = ("released-use", "lost-reference")[j % 2]
            queries.append((file, start, start + len(call), "handle_state", dict(roles, model=model)))
        files[file] = src
    return files, queries


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _require(ok, case):
    if not ok:
        raise ValueError(f"inconsistent observation evidence for {case}")


def _registration(case):
    files, queries = _inputs(case)
    _require(len(queries) == _COUNTS[case], case)
    return dict(queries=len(queries), files=len(files), sha256=_digest([files, queries, _MODES, 3]))


def _measure(view, requests, mode):
    gc.collect()
    start = perf_counter_ns()
    answers = ([view.decide(q) for q in requests] if mode == "single"
               else view.decide_many(requests))
    elapsed = perf_counter_ns() - start
    return elapsed, [answer.to_dict() for answer in answers]


def _capture(case):
    from jstring import Inspector, Request

    files, queries = _inputs(case)
    views = {mode: Inspector(files) for mode in _MODES}
    requests = [Request(*q) for q in queries]
    reference, pairs = None, []
    for i in range(4):
        pair = []
        for mode in (_MODES if i % 2 else _MODES[::-1]):
            ns, rows = _measure(views[mode], requests, mode)
            _require(len(rows) == len(requests) and all(r["reason"] == "solved" for r in rows), case)
            if reference is None:
                reference = rows
            _require(rows == reference, case)
            pair.append(dict(mode=mode, ns=ns, solved=len(rows), sha256=_digest(rows)))
        if i:
            pairs.append(pair)
    return dict(registration=_registration(case), pairs=pairs, result_sha256=_digest(reference),
                median_ns=_medians(pairs))


def _medians(pairs):
    return {mode: median(r["ns"] for pair in pairs for r in pair if r["mode"] == mode)
            for mode in _MODES}


def verify(folder):
    data = json.loads((Path(folder) / "checks.json").read_text(encoding="utf-8"))
    meta = data.pop("metadata")
    _require(re.fullmatch("[0-9a-f]{64}", meta["engine"]) and meta["script"] ==
             sha256(Path(__file__).read_bytes()).hexdigest(), "metadata")
    _require(data.keys() == _COUNTS.keys(), "cases")
    for case, entry in data.items():
        pairs, digest = entry["pairs"], entry["result_sha256"]
        _require(entry["registration"] == _registration(case) and len(pairs) == 3, case)
        _require(re.fullmatch("[0-9a-f]{64}", digest), case)
        for i, pair in enumerate(pairs):
            _require(tuple(r["mode"] for r in pair) == (_MODES[::-1] if i % 2 else _MODES), case)
            for r in pair:
                _require(type(r["ns"]) is int and r["ns"] > 0 and r["sha256"] == digest
                         and r["solved"] == _COUNTS[case], case)
        _require(entry["median_ns"] == _medians(pairs), case)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture", required=True, type=Path)
    folder = parser.parse_args().capture
    folder.mkdir(parents=True)
    from evaluation.cwe.replay import engine_digest
    report = {case: _capture(case) for case in _COUNTS}
    report["metadata"] = dict(engine=engine_digest(), script=sha256(Path(__file__).read_bytes()).hexdigest())
    (folder / "checks.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())
    for name, record in verify(folder).items():
        print(name, record["median_ns"], record["result_sha256"])
