"""Controlled declaration-provider ablation on the six #111 classroom categories.

This is a separate adapter experiment. The frozen scanner, operations,
label assignment and scoring files are unchanged. Numeric observations
come from the same integer analysis as in integer_replay. Only the
arithmetic adapter's lexical lookup changes.
"""
from __future__ import annotations

import argparse
from functools import lru_cache
import os
from pathlib import Path
from unittest.mock import patch

from evaluation.cwe import measure, operations
from jstring.scoped_symbols import ScopedBindings
from . import integer_replay as old
from .replay import _check, _json

INTEGER = "b6b3ee4936d781d0d64c9758b496839f269e0447ffc124fd549b1adc559111f1"


def run(juliet_zip, ast_grep, out):
    # One means one declaration table at a time. Consecutive operands of
    # a method share it. No table is retained beyond this experiment.
    lookup = lru_cache(maxsize=1)(ScopedBindings)
    try:
        with patch.object(operations, "Bindings", lookup):
            receipt = old.run(juliet_zip, ast_grep, out)
        stats = lookup.cache_info()
        info = dict(schema=1, fact="scoped_symbols", cache=stats.maxsize, hits=stats.hits,
                    misses=stats.misses, numeric=["integer_state", "integer_constraints"], trace=receipt)
        (out/"declarations.json").write_bytes(_json(info))
        return info
    finally:
        lookup.cache_clear()


def compare(base, integer, scoped):
    previous = old.compare(base, integer)
    current = old.compare(base, scoped)
    proof = old._record(scoped, "declarations")
    _check(previous["candidate"]["ledgerSha256"] == INTEGER and
           previous["standard"] == current["standard"] and
           proof["trace"] == current["candidate"] and proof["fact"] == "scoped_symbols" and
           proof["numeric"] == ["integer_state", "integer_constraints"] and proof["cache"] == 1,
           "different declaration experiment")
    rows = [old._rows(folder, r["candidate"], old._record(folder,"report"))
            for folder, r in ((integer, previous), (scoped, current))]
    shifts = {}
    for profile in measure.PROFILES:
        record = old._transitions(*rows, profile)
        left = previous["profiles"][profile]
        right = current["profiles"][profile]
        _check(left["before"] == right["before"] and left["initial"] == right["initial"] == record["initial"],
               "different original scenarios")
        for key, sign in (("tp", "positive"), ("fp", "negative")):
            counts = record["total"]
            _check(left["after"]["combined"][key] == counts[sign+"/retained"]+counts[sign+"/removed"]
                   and right["after"]["combined"][key] == counts[sign+"/retained"]+counts[sign+"/added"],
                   "declaration transition mismatch")
        shifts[profile] = dict(record, before=left["after"], after=right["after"],
                               direct=[p["direct"][-1] for p in (left, right)],
                               lost=[p["lost"] for p in (left, right)],
                               lostOverlapLines=[p["lostOverlapLines"][-1] for p in (left, right)])
    return current, dict(provider=proof, integer=previous["candidate"], profiles=shifts,
                         columns=["case","cwe","scenario","raw","integer","scoped","pointOld","pointNew"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--juliet", type=Path, required=True)
    cli.add_argument("--ast-grep", default=os.environ.get("AST_GREP", "ast-grep"))
    for key in ("base", "integer", "out"):
        cli.add_argument("--"+key, type=Path, required=True)
    args = cli.parse_args()
    print(_json(run(args.juliet, args.ast_grep, args.out)).decode().strip())
    paired, transitions = compare(args.base, args.integer, args.out)
    (args.out/"paired.json").write_bytes(_json(paired))
    (args.out/"marginal.json").write_bytes(_json(transitions))
    for name, panel in transitions["profiles"].items():
        print(name, panel["total"], panel["lostOverlapLines"])
