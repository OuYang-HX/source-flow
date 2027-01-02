"""Open caption inputs at a single qualified drawing observation."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_word_languages import FACT, drawings
from tests.test_open_word_languages import OPTIONS


QUALIFIED = dict(OPTIONS, receiver="qualified")


def observe(files, panel, term):
    start = files[panel].encode().index(f"emit({term})".encode()) + len(b"emit(")
    req = Request(panel, start, start + len(term.encode()), FACT, QUALIFIED)
    return Inspector(files).decide(req).answer["facts"][FACT]


class OpenReceivers(TestCase):
    def check_caption(self, files, board, panel, term):
        f = observe(files, panel, term)
        self.assertEqual(f["comparison"], "present", f.get("reasons"))
        origin, = f["origins"]
        self.assertEqual((origin["site"]["file"], origin["index"]), (board, 1))
        self.assertEqual(f["variableMasks"], [1])

        fixed = files[board].replace("paint(right)", 'paint("gold")')
        self.assertNotEqual(fixed, files[board])
        f = observe({**files, board: fixed}, panel, term)
        self.assertEqual(f["comparison"], "absent", f.get("reasons"))
        self.assertEqual(f["origins"], [])
        self.assertEqual(f["variableMasks"], [0])

    def test_canvas_receiver_preserves_cross_file_origin(self):
        for files, board, panel, term in drawings():
            with self.subTest(panel=panel):
                call = f"emit({term})"
                self.assertIn(call, files[panel])
                files[panel] = files[panel].replace(call, "canvas." + call)
                self.check_caption(files, board, panel, term)

    def test_rust_module_qualified_observation(self):
        path = "src/lib.rs"
        files = {
            path: """mod ribbon;
fn paint(title: &str) { ribbon::emit(title); }
fn draw(left: &str, right: &str) { paint(right); }
""",
            "src/ribbon.rs": "pub fn emit(word: &str) {}",
        }
        self.check_caption(files, path, path, "title")
