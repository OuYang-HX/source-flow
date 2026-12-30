"""Prepared review syntax must be interchangeable with a cold review."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jstring.review import PreparedBase, review

DRAW = "draw.py"


def drawing(color):
    return {DRAW: f'def draw():\n    return "{color}"\n'.encode()}


def record(color):
    text = f'"{color}"'
    start = drawing(color)[DRAW].index(text.encode())
    span = {"text": text, "range": {"byteOffset": {"start": start, "end": start + len(text)}}}
    return {"file": DRAW, **span, "metaVariables": {"single": {"COLOR": span}}}


class PreparedReviewTests(unittest.TestCase):
    def compare(self, prepared, before, after, **options):
        cold, warm = {}, {}
        expected = review(before, after, stats=cold, **options)
        actual = review(before, after, stats=warm, prepared_base=prepared, **options)
        self.assertEqual(expected, actual)
        self.assertEqual(cold, warm)
        return actual, warm

    def test_hit_uses_only_syntax(self):
        source = drawing("red")
        prepared = PreparedBase(source)
        with patch("jstring.engine.Parser", side_effect=AssertionError), \
             patch("jstring.review.units", side_effect=AssertionError):
            result = review(source.copy(), source, prepared_base=prepared)
        result["items"][0].clear()
        result["analyses"].clear()
        self.compare(prepared, source, source)

    def test_mapping_and_report_mutation(self):
        source = drawing("red")
        prepared = PreparedBase(source)
        head = drawing("blue")
        result, _ = self.compare(prepared, source, head, facts="value", include_values=True)
        result["items"][0]["before"].clear()
        head.clear()
        source.update(drawing("tan"))
        for base in (source, {}, drawing("red"), source, drawing("red")):
            self.compare(prepared, base, drawing("blue"), facts="value", include_values=True)
        with patch("jstring.engine.Parser", side_effect=AssertionError):
            review(drawing("red"), drawing("red"), prepared_base=prepared)

    def test_header_language_and_ambiguity(self):
        header = {"ink.h": b"int ink(void) { return 1; }\n"}
        c = {"draw.c": b'#include "ink.h"\n'}
        cpp = {"draw.cpp": b'#include "ink.h"\n'}
        base = header | c
        prepared = PreparedBase(base)
        heads = [header | cpp, header | cpp | c, header, base]
        for head in heads + heads[::-1]:
            self.compare(prepared, base, head)
            self.compare(prepared, dict(reversed(list(base.items()))), head)

    def test_incremental_repeated_edits(self):
        def scene(color):
            return {DRAW: b"# canvas\n" * 150 + drawing(color)[DRAW]}
        base = scene("red")
        prepared = PreparedBase(base, incremental_syntax=True)
        for color in ("lime", "blue", "lime"):
            _, stats = self.compare(prepared, base, scene(color), incremental_syntax=True)
            self.assertEqual(stats["incrementalFiles"], 1)
        self.compare(prepared, base, base, incremental_syntax=True)
        self.compare(prepared, base, scene("lime"))
        self.compare(prepared, base, scene("lime"), java_index="declarations", incremental_syntax=True)

    def test_cache_and_fact_selection(self):
        base, head = drawing("red"), drawing("blue")
        prepared = PreparedBase(base)
        with TemporaryDirectory(dir=".") as tmp:
            for i, fact in enumerate(("syntax", "syntax", "control", "value", "syntax")):
                cold, warm = {}, {}
                actual = review(base, head, facts=fact, cache_dir=Path(tmp) / "warm",
                                stats=warm, prepared_base=prepared)
                expected = review(base, head, facts=fact, cache_dir=Path(tmp) / "cold", stats=cold)
                self.assertEqual(expected, actual)
                self.assertEqual(cold, warm)
                if i == 1:
                    self.assertGreater(warm["cacheHits"], 0)

    def test_records_and_recovery(self):
        base, head = drawing("red"), drawing("blue")
        prepared = PreparedBase(base)
        options = dict(captures="COLOR", after_records=[record("blue")], include_values=True)
        for before in (None, base):
            self.compare(prepared, before, head, **options)
        with self.assertRaisesRegex(ValueError, "before record 1"):
            review(base, head, prepared_base=prepared, before_records=[record("tan")], **options)
        with self.assertRaisesRegex(ValueError, "unit record limit"):
            review(base, head, prepared_base=prepared, max_records=1)
        self.compare(prepared, base, head, before_records=[record("red")], **options)
        self.compare(prepared, base, head)

    def test_partial_inventory_is_discarded(self):
        base = {DRAW: b"def draw(): return 1\ndef paint(): return 2\n"}
        with patch("jstring.review_baseline._MAX_UNITS", 1):
            prepared = PreparedBase(base)
        self.compare(prepared, base, drawing("red"))
        self.compare(prepared, base, base)

    def test_java_index_and_invalid_policy(self):
        base = {"Draw.java": b'class Draw { String ink() { return "red"; } }'}
        prepared = PreparedBase(base, java_index="declarations")
        for index in ("declarations", "syntax", "declarations"):
            self.compare(prepared, base, base, java_index=index, facts="value")
        with self.assertRaises(ValueError):
            review(base, base, java_index="other", prepared_base=prepared)

    def test_limits_and_invalid_sources(self):
        for bad in ({DRAW: bytearray()}, {"../draw.py": b""}, {DRAW: b" " * (4 << 20)},
                    {f"draw{i}.py": b"" for i in range(513)}):
            with self.assertRaises(ValueError):
                PreparedBase(bad)
        base = {DRAW: b"def draw(", "ink.py": b"\xff", "empty.py": b""}
        self.compare(PreparedBase(base), base, drawing("red"))
        with self.assertRaises(ValueError):
            review({}, {}, prepared_base=PreparedBase({}), incremental_syntax=1)
