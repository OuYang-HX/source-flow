"""Compact private locations never escape positional source queries."""
from copy import deepcopy
import json
import unittest

from jstring import Inspector, Request
from jstring.argument_returns import _Point, describe
from jstring.argument_sources import ArgumentSources, _Query
from jstring.structure import enclosing
from tests.test_argument_returns import FACT, OPTION, PY, inspect


class ProjectedPoints(unittest.TestCase):
    def public(self, row):
        # Tuples can serialize as JSON arrays, so compare to an actual round trip.
        self.assertEqual(row, json.loads(json.dumps(row)))
        seen = set()

        def visit(value):
            if type(value) in (dict, list):
                self.assertNotIn(id(value), seen)
                seen.add(id(value))
                for child in value.values() if type(value) is dict else value:
                    visit(child)
        visit(row)
        return seen

    def test_shared_prefix_different_public_offsets(self):
        source = PY.replace("col = 7", "col = 7 if True else 8")
        view = Inspector({"a.py": source})
        first = inspect(source, view=view)
        self.assertTrue(first["complete"], first["reasons"])
        self.assertEqual(len(first["paths"]), 2)
        original = deepcopy(first)
        second = inspect(source, view=view)
        self.assertFalse(self.public(first) & self.public(second))
        step = first["paths"][0]["steps"][0]
        step["read"]["byteOffset"].clear()
        self.assertEqual(first["paths"][1], original["paths"][1])
        self.assertEqual(second, original)
        self.assertEqual(inspect(source, view=view), original)

    def test_equivalent_to_unpacked_query_and_full_file_bytes(self):
        for source in (PY, PY.replace("return y", "return x + y"),
                       PY.replace("col = 7", "col = missing()")):
            with self.subTest(source=source):
                source = "# 画布\r\n" + source.replace("\n", "\r\n")
                file = "草图.py"
                view = Inspector({file: source})
                pos = source.encode().rindex(b"dot")
                node = view.evaluator.exact_node(file, pos, pos + 3)
                unit = view._unit(enclosing(node), "python")
                callers = view._ensure_callers()
                query = _Query(ArgumentSources(callers), returns=True)
                expected = query.run(file, node, unit)
                expected["limitations"][-1] = (
                    "no heap or control dependence; same-file scalar parameter returns only")
                direct = describe(callers, file, node, unit)
                request = Request(file, pos, pos + 3, FACT, OPTION)
                answers = [d.answer["facts"][FACT] for d in view.decide_many([request, request])]
                seen = set()
                for report in [direct, *answers]:
                    self.assertEqual(report, expected)
                    elements = self.public(report)
                    self.assertFalse(seen & elements)
                    seen.update(elements)

    def test_scope_key_has_no_node_wrapper(self):
        files = {"left.py": PY, "right.py": PY.replace("return y", "return x")}
        view = Inspector(files)
        for name, source in files.items():
            row = inspect(source, file=name, view=view)
            self.assertTrue(row["complete"], row["reasons"])
            self.assertEqual(row["paths"][0]["terminal"]["site"]["file"], name)
        callers = view._ensure_callers()
        self.assertEqual(set(callers._projected_scopes),
                         {(name, view.evaluator.root_of(name).id) for name in files})
        for key, (report, _, _) in callers._projected_reports.entries.items():
            point = report["paths"][0]["terminal"]["site"]
            self.assertIs(type(point), _Point)
            self.assertEqual(point.file, key[0])
            with self.assertRaises(AttributeError):
                point.start = 13

    def test_interleaved_legacy_and_compact_evidence(self):
        view = Inspector({"a.py": PY})
        pos = PY.rindex("dot")
        old = Request("a.py", pos, pos+3, FACT)
        current = Request("a.py", pos, pos+3, FACT, OPTION)
        rows = view.decide_many([old, current, old, current])
        a, b, c, d = [r.answer["facts"][FACT] for r in rows]
        self.assertFalse(a["complete"])
        self.assertTrue(b["complete"])
        self.assertEqual((a, b), (c, d))
        self.assertFalse(self.public(a) & self.public(c))
        self.assertFalse(self.public(b) & self.public(d))
