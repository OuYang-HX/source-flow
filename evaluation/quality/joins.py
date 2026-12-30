"""Offline checks and a source-only replay of the frozen 0.33 observations."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from math import ceil
from pathlib import Path
from statistics import median

from evaluation.cwe.replay import engine_digest
from . import (batches, field_changes, java_field_exercises as fields, receiver_cost as cost,
               receiver_joins, receiver_query, receiver_sanity, storage_ranges)
from .replay import _check, _json, _write
from .scaling import digest, read
from .structural import _sha

ROOT = batches.FROZEN.parent/"joins"
PANEL = ROOT.parent/"receiver_joins"
BASE = "73ac5c287c3511050ea081316c8315563fcea0f6f3563f09907a4ba754672064"
ENGINE = "af82a0b044ca30e13ac692dd08d5fe1df11fc93d1c38a33fe4d17a622bb8bca9"


def _receiver_records(panel, module, prefix, engine, *, direct=False):
    result = None
    for reverse in (False, True):
        direction = "reverse" if reverse else "forward"
        path = panel/(prefix+"-"+direction+(".json" if direct else ".json.gz"))
        data = module.rescore(path)
        if prefix == "extra":
            receiver_query.verify(data)
        else:
            _check("supplement" not in data, "unexpected fact translation")
        _check(data["reverse"] is reverse and data["engine"] == engine and not data["changes"],
               "different engine, ordering or repeat")
        if result is not None:
            _check(data["answerDigest"] == result["answerDigest"], "order-dependent evidence")
        result = data
    return result


def receivers(live=False):
    original = _receiver_records(PANEL/"answers", receiver_joins, "baseline",
                                 (PANEL/"baseline.sha256").read_text().strip(), direct=True)
    result = {}
    for name, path, module in (("joins", PANEL, receiver_joins), ("sanity", PANEL/"sanity", receiver_sanity)):
        published = _receiver_records(path, module, "published", BASE)
        standard = _receiver_records(path, module, "sealed", ENGINE)
        joined = _receiver_records(path, module, "extra", ENGINE)
        _check(standard["answerDigest"] == published["answerDigest"] and
               (name != "joins" or published["answerDigest"] == original["answerDigest"]),
               "the registered query changed")
        if live:
            engine = engine_digest()
            fresh = module.measure(engine)
            extra = receiver_query.collector(module, engine, True)
            _check(not fresh["changes"] and fresh["answerDigest"] == standard["answerDigest"]
                   and extra["answerDigest"] == joined["answerDigest"], "changed receiver responses")
        a, b = standard["scores"], joined["scores"]
        moved = Counter()
        _check(a["details"].keys() == b["details"].keys(), "changed population")
        for key, prior in a["details"].items():
            after = b["details"][key]
            moved[prior["status"]+" -> "+after["status"]] += 1
            if prior.get("withRuntimePositions"):
                _check(after.get("withRuntimePositions"), "lost exact value or method location")
        result[name] = dict(registered=a["policies"], supplement=b["policies"], transitions=moved,
                            targetCounts=b.get("byTargetCount"), first=standard["answerDigest"],
                            extra=joined["answerDigest"])
    return result


def layouts(live=False):
    manifest = fields.read(fields.ROOT/"suite.json")
    _check(manifest == fields.freeze() and fields.digest(manifest) ==
           "33e197677489116ea29805405798c44473d8feb6c0f3e797d412496bb496c385", "changed field suite")
    reports = {}
    for label in ("baseline", "candidate"):
        data = fields.read(fields.ROOT/(label+".json"))
        run = data["run"]
        _check(data["suite"] == fields.digest(manifest) and data["sha256"] == fields.digest(run),
               "changed field responses")
        grades = fields.score(manifest, run)
        _check(dict(record=fields.digest(data), **grades) == fields.read(fields.ROOT/(label+".scores.json")),
               "changed field score")
        reports[label] = dict(grades=grades["counts"], answers=fields.digest(run["rows"]))
    first, second = (read(ROOT/("field-"+name+".json")) for name in ("base", "head"))
    _check((first["engine"], second["engine"]) == (BASE, ENGINE), "different field regression engines")
    if live:
        new = fields.observe(manifest["questions"])
        _check(fields.digest(new["rows"]) == reports["candidate"]["answers"], "different field observations")
        current = field_changes.collect()
        _check(_json(dict(current, engine=ENGINE)) == _json(second), "field or alias regression")
    return dict(exercises=reports, regressions=[field_changes.conclusions(r) for r in (first, second)])


def distribution(folder):
    """Validate all 12 workload cells and recover both the median and nearest-rank P95."""
    records = [json.loads(row) for row in (folder/"raw.jsonl").read_bytes().splitlines()]
    summary = read(folder/"summary.json")
    _check(summary["rounds"] == 24 and summary["engine"] == ENGINE and
           summary["script_sha256"] == digest(Path(cost.__file__)) and
           cost.summarize(records, 24) == summary["results"], "changed receiver timings")
    by_key = {}
    for r in records:
        expected = r["case"] == "single" or r["case"] == "joined" and r["fact"] == receiver_query.NEW
        _check(r["source_sha256"] == cost.digest(cost.fixture(r["case"])[0].encode())
               and len(bytes.fromhex(r["result_sha256"])) == 32 and
               r["complete"] == (r["queries"] if expected else 0), "different workload")
        key = r["case"]+"/"+str(r["queries"])+"/"+r["fact"]
        by_key.setdefault(key, []).append(r)
    results = {}
    for key, rows in by_key.items():
        cell = results[key] = dict(complete=rows[0]["complete"], answer=rows[0]["result_sha256"])
        for mode in ("cold", "reuse"):
            times = sorted(r[mode+"_ns"] for r in rows)
            _check(len(times) == 24 and all(type(t) is int and t > 0 for t in times), "bad clock")
            cell[mode] = dict(medianMs=round(median(times)/1e6, 3), p95Ms=round(times[ceil(.95*24)-1]/1e6, 3))
    return results


def evidence(*, live=False, binary=None):
    cell, sql = storage_ranges.inspect(binary, live=live)
    return cell, dict(receivers=receivers(live), fields=layouts(live), storage=sql)


def build(previous, out, *, binary=None):
    engine = engine_digest()
    cell, metrics = evidence(live=True, binary=binary)
    _check(engine_digest() == engine, "changed engine during collection")
    out.mkdir(parents=True)
    _write(out, "observations", metrics)
    _write(out, "summary", dict(schema=1, engineSha256=engine, panels=metrics,
                                evidence={"observations.json": _sha(_json(metrics))}))
    return batches.assemble(previous, out, batches.FROZEN, [cell], metrics)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--scanner")
    args = cli.parse_args()
    print(_json(evidence(live=args.live, binary=args.scanner)).decode().strip())
