"""Only local zero-value standard builders can contribute text in Go."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request, Reason
from jstring.review import review
from jstring.review_queue import select
from tests.test_accumulator_origins import FACT, LOCAL, QUERY, ask, graph
from tests.test_review_contract import record

FILE = "Sheet.go"
TARGET = "draft.String()"
PAINT = '''package studio
import caption "strings"
func draw(label string) {}
func paint(hue string) {
    var draft caption.Builder
    draft.WriteString("canvas")
    base := draft.String()
    var label caption.Builder
    label.WriteString(base)
    label.WriteString(hue)
    tone := label.String()
    draft.WriteString(tone)
    draw(draft.String())
}
func start() { paint("sky") }
'''


def page(source=PAINT):
    return review(None, {FILE: source.encode()}, [record(FILE, source, TARGET)],
                  facts=FACT, captures="X", contract=QUERY)


class GoBuilders(TestCase):
    def test_two_independent_builders_and_caller(self):
        p = page()
        f = graph(p)
        self.assertTrue(f["complete"], f["reasons"])
        self.assertEqual((f["comparison"], f["agreement"]["comparison"]), ("literal-only", "uniform"))
        self.assertFalse(select(p, "argument-agreement")[0])
        joins = [n for n in f["nodes"] if n["kind"] == "text-join"]
        self.assertEqual([(n["identity"], len(n["edges"])) for n in joins], [(0,2), (1,2), (0,1)])
        copy = deepcopy(p)
        graph(copy)["nodes"][0]["storageEvents"][2]["action"] = "alias"
        self.assertTrue(select(copy, "argument-agreement")[0])
        local = ask(PAINT, TARGET, FILE, LOCAL)
        self.assertEqual(local.reason, Reason.SOLVED, local.diagnostics)
        self.assertEqual(local.answer["facts"][FACT]["comparison"], "parameter-component")

    def test_ordinary_import_and_empty_builder(self):
        src = PAINT[:PAINT.index("    draft.WriteString")] + "    draw(draft.String())\n}\n"
        src = src.replace('caption "strings"', '"strings"').replace("caption.Builder", "strings.Builder")
        self.assertEqual(ask(src, TARGET, FILE, LOCAL).reason, Reason.SOLVED)
        self.assertFalse(select(page(src), "argument-agreement")[0])
        opts = dict(QUERY)
        del opts["storage"]
        self.assertEqual(ask(src, TARGET, FILE, opts).reason, Reason.UNSUPPORTED)

    def test_conflicts_and_unsupported_writes(self):
        for old, new in (
                ('"strings"', '"studio/drawing"'), ('caption "strings"', '"strings"'),
                ('caption "strings"', '. "strings"'), ('"strings"', '"bytes"'),
                ('hue string', 'caption string'), ('hue string', 'hue int'),
                ('hue string', 'hue []string'), ('caption.Builder', 'caption.Buffer'),
                ('var draft', 'caption := "sun"\n    var draft'),
                ('var draft caption.Builder', 'var draft caption.Builder = makeDraft()'),
                ('base :=', 'shadow := draft\n    base :='),
                ('base :=', 'pass(&draft)\n    base :='),
                ('base :=', 'draft.Reset()\n    base :='),
                ('base :=', 'draft.WriteString(ink())\n    base :=')):
            with self.subTest(old=old, new=new):
                result = ask(PAINT.replace(old,new), TARGET, FILE, QUERY)
                self.assertEqual(result.reason, Reason.UNSUPPORTED, result.diagnostics)

    def test_package_shadowing_is_snapshot_scoped(self):
        src = {FILE: PAINT, "Other.go": "package studio\nvar caption string\n"}
        i = PAINT.rindex(TARGET)
        decision = Inspector(src).decide(Request(FILE, i, i+len(TARGET), FACT, QUERY))
        self.assertEqual(decision.reason, Reason.UNSUPPORTED)
