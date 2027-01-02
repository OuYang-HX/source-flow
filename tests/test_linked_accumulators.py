"""Materialize a local ribbon before passing its title to another file."""
from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from tests.test_linked_text_imports import FACT as SOURCES, OPTIONS as TEXT
from tests.test_linked_word_languages import FACT as LANGUAGE
from tests.test_open_word_languages import OPTIONS as OPEN
from tests.test_review_contract import record


BOARD, FRAME, PANEL = "art/board.py", "art/frame.py", "art/panel.py"
FILES = {
    BOARD: "from frame import border\ndef draw(shade):\n    border(shade)\n",
    FRAME: """from panel import paint
def border(tone):
    pieces = ["ink"]
    brush = pieces
    brush.append(tone)
    saved = "".join(pieces)
    paint(saved)
""",
    PANEL: "def paint(title):\n    emit(title)\n",
}


def observe(files, fact, panel=PANEL):
    options = dict(TEXT if fact == SOURCES else OPEN, storage="accumulators", writes="local")
    report = review(None, {path: src.encode() for path, src in files.items()},
                    [record(panel, files[panel], "title")], whole_match=True,
                    facts=fact, contract=options)
    queue = "argument-inputs" if fact == SOURCES else "argument-language"
    return report["items"][0]["after"]["facts"][fact], bool(select(report, queue)[0])


class LinkedAccumulators(TestCase):
    def check(self, files, source, variation, panel=PANEL):
        for fact, expected in ((SOURCES, source), (LANGUAGE, variation)):
            with self.subTest(fact=fact):
                result, retained = observe(files, fact, panel)
                self.assertEqual(result["comparison"], expected, result.get("reasons"))
                self.assertEqual(retained, expected not in ("literal-only", "absent"))

    def test_alias_appends_open_or_fixed_text(self):
        self.check(FILES, "parameter-component", "present")
        fixed = FILES[FRAME].replace("brush.append(tone)", 'brush.append("rose")')
        self.check({**FILES, FRAME: fixed}, "literal-only", "absent")

    def test_open_origin_is_the_upstream_drawing_parameter(self):
        result, _ = observe(FILES, LANGUAGE)
        origin, = result["origins"]
        self.assertEqual(origin["site"]["file"], BOARD)
        closed = FILES[BOARD].replace("border(shade)", 'border("gold")')
        self.check({**FILES, BOARD: closed}, "literal-only", "absent")

    def test_alias_write_after_join_does_not_change_saved_text(self):
        frame = FILES[FRAME].replace("    brush.append(tone)\n", "")
        frame = frame.replace("    paint(saved)", "    brush.append(tone)\n    paint(saved)")
        self.check({**FILES, FRAME: frame}, "literal-only", "absent")

    def test_unknown_local_mutation_before_join_stays_queued(self):
        frame = FILES[FRAME].replace("brush.append(tone)", 'brush.append("rose")\n    brush.reverse()')
        self.check({**FILES, FRAME: frame}, "unknown", "unknown")

    def test_open_and_fixed_callers_are_evaluated_separately(self):
        board = FILES[BOARD] + 'def night():\n    border("blue")\n'
        result, retained = observe({**FILES, BOARD: board}, LANGUAGE)
        self.assertCountEqual(result["outcomes"], ["variable", "stable"])
        self.assertTrue(retained)
        fixed = board.replace("border(shade)", 'border("rose")')
        # Distinct literal callers are still a choice for the structural queue.
        files = {**FILES, BOARD: fixed}
        sources, _ = observe(files, SOURCES)
        self.assertEqual(sources["comparison"], "literal-only")
        result, retained = observe(files, LANGUAGE)
        self.assertEqual(result["comparison"], "absent")
        self.assertFalse(retained)

    def test_javascript_array_stays_local(self):
        files = {
            "art/board.js": 'import {paint} from "./panel";\n'
                            'export function draw(tone) { const parts = ["ink"]; const brush = parts; '
                            'brush.push(tone); const saved = parts.join(""); paint(saved); }',
            "art/panel.js": "export function paint(title) { emit(title); }",
        }
        self.check(files, "parameter-component", "present", "art/panel.js")
