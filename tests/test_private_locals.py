"""Python method locals use the nearest textual class's private prefix."""
import unittest

from tests.test_bindings import locate
from tests.test_local_components import locate as component, rows
from jstring import Inspector, Reason


class PrivateLocals(unittest.TestCase):
    def test_class_name_and_nfkc(self):
        for owner in ("Kit", "_Kit", "__Kit", "Kit"):
            source = (f"class {owner}:\n    def paint(self):\n"
                      "        __ｔone = 3\n        return _Kit__tone\n")
            with self.subTest(owner=owner):
                index, node = locate(source, marker="_Kit__tone")
                self.assertEqual(index.declaration(node).text, "__ｔone".encode())
                self.assertEqual(index.initializer(node).text, b"3")

    def test_nearest_class_wins_and_nested_function_inherits(self):
        src = ("class A:\n    class B:\n        def paint(self):\n"
               "            def line(__tone):\n                return _B__tone\n")
        index, node = locate(src, marker="_B__tone")
        self.assertEqual(index.declaration(node).text, b"__tone")
        index, node = locate(src.replace("_B__", "_A__"), marker="_A__tone")
        self.assertIsNone(index.declaration(node))

    def test_dunder_all_underscore_and_plain_function(self):
        for head, spelling, lookup in (("class ___:", "__tone", "_X__tone"),
                                        ("class X:", "__tone__", "_X__tone__"),
                                        ("", "__tone", "_X__tone")):
            indent = "    " if head else ""
            src = f"{head}\n{indent}def draw({spelling}):\n{indent}    return {lookup}\n"
            index, node = locate(src, marker=lookup)
            self.assertIsNone(index.declaration(node))

    def test_limit_on_transformed_spelling(self):
        name = "A"*250
        source = f"class {name}:\n    def draw(__tone):\n        return __tone\n"
        index, _ = locate(source, marker="__tone")
        self.assertTrue(index.exhausted)
        self.assertIn("private binding length limit exceeded", index.issues)

    def test_private_local_must_not_look_like_a_global_receiver(self):
        from tests.test_text_choices import ask
        src = ("class Pen:\n    @staticmethod\n    def paint(day):\n"
               "        _Pen__draw = day\n        tone = 'blue'\n        __draw(tone)\n")
        self.assertEqual(ask(src).reason, Reason.UNSUPPORTED)

    def test_parameter_replaces_prior_literal(self):
        text = ("class Line:\n    @staticmethod\n    def paint(tint):\n"
                "        _Line__tone = 1\n        __tone = tint\n        return _Line__tone\n")
        file, request = component(text, word="_Line__tone")
        reply = Inspector({file: text}).decide(request)
        self.assertEqual(reply.reason, Reason.SOLVED, reply.diagnostics)
        self.assertEqual(rows(reply)["comparison"], "parameter-component")
