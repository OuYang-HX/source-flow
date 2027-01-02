"""A caller builds the exact caption used by its equality guard."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_guard_joins_languages import PATHS, joined
from tests.test_linked_word_languages import FACT, drawings


def named_pattern(board, source, alternate):
    caller = joined(board, source, "paper", "right", f'"{alternate}"')
    if board.endswith(".py"):
        decl = "{}"
    elif board.endswith(".go"):
        decl = "var {} string"
    elif board.endswith(".java"):
        decl = "String {}"
    else:
        decl = "const {}" if board.endswith(".js") else "const {}: string"
    semi = "" if board.endswith((".py", ".go")) else ";"
    locals_ = (decl.format("head") + ' = "in"' + semi + "\n    "
               + decl.format("alias") + ' = head + "k"' + semi + "\n    ")
    return (caller.replace("right", "title").replace('"r"', "alias")
            .replace("if ", locals_ + "if ", 1))


class NamedPatternLanguages(TestCase):
    def test_caption_equal_to_concatenated_local(self):
        for files, board, panel, term in drawings():
            start = files[panel].encode().index(term.encode())
            for alternate, expected in (("ink", "absent"), ("blue", "present")):
                with self.subTest(board=board, alternate=alternate):
                    caller = named_pattern(board, files[board], alternate)
                    req = Request(panel, start, start + len(term.encode()), FACT, PATHS)
                    fact = Inspector({**files, board: caller}).decide(req).answer["facts"][FACT]
                    self.assertEqual(fact["comparison"], expected)
