"""Test the polyglot timing protocol without invoking either executable."""

from collections import Counter
from copy import deepcopy
from unittest import TestCase

from evaluation.quality import polyglot_cost as p


class PolyglotCostTests(TestCase):
    def test_registered_inputs(self):
        groups = p.manifest()["groups"]
        self.assertEqual(len(groups), 12)
        self.assertEqual(groups["mixed"]["sourceBytes"], 1392)
        self.assertEqual(groups["mixed"]["files"], 11)
        self.assertEqual(
            Counter(r["kind"] for r in groups["mixed"]["labels"]), dict(constant=10, finite=2, unknown=2)
        )
        self.assertEqual(sum(g["records"] for k, g in groups.items() if k != "mixed"), 14)

    def test_rotation(self):
        rounds = []
        for i in range(24):
            rounds.append([r for r in p.schedule() if r["round"] == i])
        for a, b in zip(rounds[::2], rounds[1::2], strict=True):
            self.assertEqual(
                [(r["group"], r["order"]) for r in a], [(r["group"], r["order"][::-1]) for r in b[::-1]]
            )
        for group in p.GROUPS:
            slots = [
                next(i for i, k in enumerate(r for r in step if r["group"]) if k["group"] == group)
                for step in rounds
            ]
            self.assertEqual(Counter(slots), dict.fromkeys(range(12), 2))
            first = [r["order"][0] for step in rounds for r in step if r["group"] == group]
            self.assertEqual(Counter(first), dict.fromkeys(p.ARMS, 6))

    def test_percentiles(self):
        expected = dict(n=24, median=12.5, p95=23, minimum=1, maximum=24)
        self.assertEqual(p._quantiles(list(range(24, 0, -1))), expected)
        with self.assertRaises(ValueError):
            p._quantiles([True])

    def test_score(self):
        rows = p._read(b"".join(p._inputs()["mixed"][1]))
        data = deepcopy(rows)
        for r in data:
            vals = p._values(r)
            r["stringValue"] = dict(kind=p._kind(vals), values=list(vals), reason=None if vals else "open")
        self.assertEqual(p.audit(data, rows, kind="annotate")["matched"], 14)
        self.assertEqual(p.audit(data[::-1], rows, kind="annotate")["wrongOrder"], 1)
        self.assertEqual(p.audit(data[::-1], rows, kind="pipe")["matched"], 14)
        data[-1] = data[0]
        data[2]["message"] = "different"
        next(r["stringValue"] for r in data if r["stringValue"]["kind"] == "unknown")["reason"] = ""
        result = p.audit(data, rows, kind="annotate")
        self.assertEqual([result[k] for k in ("missing", "extra", "drift", "wrongValue")], [1, 1, 1, 1])

    def test_fake_replay(self):
        batches = p._inputs()
        data, bodies = [], {}
        for step in p.schedule():
            group = step["group"]
            ns = 1 if step["round"] == -1 else 100
            if group is None:
                key = step["order"][0]
                raw = b"ast-grep 0.51.4" if key == "sgVersion" else b""
                measures = {key: p._record((ns, raw, [0], p._sha(b"")), bodies)}
            else:
                lines = batches[group][1]
                raw = b"".join(lines[::-1] if step["reverse"] else lines)
                rows = p._read(raw)
                for r in rows:
                    values = p._values(r)
                    r["stringValue"] = dict(
                        kind=p._kind(values), values=list(values), reason=None if values else "unknown"
                    )
                output = b"".join(p.json.dumps(row).encode() + b"\n" for row in rows)
                values = p._bytes([r["stringValue"] for r in rows])
                measures = dict(snapshotNs=ns)
                for arm in ("scan", "annotate", "pipe", "first", "repeat", "service"):
                    body = raw if arm == "scan" else values if arm in ("first", "repeat") else output
                    measures[arm] = p._record((ns, body, [0], p._sha(b"")), bodies)
            data.append(dict(step=step, samples=measures))
        summary = p.summarize(data, bodies)
        self.assertFalse(any(summary["allDiagnostics"].values()))
        self.assertEqual(summary["pairedPipeNs"]["singles"]["minimum"], 1100)
        self.assertEqual(summary["groups"]["mixed"]["audit"]["pipe"]["matched"], 14 * 24)
        self.assertEqual(summary["startupNs"]["cliImport"]["all"]["n"], 24)
        bodies[next(iter(bodies))] = "changed"
        with self.assertRaises(ValueError):
            p.summarize(data, bodies)
