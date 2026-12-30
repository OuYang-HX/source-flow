"""Offline validation of the two first runs, independent of any analyzer package."""
from __future__ import annotations

from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path

from evaluation.quality import receiver_sanity as panel


ROOT = Path(__file__).resolve().parent
EXPECTED = {
    "locked": "50aa549c05b3309c91843fad44ab2d9c7b9bafd39e7118a9117f342726123636",
    "first": "a4eade9e8a9825ba1bdb0d550fa8d178b8805f585cdb6904b17809ee85fec740",
}


def check_file(path, checksum):
    raw = path.read_bytes()
    if path.suffix == ".gz":
        raw = gzip.decompress(raw)
    panel.check(sha256(raw).hexdigest() == checksum, "different bytes in " + path.name)
    return raw


def verify_ledger(stem):
    rows = check_file(ROOT / (stem + ".sha256"), EXPECTED[stem])
    for line in rows.decode().splitlines():
        checksum, original = line.split("  ", 1)
        if original.startswith(("evaluation/", "tests/")):
            stored = ROOT.parents[3] / original
            if stored.name == "receiver_sanity_cases.py":
                archived = ROOT / (stored.name + ".gz")
                panel.check(stored.read_bytes() + b"\n" == check_file(archived, checksum),
                            "changed generator beyond the archived final empty line")
                continue
        else:
            name = original.removeprefix("private/")
            stored = ROOT / (name + ".gz" if name.endswith(".json") else name)
        check_file(stored, checksum)


def check_runs(arm, rows):
    records = []
    lines = (ROOT / (arm + ".jsonl")).read_text().splitlines()
    panel.check(len(lines) == 2, "summary count")
    engine = (ROOT / (arm + ".sha256")).read_text().strip()
    ids = {q["id"] for row in rows for q in row["queries"]}
    for i, direction in enumerate(("forward", "reverse")):
        result = panel.rescore(ROOT / "answers" / f"{arm}-{direction}.json.gz")
        summary = json.loads(lines[i])
        panel.check(result["engine"] == summary["engine"] == engine, "engine mismatch")
        panel.check(result["reverse"] == summary["reverse"] == bool(i), "direction")
        panel.check(set(result["answers"]) == set(result["ns"]) == ids, "position identifiers")
        panel.check(result["answerDigest"] == summary["digest"], "answer digest")
        panel.check(result["changes"] == {} and summary["changes"] == 0, "repeat changes")
        panel.check(result["scores"]["totals"] == summary["totals"], "summary scores")
        panel.check(result["summaryNs"] == summary["ns"], "summary timing")
        for row in rows:
            first = row["queries"][-1 if i else 0]["id"]
            for q in row["queries"]:
                data = result["ns"][q["id"]]
                panel.check((data["setup"] is not None) == (q["id"] == first), "first snapshot")
        records.append(result)
    panel.check(records[0]["answerDigest"] == records[1]["answerDigest"], "cross-order drift")
    return records[0]


def main():
    for stem in EXPECTED:
        verify_ledger(stem)
    rows = panel.panel()
    snapshot = gzip.decompress((ROOT / "questions.json.gz").read_bytes())
    panel.check(panel.encode(rows) == snapshot, "different generated questions")
    records = [check_runs(arm, rows) for arm in ("baseline", "candidate")]
    for record in records:
        print(record["engine"], record["scores"]["policies"])
    pairs, multi = Counter(), Counter()
    for row in rows:
        for q in row["queries"]:
            prev, current = [s["scores"]["details"][q["id"]]["status"] for s in records]
            pairs[(q["policy"], prev, current)] += 1
            if len(q["targets"]) > 1:
                multi[current] += 1
    print("transitions", dict(pairs))
    print("multiple targets", dict(multi))


if __name__ == "__main__":
    main()
