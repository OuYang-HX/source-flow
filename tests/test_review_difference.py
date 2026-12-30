"""Synthetic paired sites, independent of parsing, Git and the CLI."""
import json
import unittest

from jstring.model import Value
from jstring.proof import Evidence, _Step
from jstring.review import _Maps, _Site
from jstring.review_difference import difference


def site(**kwargs):
    return _Site("draw.py", None, "X", (0, 2), (0, 1), **kwargs)


def location(file, start=0):
    return {"file": file, "byteOffset": {"start": start, "end": start + 1}}


def text(values, file, start=0):
    step = _Step("read", "constant", file, 1, start, start + 1)
    return site(value=Value(values, _proof=Evidence((step,))))


class ReviewDifferenceTests(unittest.TestCase):
    def setUp(self):
        base = {"draw.py": b"xy", "ink.py": b"a\n", "pad.py": b"a\n"}
        self.maps = _Maps(base, {**base, "ink.py": b"b\n", "pad.py": b"c\na\n"})

    def facts(self, old, new, name="state"):
        return difference(site(facts={name: old}), site(facts={name: new}), self.maps)

    def test_result_uses_proof_location_without_disclosing_values(self):
        answer = difference(text(("amber",), "ink.py"), text(("green",), "ink.py"), self.maps)
        self.assertEqual(answer, dict(kind="result", role="proof",
                                      before=location("ink.py"), after=location("ink.py")))
        self.assertEqual(self.maps.cache, {})
        self.assertEqual(difference(text(("a",), "ink.py"), text(("a",), "ink.py"),
                                    self.maps)["kind"], "unmapped")

    def test_reordered_candidates_and_moved_evidence(self):
        self.maps.previous("pad.py", (2, 3))
        self.assertIsNone(difference(text(("x", "y"), "pad.py"),
                                     text(("y", "x"), "pad.py", 2), self.maps))
        self.assertFalse(hasattr(self.maps, "_difference_cache"))
        answer = difference(text(("x",), "ink.py"), text(("x",), "pad.py", 2), self.maps)
        self.assertEqual(answer, dict(kind="evidence", role="proof",
                                      before=location("ink.py"), after=location("pad.py", 2)))

    def test_literal_fields_are_data_even_if_they_look_like_input_positions(self):
        row = dict(location("ink.py"), line=1, secret_label=[True])
        self.assertIsNone(self.facts({"value": row}, {"value": row.copy()}))
        for update in (dict(secret_label=[1]), dict(line=2), dict(byteOffset={})):
            answer = self.facts({"value": row}, {"value": {**row, **update}})
            self.assertEqual(answer, dict(kind="result", role="selection", fact="state",
                                          before=location("draw.py"), after=location("draw.py")))
        self.assertFalse(hasattr(self.maps, "_difference_cache"))

    def test_dynamic_names_and_non_input_paths_are_never_published(self):
        a, b = location("/private/a.py"), location("unknown.py")
        data = self.facts(a, b, "secret_fact")
        self.assertEqual(data["before"], location("draw.py"))
        self.assertNotIn("fact", data)
        self.assertNotIn("private", json.dumps(data))
        self.assertNotIn("unknown.py", json.dumps(data))

    def test_mapped_fact_evidence_and_distinct_spans(self):
        self.assertIsNone(self.facts(dict(location("pad.py"), line=1),
                                     dict(location("pad.py", 2), line=2)))
        data = self.facts(location("draw.py"), location("draw.py", 1))
        self.assertEqual(data["kind"], "evidence")
        self.assertEqual(data["after"], location("draw.py", 1))
        self.assertEqual(self.facts(location("ink.py"), location("ink.py"))["kind"], "unmapped")

    def test_argument_uses_caller_coordinates(self):
        span = {"start": 0, "end": 1}
        edge = dict(kind="parameter-argument", callerFile="draw.py", calleeFile="pad.py",
                    callByteOffset=span, argumentByteOffset=span, calleeByteOffset=span,
                    parameterByteOffset=span)
        shifted = {"start": 2, "end": 3}
        new = dict(edge, calleeByteOffset=shifted, parameterByteOffset=shifted)
        self.assertIsNone(self.facts(edge, new, "callers"))
        new["argumentByteOffset"] = {"start": 1, "end": 2}
        answer = self.facts(edge, new, "callers")
        self.assertEqual(answer["role"], "argument")
        self.assertEqual(answer["after"], location("draw.py", 1))

    def test_bounded_cycles_width_and_extra_file_indexes(self):
        cycle = []
        cycle.append(cycle)
        for row in (cycle, [0] * 2048, {str(i): i for i in range(2048)}):
            answer = self.facts({"value": row}, {"value": row})
            self.assertEqual(answer["kind"], "limit")
        for i in range(17):
            file = f"color{i}.py"
            self.maps.before[file] = self.maps.after[file] = b"x"
            answer = self.facts(location(file), location(file))
            if i < 16:
                self.assertIsNone(answer)
            else:
                self.assertEqual(answer["kind"], "limit")
        self.assertEqual(len(self.maps._difference_cache), 16)
        self.assertEqual(self.maps.cache, {})
