"""Supplementary measurement using a different public fact and the original scores.

Run as a separate process. No score, target span, file, label or input order
is changed. Compare actual answers by renaming exactly one top-level fact.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import jstring

from .receiver_sanity_cases import encode


OLD = "inferred_constraints"
NEW = "receiver_constraints"


def rename(answer, incoming, outgoing):
    facts = answer["facts"]
    if set(facts) != {incoming}:
        raise ValueError("expected a single fact")
    return dict(answer, facts={outgoing: facts[incoming]})


def collector(module, engine, reverse):
    calls = []

    class View(jstring.Inspector):
        def at(self, file, start, end, *, facts):
            if facts != OLD:
                raise ValueError("unexpected request")
            response = super().at(file, start, end, facts=NEW)
            digest = sha256(encode(response)).hexdigest()
            calls.append([file, start, end, digest])
            return rename(response, NEW, OLD)

    with patch.object(jstring, "Inspector", View):
        result = module.measure(engine, reverse)
    result["supplement"] = dict(fact=NEW, scoreKey=OLD, rawCalls=calls)
    verify(result)
    return result


def verify(result):
    extra = result["supplement"]
    if extra["fact"] != NEW or extra["scoreKey"] != OLD:
        raise ValueError("unexpected query mode")
    log = []
    for answer in result["answers"].values():
        actual = rename(answer, OLD, NEW)
        loc = actual["byteOffset"]
        log.append([actual["file"], loc["start"], loc["end"], sha256(encode(actual)).hexdigest()])
    if (not log or result["changes"] or
            sorted(log * 2) != sorted(extra["rawCalls"])):
        raise ValueError("changed, missing or unmatched public responses")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=["sanity", "joins"])
    parser.add_argument("--engine", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.panel == "sanity":
        from . import receiver_sanity as module
    else:
        from . import receiver_joins as module
    answers = collector(module, args.engine, args.reverse)
    with args.out.open("xb") as stream:
        stream.write(encode(answers))
    verify(module.rescore(args.out))
    print(args.panel, args.reverse, json.dumps(answers["scores"]["totals"], sort_keys=True))


if __name__ == "__main__":
    main()
