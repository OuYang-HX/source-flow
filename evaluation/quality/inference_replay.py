"""Paired arithmetic fact-provider experiment restricted to the fixed #111 classroom archive.

Keep both independent observations. Use the very same parser, file groups, selectors,
declaration cache, value fallback, protections and observer. Replacing the Java
abstract interpreter is the only treatment. No inferred data enters the scanner.
"""
from __future__ import annotations

import argparse
from functools import lru_cache
import os
from pathlib import Path
from unittest.mock import patch

from evaluation.cwe import juliet, measure, operations, replay
from jstring import Inspector
from jstring.inferred_constraints import ApplicationCalls, InferredFlow
from jstring.scoped_symbols import ScopedBindings
from . import integer_replay as previous
from .replay import _check, _json

SCOPE = "986569bc5a8a607c037fc23e1b43dad545b9938338c337072af718d2d0d2cd14"


class _Application(Inspector):
    """Observe both views of the underlying lattice, without the narrower-than-type filter."""

    def _extended(self, key, file, node, unit):
        if key not in ("state","constraints"):
            return super()._extended(key,file,node,unit)
        _check(unit.lang=="java","expected a Java classroom")
        if self._inferred_flow is None:
            calls = ApplicationCalls(self.evaluator,unit_for=self._unit)
            self._inferred_flow = InferredFlow(self.evaluator,calls,self._unit)
        return self._inferred_flow.describe(key,file,node,unit)


def run(juliet_zip, ast_grep, out, variant):
    cls = {"scoped":previous._IntegerInspector, "application":_Application}[variant]
    lookup = lru_cache(maxsize=1)(ScopedBindings)
    try:
        with patch.object(operations,"Bindings",lookup), patch.object(previous,"_IntegerInspector",cls):
            trace = previous.run(juliet_zip,ast_grep,out)
        stats = lookup.cache_info()
        receipt = dict(variant=variant,signature=trace,observations=["state","constraints"],
                       cache=stats.maxsize,hits=stats.hits,misses=stats.misses)
        (out/"provider.json").write_bytes(_json(receipt))
        return receipt
    finally:
        lookup.cache_clear()


def compare(left,right):
    providers = [previous._record(p,"provider") for p in (left,right)]
    a,b = [previous._record(p,"report") for p in (left,right)]
    ref,trial = [previous._record(p,"trace") for p in (left,right)]
    _check(ref==dict(previous.FROZEN,engineSha256=trial["engineSha256"],ledgerSha256=SCOPE)
           and trial==dict(ref,ledgerSha256=trial["ledgerSha256"]),"different input or control ledger")
    _check(all(a[k]==b[k] for k in ("engine","schema","modeled","batchSize","dataset","ruleSha256"))
           and b["ruleSha256"]==replay.RULES and b["dataset"]["archive_sha256"]==juliet.SHA256,
           "changed protocol or input")
    for provider,variant,digest in zip(providers,("scoped","application"),(ref,trial),strict=True):
        _check(provider==dict(providers[0],signature=digest,variant=variant) and provider["cache"]==1
               and provider["observations"]==["state","constraints"],"different declaration coverage")
    rows = previous._rows(left,ref,a),previous._rows(right,trial,b)
    results = {}
    for key in measure.PROFILES:
        delta = previous._transitions(*rows,key)
        before,after = a["profiles"][key],b["profiles"][key]
        _check(before["overall"]["baseline"]==after["overall"]["baseline"],"different scoring base")
        counts = delta["total"]
        for col,sign in (("tp","positive"),("fp","negative")):
            for measured,outcome in ((before,"removed"),(after,"added")):
                _check(measured["overall"]["combined"][col] ==
                       counts[sign+"/retained"]+counts[sign+"/"+outcome],"unmatched transitions")
        results[key] = dict(delta,before=before,after=after)
    return dict(providers=providers,profiles=results,
                columns=["case","cwe","scenario","raw","scoped","application","pointOld","pointNew"])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command",required=True)
    measure_cli = modes.add_parser("run")
    measure_cli.add_argument("variant",choices=["scoped","application"])
    measure_cli.add_argument("--juliet",type=Path,required=True)
    measure_cli.add_argument("--ast-grep",default=os.environ.get("AST_GREP","ast-grep"))
    measure_cli.add_argument("--out",type=Path,required=True)
    diff = modes.add_parser("compare")
    diff.add_argument("left",type=Path)
    diff.add_argument("right",type=Path)
    args = vars(parser.parse_args())
    action = args.pop("command")
    if action=="run":
        print(_json(run(**args)).decode().strip())
    else:
        print(_json(compare(**args)).decode().strip())
