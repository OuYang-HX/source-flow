"""Entry input identity for borrowed drawing labels across native files."""
from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_text_c import HEADERS, HELPER, drawing
from tests.test_linked_text_rust import BADGE, LIB, RIBBON, SOURCE, TERM


FACT = "argument_language"
OPTIONS = dict(question="changes", model="text", selection="argument",
               linkage="snapshot", entry="draw")
DRAW = "fn draw(left: &str, right: &str) { paint(right); }"


def boards():
    for ext in HEADERS:
        files = drawing(ext, opened=True)
        board = "art/board." + ext
        files[board] = files[board].replace("*tone", "*left, const char *right").replace(
            "paint(tone)", "paint(right)")
        yield files, board, "art/panel." + ext, "badge(title)", "art/ribbon." + ext
    yield {LIB: SOURCE + DRAW, RIBBON: BADGE}, LIB, LIB, TERM, RIBBON


def observe(files, board, panel, term, mask):
    start = files[panel].encode().index(term.encode())
    policy = dict(OPTIONS, entryFile=board, inputMask=mask)
    item = Request(panel, start, start + len(term.encode()), FACT, policy)
    return Inspector(files).decide(item).answer["facts"][FACT]


class LinkedWordNative(TestCase):
    def test_only_second_entry_parameter_reaches_badge(self):
        for files, board, panel, term, _ in boards():
            for mask, expected in ((1, "absent"), (2, "present")):
                with self.subTest(board=board, mask=mask):
                    f = observe(files, board, panel, term, mask)
                    self.assertEqual((f["usedMask"], f["comparison"]), (2, expected))

    def test_fixed_return_discards_actual(self):
        for files, board, panel, term, helper in boards():
            with self.subTest(board=board):
                if helper == RIBBON:
                    files[helper] = BADGE.replace("{ word }", '{ "gold" }')
                else:
                    fixed = 'const char *badge(const char *word) { return "gold"; }'
                    files[helper] = files[helper].replace(HELPER, fixed)
                f = observe(files, board, panel, term, 2)
                self.assertEqual((f["usedMask"], f["comparison"]), (0, "absent"))

    def test_missing_helper_cannot_exclude_either_input(self):
        for files, board, panel, term, helper in boards():
            with self.subTest(board=board):
                del files[helper]
                self.assertEqual(observe(files, board, panel, term, 1)["comparison"], "unknown")

    def test_rust_import_alias_and_duplicate_binding(self):
        source = SOURCE.replace("mod ribbon;", "mod ribbon;\nuse ribbon::badge as label;")
        files = {LIB: source.replace(TERM, "label(title)") + DRAW, RIBBON: BADGE}
        f = observe(files, LIB, LIB, "label(title)", 2)
        self.assertEqual((f["usedMask"], f["comparison"]), (2, "present"))
        files[LIB] += '\nfn label(word: &str) -> &str { "gold" }'
        self.assertEqual(observe(files, LIB, LIB, "label(title)", 2)["comparison"], "unknown")

    def test_function_pointer_alias_is_not_a_direct_helper(self):
        for files, board, panel, term, _ in boards():
            if board == LIB:
                continue
            with self.subTest(board=board):
                files[panel] = files[panel].replace(
                    f"emit({term});", "const char *(*label)(const char *) = badge; emit(label(title));")
                f = observe(files, board, panel, "label(title)", 1)
                self.assertEqual(f["comparison"], "unknown")
