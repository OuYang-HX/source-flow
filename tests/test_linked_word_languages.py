"""Follow one of two drawing inputs through a caller and a caption helper."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_text_imports import EXTENSIONS, drawing
from tests.test_linked_text_java import BOARD, FILES, TERM, VIEW


FACT = "argument_language"
OPTIONS = dict(question="changes", model="text", selection="argument",
               linkage="snapshot", entry="draw")


def drawings():
    for ext in EXTENSIONS:
        files = drawing(ext, opened=True)
        board = "art/board." + ext
        kind = "" if ext in ("py", "js") else ": string"
        files[board] = files[board].replace(f"draw(ink{kind})", f"draw(left{kind}, right{kind})").replace(
            "paint(ink)", "paint(right)")
        yield files, board, "art/panel." + ext, "badge(title)"

    java = dict(FILES)
    java[BOARD] = java[BOARD].replace("draw()", "draw(String left, String right)").replace(
        'View.paint("blue")', "View.paint(right)")
    yield java, BOARD, VIEW, TERM

    go = {
        "art/board.go": "package art\nfunc draw(left string, right string) { paint(right) }\n",
        "art/panel.go": "package art\nfunc paint(title string) { emit(badge(title)) }\n",
        "art/ribbon.go": 'package art\nfunc badge(word string) string { return "r-" + word }\n',
    }
    yield go, "art/board.go", "art/panel.go", "badge(title)"


def observe(files, board, panel, term, mask):
    start = files[panel].encode().index(term.encode())
    opts = dict(OPTIONS, entryFile=board, inputMask=mask)
    query = Request(panel, start, start + len(term.encode()), FACT, opts)
    return Inspector(files).decide(query).answer["facts"][FACT]


class LinkedWordLanguages(TestCase):
    def check_masks(self, files, board, panel, term):
        for mask, expected in ((1, "absent"), (2, "present")):
            with self.subTest(board=board, mask=mask, term=term):
                f = observe(files, board, panel, term, mask)
                self.assertEqual(f["comparison"], expected, f.get("reasons"))
                self.assertEqual(f["usedMask"], 2)

    def test_only_right_changes_the_caption(self):
        for example in drawings():
            self.check_masks(*example)

    def test_renamed_caller_and_return_helper(self):
        for files, board, panel, term in drawings():
            if board.endswith(".py"):
                files[board] = files[board].replace("import paint", "import paint as tint")
                files[panel] = files[panel].replace("import badge", "import badge as label")
            elif board.endswith((".js", ".ts", ".tsx", ".ets")):
                files[board] = files[board].replace("{ paint }", "{ paint as tint }")
                files[panel] = files[panel].replace("{ badge }", "{ badge as label }")
            else:
                continue
            files[board] = files[board].replace("paint(right)", "tint(right)")
            files[panel] = files[panel].replace(term, "label(title)")
            self.check_masks(files, board, panel, "label(title)")

    def test_unbound_named_entry_does_not_prove_stability(self):
        for files, board, panel, term in drawings():
            with self.subTest(board=board):
                files[board] = files[board].replace("draw(", "sketch(")
                f = observe(files, board, panel, term, 1)
                self.assertEqual(f["comparison"], "unknown")
