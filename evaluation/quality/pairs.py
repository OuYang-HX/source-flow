"""Pair two runs of the frozen upstream local-read experiment at exact positions."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from . import unbound_corpus as corpus


def _verified_read(root, name, mode):
    summary = json.loads((root / "summary.json").read_bytes())
    data = (root / name).read_bytes()
    digest = sha256(data).hexdigest()
    if digest != summary["evidence"][name]:
        raise ValueError("unverified decision file")
    ledger = json.loads(data)
    if (ledger["fact"] != mode or ledger["inputSha256"] != corpus.INPUT_HASH
            or ledger["inventorySha256"] != corpus.INVENTORY_HASH or ledger["revision"] != corpus.REVISION):
        raise ValueError("different local-read experiment")
    sites, counts = {}, {}
    for row in ledger["rows"]:
        key = (row["file"], row["line"], row["column"], row["endColumn"], *row["span"])
        group, outcome = row["expected"], row["outcome"]
        if key in sites or outcome == "error":
            raise ValueError("unusable or repeated local-read observation")
        if outcome not in ({"unknown", "unmatched", "extra", "quiet"} if group == "silent"
                           else {"unknown", "unmatched", "hit", "miss"}):
            raise ValueError("invalid outcome")
        sites[key] = (group, outcome)
        counts.setdefault(group, Counter())[outcome] += 1
    if {k: d.total() for k, d in counts.items()} != {"E0601": 82, "E0606": 8, "silent": 127}:
        raise ValueError("changed group sizes")
    for k, d in counts.items():
        if d != Counter(ledger["counts"][k]) or d != Counter(summary["external"]["unbound-" + mode][k]):
            raise ValueError("local-read counters disagree")
    return sites, dict(engineSha256=summary["engineSha256"], ledgerSha256=digest, counts=ledger["counts"])


def compare(base, head, mode="initialization"):
    name = f"unbound-{mode}.json"
    first, initial = _verified_read(base, name, mode)
    second, current = _verified_read(head, name, mode)
    if first.keys() != second.keys():
        raise ValueError("different query positions")
    transitions, changes = {}, []
    for key, (group, old) in sorted(first.items()):
        same, new = second[key]
        if group != same:
            raise ValueError("upstream label changed")
        transitions.setdefault(group, Counter())[f"{old} -> {new}"] += 1
        if old != new:
            changes.append(dict(index=sha256(corpus.serialize(key).encode()).hexdigest(),
                                group=group, previous=old, current=new))
    return dict(schema=1, mode=mode, inventorySha256=corpus.INVENTORY_HASH, base=initial, head=current,
                pairs=len(first), transitions=transitions, changes=changes)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("head", type=Path)
    cli.add_argument("--fact", choices=("reaching", "initialization"), default="initialization")
    args = cli.parse_args()
    print(json.dumps(compare(args.base, args.head, args.fact), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
