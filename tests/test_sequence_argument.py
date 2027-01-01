"""Inspect a drawing strip exactly when it is passed to an observer."""
from unittest import TestCase

from jstring import Inspector, Reason, Request
from tests.test_sequence_boundary import COUNTED, FACT, TERMINATED


SLOT = dict(COUNTED, selection="argument")
ARG = dict(TERMINATED, model="counted", selection="argument", countArgument=1)
END = dict(TERMINATED, selection="argument")
PANEL = "# 色带\ndef draw():\n a=[2,7,8,0]\n emit(a, a[0])\n"


def ask(src, contract, *, prefix="emit(", name="a", file="panel.py"):
    start = src.encode().index((prefix + name).encode()) + len(prefix.encode())
    return Inspector({file: src}).decide(Request(file, start, start + len(name.encode()), FACT, contract))


class SequenceArgument(TestCase):
    def check(self, src, policy, comparison, first, **site):
        decision = ask(src, policy, **site)
        self.assertEqual(decision.reason, Reason.SOLVED)
        f = decision.answer["facts"][FACT]
        self.assertEqual((f["comparison"], f["first"]), (comparison, first))

    def test_state_stops_at_selected_argument(self):
        src = PANEL.replace(" emit(", " a[2]=0\n emit(") + " a[2]=8\n a[0]=1\n"
        self.check(src, SLOT, "present", 1)
        self.check(src, ARG, "present", 1)
        self.check(src, END, "absent", 1)

    def test_same_array_at_two_calls(self):
        src = PANEL + " a[3]=5\n display(a, a[0])\n"
        self.check(src, ARG, "absent", 2)
        later = ask(src, ARG, prefix="display(").answer["facts"][FACT]
        self.assertEqual(later["comparison"], "unknown")
        defined = "def emit(p, n):\n p[3]=0\n" + src.replace("emit(a, a[0])", "emit(a, 2)")
        self.check(defined, dict(ARG, helpers="locals"), "absent", 2)
        self.check(defined, dict(ARG, helpers="locals"), "present", None, prefix="display(")

    def test_alias_and_reversed_argument_positions(self):
        src = PANEL.replace("emit(a, a[0])", "strip=a\n strip[0]=1\n emit(a[0], strip)")
        self.check(src, dict(ARG, countArgument=0), "present", 2,
                   prefix="emit(a[0], ", name="strip")
        self.check(src.replace("strip[0]=1", "a[2]=0\n strip[0]=1"), SLOT, "absent", 1,
                   prefix="emit(a[0], ", name="strip")

    def test_count_from_literal_or_independent_strip(self):
        self.check(PANEL.replace(", a[0]", ", 2"), ARG, "absent", 2)
        self.check(PANEL.replace(", a[0]", ", 1"), ARG, "present", 2)
        src = PANEL.replace("emit(a, a[0])", "b=[8,1]\n emit(a, b[1])")
        self.check(src, ARG, "present", 2)
        self.check(src.replace(" emit(", " b[1]=2\n emit("), ARG, "absent", 2)

    def test_helper_mutates_before_emission(self):
        src = ("def trim(ink):\n ink[2]=0\n ink[0]=1\n" +
               PANEL.replace(" emit(", " trim(a)\n emit("))
        self.check(src, dict(ARG, helpers="locals"), "absent", 1)
        self.check(src, dict(SLOT, helpers="locals"), "absent", 1)

    def test_unproved_siblings_and_nested_statements(self):
        for src, policy in (
            (PANEL.replace("a[0]", "a[a[0]]"), ARG),
            (PANEL.replace("a[0]", "a[8]"), ARG),
            (PANEL.replace("a[0]", "tint(a)"), END),
            (PANEL.replace("a[0]", "a[0], mix(a)"), ARG),
            (PANEL.replace(" emit(", " if True:\n  emit("), SLOT),
            (PANEL.replace("emit(a, a[0])", "frame(emit(a, a[0]))"), ARG),
        ):
            with self.subTest(src=src):
                f = ask(src, policy).answer["facts"][FACT]
                self.assertEqual(f["comparison"], "unknown")

    def test_invalid_count_roles(self):
        for contract in (dict(END, model="counted"), dict(ARG, countIndex=0),
                         dict(END, countArgument=1), dict(END, countIndex=0),
                         dict(ARG, selection="call"), dict(COUNTED, countArgument=2),
                         dict(TERMINATED, model="counted", countArgument=1),
                         dict(ARG, countArgument=True), dict(ARG, countArgument=-1), dict(ARG, countArgument=16)):
            with self.subTest(contract=contract):
                self.assertEqual(ask(PANEL, contract).reason, Reason.INVALID_INPUT)

    def test_missing_or_non_integer_count_and_macro(self):
        for src, policy in ((PANEL, dict(ARG, countArgument=0)), (PANEL, dict(ARG, countArgument=2)),
                            (PANEL.replace("a[0]", "a"), ARG)):
            self.assertEqual(ask(src, policy).answer["facts"][FACT]["comparison"], "unknown")
        src = "#define N 2\nint draw(){int a[4]={2,7,8,0}; emit(a, 2); return 0;}"
        self.assertEqual(ask(src, ARG, file="paint.c").answer["facts"][FACT]["comparison"], "unknown")

    def test_context_and_queue_check_both_sites(self):
        from copy import deepcopy
        from jstring.review import review
        from jstring.review_context import _brief
        from jstring.review_queue import select
        from jstring.shape_schema import digest
        from tests.test_review_contract import record
        path = "panel.py"
        start = PANEL.encode().index(b"emit(") + 5
        report = review(None, {path:PANEL.encode()}, [record(path,PANEL,"a",start=start)],
                        captures="X",facts=FACT,contract=ARG)
        self.assertFalse(select(report,"sequence-boundary")[0])
        after = report["items"][0]["after"]
        brief = _brief(after)["facts"][FACT]
        self.assertEqual((brief["selection"],brief["argumentIndex"],brief["countArgument"]),("argument",0,1))
        original = after["facts"][FACT]
        for change in (dict(argumentCount=True),dict(argumentCount=1),dict(argumentIndex=1),
                       dict(countSite=original["site"]),dict(call=original["site"]),
                       dict(countArgument=0),dict(declared=True),dict(selection="index")):
            altered = deepcopy(report)
            f = altered["items"][0]["after"]["facts"][FACT]
            f.update(change)
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(altered,"sequence-boundary")[0],change)

    def test_nested_forwarders_at_the_actual_argument(self):
        from evaluation.quality.brush_sequence_sources import render
        from evaluation.quality.palette_cases import EXT
        for lang,ext in EXT.items():
            with self.subTest(lang=lang):
                src,_,_ = render(lang,(2,5,8,9),3,0,held=True)
                suffix = "" if lang in ("python","go") else ";"
                pad = " " * (8 if lang=="java" else 4)
                call = f"emit(a, a[0]){suffix}\n{pad}a[3] = 8{suffix}\n{pad}"
                src = src.replace("return a[0]",call+"return a[0]")
                f = ask(src,dict(ARG, helpers="locals"),file="paint."+ext).answer["facts"][FACT]
                self.assertEqual((f["comparison"],f.get("first")),("absent",2),f["reasons"])
                self.assertEqual(len(f["calls"]),2)

    def test_readme_example(self):
        from examples.sequence_review import example
        item, = example()["items"]
        for side,relation,first in (("before","aligned",2),("after","early",1)):
            f = item[side]["facts"][FACT]
            self.assertEqual((f["relation"],f["declared"],f["first"]),(relation,2,first))
