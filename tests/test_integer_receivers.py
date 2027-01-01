"""Qualified classroom observations must have a simple external receiver."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_integer_influence import BASE, CAPTURE, FACT
from tests.test_integer_influence_languages import drawings


CALL = "canvas.emit(y,x)"
WHOLE = dict(BASE, outputMask=2, receiver="qualified")
SECOND = dict(CAPTURE, receiver="qualified")


def ask(path, src, selected=CALL, options=WHOLE, fact=FACT):
    start = src.encode().rindex(selected.encode())
    req = Request(path, start, start + len(selected.encode()), fact, options)
    return Inspector({path: src}).decide(req)


class IntegerReceivers(TestCase):
    def test_whole_call_and_second_capture_in_ten_languages(self):
        for path, src in drawings(CALL, False):
            for term, options in ((CALL, WHOLE), ("x", SECOND)):
                with self.subTest(path=path, term=term):
                    f = ask(path, src, term, options).answer["facts"][FACT]
                    self.assertEqual(f["comparison"], "changes", f.get("reasons"))
                    self.assertEqual((f["outputMask"], f["rows"], f["reached"]), (2, 9, 9))
                    if term == "x":
                        self.assertEqual(f["argumentIndex"], 1)

    def test_scoped_native_call(self):
        call = "Canvas::emit(y,x)"
        sources = dict(drawings(call, False))
        for path in ("Palette.cpp", "Palette.rs"):
            with self.subTest(path=path):
                f = ask(path, sources[path], call).answer["facts"][FACT]
                self.assertEqual(f["comparison"], "changes", f.get("reasons"))

    def test_receiver_option_is_explicit(self):
        for path, src in drawings(CALL, False):
            with self.subTest(path=path):
                result = ask(path, src, options=dict(BASE, outputMask=2))
                self.assertEqual(result.reason.value, "unsupported")

    def test_bound_receiver_is_not_external(self):
        for path, src in (
            ("Palette.java", "class Palette { static void paint(int x, int y) { "
                             "int canvas = x; canvas.emit(y,x); } }"),
            ("Palette.js", "function paint(x, canvas) { let y = canvas; canvas.emit(y,x); }"),
            ("Palette.py", "def paint(x, y):\n    canvas = y\n    canvas.emit(y,x)\n"),
        ):
            with self.subTest(path=path):
                self.assertEqual(ask(path, src).reason.value, "unsupported")

    def test_optional_computed_or_indirect_receiver_stays_unknown(self):
        for call in ("canvas?.emit(y,x)", 'canvas["emit"](y,x)', "tray().emit(y,x)",
                     "studio.canvas.emit(y,x)"):
            src = f"function paint(x, y) {{ {call}; }}"
            for term, options in ((call, WHOLE), ("x", SECOND)):
                with self.subTest(call=call, term=term):
                    self.assertEqual(ask("Palette.js", src, term, options).reason.value, "unsupported")

    def test_integer_contract_uses_the_same_argument_order(self):
        path = "Palette.py"
        src = dict(drawings(CALL, False))[path]
        for coefficients, expected, failures in (([0, 1], "absent", 0), ([1, 0], "present", 6)):
            with self.subTest(coefficients=coefficients):
                constraint = dict(arguments=coefficients, parameters=[-1, 0], operator="==", constant=0)
                opts = dict(domains=BASE["domains"], receiver="qualified", constraints=[constraint])
                result = ask(path, src, CALL, opts, "integer_contract")
                f = result.answer["facts"]["integer_contract"]
                self.assertEqual(f["comparison"], expected, f.get("reasons"))
                self.assertEqual((f["reached"], f["violations"]), (9, failures))
