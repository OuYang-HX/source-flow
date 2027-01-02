"""A local Boolean can constrain the text selected by its true arm."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_flag_languages import OPTIONS, draw
from tests.test_linked_word_languages import FACT, drawings


def computed(path, compound, alternate):
    source = draw(path, False, alternate)
    if path.endswith(".py"):
        param, local = "title: str", "ok"
        condition = 'day and title == "ink"' if compound else "not day"
    elif path.endswith(".go"):
        param, local = "title string", "var ok bool"
        condition = 'day && title == "ink"' if compound else "!day"
    elif path.endswith(".java"):
        param, local = "String title", "boolean ok"
        condition = 'day && title.equals("ink")' if compound else "!day"
    else:
        param, local = ("title", "const ok") if path.endswith(".js") else (
            "title: string", "const ok: boolean")
        condition = 'day && title === "ink"' if compound else "!day"
    if compound:
        source = source.replace(")", ", " + param + ")", 1)
    head, branch = source.split("if ", 1)
    semi = "" if path.endswith((".py", ".go")) else ";"
    branch = branch.replace("day", "ok", 1).replace('"a"', "title" if compound else '"ink"')
    return f"{head}{local} = {condition}{semi}\n    if {branch}"


class ComputedFlagLanguages(TestCase):
    def test_local_flag_preserves_the_title_constraint(self):
        for files, board, panel, term in drawings():
            view = files[panel].replace(term, "title")
            start = view.encode().index(b"emit(title)") + len(b"emit(")
            for compound in (True, False):
                for alternate, expected in (("ink", "absent"), ("gold", "present")):
                    with self.subTest(board=board, compound=compound, alternate=alternate):
                        caller = computed(board, compound, alternate)
                        snapshot = {**files, board: caller, panel: view}
                        req = Request(panel, start, start + len(b"title"), FACT, OPTIONS)
                        fact = Inspector(snapshot).decide(req).answer["facts"][FACT]
                        self.assertEqual(fact["comparison"], expected)
