"""Offline checks on the first four responses and the separate timing sample."""
from __future__ import annotations

from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path

from evaluation.quality import query_outline as panel
from . import benchmark


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
LOCK = "2ad3bc4fc07b6b247cac992fc3ef8b836ac6d8b428a2133a63e148a8506b56fb"
MODULE = "091ebab17aee4a947fbb636495eb633f8222d9886a3d78729140fefec701266d"
RECORDS = {
    "syntax-forward": "efbe7957c3ca35e307ff621d3e11e4b0236a81ebef4f4432018f95a0ec2daba0",
    "syntax-reverse": "546e717a732158717f91ead5789e4129a7a1b3b5b102f62c7a430fa1412671c0",
    "outline-forward": "078229abd7df9cf6af00d1e8ab995a95845d835da67f6639f41747029d2309a2",
    "outline-reverse": "1ee0d0e26d0ce84dddcdc172c16eeb7c7f378f752dc54ff3e385035f3dd9f2ba",
}


def check(value, expected, context):
    if value != expected:
        raise ValueError(context)


def fingerprint(data):
    return sha256(data).hexdigest()


def registration():
    ledger = (HERE / "locked.sha256").read_bytes()
    check(fingerprint(ledger), LOCK, "changed registration")
    questions, labels = panel.freeze()
    data = {"evaluation/quality/query_outline." + ext:
            (ROOT / "evaluation" / "quality" / ("query_outline." + ext)).read_bytes()
            for ext in ("py", "md")}
    for key, obj in (("historical", panel.pressure_inputs()), ("queries", questions),
                     ("manifest", panel.manifest()), ("labels", labels)):
        data["private/frozen/" + key + ".json"] = panel._bytes(obj)
    for row in ledger.decode().splitlines():
        expected, path = row.split("  ", 1)
        check(fingerprint(data.pop(path)), expected, "changed protocol " + path)
    check(data, {}, "missing registration row")


def captures():
    known = {r["id"] for r in panel.freeze()[0]}
    historical = {r["id"] for r in panel.pressure_inputs()}
    paired = {}
    for key, digest in RECORDS.items():
        path = HERE / (key + ".json.gz")
        check(fingerprint(gzip.decompress(path.read_bytes())), digest, "changed first record")
        data = panel.rescore(path)
        mode = "syntax" if key.startswith("syntax") else "query_outline"
        check(data["mode"], mode, "fact")
        check(data["reverse"], key.endswith("reverse"), "direction")
        check(data["engine"], panel.BASELINE, "base engine")
        check(data["entry"], "public" if mode == "syntax" else "standalone", "entry")
        if mode == "query_outline":
            check(data["module"], MODULE, "standalone module")
        for rows, expected in ((data, known), (data["extra"], historical)):
            check(set(rows["answers"]), expected, "response identifiers")
            check(set(rows["ns"]), expected, "timing identifiers")
            check(rows["changes"], {}, "changed repeat")
        if mode in paired:
            for first, second in ((paired[mode], data), (paired[mode]["extra"], data["extra"])):
                check(first["digest"], second["digest"], "order-dependent response")
        else:
            paired[mode] = data
    return paired


def costs(paired):
    payload = (HERE / "timings.json").read_bytes()
    check(fingerprint(payload), "a9ba2c1fb6ec0af1694947dbc934f2b6dd4b45263b11a9d3cce21760e470050c",
          "changed timings")
    data = json.loads(payload)
    check(data["manifest"], panel.manifest(), "performance manifest")
    check(data["reps"], benchmark.REPS, "pair count")
    check(data["modules"]["query_outline"], MODULE, "performance module")
    for row, (item, group) in zip(data["rows"], benchmark.inputs(), strict=True):
        check((row["id"], row["group"]), (item["id"], group), "timing selection")
        for arm, mode in (("outer", "query_outline"), ("recursive", "syntax")):
            record = paired[mode]
            if group == "historical":
                record = record["extra"]
            fact = record["answers"][row["id"]]["facts"][mode]
            check(row["complete"][arm], fact["complete"], "timing completeness")
            check(len(row["ns"][arm]), data["reps"], "pair repetitions")
            if arm == "outer":
                check(sum(fact["counts"].values()), row["entries"], "timed output")
        check(0 <= row["charged"] <= 4096 and 0 <= row["entries"] <= 128, True, "budget")
    check(data["summaryNs"], benchmark.summarize(data["rows"]), "aggregate timings")
    return data["summaryNs"]


def main():
    registration()
    paired = captures()
    summary = costs(paired)
    for mode, record in paired.items():
        extra = Counter(record["extra"]["scores"].values())
        print(mode, record["scores"]["counts"], "historical", dict(extra))
    print("paired ns", summary["registered"])


if __name__ == "__main__":
    main()
