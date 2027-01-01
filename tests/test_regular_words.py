"""Small studio captions and independent checks of whole-string acceptance."""

from itertools import product
from unittest import TestCase

from jstring.regular_words import compile_word


class RegularWordsTest(TestCase):
    def test_literal_scalar_and_full_match(self):
        empty = compile_word("")
        self.assertIs(empty(""), True)
        self.assertIs(empty("纸"), False)
        label = compile_word("墨A🎨")
        self.assertTrue(label("墨A🎨"))
        for value in ("墨a🎨", "墨A", "墨A🎨纸", "纸墨A🎨", "墨A🎨\n"):
            self.assertFalse(label(value))
        dot = compile_word(".")
        for value in ("🎨", "纸", "\r", "é"):
            self.assertTrue(dot(value))
        for value in ("", "\n", "e\u0301", "\ud800", "\udfff"):
            self.assertFalse(dot(value))
        self.assertTrue(compile_word("墨\n纸")("墨\n纸"))
        self.assertFalse(compile_word("é")("e\u0301"))

    def test_classes_and_escapes(self):
        brush = compile_word("[A-Ca-z]+[^墨]")
        for value in ("Aa纸", "C🎨", "zz\n"):
            self.assertTrue(brush(value))
        for value in ("DA纸", "z墨", "A", "纸"):
            self.assertFalse(brush(value))
        self.assertTrue(compile_word("[🎨-🎪]")("🎩"))
        self.assertTrue(compile_word(r"[\]\[\-\^\\]+")("]-[^\\"))
        self.assertTrue(compile_word("[-A][A-]")("--"))
        self.assertTrue(compile_word(r"\.\^\$\[\]\(\)\{\}\|\?\*\+\\")(".^$[](){}|?*+\\"))

    def test_choice_precedence_and_repetition(self):
        word = compile_word("墨|蓝(纸|笔)+红?")
        for value in ("墨", "蓝纸", "蓝笔纸红", "蓝纸纸笔"):
            self.assertTrue(word(value))
        for value in ("", "墨红", "蓝红", "纸红", "蓝笔红红"):
            self.assertFalse(word(value))
        self.assertTrue(compile_word("(墨?)*")(""))
        self.assertTrue(compile_word("(墨*)+")(""))

    def test_short_words_by_enumeration(self):
        match = compile_word("(墨|墨蓝)*纸?")
        for length in range(7):
            for letters in product("墨蓝纸", repeat=length):
                label = "".join(letters)
                body = label.removesuffix("纸")
                expected = "纸" not in body and not body.startswith("蓝") and "蓝蓝" not in body
                self.assertIs(match(label), expected, label)

    def test_ambiguous_cycles(self):
        match = compile_word("(墨|墨墨|墨?)*蓝")
        self.assertFalse(match("墨" * 4096))
        self.assertTrue(match("墨" * 4096 + "蓝"))
        self.assertTrue(match("蓝"))

    def test_limits_and_invalid_syntax(self):
        self.assertTrue(compile_word("🎨" * 128)("🎨" * 128))
        self.assertTrue(compile_word("(" * 16 + "墨" + ")" * 16)("墨"))
        for pattern in (
            None, b"ink", "纸" * 129, "(" * 17 + "墨" + ")" * 17,
            "^墨", "墨$", "墨{2}", "{", "}", r"(墨)\1", r"\d", r"\n", r"\a", "\\",
            "?", "*", "+", "墨**", "墨??", "墨+?", "墨*+", "墨?+", "(?=墨)", "(?:墨)",
            "(?!墨)", "(?i)墨", "(", ")", "()", "|墨", "墨|", "墨||纸", "墨(纸|)",
            "[]", "[^]", "[纸", "]", "[z-a]", "[a-b-c]", "[a--z]", "[[墨]]", "[a&&b]",
            r"[\s]", "\ud800", "[\udfff]", "墨\ud800纸",
        ):
            with self.subTest(pattern=pattern), self.assertRaises(ValueError):
                compile_word(pattern)
