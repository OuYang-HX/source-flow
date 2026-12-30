"""Public opt-in Java integer observations, including loss and rejection paths."""
from copy import deepcopy
import unittest

from jstring import Inspector
from jstring.inspection import select_facts
from jstring.review_context import _fact_summary
from tests.test_route_queries import observe, span


FILE = "Page.java"
KEYS = "integer_state,integer_constraints"


def _source(body, expression, params="", declarations=""):
    return ("// 页数\nclass Page { "+declarations+" static long width("+params+") { "+
            body+" return "+expression+"; } }")


def _facts(body, expression, params="", declarations="", keys=KEYS):
    source = _source(body, expression, params, declarations)
    view = Inspector({FILE: source})
    return view.at(FILE, **span(source, expression), facts=keys)["facts"]


class IntegerStorage(unittest.TestCase):
    def check(self, expect, *args):
        facts = _facts(*args)
        a, b = facts["integer_state"], facts["integer_constraints"]
        self.assertTrue(a["complete"] and b["complete"], facts)
        self.assertEqual(a["value"], expect)
        items = expect if isinstance(expect, list) else [expect]
        self.assertEqual(b["interval"], dict(lower=min(items), upper=max(items)))
        return facts

    def test_opt_in_only_and_order_independence(self):
        self.assertEqual(len(select_facts("all")), 16)
        self.assertTrue(set(KEYS.split(",")) <= set(select_facts("full")) - set(select_facts("all")))
        normal = "state,constraints,value"
        text = _source("byte ink=127; ink++;", "ink")
        data = {FILE: text}
        view = Inspector(data)
        q = span(text, "ink")
        before = view.at(FILE, **q, facts=normal)
        extra = view.at(FILE, **q, facts=KEYS)
        self.assertEqual(before, view.at(FILE, **q, facts=normal))
        self.assertEqual(extra, Inspector(data).at(FILE, **q, facts=KEYS))
        self.assertNotIn("value", before["facts"]["state"])
        self.assertEqual(extra["facts"]["integer_state"]["value"], -128)
        combined = view.at(FILE, **q, facts=KEYS+",value")["facts"]
        self.assertEqual(combined["value"]["basis"], "integer_state")
        self.assertEqual(view.at(FILE, **q, facts=KEYS+","+normal)["facts"]["value"],
                         before["facts"]["value"])
        src = "def f(): return 1\n"
        other = Inspector({"a.py": src}).at("a.py", **span(src, "1"), facts=KEYS)
        self.assertFalse(any(v["complete"] for v in other["facts"].values()))
        self.assertEqual(set(_fact_summary(other)["facts"]), set(KEYS.split(",")))

    def test_update_evaluation_order_and_implicit_compound_cast(self):
        self.check(127, "byte p=127;", "p++")
        self.check(-128, "byte p=127;", "++p")
        self.check(9, "short ink=3; int total=ink++ + (ink+=(short)2);", "total")
        self.check(6, "short ink=3; int total=ink++ + (ink+=(short)2);", "ink")
        self.check(-2, "byte dots=127;", "dots+=dots++")
        self.check([1, 2], "int page=1;", "more ? page++ : ++page", "boolean more")
        self.check(8, "int n=91; int out=(n=4)+n++;", "out")
        self.check(2, "int n=1; int v=true ? n++ : --n;", "n")

    def test_width_promotion_shift_mask_minimum_and_remainder(self):
        self.check(-2147483648, "int x=-2147483648;", "x / -1")
        self.check(0, "long x=-9223372036854775808L;", "(int)(x/-1)")
        self.check(1, "long x=0x8000000000000000L;", "x >>> -1")
        self.check(2, "int small=1;", "small << 33L")
        self.check(-1, "long n=-9007199254740993L;", "n % 2")
        self.check(-1, "int n=0;", "~n")
        self.check(0, "char n=65535; n++;", "n")
        self.check(66, "char letter='A';", "letter+1")
        self.check(-128, "var ink=(byte)127; ink++;", "ink")
        self.check(-2147483648, "var ink=2147483647; ink++;", "ink")

    def test_full_width_intersection_before_wrapping(self):
        self.check([-128, -127, 126, 127], "if (p<126L || p>129L) return 0;", "(byte)p", "long p")
        self.check([-2147483648, -2147483647, 2147483647],
                   "if (p<2147483647L || p>2147483649L) return 0;", "(int)p", "long p")
        self.check([-2, -1, 1, 2], "if (p < -2 || p > 2 || p==0) return 0;", "p", "long p")
        self.check([0, 65534, 65535], "if (p<65533) return 0; p++;", "p", "char p")
        for condition in ("p<=9223372036854775807L", "p>=-9223372036854775808L"):
            data = _facts(f"if ({condition}) return 1;", "p", "long p")
            self.assertNotIn("value", data["integer_state"])
            self.assertNotIn("interval", data["integer_constraints"])

    def test_discontinuous_image_cannot_claim_only_the_endpoints(self):
        items = _facts("if (p<120 || p>140) return 0;", "(byte)p", "int p")
        self.assertNotIn("value", items["integer_state"])
        self.assertEqual(items["integer_constraints"]["interval"], {"lower": -128, "upper": 127})
        items = _facts("", "(short)p", "long p")
        self.assertNotIn("value", items["integer_state"])
        self.assertEqual(items["integer_constraints"]["interval"], {"lower": -32768, "upper": 32767})

    def test_json_limits_do_not_destroy_internal_precision(self):
        for expr in ("9007199254740992L", "-9007199254740992L", "0x7fffffffffffffffL"):
            answer = _facts("long n="+expr+";", "n")
            self.assertFalse(answer["integer_state"]["complete"])
            self.assertNotIn("value", answer["integer_state"])
            self.assertNotIn("interval", answer["integer_constraints"])
        self.check(1, "long n=9007199254740993L;", "(int)n")
        self.check(9007199254740991, "long n=9007199254740991L;", "n")
        answer = _facts("if(n<1L)return 0;", "n", "long n")["integer_constraints"]
        self.assertEqual(answer["interval"], dict(lower=1, upper=None))

    def test_zero_divisor_never_falls_through_to_a_later_proof(self):
        for op in ("/", "%"):
            for body in (f"int n=0; n {op}= 0; n *= 0;", f"int k=0; int a=1 {op} k; int n=3;"):
                answer = _facts(body, "n")
                for summary in answer.values():
                    self.assertFalse(summary["complete"])
                    self.assertNotIn("value", summary)
                    self.assertNotIn("interval", summary)

    def test_aliases_share_the_cell_type(self):
        self.check(65535, "char[] a=new char[]{0}; char[] b=a; b[0]--;", "a[0]")
        self.check(-128, "byte[] a={127}; a[0]++;", "a[0]")
        self.check(-32768, "Box a=new Box(); a.n=32767; Box b=a; b.n++;", "a.n", "",
                   "static class Box { short n; }")
        self.check(-2147483648, "int[] a={2147483647};", "a[0]+1")
        self.check(4, "Box b=new Box(); b.n=3; inc(b);", "b.n", "",
                   "static class Box { byte n; } static void inc(Box b) { b.n++; }")

    def test_closed_overload_resolution_uses_types_not_the_current_value(self):
        methods = ("static int pick(short v){return 2;} static int pick(int v){return 4;}"
                   "static int pick(long v){return 8;}")
        for source, arg, expected in (("byte z=1;", "((z))", 2), ("char z=1;", "z", 4),
                                      ("short z=1;", "z+1", 4), ("int z=1;", "(long)z", 8),
                                      ("long z=1;", "z", 8), ("short z=1;", "z<<1L", 4),
                                      ("", "-2147483648", 4), ("", "1", 4)):
            result = self.check(expected, source, "pick("+arg+")", "", methods)
            self.assertIn("callee", {e["role"] for e in result["integer_state"]["evidence"]})

    def test_ambiguous_or_unresolved_calls_cannot_pick_a_body(self):
        methods = ("static int f(long x,int y){return 1;} static int f(int x,long y){return 2;}")
        self.assertNotIn("value", _facts("", "f(1,1)", "", methods)["integer_state"])
        self.assertNotIn("value", _facts("int x=1;", "external(x)")["integer_state"])

    def test_edited_snapshots_evidence_and_review_privacy(self):
        base = _source("short v=32767; v++;", "v")
        head = base.replace("32767", "32766")
        view = Inspector({FILE: base})
        point = span(base, "v")
        old = view.at(FILE, **point, facts=KEYS)
        ref = deepcopy(old)
        old["facts"]["integer_state"]["evidence"][0]["byteOffset"].clear()
        old["facts"]["integer_constraints"]["interval"].clear()
        updated = view.updated({FILE: head})
        self.assertEqual(updated.at(FILE, **point, facts=KEYS), Inspector({FILE: head}).at(FILE, **point, facts=KEYS))
        self.assertEqual(view.at(FILE, **point, facts=KEYS), ref)
        item = observe({FILE: base}, FILE, "v", KEYS)
        self.assertNotIn("value", item["after"]["facts"]["integer_state"])
        self.assertNotIn("interval", item["after"]["facts"]["integer_constraints"])
        self.assertEqual(observe({FILE: base}, FILE, "v", KEYS, True)["after"]["facts"], ref["facts"])
