"""The same hit in three independent drawing snapshots."""
from unittest import TestCase

from examples.open_caption import FILE, PANEL, compare, flags, joined, with_guards
from tests.test_review_contract import record


class OpenCaption(TestCase):
    def test_discover_closed_open_and_unresolved(self):
        text = PANEL.decode()
        hit = record(FILE,text,"Canvas.emit(Labels.badge(title))","open-caption")
        hit["metaVariables"]["single"] = {"TITLE":record(FILE,text,"Labels.badge(title)")["metaVariables"]["single"]["X"]}
        outcomes = flags([hit])
        self.assertFalse(outcomes["fixedByFlag"]["queued"],outcomes)
        self.assertEqual(outcomes["fixedByFlag"]["variableMasks"],[0])
        changing = outcomes["changedByFlag"]
        self.assertTrue(changing["queued"])
        self.assertEqual((changing["booleanMask"],changing["guardMasks"],changing["dataMasks"],
                          changing["variableMasks"]),(2,[3],[1],[3]))
        choices = joined([hit])
        self.assertFalse(choices["sameAfterJoin"]["queued"])
        self.assertTrue(choices["changesAtJoin"]["queued"])
        self.assertEqual(choices["changesAtJoin"]["variableMasks"],[1])
        guarded = with_guards([hit])
        self.assertEqual([item["comparison"] for item in guarded.values()],["present","absent","present"])
        self.assertEqual([item["queued"] for item in guarded.values()],[True,False,True])
        self.assertEqual(guarded["oneChoice"]["variableMasks"],[0])
        self.assertEqual(guarded["oneChoice"]["origins"],guarded["twoChoices"]["origins"])
        self.assertEqual(compare([hit]),{
            "fixed":dict(comparison="absent",origins=[],variableMasks=[0],queued=False),
            "open":dict(comparison="present",origins=[dict(file="Board.java",line=2,index=1)],variableMasks=[1],queued=True),
            "missing":dict(comparison="unknown",origins=[],variableMasks=None,queued=True),
        })
