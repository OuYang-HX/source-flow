from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, return_text
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record

FILE, FACT = "sheet.py", "text_structure"
SEP = dict(model="separator", token="||", escape="^", quote="'")
BALANCE = dict(model="balance", open="[", close="]", quote="'", escape="^")


def sheet(first, second, tail=""):
    return (f'def page(day):\n    x = "{first}"\n    if day: x = "{second}"\n'
            f'    y = x + "{tail}"\n    draw(y)\n')


def query(src, config=SEP, fact=FACT):
    start = src.encode().rindex(b"y)")
    return Request(FILE, start, start+1, fact, config)


def ask(first, second, config=SEP, tail=""):
    src = sheet(first, second, tail)
    return Inspector({FILE: src}).decide(query(src, config)).to_dict()


class Structure(TestCase):
    def test_escape_quote_and_cross_fragment_constructs(self):
        for a, b, tail, options, expected in (
                ("tone^|", "tone|", "|", SEP, [1]),
                ("'tone||red'", "tone^^||", "", SEP, [1]),
                ("'tone^'||red'", "'a||b'||", "", SEP, [1]),
                ("[]", "][", "", BALANCE, [1]),
                ("'[[]'", "[", "", BALANCE, [1]),
                ("[^[", "[]", "]", BALANCE, [1]),
                ("demo", "@@", "", dict(model="leader", token="@"), [0, 1]),
                ("'sky'", "'sky^'", "", dict(model="quote", quote="'", escape="^"), [1]),
                ("a^^", "b^^^", "", dict(model="escape", escape="^"), [1])):
            result = ask(a, b, options, tail)
            self.assertEqual(result["reason"], "solved", result)
            self.assertEqual(result["answer"]["facts"][FACT]["matching"], expected)

    def test_invalid_controls_and_unsupported_suffix(self):
        for options in (dict(SEP, escape="'"), dict(SEP, token=""), dict(SEP, token="^one"),
                        dict(SEP, token="x"*9), dict(BALANCE, close="["), dict(model=[]),
                        dict(model="leader", token=1), dict(SEP, extra="")):
            self.assertEqual(ask("x", "y", options)["reason"], "invalid_input")
        for last in ("||^", "||'", "a'"):
            answer = ask("||", last)
            self.assertEqual(answer["reason"], "unsupported")
            self.assertFalse(answer["answer"]["facts"][FACT]["matching"])
        self.assertEqual(ask("[]", "["*33, BALANCE)["reason"], "exhausted")

    def test_input_group_and_independent_questions(self):
        src = sheet("blue^||", "blue||")
        config = dict(SEP, model="structure", check="separator", mask=1)
        reqs = [query(src), query(src, config, "input_influence"), query(src, BALANCE)]
        with patch.object(return_text, "describe", wraps=return_text.describe) as traced:
            results = Inspector({FILE: src}).decide_many(reqs)
            self.assertEqual(traced.call_count, 1)
        self.assertEqual([r.answer["facts"][q.fact]["comparison"] for r, q in zip(results, reqs)],
                         ["present", "changes", "absent"])
        self.assertNotIn("blue", str([r.to_dict() for r in results]))

    def test_question_queues(self):
        for value, retained in (("x", 0), ("||", 1), ("'x", 1)):
            src = sheet("paint", value)
            for name, options in ((FACT, SEP), ("input_influence", dict(SEP, model="structure",
                                                                       check="separator", mask=1))):
                data = review(None, {FILE: src.encode()}, [record(FILE, src, "y")], captures="X",
                              facts=name, contract=options)
                queue = name.replace("_", "-")
                self.assertEqual(len(select(data, queue)[0]), retained)
                data["items"][0]["after"]["facts"][name]["syntax"] = {}
                self.assertTrue(select(data, queue)[0])
