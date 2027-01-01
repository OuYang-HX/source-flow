"""Change only the C pattern context and preserve all other observations."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from . import argument_selector, atlas, branch_probe, native_ribbons_study as first
from .replay import _check
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "native_ribbons_fixed"
MODELS, tasks = first.MODELS, first.tasks
PRIOR = "5f3849b3dd8b98617df9139a789353174a53a9a2d504408a43c7a3344f3628ad"
PATTERN = b"""    - pattern:
        context: '$F($X);'
        selector: call_expression
"""


def selector(rows):
    old = first.panel.selector(rows)
    if any(r["language"] == "c" for r in rows.values()):
        header = b"id: call-c\nlanguage: C\n"
        _check(old.startswith(header), "changed C selector order")
        return old.replace(b"    - pattern: $F($X)\n", PATTERN, 1)
    return old


def register():
    info = first.register()
    for p in map(Path, (__file__, argument_selector.__file__)):
        info["scripts"][p.name] = digest(p)
    info.update(first=PRIOR, selector=sha256(selector(tasks())).hexdigest())
    return info


def prior():
    first.observations()
    old = read(first.ROOT / "checks.json")
    _check(old["raw"] == PRIOR, "wrong first locator receipts")
    return old, branch_probe.load(first.ROOT / "replies.json.gz", PRIOR)


def capture(folder):
    old, packet = prior()
    _check(engine_digest() == old["engine"], "different engine for locator-only correction")
    rows = {k:r for k,r in tasks().items() if r["language"] == "c"}
    changed, times = argument_selector.collect(rows, first.QUEUE, selector(rows))
    start = perf_counter_ns()
    changed["controls"] = {k:first.controls(rows[k]) for k in changed["answers"]}
    times["controls"] = perf_counter_ns() - start
    for key, values in packet.items():
        for k in rows:
            values.pop(k, None)
        values.update(changed[key])
    scores = first.score(packet)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "calls.yml").write_bytes(selector(tasks()))
    (folder / "layer.json").write_bytes(first.layer(scores))
    atlas._save(folder / "checks.json", dict(engine=old["engine"], registration=register(),
                timesNs=times, timingsFor="c", raw=branch_probe.save(folder / "replies.json.gz", packet),
                scores=atlas._hash(scores)))


def observations(folder=ROOT):
    old, saved = prior()
    checks = read(folder / "checks.json")
    rows = tasks()
    _check(register()==checks["registration"] and selector(rows)==(folder / "calls.yml").read_bytes()
           and old["engine"] == checks["engine"], "different observation tasks")
    packet = branch_probe.load(folder / "replies.json.gz", checks["raw"])
    for key, values in saved.items():
        def unchanged(table):
            return {k:v for k,v in table.items() if rows[k]["language"] != "c"}
        _check(unchanged(values) == unchanged(packet[key]), "changed observations outside C")
    scores = first.score(packet)
    _check(atlas._hash(scores)==checks["scores"] and first.layer(scores)==(folder / "layer.json").read_bytes(),
           "changed decision ledger")
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    result = observations(args.capture or ROOT)
    print(dict(sum((result[m]["total"] for m in MODELS), Counter())))
