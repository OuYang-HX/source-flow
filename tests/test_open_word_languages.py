"""Discover open caption inputs without naming an entry or selecting a mask."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_word_languages import FACT, drawings
from tests.test_linked_word_native import boards


OPTIONS = dict(model="text", question="changes", selection="argument",
               inputs="open", linkage="snapshot")


def examples():
    yield from drawings()
    for files, board, panel, term, _ in boards():
        yield files, board, panel, term


def observe(files, panel, term):
    start = files[panel].encode().index(term.encode())
    req = Request(panel, start, start + len(term.encode()), FACT, OPTIONS)
    return Inspector(files).decide(req).answer["facts"][FACT]


class OpenWordLanguages(TestCase):
    def check_right(self, files, board, panel, term):
        f = observe(files, panel, term)
        self.assertEqual(f["comparison"], "present", f.get("reasons"))
        origin, = f["origins"]
        self.assertEqual(origin["site"]["file"], board)
        # The second formal is the first and only input discovered.
        self.assertEqual(origin["index"], 1)
        self.assertEqual(f["variableMasks"], [1])

    def test_only_the_forwarded_formal_is_open(self):
        for files, board, panel, term in examples():
            with self.subTest(board=board):
                self.check_right(files, board, panel, term)

    def test_literal_argument_leaves_no_open_origin(self):
        for files, board, panel, term in examples():
            with self.subTest(board=board):
                self.assertIn("paint(right)", files[board])
                fixed = files[board].replace("paint(right)", 'paint("gold")')
                f = observe({**files, board: fixed}, panel, term)
                self.assertEqual(f["comparison"], "absent", f.get("reasons"))
                self.assertEqual(f["origins"], [])

    def test_import_alias_preserves_the_original_parameter_index(self):
        files, board, panel, term = next(row for row in drawings() if row[1].endswith(".py"))
        files[board] = files[board].replace("import paint", "import paint as tint").replace(
            "paint(right)", "tint(right)")
        self.check_right(files, board, panel, term)
