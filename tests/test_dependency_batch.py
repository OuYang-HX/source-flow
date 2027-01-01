"""The cached object is the complete structural vector, never a yes/no decision."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector
from jstring import argument_dependency as dep
from tests.test_argument_dependency import FACT, PATH, request
from tests.test_operand_cells import READ
from tests.test_return_dependency import query

SRC = "def sketch(x,y,z):\n    n = x+z\n    draw(n,y)\n"


class BatchInputs(TestCase):
    def compare(self, files, requests, runs):
        ref = Inspector(files)
        expected = [ref.decide(q).to_dict() for q in requests]
        view = Inspector(files)
        with patch.object(dep, "dependencies", wraps=dep.dependencies) as count:
            got = view.decide_many(requests)
            self.assertEqual([d.to_dict() for d in got], expected)
            self.assertEqual(count.call_count, runs)
            view.decide_many(requests)
            self.assertEqual(count.call_count, 2*runs)
        for decision, prior in zip(got, expected, strict=True):
            self.assertEqual(decision.to_dict(), prior)
            if decision.answer and decision.answer["facts"][FACT]["complete"]:
                fact = decision.answer["facts"][FACT]
                fact["parameters"][0]["byteOffset"].clear()
                fact["nodes"][-1].clear()
                fact["dependencies"].clear()

    def test_mutation_does_not_reach_a_later_query_or_request(self):
        view = Inspector({PATH: READ})
        q = request(READ, inputMask=1, outputMask=1, storage="indexed")
        result = view.decide(q)
        expected = result.to_dict()
        data = result.answer["facts"][FACT]
        data["nodes"][0]["allocation"]["byteOffset"].clear()
        data["assumptions"].clear()
        data["entry"].clear()
        data["arguments"].clear()
        self.assertEqual(view.decide(q).to_dict(), expected)
        self.assertEqual(q.contract["inputMask"], 1)

    def test_many_masks_one_dependency(self):
        requests = [request(SRC, inputMask=m, outputMask=1) for m in (1, 2, True, 4, 8, 5, 0, 2)]
        self.compare({PATH: SRC}, requests, 1)
        self.compare({PATH: SRC}, list(reversed(requests)), 1)

    def test_other_selections_and_modes_have_their_own_graph(self):
        q = request(SRC, outputMask=1)
        r = request(SRC, outputMask=2)
        s = request(SRC, outputMask=2, conditions="definitions")
        t = request(SRC, outputMask=1, entry="missing")
        self.compare({PATH: SRC}, [q, r, s, q, t, s, t, r], 3)
        self.compare({PATH: READ}, [request(READ, outputMask=1, **option)
                     for option in ({}, dict(storage="indexed"), {}, dict(storage="indexed", inputMask=2))], 1)

    def test_return_vectors_and_file_eviction(self):
        src = "def tile(x,y): return x"
        files = {f"p{i}.py": src for i in range(5)}
        rows = [query(src, path, "return x") for path in files]
        other = replace(rows[1], contract=dict(rows[1].contract, inputMask=2))
        # Only positions with multiple requests enter the cache.
        self.compare(files, [*rows, other, rows[0], rows[1]], 5)
        self.compare(files, [*rows, other, rows[0], rows[1], rows[4], rows[3], rows[2]], 7)
