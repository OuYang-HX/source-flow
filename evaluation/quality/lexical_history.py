"""Re-score saved response packets without importing a historical engine.

No sample or filename is passed to a classifier. Position i always refers to
entry i of the pinned input manifest. A row of unknowns is retained in full.
"""
from __future__ import annotations

from collections import Counter
import argparse
from hashlib import sha256
import json
from pathlib import Path

from . import normal_paths, truth_bindings, truth_closures, truth_heap, truth_oracle, truth_transfers

PANELS = {"expressions": truth_oracle, "normal": normal_paths, "bindings": truth_bindings,
          "transfers": truth_transfers, "heap": truth_heap, "closures": truth_closures}
_FIRST = dict(expressions=1, normal=1, bindings=2, transfers=5, heap=5, closures=9)
_VERSIONS = {
    "v1": "c7a7e06ba60c7605a98c98007e01b0929af9e3a2",
    "v2": "fbb4bfdf11b0abf1d6ad009a83fabe7880f9be01",
    "v3": "d92473466295a0912c0cea96d00d8801eeb0d624",
    "v5": "3f2d3be91278235ff7360547b3b774798fc8bd24",
    "v9": "a77ec08785975609552da52f21384cb4570cc2a1",
    "v12": "7f9f44cc040be930a1daa65d884660a4715eb830",
}
encode = truth_oracle.encode


def order(result):
    rows = result["records"] if "records" in result else result["details"]
    identities = [r.get("id", r.get("key")) for r in rows]
    if None in identities or len(set(identities)) != len(rows):
        raise ValueError("missing or duplicate observation ID")
    return truth_oracle._digest(identities), [r["status"] for r in rows]


def transition(old, new):
    return Counter(f"{x}/{y}" for x, y in zip(old, new, strict=True))


def timeline(root, name):
    folder = root / ("truth-v1" if name in ("expressions", "normal") else name)
    module = PANELS[name]
    if module is normal_paths:
        fingerprint = module.FROZEN
        def grade(packet):
            return module.score(packet)
    else:
        inputs, labels = module.corpus()
        fingerprint = module.INPUTS
        def grade(packet):
            return module.score(inputs, labels, packet)
    previous = keys = None
    runs = {}
    for i in range(_FIRST[name], 13):
        # v9 only introduced a new holdout. Do not invent fresh measurements
        # for existing panels. Keep every recorded intermediate attempt.
        if i == 9 and name != "closures":
            continue
        key = f"v{i}"
        stem = ("first" if i == 1 else key) + ("-holdout" if name == "normal" else "")
        data = (folder / (stem + ".json")).read_bytes()
        report = grade(json.loads(data))
        if json.loads(encode(report)) != json.loads((folder / (stem + "-score.json")).read_bytes()):
            raise ValueError(f"saved grades differ for {name} {key}")
        order_hash, statuses = order(report)
        if keys is not None and order_hash != keys:
            raise ValueError("changed observation order")
        keys = order_hash
        runs[key] = dict(source=_VERSIONS.get(key), packetSha256=sha256(data).hexdigest(),
                         counts=Counter(statuses), statuses=statuses,
                         delta=transition(previous, statuses) if previous is not None else {})
        previous = statuses
    return dict(manifestSha256=fingerprint, orderSha256=keys, first=f"v{_FIRST[name]}", runs=runs)


def record(root):
    return {"schema": 1, "panels": {name: timeline(root, name) for name in PANELS}}


def read_history(path, expected):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError("changed history")
    history = json.loads(raw)
    if history["schema"] != 1 or set(history["panels"]) != set(PANELS):
        raise ValueError("incomplete history")
    for name, item in history["panels"].items():
        last = None
        for v in sorted(item["runs"], key=lambda x: int(x[1:])):
            run = item["runs"][v]
            statuses = run["statuses"]
            if (run["counts"] != Counter(statuses)
                    or run["delta"] != (transition(last, statuses) if last is not None else {})):
                raise ValueError(f"invalid historical transition {name} {v}")
            last = statuses
    return history["panels"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    with args.out.open("xb") as file:
        file.write(encode(record(args.root)))
