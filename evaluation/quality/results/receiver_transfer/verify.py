"""Recreate the frozen Java receiver panel and check both original response pairs offline."""
from __future__ import annotations

from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import runpy

from evaluation.quality import receiver_transfer as rt


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
ENGINE = {
    "baseline": "6ea81e7b2060e99837f56458365dc22a4f537bd6ed3f9e8c7070631f68d7508a",
    "candidate": "77bdd752e6751cc25a69586c2bad3658aee6cd02854fd0f2bd82f10b7e8ddf18",
}
LEDGER = {
    "locked": "5f7c47061684d49c1fac75335cbd94c1afcddf3ae6598723bcce26af0017b3d8",
    "baseline-first": "490c854ac72c679da62b16ce1465dde1944b85847dbad8ad3fb68bea36786737",
    "candidate-first": "cfc414e627ddb6153b794d59d0354978541dc8ed9e0652753fae8fcd1a06b4f5",
}


def check(actual, expected, context):
    if actual != expected:
        raise ValueError(context)


def check_ledgers():
    for stem, digest in LEDGER.items():
        raw = (HERE / (stem + ".sha256")).read_bytes()
        check(sha256(raw).hexdigest(), digest, stem)
        for line in raw.decode().splitlines():
            checksum, name = line.split("  ", 1)
            if stem == "locked":
                data = ((HERE / name[8:]) if name.startswith("private/") else (ROOT / name)).read_bytes()
                if name == "private/register.py":
                    original = gzip.decompress((HERE / "register.py.gz").read_bytes())
                    check(data + b"\n", original, "original builder with trailing blank line")
                    data = original
            elif name.startswith("answers/"):
                data = gzip.decompress((HERE / (name + ".gz")).read_bytes())
            else:
                data = (HERE / name).read_bytes()
            check(sha256(data).hexdigest(), checksum, name)
    # Only the archived text builder runs. Its __main__ block is never entered.
    rebuilt = runpy.run_path(str(HERE / "register.py"))["cases"]()
    check(rt.digest(rebuilt), rt.MANIFEST, "rebuilt manifest")
    return rt.panel()


def costs(records):
    ns = [item for rec in records for item in rec["ns"].values()]
    return {
        "firstNs": rt.timing(v["setupNs"] + v["queryNs"] for v in ns if v["setupNs"] is not None),
        "laterNs": rt.timing(v["queryNs"] for v in ns if v["setupNs"] is None),
        "repeatNs": rt.timing(v["repeatNs"] for v in ns),
    }


def check_costs(rec, reverse, rows):
    check(rec["reverse"], reverse, "direction")
    ns = rec["ns"]
    check(set(ns), {q["id"] for r in rows for q in r["queries"]}, "timing keys")
    for row in rows:
        queries = row["queries"][::-1] if reverse else row["queries"]
        for i, q in enumerate(queries):
            data = ns[q["id"]]
            check(data["setupNs"] is None, i > 0, "first-in-snapshot timing")
            for val in data.values():
                check(val is None or (type(val) is int and val >= 0), True, "timing type")
    for k, v in costs([rec]).items():
        check(rec[k], v, k)


def first_pairs(rows):
    records = {}
    for arm, engine in ENGINE.items():
        totals = [json.loads(x) for x in (HERE / (arm + ".jsonl")).read_text().splitlines()]
        check(len(totals), 2, "first record count")
        for i, direction in enumerate(("forward", "reverse")):
            rec = rt.rescore(HERE / "answers" / f"{arm}-{direction}.json.gz")
            check(rec["engine"], engine, arm)
            check(rec["changes"], {}, "mutated response")
            check(set(rec["answers"]), set(rec["ns"]), "first answer identifiers")
            check_costs(rec, bool(i), rows)
            for key in ("firstNs", "laterNs", "repeatNs", "engine", "reverse"):
                check(totals[i][key], rec[key], key)
            check(totals[i]["totals"], rec["scores"]["totals"], "totals")
            check(totals[i]["digest"], rec["answerDigest"], "digest")
            if i:
                check(rec["answerDigest"], records[arm]["answerDigest"], "query order")
            else:
                records[arm] = rec
    return records


def additional_costs(rows, records):
    raw = gzip.decompress((HERE / "timings.json.gz").read_bytes())
    check(sha256(raw).hexdigest(), "a991689e6a6c9fdd0c08d15b8031bcfe1f74f1847a7da5a687e4bc5e657fe6e2",
          "supplementary sample")
    data = json.loads(raw)
    runs = data["runs"]
    check(len(runs), 8, "sample count")
    for rec, symbol, reverse in zip(runs, "ABBABAAB", "00110011", strict=True):
        arm = "candidate" if symbol == "B" else "baseline"
        check(rec["arm"], arm, "sample arm")
        check(rec["engine"], ENGINE[arm], "sample engine")
        check(rec["answerDigest"], records[arm]["answerDigest"], "sample response")
        check_costs(rec, reverse == "1", rows)
    result = {arm: costs(r for r in runs if r["arm"] == arm) for arm in ENGINE}
    check(result, data["aggregates"], "sample aggregates")
    return result


def comparison(rows, records):
    # These are descriptive cross-tabs, never a change to the registered grade.
    transitions = Counter()
    stats = {key: Counter() for key in ENGINE}
    changed = {}
    for row in rows:
        for q in row["queries"]:
            key = q["id"]
            pair = []
            for arm, rec in records.items():
                detail = rec["scores"]["details"][key]
                fact = rec["answers"][key]["facts"]["inferred_constraints"]
                group = detail["outcome"]
                pair.append(group)
                counter = stats[arm]
                if fact.get("storageType") == "int":
                    counter[group + "-int"] += 1
                for anchor in ("receiver", "binder"):
                    if detail["matches"][anchor]:
                        counter[group + "-" + anchor] += 1
            label = " to ".join(pair)
            transitions[label] += 1
            if pair[0] != pair[1]:
                changed[key] = label
    return dict(transitions=transitions, anchorAndType=stats, changed=changed)


def main():
    rows = check_ledgers()
    first = first_pairs(rows)
    extra = additional_costs(rows, first)
    diff = comparison(rows, first)
    for arm, rec in first.items():
        print(arm, rec["scores"]["totals"])
        print("anchors and type", dict(diff["anchorAndType"][arm]))
        print("supplementary ns", extra[arm])
    print("outcome changes", dict(diff["transitions"]))
    print("lost strict", [k for k, v in diff["changed"].items() if v.startswith("strict to ")])


if __name__ == "__main__":
    main()
