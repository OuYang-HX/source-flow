"""Compare complete panels with embedded, independently verified engine identities.

The first six panels must be byte-identical. Newer responses sometimes carry
the engine digest, or a hash of that very response. Check each identifier
before substituting only its exact top-level field. No other key is ignored.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import equivalent, public_java_writes, public_js_writes
from .replay import _check, _json

APPENDED = ("selected", "origins", "routes", "storage", "partitions", "numeric")
_DEPENDENT = {"public_java_writes-score.json": public_java_writes,
              "public_js_writes-uses-score.json": public_js_writes,
              "public_js_writes-use_paths-score.json": public_js_writes}


def _normalize(folder, name, digest):
    data = json.loads((folder / name).read_bytes())
    _check(type(data) is dict, "unexpected changed evidence " + name)
    fields = []
    if name in {"assertion_paths.json", "event_protocol.json"} and "uncompressed" in data:
        from . import routes
        module = routes.events if name == "event_protocol.json" else routes.assertions
        _check(data.get("engine") == digest and all("repeat" not in r for r in data["rows"]),
               "unexpected repeated observation")
        routes.expand(module, data)
        data["uncompressed"] = None
        fields.append("uncompressed")
    for key in ("engine", "engineSha256"):
        if key in data:
            _check(data[key] == digest, "invalid embedded engine " + name)
            data[key] = None
            fields.append(key)
    if name in _DEPENDENT:
        base = name.removesuffix("-score.json") + ".json"
        replies = json.loads((folder / base).read_bytes())
        _check(replies["engine"] == digest and data["predictions"] == _DEPENDENT[name].digest(replies),
               "invalid response digest " + name)
        data["predictions"] = None
        fields.append("predictions")
    _check(fields, "no engine fields to compare " + name)
    return data, fields


def compare(before, after):
    n = len(equivalent.PANELS)
    _check(len(before) == len(after) and n < len(before) <= n+len(APPENDED), "expected complete replays")
    summary = equivalent.compare(before[:n], after[:n])
    summary["normalized"] = {}
    for panel, a, b in zip(APPENDED[:len(before)-n], before[n:], after[n:], strict=True):
        first, old = equivalent._read(a)
        last, new = equivalent._read(b)
        _check(first == summary["before"] and last == summary["after"] and old.keys() == new.keys(),
               "inconsistent replay inventory")
        updates = {}
        for name in sorted(old):
            if old[name] == new[name]:
                continue
            one, fields = _normalize(a, name, first)
            two, other = _normalize(b, name, last)
            _check(fields == other and _json(one) == _json(two), "changed evidence in " + name)
            updates[name] = dict(fields=fields, before=old[name])
        summary["normalized"][panel] = updates
        summary["evidence"][panel] = new
        summary["files"] += len(new)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--before", nargs="+", type=Path, required=True)
    cli.add_argument("--after", nargs="+", type=Path, required=True)
    args = cli.parse_args()
    print(_json(compare(args.before, args.after)).decode().strip())
