"""Compare caller-only caption edits at an unchanged qualified panel hit."""

from unittest import TestCase

from jstring.review import review
from tests.test_linked_guard_joins_languages import PATHS
from tests.test_linked_word_languages import FACT, drawings
from tests.test_review_contract import record


OPTIONS = dict(PATHS, receiver="qualified")


class PairedWordLanguages(TestCase):
    def test_grouping_and_prefix_edits_in_the_caller(self):
        for files, board, panel, term in drawings():
            view = files[panel].replace(f"emit({term})", "Canvas.emit(title)")
            start = view.encode().index(b"Canvas.emit(title)") + len(b"Canvas.emit(")
            hit = record(panel, view, "title", start=start)
            snapshot = {path: source.encode() for path, source in files.items()}
            snapshot[panel] = view.encode()
            caller = files[board]
            self.assertIn("paint(right)", caller)
            before = {**snapshot, board: caller.replace("paint(right)", 'paint("a" + right)').encode()}
            for expr, expected in (('("a" + right)', "equal"), ('"b" + right', "changed")):
                with self.subTest(board=board, expected=expected):
                    edited = caller.replace("paint(right)", f"paint({expr})")
                    after = {**snapshot, board: edited.encode()}
                    report = review(before, after, [hit], before_records=[hit], captures="X",
                                    facts=FACT, contract=OPTIONS, align_text_origins=True)
                    item, = report["items"]
                    self.assertEqual(item["textDelta"]["comparison"], expected)
