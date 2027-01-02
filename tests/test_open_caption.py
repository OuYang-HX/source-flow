"""The same hit in three independent drawing snapshots."""
from unittest import TestCase

from examples.open_caption import FILE, PANEL, compare
from tests.test_review_contract import record


class OpenCaption(TestCase):
    def test_discover_closed_open_and_unresolved(self):
        text = PANEL.decode()
        hit = record(FILE,text,"Canvas.emit(Labels.badge(title))","open-caption")
        hit["metaVariables"]["single"] = {"TITLE":record(FILE,text,"Labels.badge(title)")["metaVariables"]["single"]["X"]}
        self.assertEqual(compare([hit]),{
            "fixed":dict(comparison="absent",origins=[],variableMasks=[0],queued=False),
            "open":dict(comparison="present",origins=[dict(file="Board.java",line=2,index=1)],variableMasks=[1],queued=True),
            "missing":dict(comparison="unknown",origins=[],variableMasks=None,queued=True),
        })
