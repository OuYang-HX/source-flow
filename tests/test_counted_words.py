"""Small independent word enumerations for bounded repetition and absolute anchors."""
from itertools import product
from unittest import TestCase

from jstring.counted_words import compile_counted
from jstring.regular_words import compile_word
from tests.test_text_acceptance import example, fact, QUEUE, select


def match(s):
    return compile_counted(s)[0]


class CountedWords(TestCase):
    def test_whole_text_and_zero_width(self):
        for pattern in ("", "^", "$", "^$", "$^", "x{0}", "(^(x|y){0}$){2}", "(x?){0,}"):
            self.assertTrue(match(pattern)(""), pattern)
        for pattern in ("a^", "$a", "^a$b", "a$^", "a$z?", "(a$){2}"):
            accept = match(pattern)
            for text in ("a","aa","ab","a\n","az",""):
                self.assertEqual(accept(text), pattern=="a$z?" and text=="a", (pattern,text))
        self.assertTrue(match(r"\^\$\{a\}")("^${a}"))
        self.assertFalse(match("^x$")("x\n"))
        self.assertTrue(match("(^x|y$){2}")("xy"))
        self.assertFalse(match("(^x|y$){2}")("xx"))

    def test_closed_open_and_nested_counts(self):
        patterns = {"a{2,4}": {"aa","aaa","aaaa"},
                    "(ab|b){1,2}": {"ab","b","abab","abb","bab","bb"},
                    "(a{1,2}b){2}": {"abab","aabab","abaab","aabaab"},
                    "a{0,2}b{0,2}": {"a"*i+"b"*j for i in range(3) for j in range(3)},
                    "(a?){2,}": {"a"*i for i in range(7)},
                    "^(a|bb){0}b+$": {"b"*i for i in range(1,7)}}
        for pattern, expected in patterns.items():
            check = match(pattern)
            for n in range(7):
                for letters in product("ab",repeat=n):
                    text = "".join(letters)
                    self.assertIs(check(text),text in expected,(pattern,text))
        self.assertTrue(match("[🎨-🎪]{64}")("🎩"*64))
        self.assertTrue(match("墨{2,}")("墨"*1024))
        self.assertFalse(match("墨{2,}")("墨"))

    def test_grammar_bound_and_opt_in(self):
        for pattern in ("a{2,1}", "a{-1}", "a{,}", "a{,2}", "a{}","a{65}", "a{2,65}",
                        "(ab{20}){20}", "a{1}+", "a*{3}", "^?", "$*", "a{1}{1}", "a{١}",
                        "a{1,2}?", "a{2", "a}", "(a)\\1", "a{1,2,3}"):
            with self.subTest(pattern=pattern), self.assertRaises(ValueError):
                match(pattern)
        with self.assertRaises(ValueError):
            compile_word("^a{2}$")
        once = compile_counted("[axy]")[1]
        self.assertGreater(compile_counted("[axy]{5}")[1], once*3)

    def test_input_rows_and_review(self):
        spec = dict(kind="counted",pattern="^[A-Za-z]{5}$")
        result = example(actual=spec)
        self.assertEqual(fact(result)["disputed"], [0,1])
        self.assertEqual(select(result,QUEUE)[0],result["items"])
        ok = example(actual=spec,expected=dict(kind="allow",case="ascii",words=["ochre"]))
        self.assertFalse(select(ok,QUEUE)[0])
