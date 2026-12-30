"""Offline audit. Read only fixed cases and compare fresh records to first run."""
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from jstring import Inspector
from jstring import storage_values

ROOT = Path(__file__).parent / "results/storage_values"
LOCK = "26119c4a79529e493b37fc45816b47e7aec83da53e5dc76edd5ea292cd80def1"


def solve(case):
    file = "drawing.sql"
    inspector = Inspector({file: case["sql"]})
    start = case["start"]
    end = start + len(case["token"].encode())
    node = inspector.evaluator.exact_node(file, start, end)
    old = inspector.at(file, start, end, facts="state,sql_projection") if node else None
    report = storage_values.describe(file, node, "sql", case["contract"])
    expected = case["expected"]
    if expected is None:
        passed = report["complete"] is False
    else:
        passed = (report["complete"] and report["table"] == case["contract"]["table"]
                  and report["affinity"] == case["contract"]["columns"][expected[0]]
                  and [report[k] for k in ("column", "ordinal", "inputClass", "storageClass")]
                  == expected)
    return dict(name=case["name"], selected=node is not None, old=old, report=report,
                group="exact" if expected else "guard", passed=passed)


def measure():
    raw = (ROOT / "protocol.json").read_bytes()
    if sha256(raw).hexdigest() != LOCK:
        raise ValueError("changed protocol")
    cases = json.loads(raw)["cases"]
    rows = list(map(solve, cases))
    stable = rows == list(map(solve, reversed(cases)))[::-1]
    start = perf_counter_ns()
    for _ in range(20):
        stable &= list(map(solve, cases)) == rows
    elapsed = perf_counter_ns() - start
    return dict(protocol=LOCK, stable=stable, rows=rows,
                engine=sha256(Path(storage_values.__file__).read_bytes()).hexdigest(),
                elapsedNs=elapsed)


def matrix():
    from itertools import permutations
    raw = (ROOT / "matrix.json").read_bytes()
    if sha256(raw).hexdigest() != "d61bd380a6fc55d2a97c7d4555692553c8fb005aa734234afbd20850535a1709":
        raise ValueError("matrix changed")
    plan = json.loads(raw)
    if sha256(Path(storage_values.__file__).read_bytes()).hexdigest() != plan["frozen"]:
        raise ValueError("engine changed")
    legend = dict(N="NULL", I="INTEGER", R="REAL", T="TEXT")
    for order in permutations(plan["columns"]):
        for token, initial, truth in plan["cases"]:
            for affinity, code in zip(plan["affinities"], truth, strict=True):
                values = dict(x="4", y="5", paint=token)
                sql = ("INSERT INTO dots (" + ",".join(order) + ") VALUES ("
                       + ",".join(values[c] for c in order) + ");")
                contract = dict(table="dots", write="sqlite-ordinary-insert",
                                columns=dict(x="INTEGER", y="INTEGER", paint=affinity))
                expected = None if code == "?" else [
                    "paint", order.index("paint") + 1, initial, legend[code]]
                yield dict(name="/".join([*order, token, affinity]), sql=sql,
                           start=sql.index(token), token=token, contract=contract, expected=expected)


def audit():
    result = measure()
    rows = list(map(solve, matrix()))
    result["matrixStable"] = rows == list(map(solve, reversed(list(matrix()))))[::-1]
    result["matrix"] = rows
    return result


def locations(binary):
    from subprocess import check_output
    from tempfile import TemporaryDirectory
    from evaluation.cwe.grammars import arguments

    cases = json.loads((ROOT / "protocol.json").read_bytes())["cases"]
    rule = ROOT / "locator.yml"
    records = []
    with TemporaryDirectory(dir=".") as folder:
        args = arguments("sql", Path(folder))
        for case in cases:
            raw = check_output([binary, "scan", *args, "--rule", str(rule), "--stdin",
                                "--json=compact"], input=case["sql"].encode(), timeout=10)
            sites = [hit["range"]["byteOffset"] for hit in json.loads(raw)]
            target = dict(start=case["start"], end=case["start"] + len(case["token"].encode()))
            records.append(dict(name=case["name"], sites=sites, located=target in sites))
    return dict(rule=sha256(rule.read_bytes()).hexdigest(), records=records,
                version=check_output([binary, "--version"], text=True).strip())


if __name__ == "__main__":
    import sys
    fresh = audit()
    saved = json.loads((ROOT / "replay.json").read_bytes())
    print("20 full passes (ns)", fresh.pop("elapsedNs"), "saved", saved.pop("elapsedNs"))
    for key in ("rows", "matrix"):
        for group in ("exact", "guard"):
            rows = [r for r in fresh[key] if r["group"] == group]
            print(key, group, sum(r["passed"] for r in rows), "/", len(rows))
    if fresh != saved or not fresh["stable"] or not fresh["matrixStable"]:
        raise SystemExit("changed evidence")
    if len(sys.argv) > 1:
        if locations(sys.argv[1]) != json.loads((ROOT / "locator.json").read_bytes()):
            raise SystemExit("changed locator evidence")
