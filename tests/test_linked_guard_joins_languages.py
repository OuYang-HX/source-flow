"""Trace a caption selected by a caller branch into a separate panel."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_guard_languages import OPTIONS
from tests.test_linked_word_languages import FACT, drawings


PATHS = dict(OPTIONS, joins="paths")


def joined(board, source, initial, yes, no):
    if board.endswith(".py"):
        body = f't = "{initial}"\n    if right == "r":\n        t = {yes}'
        if no is not None:
            body += f"\n    else:\n        t = {no}"
        return source.replace("paint(right)", body + "\n    paint(t)")

    call = "paint(right);"
    semi = ";"
    if board.endswith(".go"):
        decl, condition = "var t string", 'right == "r"'
        call, semi = "paint(right)", ""
    elif board.endswith(".java"):
        decl, condition = "String t", '(right.equals("r"))'
        call = "View.paint(right);"
    else:
        decl = "let t" if board.endswith(".js") else "let t: string"
        condition = '(right === "r")'
    body = f'{decl} = "{initial}"{semi}\n    if {condition} {{ t = {yes}{semi} }}'
    if no is not None:
        body += f" else {{ t = {no}{semi} }}"
    return source.replace(call, body + "\n    " + call.replace("right", "t"))


class LinkedGuardJoinsLanguages(TestCase):
    def test_observed_text_after_join(self):
        for files, board, panel, term in drawings():
            start = files[panel].encode().index(term.encode())
            for initial, yes, no, mask in (
                ("r", "right", None, 0),
                ("b", "right", None, 1),
                ("b", '"gold"', '"gold"', 0),
                ("r", '"gold"', '"blue"', 1),
            ):
                with self.subTest(board=board, initial=initial, yes=yes, no=no):
                    source = joined(board, files[board], initial, yes, no)
                    req = Request(panel, start, start + len(term.encode()), FACT, PATHS)
                    fact = Inspector({**files, board: source}).decide(req).answer["facts"][FACT]
                    self.assertEqual(fact["comparison"], "present" if mask else "absent")
                    self.assertEqual(fact["variableMasks"], [mask])
