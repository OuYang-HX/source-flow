"""Caller guards can fix an open caption before it reaches the panel."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_word_languages import FACT, drawings
from tests.test_open_word_languages import OPTIONS as OPEN


OPTIONS = dict(OPEN, conditions="linked", guardInputs="parameters")


def guarded(board, source, equal):
    op = "==" if equal else "!="
    if board.endswith(".py"):
        call = "paint(right)"
        branch = f'if right {op} "r":\n        {call}'
    elif board.endswith(".go"):
        call = "paint(right)"
        branch = f'if right {op} "r" {{ {call} }}'
    elif board.endswith(".java"):
        call = "View.paint(right);"
        test = ("" if equal else "!") + 'right.equals("r")'
        branch = f"if ({test}) {{ {call} }}"
    else:
        call = "paint(right);"
        branch = f'if (right {op}= "r") {{ {call} }}'
    assert source.count(call) == 1
    return source.replace(call, branch)


class LinkedGuardLanguages(TestCase):
    def test_equality_fixes_the_caption_but_inequality_leaves_choices(self):
        for files, board, panel, term in drawings():
            start = files[panel].encode().index(term.encode())
            for equal, mask in ((True, 0), (False, 1)):
                with self.subTest(board=board, equal=equal):
                    source = guarded(board, files[board], equal)
                    req = Request(panel, start, start + len(term.encode()), FACT, OPTIONS)
                    fact = Inspector({**files, board: source}).decide(req).answer["facts"][FACT]
                    self.assertEqual(fact["comparison"], "absent" if equal else "present",
                                     fact.get("reasons"))
                    self.assertEqual(fact["variableMasks"], [mask])
                    self.assertEqual(fact["dataMasks"], [1])
                    self.assertEqual(fact["guardMasks"], [1])
