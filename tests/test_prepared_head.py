"""Prepared head syntax is optional and never supplies missing declarations."""

from unittest import TestCase
from unittest.mock import patch

from jstring.review import PreparedBase, _evaluate_pair, review


_LIB = {"Paint.java": b'class Paint { static String tone() { return "green"; } }'}
_DRAW = {"Draw.java": b"class Draw { String draw() { return Paint.tone(); } }"}
_OLD = {"Paint.java": _LIB["Paint.java"].replace(b"green", b"blue")}
_BAD = {"Broken.java": b"class Broken {"}
_PY = {"line.py": b"def line():\n    for i in range(3):\n        ink(i)\n"}


def _record(files, path, text):
    start = files[path].index(text.encode())
    return dict(file=path, text=text, range=dict(byteOffset=dict(start=start, end=start + len(text.encode()))))


class PreparedHeadTests(TestCase):
    def compare(self, prepared, before, after, **options):
        cold, warm = {}, {}
        expected = review(before, after, stats=cold, **options)
        with patch("jstring.review._evaluate_pair", wraps=_evaluate_pair) as pair:
            actual = review(before, after, prepared_head=prepared, stats=warm, **options)
        self.assertEqual(expected, actual)
        self.assertEqual(cold, warm)
        base, head = pair.call_args.args[:2]
        self.assertIsNot(head, prepared._template)
        self.assertIsNot(base, prepared._template)
        self.assertEqual(set(head.files()), set(after))
        self.assertEqual(set(base.files()), set(before or {}))
        return base, head

    def test_records_with_changing_support(self):
        rows = [_record(_DRAW, "Draw.java", "Paint.tone()")]
        for policy in ("syntax", "declarations"):
            prepared = PreparedBase(_LIB | _BAD, records_only=True, java_index=policy)
            options = dict(after_records=rows, whole_match=True, java_index=policy,
                           facts="value", include_values=True)
            for support in (_LIB, {}, _OLD, _LIB | _BAD, _LIB):
                after = _DRAW | support
                for before, paired in ((None, False), (_DRAW | _OLD, False), (_DRAW, True)):
                    with self.subTest(policy=policy, files=list(after), paired=paired):
                        _, head = self.compare(prepared, before, after,
                                               before_records=rows if paired else None, **options)
                        self.assertEqual(head.root_of("Paint.java") is prepared._template.root_of("Paint.java"),
                                         support.get("Paint.java") == _LIB["Paint.java"])
            self.assertNotIn("_java", vars(prepared._template))
            self.assertNotIn("_project", vars(prepared._template))

    def test_same_snapshot_and_shared_library(self):
        prepared = PreparedBase(_LIB | _PY)
        with patch("jstring.engine.Parser", side_effect=AssertionError), \
             patch("jstring.review.units", side_effect=AssertionError):
            review(None, _LIB, prepared_head=prepared)
            review(_PY, _PY, prepared_head=prepared)
        base, head = self.compare(prepared, _LIB | _PY, _LIB | _DRAW)
        self.assertIs(base.root_of("Paint.java"), prepared._template.root_of("Paint.java"))
        self.assertIs(head.root_of("Paint.java"), base.root_of("Paint.java"))
        self.assertNotIn("line.py", head.files())

    def test_records_only_reuses_library_across_callers(self):
        prepared = PreparedBase(_LIB, records_only=True)
        # Every request adds a fresh Python caller. Its Java support needs
        # neither a parser nor a unit inventory in record mode.
        from jstring.engine import Parser
        with patch("jstring.engine.Parser", wraps=Parser) as parser:
            for name in ("line.py", "curve.py"):
                after = _LIB | {name: _PY["line.py"]}
                review(None, after, [_record(after, name, "ink(i)")],
                       whole_match=True, prepared_head=prepared)
        self.assertEqual(parser.call_count, 2)
        self.assertEqual(prepared._inventory, {})

    def test_base_is_still_exact_and_misses_keep_base_syntax(self):
        before = _DRAW | _OLD
        prior = PreparedBase(before)
        prepared = PreparedBase(_LIB, records_only=True)
        base, head = self.compare(prepared, before, _DRAW | _LIB, prepared_base=prior)
        self.assertIs(base.root_of("Draw.java"), prior._template.root_of("Draw.java"))
        self.assertIs(base.root_of("Draw.java"), head.root_of("Draw.java"))
        self.assertIs(head.root_of("Paint.java"), prepared._template.root_of("Paint.java"))
        base, head = self.compare(prepared, _DRAW, _DRAW | _PY, prepared_base=prior)
        self.assertIsNot(base.root_of("Draw.java"), prior._template.root_of("Draw.java"))
        self.assertIs(head.root_of("Draw.java"), base.root_of("Draw.java"))

    def test_policies_and_path(self):
        prepared = PreparedBase(_PY, records_only=True)
        for options in (dict(java_index="declarations"), dict(incremental_syntax=True)):
            _, head = self.compare(prepared, None, _PY, **options)
            self.assertIsNot(head.root_of("line.py"), prepared._template.root_of("line.py"))
        _, head = self.compare(prepared, None, {"new.py": _PY["line.py"]})
        self.assertIsNot(head.root_of("new.py"), prepared._template.root_of("line.py"))
        with self.assertRaisesRegex(TypeError, "prepared_head"):
            review(None, _PY, prepared_head=_PY)
        for options in (dict(java_index="other"), dict(incremental_syntax=1)):
            with self.assertRaises(ValueError):
                review(None, _PY, prepared_head=prepared, **options)

    def test_header_inference(self):
        header = {"ink.h": b"int ink(void) { return 1; }\n"}
        c = {"draw.c": b'#include "ink.h"\n'}
        cpp = {"draw.cpp": b'#include "ink.h"\n'}
        prepared = PreparedBase(header | c)
        root = prepared._template.root_of("ink.h")
        self.assertIsNotNone(root)
        for context in (cpp, c | cpp, {}, c):
            _, head = self.compare(prepared, None, header | context)
            self.assertEqual(head.root_of("ink.h") is root, context == c)

    def test_updated_template_and_invocation_contract(self):
        prepared = PreparedBase(_PY, records_only=True, incremental_syntax=True)
        changed = {"line.py": _PY["line.py"].replace(b"range(3)", b"range(5)")}
        updated = prepared.updated(changed)
        for template, files in ((updated, changed), (prepared, _PY)):
            row = _record(files, "line.py", "ink(i)")
            _, head = self.compare(template, None, files, after_records=[row], whole_match=True,
                                   facts="invocations", contract={"maximum": 2}, incremental_syntax=True)
            self.assertIs(head.root_of("line.py"), template._template.root_of("line.py"))
