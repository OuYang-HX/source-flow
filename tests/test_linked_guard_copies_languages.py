"""Caller-local caption tests constrain only the parameter they copy."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_guard_languages import OPTIONS, guarded
from tests.test_linked_word_languages import FACT, drawings


def local_guard(board, source, value, literal, equal):
    guarded_source = guarded(board, source, equal)
    before, branch = guarded_source.split("if ", 1)
    branch = branch.replace("right", "tone", 1).replace('"r"', f'"{literal}"', 1)
    if board.endswith(".py"):
        declaration = f"tone = {value}\n    "
    elif board.endswith(".go"):
        declaration = f"var tone string = {value}\n    "
    elif board.endswith(".java"):
        declaration = f"String tone = {value}; "
    elif board.endswith(".js"):
        declaration = f"const tone = {value}; "
    else:
        declaration = f"const tone: string = {value}; "
    return before + declaration + "if " + branch


class LinkedGuardCopiesLanguages(TestCase):
    def test_local_guard_on_forwarded_or_independent_text(self):
        for files, board, panel, term in drawings():
            start = files[panel].encode().index(term.encode())
            for value, literal in (("right", "gold"), ('"r" + right', "rose"), ("left", "ink")):
                for equal in (True, False):
                    with self.subTest(board=board, value=value, equal=equal):
                        source = local_guard(board, files[board], value, literal, equal)
                        req = Request(panel, start, start + len(term.encode()), FACT, OPTIONS)
                        fact = Inspector({**files, board: source}).decide(req).answer["facts"][FACT]
                        fixed = equal and value != "left"
                        self.assertEqual(fact["comparison"], "absent" if fixed else "present")
                        self.assertEqual(fact["variableMasks"], [0] if fixed else [1])
