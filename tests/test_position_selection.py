"""The same native drawing position as an ast-grep capture or whole match."""
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import _brief
from jstring.review_queue import select
from tests.test_review_contract import record


class PositionSelection(TestCase):
    def read(self, src, hit, opts, expected, ext="cpp"):
        path = "strip." + ext
        q = Request(path, src.index(hit), src.index(hit) + len(hit), "pointer_origin", opts)
        result = Inspector({path:src}).decide(q)
        if expected == "invalid":
            self.assertEqual(result.reason.value, "invalid_input")
            return
        f = result.answer["facts"]["pointer_origin"]
        self.assertEqual(f["comparison"], expected, f.get("reasons"))
        return f

    def test_expression_and_whole_call(self):
        expr = "(2 + p) - &a[2*1]"
        call = f"emit({expr})"
        src = f"void draw(){{ int a[3]={{0}}; int *p=&a[1]; {call}; }}"
        for ext in ("c", "cpp"):
            for hit, opts in ((expr, dict(selection="expression")),
                              (call, dict(selection="difference", argument=0))):
                f = self.read(src, hit, dict(opts, inputs="zero"), "absent", ext)
                self.assertEqual(f["differences"], [1])
                self.assertEqual(f["site"]["byteOffset"]["start"], src.index(hit))

    def test_bool_inputs_and_context(self):
        name = "emit(p,a)"
        opts = dict(selection="pair", originArgument=1, argument=0, inputs="booleans", expect="same-position")
        for ext, flag in (("c","_Bool"),("cpp","bool")):
            src = (f"void draw({flag} move){{ int a[3]={{0}}; int *p=a;"
                   f" if(move){{ p=1+a; }} {name}; }}")
            f = self.read(src, name, opts, "present", ext)
            self.assertEqual((f["matchingRows"], f["differences"], f["separateRows"]), ([1],[0,1],[]))
            path = "strip." + ext
            report = review(None, {path:src.encode()}, [record(path,src,name)], whole_match=True,
                            facts="pointer_origin", contract=opts)
            self.assertTrue(select(report, "pointer-origin")[0])
            brief = _brief(report["items"][0]["after"])["facts"]["pointer_origin"]
            self.assertEqual((brief["witnessRow"],brief["positions"]), (1, [[0,1],[0,0]]))

    def test_one_past_store_and_other_arguments(self):
        opts = dict(selection="difference", argument=1, inputs="zero")
        for before, other, expected in (("a[1]=0;","0","absent"), ("p[0]=7;","0","unknown"),
                                        ("","adjust()","unknown"), ("","p - a","unknown")):
            call = f"emit({other}, p - a)"
            src = f"void draw(){{ int a[2]={{0}}; int *p=a+2; {before} {call}; }}"
            self.read(src, call, opts, expected)

    def test_no_guessing_contracts(self):
        call = "emit(a,a)"
        src = f"void draw(){{ int a[3]={{0}}; {call}; }}"
        for opts in (dict(selection="pair", originArgument=0, argument=0, expect="same-position"),
                     dict(selection="difference", argument=True),
                     dict(selection="expression", argument=0),dict(selection="cast")):
            self.read(src, call, dict(opts, inputs="zero"), "invalid")
