"""A sibling badge helper may collapse all open titles to one color."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_guard_joins_languages import PATHS
from tests.test_linked_word_languages import FACT, drawings


def badge(path, fallback):
    if path.endswith(".java"):
        return ('package art; class Labels { static String badge(String word) { '
                f'return word.equals("r") ? word : "{fallback}"; }} }}')
    if path.endswith(".py"):
        return f'def badge(word):\n    return word if word == "r" else "{fallback}"\n'
    kind = "" if path.endswith(".js") else ": string"
    return (f'export function badge(word{kind}){kind} {{ '
            f'return word === "r" ? word : "{fallback}"; }}')


class ReturnChoiceLanguages(TestCase):
    def test_conditional_return_in_separate_badge_file(self):
        for files, board, panel, term in drawings():
            if board.endswith(".go"):
                continue
            helper, = files.keys() - {board, panel}
            start = files[panel].encode().index(term.encode())
            for fallback, comparison, mask in (("r", "absent", 0), ("b", "present", 1)):
                with self.subTest(helper=helper, fallback=fallback):
                    snapshot = {**files, helper: badge(helper, fallback)}
                    req = Request(panel, start, start + len(term.encode()), FACT, PATHS)
                    fact = Inspector(snapshot).decide(req).answer["facts"][FACT]
                    self.assertEqual(fact["comparison"], comparison)
                    self.assertEqual(fact["variableMasks"], [mask])
