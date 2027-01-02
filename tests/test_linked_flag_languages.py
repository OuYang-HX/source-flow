"""A Boolean caller parameter selects the title sent to a sibling panel."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_guard_joins_languages import PATHS
from tests.test_linked_word_languages import FACT, drawings


OPTIONS = dict(PATHS, flags="booleans")


def draw(path, negated, alternate):
    if path.endswith(".py"):
        condition = "not day" if negated else "day"
        return ('from panel import paint\ndef draw(day: bool):\n    t = "ink"\n'
                f'    if {condition}:\n        t = "a"\n    else:\n        t = "{alternate}"\n'
                '    paint(t)\n')
    flag = "!day" if negated else "day"
    if path.endswith(".go"):
        return ('package art\nfunc draw(day bool) {\n    var t string = "ink"\n'
                f'    if {flag} {{ t = "a" }} else {{ t = "{alternate}" }}\n    paint(t)\n}}\n')
    if path.endswith(".java"):
        head = "package art; class Board { static void draw(boolean day) { String t"
        tail = "View.paint(t); } }"
    else:
        param, result, local = ("", "", "") if path.endswith(".js") else (
            ": boolean", ": void", ": string")
        head = f'import {{ paint }} from "./panel";\nfunction draw(day{param}){result} {{ let t{local}'
        tail = "paint(t); }"
    return (head + ' = "ink";\n'
            + f'    if ({flag}) {{ t = "a"; }} else {{ t = "{alternate}"; }}\n    ' + tail)


class LinkedFlagLanguages(TestCase):
    def test_flag_controls_title_only_when_arms_differ(self):
        for files, board, panel, term in drawings():
            view = files[panel].replace(term, "title")
            start = view.encode().index(b"emit(title)") + len(b"emit(")
            for negated in (False, True):
                for alternate, comparison, mask in (("a", "absent", 0), ("b", "present", 1)):
                    with self.subTest(board=board, negated=negated, alternate=alternate):
                        snapshot = {**files, board: draw(board, negated, alternate), panel: view}
                        req = Request(panel, start, start + len(b"title"), FACT, OPTIONS)
                        fact = Inspector(snapshot).decide(req).answer["facts"][FACT]
                        self.assertEqual(fact["comparison"], comparison)
                        self.assertEqual(fact["variableMasks"], [mask])
