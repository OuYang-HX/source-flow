"""Static inspection of brush examples. The snippets are never executed."""
import unittest

from jstring import Inspector
from jstring.call_totals import describe
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


def _selection(body, java=False):
    if java:
        file = "Brush.java"
        source = ("class Brush { void paint(boolean wide) { " + body +
                  " } void dab() {} void dot() {} }")
    else:
        file = "brush.py"
        source = "def paint(wide, dab, dot):\n    " + body.replace("\n", "\n    ") + "\n"
    pieces = source.encode().split(b"@")
    raw = bytearray()
    spans = []
    for index, piece in enumerate(pieces):
        if index % 2:
            spans.append((len(raw), len(raw) + len(piece)))
        raw.extend(piece)
    view = Inspector({file: raw.decode()})
    return view, file, tuple(view.evaluator.exact_node(file, *span) for span in spans)


def _args(body, java=False):
    view, file, sites = _selection(body, java)
    ev = view.evaluator
    fn = enclosing(sites[0])
    unit = view._unit(fn, ev.language_of(file))
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return (flow, file, fn, unit), sites


class CallTotalsTests(unittest.TestCase):
    def check(self, body, maximum, lo, hi, comparison, java=False):
        args, sites = _args(body, java)
        result = describe(*args, contract=(sites, maximum))
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["kind"], "call-totals")
        self.assertEqual((result["minCount"], result["maxCount"], result["comparison"]),
                         (str(lo), str(hi), comparison))
        self.assertTrue(result["assumptions"])
        calls = [e for e in result["evidence"] if e["role"] == "call"]
        self.assertCountEqual([(e["file"], e["line"], *e["byteOffset"].values()) for e in calls],
                              [(args[1], s.start_point.row + 1, *s.byte_range) for s in sites])
        return result

    def rejected(self, args, contract):
        result = describe(*args, contract=contract)
        self.assertFalse(result["complete"], result)
        self.assertEqual(result["comparison"], "unknown")
        self.assertTrue(result["reasons"])
        self.assertFalse({"minCount", "maxCount", "count"} & result.keys())

    def test_mutually_exclusive_guards(self):
        self.check("# 画笔\nif wide: @dab()@\nif not wide: @dot()@\ndab()",
                   1, 1, 1, "within-limit")
        self.check("if (wide) @dab()@; else @dot()@; if (wide) @dot()@;",
                   1, 1, 2, "crosses-limit", java=True)

    def test_shared_entry_flag_and_large_loop(self):
        self.check("if wide: @dab()@\nfor i in range(1000000000):\n"
                   "    if not wide: @dot()@", 0, 1, 1000000000, "over-limit")

    def test_java_transfers(self):
        result = self.check("for (int i=0; i<10; i++) { if (i==2) continue; "
                            "@dot()@; if (wide) return; if (i==4) break; @dab()@; } @dot()@;",
                            7, 1, 8, "crosses-limit", java=True)
        self.assertTrue({"guard", "loop", "initialization", "transfer", "function"}
                        <= {e["role"] for e in result["evidence"]})

    def test_limits(self):
        self.check("\n".join(["@dab()@"] * 16), 16, 16, 16, "within-limit")
        args, sites = _args("\n".join(["@dab()@"] * 17))
        for contract in (None, ((), 1), (sites, 1), (sites[:1] * 2, 1),
                         (sites[:1], True), (sites[:1], -1), (sites[:1], 10**78)):
            self.rejected(args, contract)

    def test_magnitude_and_empty_loop(self):
        self.check("for i in range(0): @dot()@", 0, 0, 0, "within-limit")
        args, sites = _args(f"for i in range({10**40}):\n    for j in range({10**38}): @dab()@")
        self.rejected(args, (sites, 1))


    def test_incomplete_or_effectful_selection(self):
        for body in ("@dab()@\nreturn\nwide = False", "if missing: @dot()@",
                     "for i in @range(3)@:\n    @dab()@", "@dot()@\n@dab@()",
                     "@dab()@\nif False: dot(dab())"):
            args, sites = _args(body)
            self.rejected(args, (sites, 1))
        args, sites = _args("@dab()@")
        self.rejected((*args[:2], sites[0], args[3]), (sites, 1))
        self.rejected(args, (_args("@dot()@")[1], 1))
