"""Borrowed classroom labels crossing explicit Rust module boundaries."""

from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_linked_text_imports import FACT, OPTIONS
from tests.test_review_contract import record


LIB = "src/lib.rs"
RIBBON = "src/ribbon.rs"
BADGE = "pub fn badge(word: &str) -> &str { word }"
TERM = "ribbon::badge(title)"
SOURCE = """mod ribbon;
fn emit(word: &str) {}
fn paint(title: &str) { emit(ribbon::badge(title)); }
"""
DRAW = 'fn draw() { paint("rose"); }'


def observe(files, path=LIB, term=TERM):
    start = files[path].encode().index(term.encode())
    query = Request(path, start, start + len(term.encode()), FACT, OPTIONS)
    return Inspector(files).decide(query).answer["facts"][FACT]["comparison"]


class LinkedTextRust(TestCase):
    def test_qualified_return_with_closed_and_open_input(self):
        self.assertEqual(observe({LIB: SOURCE + DRAW, RIBBON: BADGE}), "literal-only")
        self.assertEqual(observe({LIB: SOURCE, RIBBON: BADGE}), "parameter-component")

    def test_literal_return_does_not_depend_on_open_word(self):
        helper = 'pub fn badge(word: &str) -> &str { "blue" }'
        self.assertEqual(observe({LIB: SOURCE, RIBBON: helper}), "literal-only")

    def test_aliased_import(self):
        src = SOURCE.replace("mod ribbon;", "mod ribbon;\nuse ribbon::badge as label;")
        src = src.replace(TERM, "label(title)")
        for caller, expected in ((DRAW, "literal-only"), ("", "parameter-component")):
            with self.subTest(caller=caller):
                self.assertEqual(observe({LIB: src + caller, RIBBON: BADGE},
                                         term="label(title)"), expected)

    def test_caller_enters_public_module_function(self):
        module = """fn emit(word: &str) {}
pub fn paint(title: &str) { emit(badge(title)); }
""" + BADGE
        for caller, expected in (('fn draw() { ribbon::paint("gold"); }', "literal-only"),
                                 ("fn draw(ink: &str) { ribbon::paint(ink); }", "parameter-component")):
            with self.subTest(caller=caller):
                files = {LIB: "mod ribbon;\n" + caller, RIBBON: module}
                self.assertEqual(observe(files, RIBBON, "badge(title)"), expected)

    def test_missing_private_or_ambiguous_targets_remain_for_review(self):
        for source, modules in (
            (SOURCE, {}),
            (SOURCE.removeprefix("mod ribbon;\n"), {RIBBON: BADGE}),
            (SOURCE, {RIBBON: BADGE.removeprefix("pub ")}),
            (SOURCE, {RIBBON: BADGE, "src/ribbon/mod.rs": BADGE}),
            (SOURCE, {RIBBON: BADGE + "\n" + BADGE}),
        ):
            with self.subTest(source=source, modules=modules):
                files = {LIB: source + DRAW, **modules}
                self.assertEqual(observe(files), "unknown")
                report = review(None, {path: text.encode() for path, text in files.items()},
                                [record(LIB, files[LIB], TERM)], whole_match=True,
                                facts=FACT, contract=OPTIONS)
                self.assertTrue(select(report, "argument-inputs")[0])
