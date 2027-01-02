"""Compare guarded and unconditional captions assembled by the caller."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_guard_joins_languages import PATHS, joined
from tests.test_linked_word_languages import FACT, drawings
from tests.test_open_word_languages import OPTIONS as OPEN


def caption(board, source, fixed=False, fallback=None):
    if board.endswith(".py"):
        part = "'k'" if fixed else "right"
        local = 'label = f"in{' + part + '}"\n    '
        call = "paint(right)"
    elif board.endswith(".java"):
        part = '"k"' if fixed else "right"
        local = f'String label = "in".concat({part}); '
        call = "View.paint(right)"
    else:
        part = '"k"' if fixed else "right"
        decl = "const label" if board.endswith(".js") else "const label: string"
        local = decl + " = `in${" + part + "}`; "
        call = "paint(right)"
    if fallback is None:
        return source.replace(call, local + call.replace("right", "label"))
    guarded = joined(board, source, "paper", "label", f'"{fallback}"')
    return guarded.replace('"r"', '"k"').replace("if ", local + "if ", 1)


class WordTemplateLanguages(TestCase):
    def test_caption_with_and_without_a_guard(self):
        for files, board, panel, term in drawings():
            if board.endswith(".go"):
                continue
            start = files[panel].encode().index(term.encode())
            for options, fixed, fallback, expected in (
                (PATHS, False, "ink", "absent"),
                (PATHS, False, "sky", "present"),
                (OPEN, True, None, "absent"),
                (OPEN, False, None, "present"),
            ):
                with self.subTest(board=board, fixed=fixed, fallback=fallback):
                    caller = caption(board, files[board], fixed, fallback)
                    req = Request(panel, start, start + len(term.encode()), FACT, options)
                    fact = Inspector({**files, board: caller}).decide(req).answer["facts"][FACT]
                    self.assertEqual(fact["comparison"], expected)
