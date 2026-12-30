"""Supplementary timings on identical nodes. Neither pass executes SQL."""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.quality import query_outline as panel

REPS = 8
ARMS = ("recursive", "outer")


def inputs():
    queries, labels = panel.freeze()
    for item, label in zip(queries, labels, strict=True):
        if label["expected"] is not None:
            yield item, label["group"]
    for item in panel.pressure_inputs():
        yield item, "historical"


def sample(item, group):
    from jstring import Inspector
    from jstring.query_outline import _Outline, _statement, describe
    from jstring.query_shape import query_shape
    from jstring.structure import enclosing

    name = item["file"]
    view = Inspector({name: item["source"]})
    pos = item["selection"]["byteOffset"]
    node = view.evaluator.exact_node(name, pos["start"], pos["end"])
    unit = view._unit(enclosing(node), view.evaluator.language_of(name))
    funcs = dict(recursive=lambda: query_shape(node), outer=lambda: describe(None, name, node, unit))
    first = {key: f() for key, f in funcs.items()}
    elapsed = {k: [] for k in ARMS}
    for index in range(REPS):
        for key in (ARMS if index % 2 == 0 else ARMS[::-1]):
            f = funcs[key]
            begin = perf_counter_ns()
            actual = f()
            finish = perf_counter_ns()
            elapsed[key].append(finish - begin)
            panel._require(actual == first[key], "unstable response")
            del actual
    # Read counters separately, entirely outside the timed region.
    probe = _Outline()
    remaining_nodes, remaining_entries = probe.nodes, probe.entries
    output = probe.collect(_statement(node))
    charged = remaining_nodes - probe.nodes
    entries = remaining_entries - probe.entries
    panel._require(entries == sum(map(len, output.values())), "unaccounted output")
    return dict(id=item["id"], group=group, charged=charged, entries=entries, ns=elapsed,
                complete={key: v["complete"] for key, v in first.items()})


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["group"]].append(row)
        if row["group"] != "historical":
            groups["registered"].append(row)
            groups["both" if row["complete"]["recursive"] else "outer-only"].append(row)
    return {key: {arm: panel._stats(t for r in values for t in r["ns"][arm]) for arm in ARMS}
            for key, values in groups.items()}


def run():
    from jstring import query_outline, query_shape

    manifest = panel.manifest()
    modules = {name: sha256(Path(m.__file__).read_bytes()).hexdigest()
               for name, m in (("query_outline", query_outline), ("query_shape", query_shape))}
    rows = [sample(item, group) for item, group in inputs()]
    return dict(manifest=manifest, modules=modules, reps=REPS, rows=rows, summaryNs=summarize(rows))


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, separators=(",", ":")))
