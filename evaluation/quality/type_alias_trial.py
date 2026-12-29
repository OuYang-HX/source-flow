"""Retain the pre-alias and first-expansion results with each subsequent replay."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from jstring import Inspector
from . import type_aliases as protocol
from .replay import _check, _json, _write
from evaluation.cwe.replay import engine_digest

ROOT = Path(__file__).resolve().parent / "controls" / "type_aliases"
LOCKS = {
    "protocol": "5574a78271873427db8b73c5a1af49ea5bf22c07fa3558228ffb35118a17c1fc",
    "original": "ef27e3869700b550129aafacf7671ff03aa389881899165979e9bfbe883062a0",
    "first": "0680a3af324e0075c5e6ff9e9209114f31a8e93f5440b1d19fffdd96c8c65d5a",
}


def _lock(path, name):
    data = path.read_bytes()
    _check(sha256(data).hexdigest() == LOCKS[name], "changed alias protocol or history")
    return data


def run(out):
    _lock(Path(protocol.__file__), "protocol")
    before, first = [json.loads(_lock(ROOT / f"{name}-score.json", name)) for name in ("original", "first")]
    _check(not out.exists() or not any(out.iterdir()), "use an empty output directory")
    out.mkdir(parents=True, exist_ok=True)
    engine = engine_digest()
    inputs, labels = protocol.freeze()
    _check((protocol.digest(inputs), protocol.digest(labels)) == (protocol.INPUTS, protocol.LABELS),
           "changed registration")
    packet = out / "predictions.json"
    packet.write_bytes(protocol.encode(protocol._query(inputs, Inspector)))
    grade = protocol.score(inputs, labels, json.loads(packet.read_bytes()))
    current = protocol.encode(grade)
    (out / "score.json").write_bytes(current)
    transitions = Counter()
    for a, b, c in zip(before["rows"], first["rows"], grade["rows"], strict=True):
        _check(a["id"] == b["id"] == c["id"] and a["basis"] == b["basis"] == c["basis"],
               "unaligned alias controls")
        transitions["/".join((c["basis"], a["outcome"], b["outcome"], c["outcome"]))] += 1
    summary = dict(inputs=protocol.INPUTS, labels=protocol.LABELS, locks=LOCKS, engineSha256=engine,
                   cases=len(inputs), transitions=transitions, predictions=grade["predictions"],
                   score=sha256(current).hexdigest(),
                   outcomes=Counter(r["outcome"] for r in grade["rows"]))
    _check(engine == engine_digest(), "engine changed during replay")
    _write(out, "summary", summary)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    print(_json(run(cli.parse_args().out)).decode().strip())
