"""Parse only tiny, synthetic drawing methods."""
from types import SimpleNamespace
from unittest import TestCase

from tree_sitter import Parser

from jstring.bindings import Bindings
from jstring.languages import grammar
from jstring.predicates import declared
from jstring.stable_copies import stable_copy


def proof(body, params="int ink"):
    text = f"class Palette {{ int shade; long paint({params}) {{ {body} }} }}"
    root = Parser(grammar("java")).parse(text.encode()).root_node
    assert not root.has_error
    method = root.named_child(0).child_by_field_name("body").named_child(1)
    names = Bindings(method, "java")
    storage = {d: declared(d, "java", storage=True) for d, *_ in names.references()}
    flow = SimpleNamespace(ir=SimpleNamespace(bindings=names), storage=storage,
                           budget=SimpleNamespace(spend=lambda: None))
    at = text.rindex("return ") + len("return ")
    return stable_copy(flow, root.descendant_for_byte_range(at, at+1))


class StableCopies(TestCase):
    def test_wrap_before_widening(self):
        for expr, width in [("ink+1", 32), ("1L+(ink)", 64), ("ink - -1", 32)]:
            p = proof(f"long red = ({expr}); long blue = red; return blue;")
            self.assertEqual((p.root.text, p.delta, p.bits, p.storage_bits), (b"ink", 1, width, 64))
            self.assertEqual([(s.declaration.text, s.bits, s.storage_bits) for s in p.steps],
                             [(b"red", width, 64), (b"blue", 0, 64)])
            self.assertEqual(p.steps[0].initializer.text, f"({expr})".encode())

    def test_promotion(self):
        p = proof("long red = ink; long blue = red - 2; return blue;", "char ink")
        self.assertEqual((p.delta, p.bits), (-2, 64))
        p = proof("int red = ink + 0xffffffff; return red;", "byte ink")
        self.assertEqual((p.delta, p.bits), (-1, 32))
        self.assertEqual(proof("return ink;").steps, ())

    def test_local_identity(self):
        p = proof("{ int red = 3; red++; } int red = 9; long blue = red; return blue;")
        self.assertEqual(p.root.parent.child_by_field_name("value").text, b"9")
        self.assertEqual((p.delta, p.bits), (0, 0))

    def test_unknown(self):
        for body in [
            "int red = shade; return red;", "int red = this.shade; return red;",
            "{ int shade = ink; } int red = shade; return red;",
            "int red = ink; ink++; return red;", "int red = ink; ++red; return red;",
            "int red = ink; red += 2; return red;", "int red = ink; (ink)++; return red;",
            "Integer red = ink; int blue = red; return blue;",
            "int red = (short)ink; return red;", "short red = ink; return red;",
            "int red = ink + 1L; return red;", "int red = 2 - ink; return red;",
            "int red = ink+1; long blue = red+1L; return blue;",
            "int a=ink,b=a,c=b,d=c,e=d; return e;",
            "int red=" + "("*18 + "ink" + ")"*18 + "; return red;",
        ]:
            with self.subTest(body=body):
                self.assertIsNone(proof(body))
        for param in ["Integer ink", "int ink[]", "int[] ink", "char ink"]:
            self.assertIsNone(proof("short red = ink; return red;", param))
