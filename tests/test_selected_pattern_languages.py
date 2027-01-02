"""Keep a selected caption key correlated with the flag that chose it."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_flag_languages import OPTIONS
from tests.test_linked_word_languages import FACT, drawings


def draw(path, negated):
    if path.endswith(".py"):
        guard = "not day" if negated else "day"
        return f'''from panel import paint
def draw(day: bool, title: str):
    key = "ink"
    if day:
        key = "sky"
    t = "ink"
    if title == key:
        if {guard}:
            t = title
    paint(t)
'''
    guard = "!day" if negated else "day"
    if path.endswith(".go"):
        return f'''package art
func draw(day bool, title string) {{
    var key string = "ink"
    if day {{ key = "sky" }}
    var t string = "ink"
    if title == key {{ if {guard} {{ t = title }} }}
    paint(t)
}}
'''
    if path.endswith(".java"):
        head = "package art; class Board { static void draw(boolean day, String title) {"
        decl, equals, tail = "String {}", "title.equals(key)", "View.paint(t); } }"
    else:
        typed = not path.endswith(".js")
        signature = "(day: boolean, title: string): void" if typed else "(day, title)"
        head = 'import { paint } from "./panel";\nfunction draw' + signature + " {"
        decl = "let {}: string" if typed else "let {}"
        equals, tail = "title === key", "paint(t); }"
    return f'''{head}
    {decl.format("key")} = "ink";
    if (day) {{ key = "sky"; }}
    {decl.format("t")} = "ink";
    if ({equals}) {{ if ({guard}) {{ t = title; }} }}
    {tail}
'''


class SelectedPatternLanguages(TestCase):
    def test_nested_flag_selects_which_key_can_reach_the_panel(self):
        for files, board, panel, term in drawings():
            start = files[panel].encode().index(term.encode())
            for negated, expected in ((True, "absent"), (False, "present")):
                with self.subTest(board=board, negated=negated):
                    snapshot = {**files, board: draw(board, negated)}
                    req = Request(panel, start, start + len(term.encode()), FACT, OPTIONS)
                    fact = Inspector(snapshot).decide(req).answer["facts"][FACT]
                    self.assertEqual(fact["comparison"], expected)
