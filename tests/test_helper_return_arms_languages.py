"""Compare early and paired returns in a sibling caption helper."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_linked_guard_joins_languages import PATHS
from tests.test_linked_word_languages import FACT, drawings


def badge(path, fallback, explicit_else):
    if path.endswith(".py"):
        tail = "    else:\n        " if explicit_else else "    "
        return ('def badge(word):\n    if word == "r":\n        return word\n'
                + tail + f'return "{fallback}"\n')

    semi = ";"
    end = "}\n"
    if path.endswith(".go"):
        head = "package art\nfunc badge(word string) string"
        condition = 'word == "r"'
        semi = ""
    elif path.endswith(".java"):
        head = "package art; class Labels { static String badge(String word)"
        condition = '(word.equals("r"))'
        end = "} }\n"
    else:
        kind = "" if path.endswith(".js") else ": string"
        head = f"export function badge(word{kind}){kind}"
        condition = '(word === "r")'
    first = f"if {condition} {{ return word{semi} }}"
    second = f'return "{fallback}"{semi}'
    tail = f" else {{ {second} }}" if explicit_else else "\n    " + second
    return head + " {\n    " + first + tail + "\n" + end


class HelperReturnArmsLanguages(TestCase):
    def test_return_paths_preserve_the_guard_on_word(self):
        for files, board, panel, term in drawings():
            helper, = files.keys() - {board, panel}
            start = files[panel].encode().index(term.encode())
            for explicit_else in (False, True):
                for fallback, comparison, mask in (("r", "absent", 0), ("b", "present", 1)):
                    with self.subTest(helper=helper, explicit_else=explicit_else, fallback=fallback):
                        snapshot = {**files, helper: badge(helper, fallback, explicit_else)}
                        req = Request(panel, start, start + len(term.encode()), FACT, dict(PATHS))
                        fact = Inspector(snapshot).decide(req).answer["facts"][FACT]
                        self.assertEqual(fact["comparison"], comparison)
                        self.assertEqual(fact["variableMasks"], [mask])
