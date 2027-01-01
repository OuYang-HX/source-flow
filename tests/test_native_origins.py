"""Native text only after checking signature, storage and lexical provenance."""
from unittest import TestCase

from jstring import Reason
from jstring.review import review
from jstring.review_queue import select
from tests.test_accumulator_origins import FACT, QUERY, LOCAL, ask, graph
from tests.test_review_contract import record


OPTS = {k:v for k,v in QUERY.items() if k != "storage"}
DIRECT = {k:v for k,v in LOCAL.items() if k != "storage"}
ARG = "copy(copy(tint))"
C = '''void observe(const char *label) {}
const char *copy(const char *s) {
    const char *piece = s;
    return piece;
}
void sketch(const char *tint) {
    observe(copy(copy(tint)));
}
void morning(void) { sketch("tile"); }
'''
R = '''fn observe(label: &str) {}
fn copy(s: &str) -> &str {
    let piece: &str = s;
    piece
}
fn sketch(tint: &str) {
    observe(copy(copy(tint)));
}
fn morning() { sketch("tile"); }
'''
CASES = (("Art.c", C), ("Art.cpp", C), ("art.rs", R))


class NativeOrigins(TestCase):
    def test_calls_values_and_open_inputs(self):
        for file, source in CASES:
            with self.subTest(file=file):
                q = ask(source, ARG, file, OPTS)
                self.assertEqual(q.reason, Reason.SOLVED, q.diagnostics)
                f = q.answer["facts"][FACT]
                self.assertEqual((f["comparison"], f["invocations"]), ("literal-only",1))
                calls = [n for n in f["nodes"] if n["kind"] == "call-return"]
                self.assertEqual(len(calls), 2)
                self.assertEqual(calls[0]["target"], calls[1]["target"])
                self.assertNotEqual(calls[0]["id"], calls[1]["id"])
                local = ask(source, ARG, file, DIRECT)
                self.assertEqual(local.answer["facts"][FACT]["comparison"], "parameter-component")
                other = source.splitlines()[-1].replace("morning","evening").replace("tile","ink")
                changed = ask(source+other+"\n", ARG, file, OPTS)
                self.assertEqual(changed.answer["facts"][FACT]["agreement"]["comparison"], "divergent")

    def test_revision_comparison(self):
        for file, src in CASES:
            for value, mode in (('("tile")', "equal"), ('"mosaic"', "changed")):
                after = src.replace('"tile"', value)
                p = review({file:src.encode()}, {file:after.encode()}, [record(file,after,ARG)],
                           before_records=[record(file,src,ARG)], captures="X", facts=FACT,
                           contract=OPTS, align_text_origins=True)
                self.assertTrue(graph(p)["complete"])
                self.assertEqual(p["items"][0]["textDelta"]["comparison"], mode)
                self.assertEqual(bool(select(p, "text-change")[0]), mode=="changed")

    def test_unverified_signatures_and_effects(self):
        for name, src in CASES:
            rust = name.endswith("rs")
            cases = [
                src[src.index("\n")+1:],
                src.replace("observe(", "missing(",1),
                src.replace('sketch("tile")', 'sketch(source())'),
                src.replace('"tile"', r'"ti\nle"'),
                src.replace("label: &str", "label: &mut str") if rust else
                    src.replace("const char *label", "char *label"),
                src.replace("let piece", "let mut piece") if rust else
                    src.replace("const char *piece", "char *piece"),
                src.replace("    piece\n", "    opaque(piece)\n") if rust else
                    src.replace("return piece;", "piece = s; return piece;"),
                "#[inline]\n"+src if rust else "#define TINT 1\n"+src,
                src.replace('let piece: &str = s;', 'let unused = s; let piece = s;') if rust else
                    src.replace('return piece;', 'const char *unused = piece; return piece;'),
            ]
            for i, case in enumerate(cases):
                with self.subTest(file=name, edit=i):
                    self.assertEqual(ask(case, ARG, name, OPTS).reason, Reason.UNSUPPORTED)

    def test_limits(self):
        for file, src in CASES:
            target = "copy("*10 + "tint" + ")"*10
            self.assertEqual(ask(src.replace(ARG,target),target,file,OPTS).reason, Reason.EXHAUSTED)
            too_long = src.replace('"tile"', '"'+("d"*1024)+'"')
            self.assertEqual(ask(too_long, ARG, file, OPTS).reason, Reason.EXHAUSTED)
