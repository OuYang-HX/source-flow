"""Successive baselines must behave like independent cold reviews."""
import gc
from unittest import TestCase
from unittest.mock import patch
from weakref import ref

from jstring.review import PreparedBase, review
from jstring.structure import SyntaxIndexExhausted, units
from tests.test_prepared_contract import lesson, observe
from tests.test_review_baseline import drawing, record


class RollingBaseTests(TestCase):
    def compare(self, prepared, before, after, **options):
        cold = observe(before, after, **options)
        self.assertEqual(cold, observe(before, after, prepared_base=prepared, **options))
        return cold[0]

    def test_history(self):
        policy = dict(java_index="declarations", incremental_syntax=True)
        first = lesson()
        original = prepared = PreparedBase(first, **policy)
        edited = lesson("blue")
        broken = edited | {"Palette.java": b"class Palette {", "brush.py": b"\xff"}
        for before in (edited, broken, drawing("red"), {}, first):
            supplied = before.copy()
            prepared = prepared.updated(supplied)
            supplied.clear()
            self.assertEqual(prepared._sources, before)
            self.assertEqual(prepared._template.java_index, "declarations")
            self.assertTrue(prepared._template.incremental_syntax)
            self.assertIsNone(self.compare(prepared, before, lesson("green"),
                                           facts="all", **policy))
            self.compare(prepared, before, first)
            self.compare(prepared, edited, first, **policy)
            self.compare(original, first, edited, **policy)

    def test_reuse_and_lifetime(self):
        base = lesson()
        prepared = PreparedBase(base)
        template = ref(prepared._template)
        path = "Brush.java"
        shared = prepared._template.root_of(path)
        inventory = prepared._inventory[id(shared)]
        changed = lesson("blue")
        changed[path] = bytes(bytearray(base[path]))
        with patch("jstring.review_baseline.units", wraps=units) as walk:
            prepared = prepared.updated(changed)
            walk.assert_called_once_with(prepared._template.root_of("Palette.java"))
        gc.collect()
        self.assertIsNone(template())
        self.assertIs(shared, prepared._template.root_of(path))
        self.assertIs(base[path], prepared._sources[path])
        self.assertIs(inventory, prepared._inventory[id(shared)])
        with patch("jstring.engine.Parser", side_effect=AssertionError), \
             patch("jstring.review_baseline.units", side_effect=AssertionError):
            prepared.updated(changed)
        self.compare(prepared, changed, base, facts="value", include_values=True)

    def test_header_inference(self):
        header = {"ink.h": b"int ink(void) { return 1; }\n"}
        c = {"draw.c": b'#include "ink.h"\n'}
        cpp = {"draw.cpp": b'#include "ink.h"\n'}
        prepared = PreparedBase(header | c)
        for before in (header | cpp, header | c | cpp, header, header | c):
            prepared = prepared.updated(before)
            cold = PreparedBase(before)
            self.assertEqual(prepared._template.language_of("ink.h"),
                             cold._template.language_of("ink.h"))
            self.assertEqual(set(prepared._inventory),
                             {id(prepared._template.root_of(p)) for p in before
                              if prepared._template.root_of(p) is not None})
            self.compare(prepared, before, header | cpp)

    def test_records_then_units(self):
        before, after = drawing("red"), drawing("blue")
        with patch("jstring.review_baseline.units", side_effect=AssertionError):
            prepared = PreparedBase(after, records_only=True).updated(before)
            options = dict(after_records=[record("blue")], captures="COLOR")
            self.assertIsNone(self.compare(prepared, before, after, **options))
            for color, error in (("tan", ValueError), ("red", None)):
                self.assertIs(self.compare(prepared, before, after,
                                           before_records=[record(color)], **options), error)
        self.assertIs(self.compare(prepared, before, after, max_records=1), ValueError)
        self.assertIsNone(self.compare(prepared, before, after))
        self.assertEqual(prepared._inventory, {})

    def test_budget_counts_shared_nodes_and_discards_partial_files(self):
        one = drawing("red")
        two = {"two.py": b"def a(): return 1\ndef b(): return 2\n"}
        both = one | two
        with patch("jstring.review_baseline._MAX_UNITS", 2):
            for initial in (one, two):
                prepared = PreparedBase(initial).updated(both)
                self.assertEqual(list(map(len, prepared._inventory.values())), [1])
                self.compare(prepared, both, one)
                recovered = prepared.updated(two)
                self.assertEqual(list(map(len, recovered._inventory.values())), [2])
                self.compare(recovered, two, both)

    def test_validation_and_recovery(self):
        before = drawing("red")
        prepared = PreparedBase(before)
        with self.assertRaises(ValueError):
            PreparedBase(before, records_only=1)
        for bad in ({"bad.py": bytearray()}, {"../bad.py": b""},
                    {"墨.py": b" " * ((4 << 20) - 5)}, {f"{n}.py": b"" for n in range(513)}):
            with self.assertRaises(ValueError):
                prepared.updated(bad)
        after = drawing("tan")
        with patch("jstring.review_baseline.units", side_effect=SyntaxIndexExhausted):
            limited = prepared.updated(after)
        self.assertFalse(limited._inventory)
        self.compare(limited, after, before)
        self.compare(prepared, before, after)
