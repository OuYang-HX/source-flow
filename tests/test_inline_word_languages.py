"""Compare inline and locally saved conditional captions across files."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_guard_joins_languages import PATHS
from tests.test_linked_word_languages import FACT, drawings


def caption(board, source, fallback, local):
    call = "paint"
    separator = "; "
    if board.endswith(".py"):
        expr = f'right if right == "r" else "{fallback}"'
        decl, separator = "tone", "\n    "
    elif board.endswith(".java"):
        expr = f'right.equals("r") ? right : "{fallback}"'
        decl, call = "String tone", "View.paint"
    else:
        expr = f'right === "r" ? right : "{fallback}"'
        decl = "const tone" if board.endswith(".js") else "const tone: string"
    body = f"{decl} = {expr}{separator}{call}(tone)" if local else f"{call}({expr})"
    return source.replace(f"{call}(right)", body)


class InlineWordLanguages(TestCase):
    def test_conditional_caption_at_caller(self):
        for files, board, panel, term in drawings():
            if board.endswith(".go"):
                continue
            start = files[panel].encode().index(term.encode())
            for local in (False, True):
                for fallback, mask in (("r", 0), ("s", 1)):
                    with self.subTest(board=board, local=local, fallback=fallback):
                        source = caption(board, files[board], fallback, local)
                        req = Request(panel, start, start + len(term.encode()), FACT, PATHS)
                        fact = Inspector({**files, board: source}).decide(req).answer["facts"][FACT]
                        self.assertEqual(fact["comparison"], "present" if mask else "absent")
                        self.assertEqual(fact["variableMasks"], [mask])
