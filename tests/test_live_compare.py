"""Offline checks for the neutral liveness protocol."""
from __future__ import annotations

from collections import Counter
from importlib import import_module
from itertools import permutations
from unittest import TestCase

from evaluation.quality import live_compare as bench
from evaluation.quality.live_fixtures import LANGUAGES, digest, sources
from evaluation.quality.live_truth import graphs, expected, INCOMPLETE, OUTSIDE


class LiveStudy(TestCase):
    def test_commitment(self):
        data = sources()
        self.assertEqual(digest(data),bench.SOURCE)
        self.assertEqual(len(data),24)
        self.assertEqual(sum(len(s["ranges"]) for s in data),126)
        self.assertEqual({s["language"] for s in data},set(LANGUAGES))
        self.assertEqual([len(s["ranges"]) for s in data[::6]], [9,6,3,3])
        self.assertEqual(data[0]["ranges"][0]["start"],len("# 画板配色\n".encode()))

    def test_paired_order(self):
        schedule = bench.schedule()
        self.assertEqual(len(schedule),24)
        counts = Counter(tuple(row["arms"]) for row in schedule)
        self.assertEqual(counts,{key:4 for key in permutations(bench.ARMS)})
        for k in range(3):
            self.assertEqual(Counter(x["arms"][k] for x in schedule),{arm:8 for arm in bench.ARMS})
        for order in counts:
            rows = [p for p in schedule if tuple(p["arms"])==order]
            self.assertEqual(sum(p["channels"][0]=="public" for p in rows),2)
            self.assertEqual(sum(p["languages"][0]=="rust" for p in rows),0)
            self.assertEqual(sum(p["languages"][0]=="python" for p in rows),2)

    def test_quantiles_and_pairing(self):
        self.assertEqual(bench.stats(range(1,25)),dict(n=24,median=12.5,p95=23))
        with self.assertRaises(ValueError):
            bench.stats([8]*23)
        a = [dict(wallNs=i*6,processNs=i*3) for i in range(1,25)]
        b = [dict(wallNs=i*3,processNs=i*3) for i in range(1,25)]
        ratios = bench._metrics(a,b)
        self.assertEqual(ratios["wallNs"]["pairedSpeedup"]["median"],2)
        self.assertEqual(ratios["processNs"]["faster"],0)

    def test_graph_oracle(self):
        first = {}
        for g in graphs():
            first[g["case"]] = expected(g)
            if g["case"]=="diagnostics":
                break
        blocks = first["loop-kill"]["blocks"]
        self.assertNotIn(0,blocks[0]["liveIn"])
        self.assertIn(0,blocks[1]["liveOut"])
        self.assertIn(1,blocks[3]["liveIn"])
        self.assertIn(1,blocks[3]["writes"])
        self.assertIn(1,first["island"]["blocks"][5]["liveIn"])
        self.assertEqual(first["ownership"]["blocks"][3]["reads"],[])
        self.assertIn(2,first["ownership"]["blocks"][2]["reads"])
        self.assertEqual(first["outside"]["reasons"],[OUTSIDE])
        self.assertEqual(first["diagnostics"]["reasons"],["first","shared","last",INCOMPLETE])

    def test_strictly_typed_results(self):
        self.assertTrue(bench._same([dict(complete=True,id=1)],[dict(id=1,complete=True)]))
        self.assertFalse(bench._same([True],[1]))
        self.assertFalse(bench._same([1],(1,)))
        self.assertFalse(bench._same({"a":1},{"a":1,"b":None}))
        self.assertFalse(bench._same({"reasons":["a","b"]},{"reasons":["b","a"]}))
        first = bench._results([{"complete":True}],[{"complete":False}])
        self.assertFalse(first["equal"])
        self.assertEqual(first["positions"],[0])
        self.assertEqual(first["observedStatus"],["complete"])

    def test_input_mutation_and_exception(self):
        item = next(graphs())
        from evaluation.quality.live_fixtures import encoded
        raw = encoded([item["symbols"],item["graph"]])
        records = [(item["case"],raw,expected(item))]

        def mutator(s,g):
            s.clear()
            return expected(item)

        def exc(s,g):
            raise ValueError("private data must not appear")

        row, = bench._stress(records,mutator)
        self.assertFalse(row["inputStable"])
        self.assertFalse(bench._valid([row]))
        row, = bench._stress(records,exc)
        self.assertFalse(row["equal"])
        self.assertNotIn("private data",str(row))

    def test_binding_and_restoration(self):
        kernel = import_module("jstring.liveness")
        inspection = import_module("jstring.inspection")
        old = kernel.liveness
        events = []

        def tap(s,g):
            events.append(1)
            return old(s,g)

        with self.assertRaisesRegex(ValueError,"test end"):
            with bench.install(tap):
                self.assertIs(kernel.liveness,tap)
                self.assertIs(inspection.liveness,tap)
                out = bench._inspect(sources()[0],"flow")
                self.assertEqual(len(events),len(out))
                raise ValueError("test end")
        self.assertIs(kernel.liveness,old)
        self.assertIs(inspection.liveness,old)

