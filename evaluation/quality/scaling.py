"""Audit the 0.32 experiments without a scanner, compiler, target code or native library."""
from __future__ import annotations

from hashlib import sha256
from itertools import permutations
import json
from math import ceil
from pathlib import Path
from statistics import median
import subprocess
import sys
import tarfile

from . import batches, benchmark, live_compare, live_recount, pr_windows, view_scale
from .replay import _check

HERE = Path(__file__).resolve().parent
ROOT = HERE / "results" / "scaling"
CANDIDATE = "3555474ade4ce59b67feb3528616b6d500e3689cbc1ef853be189693491be8d2"
STREAM = "c8c08904858649b24e2d9fd99d5383b0ee83c0be0d5b92937f8c2090e2e0ca54"


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def benchmark_times(packets):
    """Pool paired samples. Require a single answer fingerprint in each lane."""
    _check(len(packets) == 8, "missing PR trials")
    for packet in packets:
        _check(benchmark.stats(packet["samples"]) == packet["stats"], "bad PR distribution")
    result = {}
    for mode in ("state,constraints", "reachability", "pr"):
        answers = {r[mode][2] for p in packets for group in p["samples"].values() for r in group}
        _check(len(answers) == 1, "different PR answers")
        phases = result[mode] = {}
        for i in range(1 if mode == "pr" else 2):
            sides = phases[("first", "repeat")[i]] = {}
            for arm in ("base", "head"):
                values = sorted(r[mode][i] for p in packets for r in p["samples"][arm])
                n = len(values)
                _check(n == 192 and values[0] > 0, "incomplete timing sample")
                sides[arm] = dict(samples=n, medianMs=round(median(values), 3),
                                  p95Ms=round(values[ceil(.95*n)-1], 3))
    return result


def _stream_rows(rows):
    expected = [(i, n, a) for i, sizes in enumerate(permutations((100, 800, 5000)))
                for n in sizes for a in ("AB" if i % 2 == 0 else "BA")]
    _check([(r["round"], r["files"], r["arm"]) for r in rows] == expected, "different trial order")
    result = {}
    for size in (100, 800, 5000):
        pairs = [r for r in rows if r["files"] == size]
        fields = ("sha", "outputBytes", "rows", "exact", "interval", "gap", "wrong")
        measurements = {tuple(r[k] for k in fields) for r in pairs}
        _check(len(measurements) == 1, "different streaming results")
        cell = result[str(size)] = dict(zip(fields, measurements.pop(), strict=True))
        _check(cell["rows"] == cell["interval"] == 2*size and cell["exact"] == 3*size//2
               and cell["gap"] == cell["wrong"] == 0 and cell["outputBytes"] > 0
               and len(bytes.fromhex(cell["sha"])) == 32, "unexpected streaming answers")
        cell.update(exactRate=cell["exact"]/cell["rows"], intervalRate=cell["interval"]/cell["rows"])
        for key, unit, scale in (("KiB", "MiB", 1024), ("ns", "seconds", 1e9)):
            a, b = [[r[key]/scale for r in pairs if r["arm"] == side] for side in "AB"]
            _check(min(a+b) > 0, "invalid metric")
            cell[unit] = dict(A=median(a), B=median(b), pairedDifference=median(y-x for x,y in zip(a,b)),
                              pairedSavingsPercent=median(100*(y-x)/y for x,y in zip(a,b)))
    return result


def streaming():
    """Read only data from the archive. Keep re-execution separate from offline verification."""
    path = ROOT / "stream32.tar.gz"
    _check(digest(path) == STREAM, "altered streaming trial")
    with tarfile.open(path) as archive:
        def data(key):
            return archive.extractfile(key).read()
        for filename in ("checksums", "frozen"):
            for line in data(filename).decode("ascii").splitlines():
                code, name = line.split()
                _check(sha256(data(name)).hexdigest() == code, "streaming registration drift")
        _check(json.loads(data("spec.json"))["engine"] == CANDIDATE, "streaming engine drift")
        summary = _stream_rows([json.loads(r) for r in data("raw.jsonl").splitlines()])
        _check(summary == json.loads(data("summary.json")), "different streaming statistics")
        return summary


def views():
    table = pr_windows.verify(ROOT / "pr-comparison.ndjson.gz")
    _check(table == read(ROOT / "pr-comparison.json"), "different PR comparison")
    base = read(batches.FROZEN / "verification31.json")["stage"]["currentEngineSha256"]
    _check(table["engines"] == dict(base=base, head=CANDIDATE), "incorrect paired versions")
    folder = ROOT.parent / "view_scale"
    view_scale.verify(folder, True)
    arms = read(folder / "arms.json")
    _check(arms["engines"] == read(folder / "paired.json")["engines"]
           == dict(base=base, candidate=CANDIDATE), "incorrect query versions")
    return dict(pr=table, queries=read(folder / "paired-summary.json"), streaming=streaming())


def liveness():
    """Recover all attempts, including the initial bridge before additional protocol checks."""
    root = ROOT.parent / "live_compare"
    lab = HERE / "rust_flow"
    reference = live_compare.verify(root / "fixed", root / "reference")
    _check(reference == read(root / "old.json") and live_recount.recount(root / "reference")
           == read(root / "original-recount.json"), "changed reference")
    results = {}
    for name, implementation, bridge in (
        ("paired", lab / "initial", lab / "initial"),
        ("checked", lab, lab / "checked"),
        ("final", lab, lab),
        ("second", lab, lab),
    ):
        p = root / name
        record = read(p / "receipt.json")
        artifacts = record["artifacts"]
        _check(record["baseline"] == reference["receipt"] and
               digest(implementation / "typed.rs") == artifacts["rustSource"] and
               digest(bridge / "pilot.py") == artifacts["rust"] and
               artifacts["python"] == "b57121341a3e85d1e6cc47af52be92ad961fe934b226fa81d438887e7f64f793",
               "different liveness adapters")
        result = live_compare.verify(root / "fixed", p)
        _check(result == read(root / (name+"-result.json")) and
               all(v["checks"] == 6744 and v["equivalent"] and not v["failures"]
                   for v in result["results"].values()), "changed semantic result")
        detail = live_recount.recount(p)
        if name == "paired":
            _check(detail == read(root / "paired-recount.json"), "changed first paired result")
        results[name] = dict(result=result, recount=detail)
    return results


def syntax():
    """Use the original, isolated audit driver. No Cargo or Java process is started."""
    folder = HERE / "drawing-ast-bridge"
    subprocess.run([sys.executable, "-B", "-X", "utf8", "verify.py"], cwd=folder, check=True,
                   stdout=subprocess.PIPE, timeout=60)
    return read(folder / "evidence" / "summary.json")


if __name__ == "__main__":
    print(json.dumps(dict(views=views(), liveness=liveness(), syntax=syntax()), sort_keys=True, indent=2))
