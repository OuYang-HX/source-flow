"""Keep both PointerBench predictions and reconcile only non-conflicting evidence."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from jstring import Inspector
from . import pointer_bench as pb

BASELINE = "97041e5213529785e10cf135b6bbe03d512b2771919421d9760b0e4d3c3809b5"
_LABELS = ("alias", "distinct")
_STATES = (*_LABELS, "unknown", "unmatched", "error")


def combine(a, b):
    if "error" in (a, b):
        return "error"
    if "unmatched" in (a, b):
        return "unmatched"
    if a == "unknown":
        return b
    return a if b in {"unknown", a} else "unknown"


def prediction(fact, left, right):
    if fact.get("complete") is not True or fact.get("point") != "after-statement":
        return "unknown"
    slots = []
    for name in (left, right):
        visible = [v for v in fact["variables"] if v["visible"] and v["name"] == name]
        if len(visible) != 1:
            return "unmatched"
        slots.append(visible[0])
    if any(x["unknown"] or not x["objects"] for x in slots):
        return "unknown"
    pair = {s["id"] for s in slots}
    matches = [p["relation"] for p in fact["pairs"] if {p["left"], p["right"]} == pair]
    if len(matches) != 1 or len(pair) != 2:
        return "error"
    return {"may": "alias", "must": "alias", "distinct": "distinct",
            "unknown": "unknown"}.get(matches[0], "error")


def evaluate(directory):
    files, inventory = pb.verified(directory)
    helpers = {f: files[f] for f in pb.HELPERS}
    old = pb.evaluate(files, inventory["cases"])
    replay = pb.serialize(dict(revision=pb.REVISION, inputSha256=pb.INPUT_HASH,
                               inventorySha256=pb.INVENTORY_HASH, **old))
    if sha256(replay.encode()).hexdigest() != BASELINE:
        raise ValueError("original PointerBench results changed")
    rows = []
    for i, case in enumerate(old["cases"]):
        if not case["queried"]:
            continue
        file = case["file"]
        try:
            view = Inspector({file: files[file], **helpers})
            fact = view.at(file, *case["span"], facts="identities")["facts"]["identities"]
        except Exception:
            fact = None
        for j, row in enumerate(case["peers"]):
            if row["scope"] != "local":
                continue
            try:
                second = "error" if fact is None else prediction(fact, case["target"], row["peer"])
            except (KeyError, TypeError, ValueError):
                second = "error"
            first = row["outcome"]
            rows.append(dict(case=i, pair=j, expected=row["expected"], aliases=first, identities=second,
                             combined=combine(first, second), conflict={first, second} == set(_LABELS)))
    if Counter(r["expected"] for r in rows) != {"alias": 26, "distinct": 48}:
        raise ValueError("missing or duplicate pairs")
    counts = {}
    for key in ("aliases", "identities", "combined"):
        counts[key] = {label: dict.fromkeys(_STATES, 0) for label in _LABELS}
        for row in rows:
            counts[key][row["expected"]][row[key]] += 1
    return dict(schema=1, baselineSha256=BASELINE, inventorySha256=pb.INVENTORY_HASH,
                counts=counts, conflicts=sum(row["conflict"] for row in rows), rows=rows,
                inapplicable=old["inapplicable"])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    args = cli.parse_args()
    try:
        result = evaluate(args.directory)
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
    print(json.dumps(result, sort_keys=True, indent=2))
    return int(bool(result["conflicts"]) or any(
        row["combined"] not in ("unknown", row["expected"]) for row in result["rows"]))


if __name__ == "__main__":
    raise SystemExit(main())
