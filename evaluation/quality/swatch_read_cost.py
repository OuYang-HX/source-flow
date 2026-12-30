"""Time reading the fixed archive once per batch, separately from queries."""
from hashlib import sha256
from statistics import median
from time import perf_counter_ns

from . import lesson_groups, lesson_probe, swatch_sources
from .branch_cost import _check, _compact, _digest

PAIRS = 12


def _schedule():
    arms = ("consumers", "withClasses")
    for i in range(PAIRS):
        for mode in arms[::-1] if i % 2 else arms:
            yield i, mode


def _files(values):
    return _digest({key: sha256(text).hexdigest() for key, text in values.items()})


def measure(archive):
    records = []
    for i, mode in _schedule():
        read = lesson_probe.sources if mode == "consumers" else swatch_sources.sources
        start = perf_counter_ns()
        data = read(archive)
        ns = perf_counter_ns() - start
        manifest = None
        if mode == "withClasses":
            manifest = _digest(swatch_sources.manifest(data))
            data = {k: v["source"].encode() for k, v in data.items()}
        records.append(dict(pair=i, mode=mode, ns=ns, files=_files(data), manifest=manifest))
    result = dict(archive=lesson_groups.SHA256, records=records)
    return dict(result, checksum=_digest(result))


def summarize(packet, observations):
    data = packet.copy()
    _check(data.pop("checksum", None) == _digest(data) and
           set(data) == {"archive", "records"} and data["archive"] == lesson_groups.SHA256,
           "different archive or measurements")
    files = _digest({key: loc["sha256"] for key, loc in observations["anchors"].items()})
    manifest = _digest(observations["manifest"])
    samples = dict(consumers=[], withClasses=[])
    for row, (i, mode) in zip(data["records"], _schedule(), strict=True):
        ns = row["ns"]
        expected = dict(pair=i, mode=mode, ns=ns, files=files,
                        manifest=manifest if mode == "withClasses" else None)
        _check(type(ns) is int and ns > 0 and _compact(row) == _compact(expected),
               "different inputs, order or timer")
        samples[mode].append(ns)
    before, after = samples.values()
    return dict(pairs=PAIRS, consumersMedianNs=median(before), withClassesMedianNs=median(after),
                pairedDeltaMedianNs=median(b-a for a, b in zip(before, after, strict=True)),
                ratio=median(b/a for a, b in zip(before, after, strict=True)))
